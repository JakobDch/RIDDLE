"""The schema of the data space, read from the class semantic models.

One Turtle file per class describes its attributes and links. This module parses
them into :class:`ClassInfo` objects and answers the structural questions the
agent asks: which classes exist, what a class looks like, which properties hold
text, and how classes connect (shortest path over object properties).

No index, no embeddings: the semantic models are small enough to hold in memory,
and ranking candidates is the job of :mod:`riddle_baseline.rankers`.
"""

from __future__ import annotations

import re
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph, Literal, URIRef

from riddle_baseline.config import available_datasets, semantic_models_path

XSD_NS = "http://www.w3.org/2001/XMLSchema#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_TEXT_RANGES = {"xsd:string", "rdf:langString", "rdfs:Literal", ""}
# Ranges that are literal values although their IRI is not in the XSD namespace.
_LITERAL_RANGES = {RDF_NS + "langString", RDF_NS + "PlainLiteral", RDF_NS + "HTML", RDF_NS + "XMLLiteral",
                   RDFS_NS + "Literal", "http://www.opengis.net/ont/geosparql#wktLiteral",
                   "http://www.opengis.net/ont/geosparql#gmlLiteral"}
# Statements about the class itself, not properties of its instances.
_STRUCTURAL = {RDF_NS + "type", RDFS_NS + "subClassOf"}


def is_literal_range(iri: str) -> bool:
    return iri.startswith(XSD_NS) or iri in _LITERAL_RANGES


@dataclass
class PropertyInfo:
    iri: str
    qname: str
    range: str
    is_object: bool


@dataclass
class ClassInfo:
    key: str  # option key handed to a ranker (qname, or "DATASET qname" across datasets)
    iri: str
    qname: str
    dataset: str
    file: str
    properties: list[PropertyInfo] = field(default_factory=list)

    @property
    def local_name(self) -> str:
        return self.qname.split(":")[-1]

    def describe(self, with_dataset: bool = False) -> str:
        return class_option(self.qname + (f" (dataset {self.dataset})" if with_dataset else ""),
                            [p.qname for p in self.properties if not p.is_object],
                            [(p.qname, p.range) for p in self.properties if p.is_object])


def class_option(name: str, attributes: list[str], links: list[tuple[str, str]]) -> str:
    """How a class is shown to the ranker (find_classes within one endpoint)."""
    parts = [f"Class {name}"]
    if attributes:
        parts.append("Attributes: " + ", ".join(sorted(set(attributes))))
    if links:
        parts.append("Links: " + ", ".join(sorted({f"{p} -> {r}" for p, r in links})))
    return ". ".join(parts)


@dataclass
class DatasetSchema:
    dataset: str
    classes: dict[str, ClassInfo]
    prefixes: dict[str, str]


def load_dataset_schema(models_dir: Path, dataset: str) -> DatasetSchema:
    """Parse all class semantic models of one dataset."""
    if not models_dir.is_dir():
        raise FileNotFoundError(f"No class semantic models at {models_dir}")
    classes: dict[str, ClassInfo] = {}
    prefixes: dict[str, str] = {}
    for path in sorted(models_dir.glob("*.ttl")):
        graph = Graph()
        graph.parse(path, format="turtle")
        nm = graph.namespace_manager
        for prefix, ns in graph.namespaces():
            if prefix:
                prefixes.setdefault(prefix, str(ns))
        for subject in set(graph.subjects()):
            if not isinstance(subject, URIRef):
                continue
            qname = nm.qname(subject)
            info = classes.setdefault(qname, ClassInfo(qname, str(subject), qname, dataset, path.name))
            for predicate, obj in sorted(graph.predicate_objects(subject)):
                if str(predicate) in _STRUCTURAL:
                    continue
                if isinstance(obj, Literal):
                    rng = nm.qname(obj.datatype) if obj.datatype else "rdfs:Literal"
                    is_object = False
                else:
                    rng = nm.qname(obj)
                    is_object = not is_literal_range(str(obj))
                info.properties.append(PropertyInfo(str(predicate), nm.qname(predicate), rng, is_object))
    return DatasetSchema(dataset, classes, prefixes)


class SchemaStore:
    """Lazily loaded schemas of all datasets of the data space."""

    def __init__(self, datasets: tuple[str, ...] | None = None):
        self._datasets = datasets
        self._lock = threading.Lock()
        self._schemas: dict[str, DatasetSchema] = {}
        self._compact: dict[str, str] | None = None
        self._by_key: dict[str, ClassInfo] = {}

    # -- datasets -----------------------------------------------------------
    @property
    def datasets(self) -> tuple[str, ...]:
        if self._datasets is None:
            self._datasets = available_datasets()
        return self._datasets

    def resolve_dataset(self, dataset: str) -> str:
        """The schema family a name denotes (case-insensitive)."""
        wanted = dataset.strip().lower()
        for ds in self.datasets:
            if ds.lower() == wanted:
                return ds
        raise ValueError(f"Unknown schema {dataset!r}. Known schemas: {', '.join(self.datasets)}.")

    def has_dataset(self, dataset: str) -> bool:
        wanted = dataset.strip().lower()
        return any(ds.lower() == wanted for ds in self.datasets)

    # -- schemas ------------------------------------------------------------
    def schema(self, dataset: str) -> DatasetSchema:
        ds = self.resolve_dataset(dataset)
        with self._lock:
            if ds not in self._schemas:
                self._schemas[ds] = load_dataset_schema(semantic_models_path(ds), ds)
            return self._schemas[ds]

    def classes(self, dataset: str) -> dict[str, ClassInfo]:
        return self.schema(dataset).classes

    def prefixes(self, dataset: str) -> dict[str, str]:
        return self.schema(dataset).prefixes

    def compact_class_options(self) -> tuple[dict[str, str], dict[str, ClassInfo]]:
        """All classes of all datasets as ``'DATASET qname' -> 'LocalName (DATASET)'``.

        Returns the option dict and the lookup from option key to class.
        """
        with self._lock:
            if self._compact is None:
                options: dict[str, str] = {}
                for ds in self.datasets:
                    schema = self._schemas.get(ds) or load_dataset_schema(semantic_models_path(ds), ds)
                    self._schemas[ds] = schema
                    for cls in schema.classes.values():
                        key = f"{ds} {cls.qname}"
                        self._by_key[key] = cls
                        options[key] = f"{cls.local_name} ({ds})"
                self._compact = options
            return self._compact, self._by_key

    def find_class(self, name: str, dataset: str) -> ClassInfo:
        classes = self.classes(dataset)
        wanted = name.strip().removeprefix("<").removesuffix(">")
        for cls in classes.values():
            if wanted in (cls.qname, cls.iri):
                return cls
        local = re.split(r"[:#/]", wanted)[-1]
        matches = [c for c in classes.values() if c.local_name == local]
        if len(matches) == 1:
            return matches[0]
        raise KeyError(f"No class {name!r} in this endpoint's schema. Use a class name returned by find_classes.")

    def find_class_any(self, name: str) -> ClassInfo:
        """A class by qname, IRI or local name across every schema (for endpoints that span them all)."""
        wanted = name.strip().removeprefix("<").removesuffix(">")
        local = re.split(r"[:#/]", wanted)[-1]
        by_local: list[ClassInfo] = []
        for ds in self.datasets:
            for cls in self.classes(ds).values():
                if wanted in (cls.qname, cls.iri):
                    return cls
                if cls.local_name == local:
                    by_local.append(cls)
        if len(by_local) == 1:
            return by_local[0]
        if by_local:
            raise KeyError(f"{name!r} exists in several schemas ({', '.join(sorted({c.dataset for c in by_local}))}); "
                           f"name the endpoint or use the qualified class name.")
        raise KeyError(f"No class {name!r} in any schema. Use a class name returned by find_classes.")

    def class_model_text(self, cls: ClassInfo) -> str:
        return (semantic_models_path(cls.dataset) / cls.file).read_text(encoding="utf-8")

    def string_properties(self, dataset: str) -> list[str]:
        """IRIs of text-valued datatype properties, name-bearing ones first."""
        seen: set[str] = set()
        out: list[str] = []
        for cls in self.classes(dataset).values():
            for p in cls.properties:
                if p.is_object or p.range not in _TEXT_RANGES or p.iri in seen:
                    continue
                seen.add(p.iri)
                out.append(p.iri)
        hints = ("label", "name", "title", "designation", "denomination", "preflabel")

        def name_first(iri: str) -> tuple[int, str]:
            local = iri.rsplit("#", 1)[-1].rsplit("/", 1)[-1].lower()
            return (0 if any(h in local for h in hints) else 1, local)

        out.sort(key=name_first)
        return out

    def shorten(self, iri: str, dataset: str | None = None) -> str:
        """Render an IRI as prefix:local using the dataset's prefixes."""
        if not iri:
            return ""
        prefixes = self.prefixes(dataset) if dataset else {}
        for prefix, ns in prefixes.items():
            if ns and iri.startswith(ns):
                return f"{prefix}:{iri[len(ns):]}"
        if iri.startswith(RDFS_NS):
            return f"rdfs:{iri[len(RDFS_NS):]}"
        return iri

    # -- paths --------------------------------------------------------------
    def find_path(self, class_names: list[str], dataset: str) -> dict:
        """Shortest connection between classes over object properties (BFS)."""
        if len(class_names) < 2:
            return {"error": "Need at least 2 classes to find a path", "classes": class_names}
        schema = self.schema(dataset)
        by_local: dict[str, ClassInfo] = {}
        for cls in schema.classes.values():
            by_local.setdefault(cls.local_name, cls)
            by_local.setdefault(cls.qname, cls)

        def node(name: str) -> str | None:
            cls = by_local.get(name.strip().removeprefix("<").removesuffix(">"))
            if cls is None:
                cls = by_local.get(name.split(":")[-1])
            return cls.qname if cls else None

        graph: dict[str, list[tuple[str, str, bool]]] = {}
        for cls in schema.classes.values():
            for p in cls.properties:
                if not p.is_object:
                    continue
                target = by_local.get(p.range) or by_local.get(p.range.split(":")[-1])
                if target is None:
                    continue
                graph.setdefault(cls.qname, []).append((target.qname, p.qname, False))
                graph.setdefault(target.qname, []).append((cls.qname, p.qname, True))

        normalized = [node(c) for c in class_names]
        unknown = [c for c, n in zip(class_names, normalized, strict=False) if n is None]
        if unknown:
            return {"connected": False, "error": f"Unknown classes: {unknown}", "classes": class_names}

        def bfs(start: str, goal: str) -> list[dict] | None:
            if start == goal:
                return []
            queue = deque([start])
            parent: dict[str, tuple[str, str, bool] | None] = {start: None}
            while queue:
                current = queue.popleft()
                for nxt, prop, reverse in graph.get(current, []):
                    if nxt in parent:
                        continue
                    parent[nxt] = (current, prop, reverse)
                    if nxt == goal:
                        edges: list[dict] = []
                        cursor = goal
                        while parent[cursor] is not None:
                            prev, prop_, rev = parent[cursor]
                            edge = {"from": cursor if rev else prev, "property": prop_,
                                    "to": prev if rev else cursor}
                            edges.append(edge)
                            cursor = prev
                        edges.reverse()
                        return edges
                    queue.append(nxt)
            return None

        edges: list[dict] = []
        connected = True
        for a, b in zip(normalized, normalized[1:], strict=False):
            path = bfs(a, b)  # type: ignore[arg-type]
            if path is None:
                connected = False
                continue
            for edge in path:
                if edge not in edges:
                    edges.append(edge)
        if not edges and not connected:
            return {"connected": False, "classes": normalized,
                    "error": f"No path found between classes {normalized}"}
        triples = [f"{e['from']} {e['property']} {e['to']} ." for e in edges]
        used = {v.split(":")[0] for e in edges for v in (e["from"], e["property"], e["to"]) if ":" in v}
        prefix_lines = [f"PREFIX {p}: <{schema.prefixes[p]}>" for p in sorted(used) if p in schema.prefixes]
        return {"connected": connected, "classes": normalized, "path": edges,
                "triples": triples, "prefixes": "\n".join(prefix_lines)}
