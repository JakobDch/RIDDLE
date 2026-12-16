"""Entity lookup: find which classes and properties carry a given name.

When a question names a real-world thing ("Mayo Clinic", "North Sea"), that
name lives in the DATA, not in class or property names, so schema search cannot
find it. This module answers: *where in the data space does this string occur?*

The search goes through the SPARQL endpoint itself, one text property at a
time. It needs nothing but the endpoint, so it works the same on a virtual and
on a materialised knowledge graph. Searchable are literals whose declared
datatype is textual; numbers, dates and geometries are not names.

What could not be searched is named in the result (an endpoint without a
schema, a property that did not answer in time): a missing match there is not
evidence that the entity does not exist. An endpoint that is down aborts the
run instead of looking like "no match".
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx

from riddle_baseline.catalog import Catalog
from riddle_baseline.dataspace import endpoint_url
from riddle_baseline.query_slots import coordinated
from riddle_baseline.reconnect import reconnecting
from riddle_baseline.schema import SchemaStore

_TEXT_DATATYPES = {
    "http://www.w3.org/2001/XMLSchema#string",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString",
    "http://www.w3.org/2000/01/rdf-schema#Literal",
}
MAX_VALUE_LENGTH = 500
QUERY_TIMEOUT = 20
MAX_VALUES_PER_READING = 8
# Some endpoints have 160 text properties and answer in about 1.5 s each: the budget leaves room for all of them.
SEARCH_TIME_BUDGET = 480.0
# An endpoint goes on working on a query its client gave up on and has few connections, so
# the search of one endpoint ends when this many of its properties did not answer in time.
MAX_SLOW_PROPERTIES = 2
# How many bearers one class lookup names (the query travels in the URL).
CLASS_LOOKUP_CHUNK = 25


def is_text_datatype(datatype: str | None) -> bool:
    if datatype is None or datatype == "":
        return True
    return str(datatype) in _TEXT_DATATYPES


@dataclass
class EntityMatch:
    """One reading of a searched name: a class/property that carries it."""

    dataset: str
    class_uri: str
    property_uri: str
    values: list[str] = field(default_factory=list)
    n_entities: int = 0
    value_counts: dict[str, int] = field(default_factory=dict)


class SparqlEntitySearch:
    """Search through the SPARQL endpoint itself, one text property per query."""

    def __init__(self, dataset: str, endpoint: str, properties: Sequence[str]):
        self.dataset = dataset
        self.endpoint = endpoint
        self.properties = list(properties)

    def available(self) -> bool:
        return bool(self.endpoint and self.properties)

    def search(self, keyword: str, limit: int = 50, deadline: float | None = None) -> tuple[list[EntityMatch], int]:
        """``(matches, number of properties not searched)``. A property is not searched when its
        query fails or gets no answer in ``QUERY_TIMEOUT`` s, when ``MAX_SLOW_PROPERTIES`` before it
        got none, or when ``deadline`` (``time.monotonic()``) has passed. A connection that fails
        raises: the endpoint is down."""
        escaped = keyword.replace("\\", "\\\\").replace('"', '\\"')
        matches: dict[tuple, EntityMatch] = {}
        unsearched = slow = 0
        known: dict[str, list[str]] = {}  # the classes of the bearers looked up so far in this search
        lookups = True  # until the endpoint does not give classes in time: then the bearers go without
        for prop in self.properties:
            if slow >= MAX_SLOW_PROPERTIES or (deadline is not None and time.monotonic() >= deadline):
                unsearched += 1
                continue
            # The class of a bearer is asked for the bearers found, in a query of its own: asked together with the
            # name ("OPTIONAL { ?s a ?cls }") a virtual endpoint joins the name with every class it serves, which
            # takes 10 to more than 75 s where the name alone takes 1 to 2.5 s.
            query = (
                f"SELECT ?s ?o WHERE {{ ?s <{prop}> ?o "
                f'FILTER(isLiteral(?o) && CONTAINS(UCASE(STR(?o)), UCASE("{escaped}"))) }} '
                f"LIMIT {max(limit, 100)}"
            )
            try:
                r = coordinated(lambda: reconnecting(lambda: httpx.get(
                    self.endpoint, params={"query": query}, headers={"Accept": "application/sparql-results+json"},
                    timeout=QUERY_TIMEOUT), "entity search"), "entity search")
            except httpx.ReadTimeout:
                slow += 1
                unsearched += 1
                continue
            if r.status_code != 200:
                unsearched += 1
                continue
            found: list[tuple[str, str]] = []  # (bearer, name)
            for binding in r.json().get("results", {}).get("bindings", []):
                obj = binding.get("o") or {}
                if not is_text_datatype(obj.get("datatype")):
                    continue
                text = (obj.get("value") or "").strip()
                if not text or len(text) > MAX_VALUE_LENGTH:
                    continue
                found.append(((binding.get("s") or {}).get("value", ""), text))
            new = {s for s, _ in found if s and s not in known}
            if lookups and new:
                answered, lookups = self._classes_of(new)
                known.update(answered)
            for subject, text in found:
                for cls in known.get(subject) or [""]:
                    key = (self.dataset, cls, prop)
                    match = matches.setdefault(key, EntityMatch(self.dataset, cls, prop))
                    match.n_entities += 1
                    match.value_counts[text] = match.value_counts.get(text, 0) + 1
        return _finalize(matches.values()), unsearched

    def _classes_of(self, subjects: set[str]) -> tuple[dict[str, list[str]], bool]:
        """``(classes of the bearers asked, whether the endpoint answered in time)``, asked with the bearers
        bound. A bearer whose classes the endpoint does not give is kept without a class: its name was found,
        which is what the search is for. After a lookup that got no answer in time the search asks for no more
        classes on this endpoint (on some, the class of a bound bearer alone takes longer than the time a
        query gets)."""
        iris = sorted(s for s in subjects if s.startswith(("http://", "https://", "urn:")) and not set(s) & set(' <>"{}|\\^`'))
        out: dict[str, list[str]] = {}
        for start in range(0, len(iris), CLASS_LOOKUP_CHUNK):
            chunk = iris[start:start + CLASS_LOOKUP_CHUNK]
            query = f"SELECT ?s ?cls WHERE {{ VALUES ?s {{ {' '.join(f'<{s}>' for s in chunk)} }} ?s a ?cls }}"
            try:
                r = coordinated(lambda: reconnecting(lambda: httpx.get(
                    self.endpoint, params={"query": query}, headers={"Accept": "application/sparql-results+json"},
                    timeout=QUERY_TIMEOUT), "entity search"), "entity search")
            except httpx.ReadTimeout:
                return out, False
            if r.status_code != 200:
                continue
            for s in chunk:
                out.setdefault(s, [])  # asked and answered: not asked again, also when it has no class
            for binding in r.json().get("results", {}).get("bindings", []):
                subject = (binding.get("s") or {}).get("value", "")
                cls = (binding.get("cls") or {}).get("value", "")
                if subject and cls and cls not in out.setdefault(subject, []):
                    out[subject].append(cls)
        return out, True


def _finalize(matches) -> list[EntityMatch]:
    """Representative values per reading; fewest bearers first."""
    out = []
    for match in matches:
        ordered = sorted(match.value_counts.items(), key=lambda kv: (kv[1], len(kv[0])))
        match.values = [v for v, _ in ordered[:MAX_VALUES_PER_READING]]
        out.append(match)
    out.sort(key=lambda m: (m.n_entities, len(m.values)))
    return out


# -- the tool ---------------------------------------------------------------


def _search_one_endpoint(store: SchemaStore, endpoint: str, family: str, keyword: str, limit: int,
                         deadline: float) -> tuple[list[EntityMatch], int, int] | None:
    """``(matches, properties not searched, text properties)`` of one endpoint; ``None`` when it
    has no URL or no text property and so cannot be searched this way."""
    try:
        url = endpoint_url(endpoint)
    except KeyError:
        return None
    backend = SparqlEntitySearch(endpoint, url, store.string_properties(family))
    if not backend.available():
        return None
    matches, unsearched = backend.search(keyword, limit=limit, deadline=deadline)
    return matches, unsearched, len(backend.properties)


def search_entities(store: SchemaStore, catalog: Catalog, keyword: str, endpoints: Sequence[str],
                    limit: int = 50, time_budget: float = SEARCH_TIME_BUDGET) -> str:
    """Find named entities by keyword in the data of the given endpoints; rendered as text."""
    entries = [catalog.resolve(e) for e in endpoints]
    deadline = time.monotonic() + time_budget
    searched: list[str] = []
    unreached: list[str] = []
    partly: list[str] = []
    family_of: dict[str, str | None] = {}
    all_matches: list[EntityMatch] = []
    for entry in entries:
        family_of[entry.id] = entry.schema
        found = None
        if entry.schema is not None and time.monotonic() < deadline:
            found = _search_one_endpoint(store, entry.id, entry.schema, keyword, limit, deadline)
        if found is None:
            unreached.append(entry.id)
            continue
        matches, unsearched, n_properties = found
        searched.append(entry.id)
        all_matches.extend(matches)
        if unsearched:
            partly.append(f"{entry.id} ({unsearched} of {n_properties} text properties)")
    all_matches.sort(key=lambda m: m.n_entities)

    if unreached:
        header = (f"Searched {len(searched)} of {len(entries)} endpoint(s). COULD NOT SEARCH: "
                  f"{', '.join(unreached)} — absence of a match there is NOT evidence the entity does not exist "
                  f"(federations and endpoints without a schema are not searchable this way; query them with "
                  f"run_sparql).")
    else:
        header = (f"Searched {len(searched)} endpoint(s): {', '.join(searched)}. "
                  f"This says nothing about the endpoints not searched.")
    lines = [header]
    if partly:
        lines.append(f"NOT SEARCHED, because the endpoint did not answer in time: {'; '.join(partly)} — absence "
                     f"of a match there is NOT evidence the entity does not exist. To look into one property, "
                     f"use find_values on its class.")
    if not all_matches:
        lines.append(f'No match for "{keyword}" in the endpoints above. Try a shorter fragment, '
                     f"a different spelling, or other endpoints.")
        return "\n".join(lines)
    lines.append("")
    lines.append(f'{len(all_matches)} reading(s) of "{keyword}" — each is a different answer to a counting question:')
    for m in all_matches[:limit]:
        examples = [f"{v} (x{m.value_counts[v]})" if m.value_counts.get(v, 1) > 1 else v for v in m.values]
        family = family_of.get(m.dataset)
        lines.append("")
        lines.append(f"{m.dataset} · {store.shorten(m.class_uri, family) or '(untyped)'} · "
                     f"{store.shorten(m.property_uri, family)} — {m.n_entities} entities")
        for example in examples:
            lines.append(f"    {example}")
    return "\n".join(lines)
