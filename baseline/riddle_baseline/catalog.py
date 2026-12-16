"""The catalogue of the data space: every endpoint as its publisher describes it.

The benchmark ships a DCAT 3 catalogue (``catalog/endpoints_catalog.ttl`` in
the RIDDLE repository). Each ``dcat:Dataset`` is one endpoint with a title,
description, publisher, keywords, theme, licence, the vocabularies it conforms
to and the URL of its SPARQL service; the federations are ``dcat:DataService``s
that serve every dataset. The agent never sees those URLs (neither in
``read_endpoint`` nor in the catalogue graph it can query): they are the
addresses the system under test reaches the endpoints by, not addresses inside
the data space, and a query that names one in a ``SERVICE`` clause fails inside
the federation. The agent names endpoints by their identifier only. The
catalogue says nothing about how endpoints relate to each other (no part-of
links, no sizes): two endpoints that overlap are told apart by reading both
entries.

This module separates two notions the agent needs to keep apart:

* an **endpoint** — a catalogue entry, what the agent chooses between and
  queries (``ep17``, ``federation``);
* a **schema** — a family of class semantic models (``EIA860``), which several
  endpoints may share. Which family describes an endpoint is known to this
  module (from the benchmark's name of the endpoint, else from the ontology
  namespaces in ``dct:conformsTo``) and is never shown to the agent: the tools
  answer per endpoint and do not say which endpoints share a schema.

Without a catalogue file (unit tests, a bare data space) every schema family is
exposed as one endpoint of the same name, so the agent's tools keep working.

The catalogue graph is also queryable with SPARQL (``catalog_sparql``), which
the agent reaches as the pseudo-endpoint ``catalog``.
"""

from __future__ import annotations

import logging
import threading
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF

from riddle_baseline.benchmark.endpoints import internal_id
from riddle_baseline.config import available_datasets, get_settings, semantic_models_path

logger = logging.getLogger(__name__)

CATALOG_FILE = "endpoints_catalog.ttl"
CATALOG_ENDPOINT = "catalog"
THEME_NAL = "http://publications.europa.eu/resource/authority/data-theme/"
# Catalogue identifiers whose schema family carries another directory name.
_FAMILY_ALIASES = {"OFF": "OPENFOODFACTS"}


@dataclass(frozen=True)
class CatalogEntry:
    """One endpoint of the data space as the catalogue describes it."""

    id: str
    iri: str
    kind: str  # "dataset" | "federation" | "catalog"
    title: str
    description: str
    publisher: str
    keywords: tuple[str, ...]
    themes: tuple[str, ...]
    license: str
    rights: str
    landing_page: str
    conforms_to: tuple[str, ...]
    endpoint_url: str
    schema: str | None  # class-semantic-model family, None when the endpoint has none (or spans all)

    @property
    def is_federation(self) -> bool:
        return self.kind == "federation"

    def one_line(self) -> str:
        who = f" ({self.publisher})" if self.publisher else ""
        return f"{self.id}: {self.title}{who}"

    def record(self) -> dict[str, Any]:
        """The full entry, as ``read_endpoint`` returns it."""
        return {
            "endpoint": self.id, "kind": self.kind, "title": self.title, "description": self.description,
            "publisher": self.publisher, "keywords": list(self.keywords), "themes": list(self.themes),
            "license": self.license or self.rights, "landing_page": self.landing_page,
            "conforms_to": list(self.conforms_to),
        }

    def ranking_text(self) -> str:
        """What a ranker sees when it scores this endpoint for a term."""
        parts = [self.title]
        if self.description:
            parts.append(self.description)
        if self.publisher:
            parts.append(f"Publisher: {self.publisher}.")
        if self.keywords:
            parts.append("Keywords: " + ", ".join(self.keywords) + ".")
        return " ".join(parts)


class Catalog:
    """All endpoints of the data space, by identifier."""

    def __init__(self, entries: dict[str, CatalogEntry], graph: Graph | None, source: Path | None):
        self.entries = entries
        self.graph = graph
        self.source = source
        self._lock = threading.Lock()

    # -- lookup -------------------------------------------------------------
    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(self.entries)

    def get(self, endpoint: str) -> CatalogEntry | None:
        return self.entries.get(endpoint) or self.entries.get(endpoint.strip().lower())

    def resolve(self, endpoint: str) -> CatalogEntry:
        """The entry an agent means by ``endpoint`` (case-insensitive)."""
        entry = self.get(endpoint)
        if entry is not None:
            return entry
        raise KeyError(f"Unknown endpoint {endpoint!r}. Use an identifier from list_endpoints or find_endpoints.")

    def datasets(self) -> list[CatalogEntry]:
        return [e for e in self.entries.values() if e.kind == "dataset"]

    def federations(self) -> list[CatalogEntry]:
        return [e for e in self.entries.values() if e.kind == "federation"]

    def endpoints_of_schema(self, family: str) -> list[str]:
        return [e.id for e in self.entries.values() if e.schema == family]

    def schemas(self) -> dict[str, list[str]]:
        """Schema family -> the endpoints that speak it."""
        out: dict[str, list[str]] = {}
        for e in self.entries.values():
            if e.schema:
                out.setdefault(e.schema, []).append(e.id)
        return out

    # -- text for the agent -------------------------------------------------
    def listing(self) -> str:
        datasets = self.datasets()
        feds = self.federations()
        lines = [f"{len(datasets)} endpoints in the data space, each published by one organisation "
                 "(one line each, a rough summary: an endpoint often holds more than its line names):"]
        lines += [f"  {e.one_line()}" for e in datasets]
        if feds:
            lines.append(f"{len(feds)} federation endpoint(s) spanning several of them:")
            lines += [f"  {e.one_line()}" for e in feds]
        lines.append(f"The catalogue itself answers SPARQL as endpoint '{CATALOG_ENDPOINT}' "
                     "(DCAT: dcat:Dataset, dct:title, dct:description, dct:publisher, dcat:keyword, "
                     "dcat:theme, dct:conformsTo).")
        return "\n".join(lines)

    def ranking_options(self) -> dict[str, str]:
        return {e.id: e.ranking_text() for e in self.entries.values() if e.kind != "catalog"}

    # -- SPARQL over the catalogue -------------------------------------------
    def sparql(self, query: str) -> dict[str, Any]:
        """Run a SPARQL query over the catalogue graph; same result shape as ``dataspace.sparql``."""
        if self.graph is None:
            return {"error": "No catalogue file is loaded; the catalog endpoint is empty."}
        try:
            with self._lock:
                res = self.graph.query(query)
        except Exception as exc:  # noqa: BLE001 — a malformed query goes back to the agent
            return {"error": f"{type(exc).__name__}: {exc}"}
        if res.type == "ASK":
            return {"boolean": bool(res.askAnswer)}
        if res.type != "SELECT":
            return {"error": f"Only SELECT and ASK are supported on the catalogue, not {res.type}."}
        columns = [str(v) for v in res.vars]
        bindings = []
        for row in res:
            b: dict[str, Any] = {}
            for var, value in zip(columns, row, strict=False):
                if value is None:
                    continue
                if isinstance(value, Literal):
                    cell: dict[str, Any] = {"type": "literal", "value": str(value)}
                    if value.language:
                        cell["xml:lang"] = value.language
                    elif value.datatype:
                        cell["datatype"] = str(value.datatype)
                elif isinstance(value, URIRef):
                    cell = {"type": "uri", "value": str(value)}
                else:
                    cell = {"type": "bnode", "value": str(value)}
                b[var] = cell
            bindings.append(b)
        return {"columns": columns, "bindings": bindings}


# -- loading -----------------------------------------------------------------


def _text(graph: Graph, subject: URIRef, predicate: URIRef) -> str:
    value = graph.value(subject, predicate)
    return str(value) if value is not None else ""


def _texts(graph: Graph, subject: URIRef, predicate: URIRef) -> tuple[str, ...]:
    return tuple(sorted(str(o) for o in graph.objects(subject, predicate)))


def _publisher_name(graph: Graph, subject: URIRef) -> str:
    agent = graph.value(subject, DCTERMS.publisher)
    if agent is None:
        return ""
    return _text(graph, agent, FOAF.name) or str(agent).rsplit(":", 1)[-1]


def _namespace_of(iri: str) -> str:
    cut = max(iri.rfind("#"), iri.rfind("/"))
    return iri[:cut] if cut > 0 else iri


@lru_cache(maxsize=8)
def _family_namespaces(family: str, models_dir: str) -> frozenset[str]:
    """Ontology namespaces a schema family's classes and properties live in."""
    namespaces: set[str] = set()
    for path in Path(models_dir).glob("*.ttl"):
        graph = Graph()
        graph.parse(path, format="turtle")
        for s in set(graph.subjects()):
            if isinstance(s, URIRef):
                namespaces.add(_namespace_of(str(s)))
        for p in set(graph.predicates()):
            namespaces.add(_namespace_of(str(p)))
    return frozenset(namespaces)


def _schema_resolver(families: tuple[str, ...]):
    """Build ``conforms_to -> family`` resolution over the given schema families.

    An endpoint's family is the one its identifier names, else the one whose namespaces its
    ``dct:conformsTo`` names (a namespace few families use weighs more). Families can share a
    vocabulary, one reusing classes of the other: of several families with the same weight the one
    is taken that uses the fewest namespaces the endpoint does not declare. ``None`` when that
    still leaves more than one.
    """
    by_family = {f: _family_namespaces(f, str(semantic_models_path(f))) for f in families}
    shared = Counter(ns for nss in by_family.values() for ns in nss)

    def resolve(identifier: str, conforms_to: tuple[str, ...]) -> str | None:
        stem = internal_id(identifier).split("__", 1)[0].upper()
        stem = _FAMILY_ALIASES.get(stem, stem)
        if stem in by_family:
            return stem
        wanted = {c.rstrip("#/") for c in conforms_to}
        scored = []
        for family, nss in by_family.items():
            weight = sum(1 / shared[ns] for ns in wanted if ns in nss)
            if weight:
                scored.append((-weight, len(nss - wanted), family))
        scored.sort()
        if not scored or (len(scored) > 1 and scored[0][:2] == scored[1][:2]):
            return None
        return scored[0][2]

    return resolve


def _parse_catalog(path: Path, families: tuple[str, ...]) -> tuple[dict[str, CatalogEntry], Graph]:
    graph = Graph()
    graph.parse(path, format="turtle")
    resolve = _schema_resolver(families)
    entries: dict[str, CatalogEntry] = {}

    # datasets, reached through their distribution's access service
    for ds in graph.subjects(RDF.type, DCAT.Dataset):
        ident = _text(graph, ds, DCTERMS.identifier) or str(ds).rsplit(":", 1)[-1]
        url = ""
        for dist in graph.objects(ds, DCAT.distribution):
            url = _text(graph, dist, DCAT.accessURL)
            service = graph.value(dist, DCAT.accessService)
            if not url and service is not None:
                url = _text(graph, service, DCAT.endpointURL)
            if url:
                break
        conforms = _texts(graph, ds, DCTERMS.conformsTo)
        entries[ident] = CatalogEntry(
            id=ident, iri=str(ds), kind="dataset",
            title=_text(graph, ds, DCTERMS.title), description=_text(graph, ds, DCTERMS.description),
            publisher=_publisher_name(graph, ds), keywords=_texts(graph, ds, DCAT.keyword),
            themes=tuple(t.removeprefix(THEME_NAL) for t in _texts(graph, ds, DCAT.theme)),
            license=_text(graph, ds, DCTERMS.license), rights=_text(graph, ds, DCTERMS.rights),
            landing_page=_text(graph, ds, DCAT.landingPage), conforms_to=conforms, endpoint_url=url,
            schema=resolve(ident, conforms),
        )

    # federations: services of their own (not a dataset's access service) that serve several datasets
    for svc in graph.subjects(RDF.type, DCAT.DataService):
        ident = _text(graph, svc, DCTERMS.identifier)
        n = sum(1 for _ in graph.objects(svc, DCAT.servesDataset))
        if not ident or ident in entries or n < 2:
            continue
        entries[ident] = CatalogEntry(
            id=ident, iri=str(svc), kind="federation",
            title=_text(graph, svc, DCTERMS.title), description=_text(graph, svc, DCTERMS.description),
            publisher=_publisher_name(graph, svc), keywords=(), themes=(), license="", rights="",
            landing_page="", conforms_to=_texts(graph, svc, DCTERMS.conformsTo),
            endpoint_url=_text(graph, svc, DCAT.endpointURL), schema=None,
        )
    # the URLs stay in the entries (for the system), not in the graph the agent queries
    for predicate in (DCAT.accessURL, DCAT.endpointURL):
        graph.remove((None, predicate, None))
    return dict(sorted(entries.items())), graph


def _synthesized(families: tuple[str, ...], present: dict[str, CatalogEntry]) -> dict[str, CatalogEntry]:
    """One endpoint per schema family the catalogue does not describe."""
    covered = {e.schema for e in present.values() if e.schema}
    out: dict[str, CatalogEntry] = {}
    for family in families:
        if family in covered:
            continue
        ident = family.lower()
        url = ""
        try:
            from riddle_baseline.benchmark.endpoints import get_endpoint

            ep = get_endpoint(ident)
            url = ep.url if ep else ""
        except Exception:  # noqa: BLE001 — a bare data space has no endpoint registry
            url = ""
        out[ident] = CatalogEntry(id=ident, iri=f"urn:riddle:dataset:{ident}", kind="dataset", title=family,
                                  description="", publisher="", keywords=(), themes=(), license="", rights="",
                                  landing_page="", conforms_to=(), endpoint_url=url, schema=family)
    return out


@lru_cache(maxsize=4)
def _build(path_str: str | None, mtime: float, families: tuple[str, ...]) -> Catalog:
    entries: dict[str, CatalogEntry] = {}
    graph: Graph | None = None
    path = Path(path_str) if path_str else None
    if path is not None:
        entries, graph = _parse_catalog(path, families)
        logger.info("catalogue %s: %d endpoints, %d with a schema", path.name, len(entries),
                    sum(1 for e in entries.values() if e.schema))
        # A catalogue says which endpoints there are: none is made up for a family it does not describe.
        without = sorted(e.id for e in entries.values() if e.kind == "dataset" and not e.schema)
        if without:
            logger.warning("catalogue endpoints without a schema (their classes cannot be read): %s", ", ".join(without))
        uncovered = sorted(set(families) - {e.schema for e in entries.values() if e.schema})
        if uncovered:
            logger.warning("schema families no endpoint of the catalogue has: %s", ", ".join(uncovered))
    else:
        entries.update(_synthesized(families, entries))
    entries[CATALOG_ENDPOINT] = CatalogEntry(
        id=CATALOG_ENDPOINT, iri="urn:vkgqa:catalog", kind="catalog", title="The catalogue of the data space",
        description="DCAT 3 descriptions of every endpoint: title, description, publisher, keywords, theme, "
                    "licence and vocabularies (dct:conformsTo).",
        publisher="", keywords=(), themes=(), license="", rights="", landing_page="", conforms_to=(),
        endpoint_url="", schema=None)
    return Catalog(entries, graph, path)


def _catalog_path() -> Path | None:
    try:
        candidate = get_settings().catalog_file
    except RuntimeError:
        return None
    return candidate if candidate.is_file() else None


def get_catalog(families: tuple[str, ...] | None = None) -> Catalog:
    """The catalogue for the configured benchmark directory and schema families."""
    path = _catalog_path()
    mtime = path.stat().st_mtime if path else 0.0
    return _build(str(path) if path else None, mtime, families or available_datasets())


def schema_family(endpoint: str) -> str | None:
    """The schema family of an endpoint given by benchmark name or catalogue identifier. An endpoint the
    catalogue does not list has the family its name says."""
    from riddle_baseline.benchmark.endpoints import public_id

    catalog = get_catalog()
    entry = catalog.get(public_id(endpoint)) or catalog.get(endpoint)
    if entry is not None:
        return entry.schema
    stem = internal_id(endpoint).split("__", 1)[0].upper()
    stem = _FAMILY_ALIASES.get(stem, stem)
    return stem if stem in available_datasets() else None


def endpoints_without_schema() -> list[str]:
    """Catalogue endpoints whose classes cannot be read because no schema family could be assigned."""
    return sorted(e.id for e in get_catalog().datasets() if not e.schema)


def reset_catalog_cache() -> None:
    _build.cache_clear()
    _family_namespaces.cache_clear()
