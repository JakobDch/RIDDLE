"""Tools of the single agent: catalogue, schema search, data value search,
entity search, free SPARQL, clarification, submission.

Two notions run through every tool and are kept apart on purpose:

* an **endpoint** is a catalogue entry — what the agent chooses between and
  queries (``ep17``, ``federation``, or ``catalog`` for the catalogue itself);
* a **schema** is a family of class semantic models that several endpoints may
  share. Schema tools take an endpoint and look at its schema; data tools send
  the query to the endpoint. No tool says which family an endpoint belongs to
  or which other endpoints speak the same schema: that is for the agent to find
  out from the catalogue and from the schemas themselves.

Every ``find_*`` result carries the ranker's probabilities; when the two best
candidates are close (see :func:`riddle_baseline.rankers.competing`) the result names them
as ``competing``, the agent's cue for a possible ambiguity — for endpoints
exactly as for classes, properties and values. Which ranker scores the
candidates is invisible to the tools. The baseline ranker (``scored = False``)
withholds that signal: the candidates come in rank order, without probabilities
and without ``competing``. The docstrings below are the tool descriptions the
agent sees; they do not mention the signal, so they are the same in every
condition.
"""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from riddle_baseline.benchmark.endpoints import scrub
from riddle_baseline.catalog import CATALOG_ENDPOINT, Catalog, CatalogEntry, get_catalog
from riddle_baseline.dataspace import endpoint_url, sparql
from riddle_baseline.entities import search_entities as _search_entities
from riddle_baseline.rankers.base import Ranker, competing
from riddle_baseline.schema import ClassInfo, SchemaStore
from riddle_baseline.users import DONT_KNOW_RESPONSE, UserProxy

TOP_K = 5
# A class model is shown whole when it fits; a longer one keeps every property with its range and leaves out
# descriptions, saying so (a tool result is cut at 12,000 characters, and a cut must never hide a property).
CLASS_MODEL_MAX_CHARS = 10_500


def fit_class_model(text: str, limit: int = CLASS_MODEL_MAX_CHARS) -> str:
    if len(text) <= limit:
        return text
    head, _, descriptions = text.partition("\n\n# ")  # prefixes, notes and triples | descriptions per property
    blocks = ("# " + descriptions).split("\n# ") if descriptions else []
    blocks = [blocks[0]] + ["# " + b for b in blocks[1:]] if blocks else []
    note = ("\n\n# Descriptions of {n} further properties are left out because the model is long; "
            "every property and its range is listed above.")
    kept: list[str] = []
    size = len(head) + len(note) + 10
    for block in blocks:
        if size + len(block) + 1 > limit:
            break
        kept.append(block)
        size += len(block) + 1
    out = head + ("\n\n" + "\n".join(kept) if kept else "")
    return out + note.format(n=len(blocks) - len(kept)) if len(kept) < len(blocks) else out
RDFS_RESOURCE = "http://www.w3.org/2000/01/rdf-schema#Resource"

# What the ranker is told per tool (an embedding ranker ignores it).
INSTRUCTIONS = {
    "find_endpoints": "Which endpoint of the data space holds what is searched for with this term? "
                      "Judge by what its publisher says it holds.",
    "find_classes": "Which class of the data schema denotes what is searched for with this term? "
                    "Synonyms, broader and narrower terms count as matches.",
    "find_properties": "Which property of this class denotes what is searched for with this term? "
                       "Synonyms and paraphrases count as matches.",
    "find_values": "Which of these data values is referred to? Other spellings, abbreviations "
                   "and former names count as matches.",
}


def search_query(term: str) -> str:
    return f"Search term: {term}"


def value_query(keyword: str) -> str:
    return f"Searched value: {keyword}"


def property_option(prop: str, cls: str, is_link: bool, range_: str | None) -> str:
    """How a property is shown to the ranker; ``range_`` None when the type is unknown."""
    kind = "links to" if is_link else "value of type"
    return f"Property {prop} of class {cls}" + (f", {kind} {range_}" if range_ else "")
TOP_K_ENDPOINTS = 8
# How long one query may run: run_sparql defaults to 60 s and the agent may raise it to 120 s,
# the time every intent query of the benchmark fits in; submit_answer always allows 120 s.
SPARQL_DEFAULT_TIMEOUT = 60
SPARQL_MAX_TIMEOUT = 120
MAX_VALUES = 3000
ROWS_SHOWN = 20

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]


def boolean_table(value: bool) -> dict[str, Any]:
    """The result of an ASK query as a one-row, one-column table (``answer``: true | false)."""
    return {"columns": ["answer"], "bindings": [{"answer": {"type": "literal", "value": str(bool(value)).lower()}}]}


@dataclass
class RunState:
    """Per-run state shared by the tools."""

    ranker: Ranker
    user: UserProxy
    store: SchemaStore
    on_event: EventCallback | None = None
    catalog: Catalog | None = None
    tool_log: list[dict] = field(default_factory=list)
    clarifications: list[dict] = field(default_factory=list)
    final: dict | None = None

    async def emit(self, event: dict[str, Any]) -> None:
        if self.on_event is not None:
            await self.on_event(event)


def _is_dont_know(text: str) -> bool:
    """The user picked the fixed "I don't know" choice (any spelling of it)."""
    t = text.strip().lower().rstrip(".!").replace("\u2019", "'")
    return t in {"i don't know", "i dont know", "don't know", "dont know", "weiß nicht", "ich weiß es nicht",
                 "ich weiß nicht"}


def build_tools(state: RunState) -> list:
    from langchain_core.tools import StructuredTool

    store = state.store
    catalog = state.catalog or get_catalog(store.datasets)
    state.catalog = catalog

    signal = state.ranker.scored

    def prob(p: float) -> dict:
        return {"probability": round(p, 3)} if signal else {}

    def cue(ranked, label) -> dict:
        return {"competing": c} if signal and (c := competing(ranked, label)) else {}

    def timed(name, fn):
        def wrapper(**kwargs):
            t0 = time.perf_counter()
            try:
                return fn(**kwargs)
            except (KeyError, ValueError) as exc:
                return {"error": str(exc.args[0]) if exc.args else str(exc)}
            finally:
                state.tool_log.append({"tool": name, "args": kwargs,
                                       "seconds": round(time.perf_counter() - t0, 3)})
        return wrapper

    # -- resolution helpers ---------------------------------------------------

    def entry_of(endpoint: str) -> CatalogEntry:
        entry = catalog.get(endpoint)
        if entry is None:
            raise KeyError(f"Unknown endpoint {endpoint!r}. Use an identifier from list_endpoints or find_endpoints.")
        return entry

    def schema_of(endpoint: str) -> str:
        """The schema family behind an endpoint (never shown to the agent)."""
        entry = entry_of(endpoint)
        if entry.schema is None:
            raise KeyError(f"{entry.id!r} has no schema of its own. Look at the schema of an endpoint that holds "
                           f"the data.")
        return entry.schema

    def class_of(name: str, endpoint: str) -> ClassInfo:
        return store.find_class(name, schema_of(endpoint))

    # -- catalogue ------------------------------------------------------------

    def list_endpoints() -> str:
        """Every endpoint of the data space in one line each: identifier, what it holds, who publishes it."""
        return catalog.listing()

    def find_endpoints(term: str) -> dict:
        """Find the endpoints whose published description fits a term, best first.

        term: a short phrase for the kind of data or the organisation looked for,
        e.g. "museum collections", "school enrolment Canada".
        """
        options = catalog.ranking_options()
        ranked = state.ranker.rank(search_query(term), INSTRUCTIONS["find_endpoints"],
                                   options, min_p=0.02, top_k=TOP_K_ENDPOINTS)

        def label(k: str) -> str:
            e = catalog.entries[k]
            return f"{e.id} — {e.title}"

        return {
            "endpoints": [{"endpoint": k, "title": catalog.entries[k].title, "publisher": catalog.entries[k].publisher,
                           **prob(p)} for k, p in ranked],
            **cue(ranked, label),
        }

    def read_endpoint(endpoint: str) -> dict:
        """The full catalogue entry of one endpoint: description, publisher, keywords, theme,
        licence and the vocabularies it conforms to."""
        return entry_of(endpoint).record()

    # -- schema ---------------------------------------------------------------

    def find_classes(term: str, endpoint: str) -> dict:
        """Find the classes (kinds of things) of ONE endpoint's schema that a term refers to.

        term: a short noun phrase for ONE kind of thing, e.g. "museum object", "school".
        endpoint: the endpoint whose schema is searched.
        Returns classes, best first.
        """
        classes = store.classes(schema_of(endpoint))
        options = {k: c.describe() for k, c in classes.items()}
        ranked = state.ranker.rank(search_query(term), INSTRUCTIONS["find_classes"],
                                   options, min_p=0.02, top_k=TOP_K)
        return {
            "classes": [{"class": classes[k].qname, **prob(p)} for k, p in ranked],
            **cue(ranked, lambda k: classes[k].qname),
        }

    def read_class(class_name: str, endpoint: str) -> dict:
        """The full model of one class of an endpoint's schema: its PREFIX declarations, attributes
        (with value types) and links to other classes."""
        cls = class_of(class_name, endpoint)
        return {"class": cls.qname, "iri": cls.iri, "model": fit_class_model(store.class_model_text(cls))}

    def find_properties(term: str, class_name: str, endpoint: str) -> dict:
        """Find the properties of ONE class that a term refers to (an attribute or a link).

        term: a short phrase for one quantity or relation, e.g. "depth", "operator".
        Returns properties, best first.
        """
        cls = class_of(class_name, endpoint)
        ranges: dict[str, list[str]] = {}  # a property can have several ranges: every one is shown
        links: dict[str, bool] = {}
        for p in cls.properties:
            ranges.setdefault(p.qname, []).append(p.range)
            links[p.qname] = links.get(p.qname, False) or p.is_object
        shown = {q: " or ".join(sorted(set(r))) for q, r in ranges.items()}
        options = {q: property_option(q, cls.qname, links[q], shown[q]) for q in ranges}
        ranked = state.ranker.rank(search_query(term), INSTRUCTIONS["find_properties"],
                                   options, min_p=0.02, top_k=TOP_K)
        return {
            "class": cls.qname,
            "properties": [{"property": q, "range": shown[q], "is_link": links[q], **prob(p)} for q, p in ranked],
            **cue(ranked, lambda q: q),
        }

    def find_path(classes: list[str], endpoint: str) -> Any:
        """Object properties that connect the given classes of one endpoint's schema (for joins)."""
        return store.find_path(classes, schema_of(endpoint))

    # -- data -----------------------------------------------------------------

    def find_values(keyword: str, class_name: str, property_name: str, endpoint: str) -> dict:
        """Find the data values of a class's property that a keyword refers to — names,
        codes, statuses — in the data of ONE endpoint. Other spellings, abbreviations and
        former names count as matches.

        Class and property anchor the search: take them from read_class / find_properties.
        Returns the matching values, best first.
        """
        entry = entry_of(endpoint)
        cls = class_of(class_name, endpoint)
        prop = next((p for p in cls.properties if property_name.strip() in (p.qname, p.iri)), None)
        if prop is None:
            raise KeyError(f"{property_name!r} is not a property of {cls.qname}. Check read_class.")
        url = endpoint_url(entry.id)
        # rdfs:Resource stands for the resources that have no class: their values are found without a type triple
        base = (f"?s <{prop.iri}> ?v ." if cls.iri == RDFS_RESOURCE else f"?s a <{cls.iri}> ; <{prop.iri}> ?v .")
        count = sparql(url, f"SELECT (COUNT(DISTINCT ?v) AS ?n) WHERE {{ {base} }}")
        if "error" in count:
            return {"error": scrub(count["error"])}
        n = int(count["bindings"][0]["n"]["value"])
        prefilter = None
        if n <= MAX_VALUES:
            q = f"SELECT DISTINCT ?v WHERE {{ {base} }} LIMIT {MAX_VALUES}"
        else:
            tokens = re.findall(r"[\w\-./']{3,}", keyword)
            prefilter = "|".join(re.escape(t).replace("\\", "\\\\") for t in tokens)
            if not prefilter:
                return {"error": f"{n} distinct values; give a keyword with at least one word of 3+ letters."}
            q = f'SELECT DISTINCT ?v WHERE {{ {base} FILTER(regex(str(?v), "{prefilter}", "i")) }} LIMIT {MAX_VALUES}'
        res = sparql(url, q)
        if "error" in res:
            return {"error": scrub(res["error"])}
        values = list(dict.fromkeys(b["v"]["value"] for b in res["bindings"] if b["v"]["value"].strip()))
        if not values:
            return {"endpoint": entry.id, "values": [], "distinct_values": n,
                    "note": "No value of this property contains the keyword's words."}
        options = {f"v{i}": v for i, v in enumerate(values)}
        ranked = state.ranker.rank(value_query(keyword), INSTRUCTIONS["find_values"],
                                   options, min_p=0.02, top_k=TOP_K)
        return {
            "endpoint": entry.id, "class": cls.qname, "property": prop.qname, "distinct_values": n,
            "searched": len(values), "lexical_prefilter": bool(prefilter),
            "values": [{"value": options[k], **prob(p)} for k, p in ranked],
            **cue(ranked, lambda k: options[k]),
        }

    def search_entities(keyword: str, endpoints: list[str]) -> str:
        """Find named entities (a well, a hospital, a company) by keyword in the data of the given
        endpoints, without knowing class or property yet. Name the 1-3 endpoints the name most
        likely lives in; then pin down its exact value with find_values."""
        ids = [entry_of(e).id for e in endpoints]
        return _search_entities(store, catalog, keyword, ids)

    def run_sparql(query: str, endpoint: str, timeout_seconds: int = SPARQL_DEFAULT_TIMEOUT) -> dict:
        """Run any SPARQL query against one endpoint — to explore the data, count, sample
        values or test a join. Declare every prefix you use. Shows the first rows and the
        row count. The endpoint 'catalog' queries the DCAT catalogue itself.
        timeout_seconds: how long the query may run (default 60, at most 120); raise it
        for a heavy aggregation that is right but slow."""
        entry = entry_of(endpoint)
        timeout = max(5, min(int(timeout_seconds), SPARQL_MAX_TIMEOUT))
        res = (catalog.sparql(query) if entry.id == CATALOG_ENDPOINT
               else sparql(endpoint_url(entry.id), query, timeout=timeout))
        if "bindings" not in res:
            if "error" in res:
                res["error"] = scrub(res["error"])
            if "took longer" in str(res.get("error", "")) and timeout < SPARQL_MAX_TIMEOUT:
                res["error"] += f" Or allow up to {SPARQL_MAX_TIMEOUT} s with timeout_seconds."
            return res
        rows = [{k: v["value"][:200] for k, v in b.items()} for b in res["bindings"][:ROWS_SHOWN]]
        out = {"endpoint": entry.id, "columns": res["columns"], "row_count": len(res["bindings"]), "rows": rows}
        if len(res["bindings"]) > ROWS_SHOWN:
            out["note"] = (f"Showing the first {ROWS_SHOWN} of {len(res['bindings'])} rows. To see particular rows, "
                           "narrow the query (FILTER, or ORDER BY with LIMIT).")
        return out

    def submit_answer(query: str, endpoint: str, explanation: str) -> dict:
        """Submit the final answer: the SPARQL query and the endpoint it is to run on. It is
        executed; on success the task is complete. explanation: one or two sentences in the
        user's domain language saying what the result shows and whose data it comes from."""
        entry = entry_of(endpoint)
        if entry.id == CATALOG_ENDPOINT:
            raise KeyError("The catalogue describes the data space; the answer must come from a data endpoint.")
        # the submitted query always gets the full time a query may take
        res = sparql(endpoint_url(entry.id), query, timeout=SPARQL_MAX_TIMEOUT)
        if "boolean" in res:  # an ASK query: a yes/no answer, kept as a one-cell table
            res = boolean_table(res["boolean"])
        if "bindings" not in res:
            return {"error": scrub(res.get("error", "query returned no result set")),
                    "note": "Fix the query and submit again."}
        state.final = {"query": query, "endpoint": entry.id, "schema": entry.schema, "explanation": explanation,
                       "columns": res["columns"], "bindings": res["bindings"]}
        return {"accepted": True, "endpoint": entry.id, "row_count": len(res["bindings"])}

    fns = [list_endpoints, find_endpoints, read_endpoint, find_classes, read_class, find_properties,
           find_values, search_entities, find_path, run_sparql, submit_answer]
    # the timing wrapper takes **kwargs, so the argument schema comes from the original function
    tools = [StructuredTool.from_function(func=timed(f.__name__, f), name=f.__name__, description=f.__doc__,
                                          args_schema=StructuredTool.from_function(f).args_schema)
             for f in fns]

    async def ask_user(question: str, options: list[str]) -> str:
        """Ask the user about one choice their wording leaves open, and offer the answers to
        pick from. question: what is open, in their domain language (never class or property
        names). options: the readings you found, one answer each, worded so that the user can
        tell them apart. The user picks the answer they mean, or tells you that none of them
        is, or that they don't know. Leave options empty only to ask for a value the data
        cannot hold (where a vague measure draws the line). When several choices are open,
        call this once for each."""
        t0 = time.perf_counter()
        options = [str(o).strip() for o in options or [] if str(o).strip()]
        await state.emit({"type": "ask_user", "question": question, "options": options})
        answer = await state.user.ask(question, options)
        await state.emit({"type": "user_answer", "question": question, "answer": answer.text,
                          "user": state.user.name})
        state.clarifications.append({"question": question, "options": options, "answer": answer.text,
                                     "record": answer.record})
        state.tool_log.append({"tool": "ask_user", "args": {"question": question, "options": options},
                               "seconds": round(time.perf_counter() - t0, 3)})
        if _is_dont_know(answer.text):
            return DONT_KNOW_RESPONSE
        return answer.text

    tools.append(StructuredTool.from_function(coroutine=ask_user, name="ask_user", description=ask_user.__doc__))
    return tools
