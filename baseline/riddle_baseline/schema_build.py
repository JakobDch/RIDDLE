"""Build the class semantic models of a schema family from what its endpoint serves.

A class semantic model says which properties the instances of a class carry and what
their values are: a datatype, or the classes a link leads to. This module derives the
models in two steps, so that they are complete and exact for any R2RML mapping:

1. **Candidates from the mapping and the ontology** (:func:`candidates`). Every triples
   map is read in full (:func:`parse_r2rml`): subject maps by template, column or
   constant, classes from ``rr:class`` and from ``rdf:type`` maps, predicate-object maps
   with column, template, constant and referencing object maps. The ontology adds what an
   OWL 2 QL endpoint infers: superclasses, super-properties, inverses, domains and
   ranges. A class and a property become a candidate pair whenever the mapping *can*
   put them on the same resource, i.e. their subject terms can produce the same IRI
   (:func:`compatible`). The candidates are a superset of what exists; a construct the
   reader does not know raises :class:`MappingError` instead of being skipped.

2. **Confirmation at the endpoint** (:func:`confirm`). Every candidate is asked for at
   the endpoint (``ASK { ?s a C ; p ?o }``), every link for its target classes. A pair the
   endpoint answers ``false`` for is dropped. What the endpoint does not answer in time
   is computed in the source database (:mod:`riddle_baseline.schema_sql`), which always answers;
   without a database such a pair is kept and listed as unconfirmed. The answers are
   cached, so a build can be repeated offline.

Nothing is sampled: the result depends on the mapping, the ontology and the existence of
data, not on row order. :func:`render` writes one Turtle file per class in the format
:mod:`riddle_baseline.schema` reads.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, XSD

RR = Namespace("http://www.w3.org/ns/r2rml#")
LANG_STRING = str(RDF.langString)
RESOURCE = str(RDFS.Resource)  # the "class" of resources that have none
BUILDER_VERSION = "2026-11-11"

_RR_KNOWN = {RR.logicalTable, RR.tableName, RR.sqlQuery, RR.sqlVersion, RR.subjectMap, RR.subject, RR["class"],
             RR.template, RR.column, RR.constant, RR.termType, RR.predicateObjectMap, RR.predicate, RR.predicateMap,
             RR.object, RR.objectMap, RR.datatype, RR.language, RR.parentTriplesMap, RR.joinCondition, RR.child,
             RR.parent, RR.inverseExpression}
_META_NAMESPACES = (str(OWL), str(RDFS), str(RDF), str(XSD))


class MappingError(ValueError):
    """The mapping uses a construct this builder does not cover, or is malformed."""


# -- R2RML ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    """An R2RML term map, normalised. ``kind``: template | column | constant; ``term_type``: IRI | BlankNode |
    Literal; for literals ``datatype`` is the declared datatype IRI, ``rdf:langString`` for a language-tagged
    one, or "" when the datatype follows from the SQL type of the column (natural mapping)."""

    kind: str
    value: str
    term_type: str
    datatype: str = ""

    @property
    def node(self) -> str:
        """Identity of the resources the term can produce, for matching subjects and objects: a template by its
        shape, a constant by its IRI, a column-valued IRI as ``?…`` (it can be any IRI)."""
        if self.kind == "constant":
            return self.value
        if self.kind == "column":
            return "?"
        shape = template_shape(self.value)
        return "?" if shape == "{}" else ("_:" if self.term_type == "BlankNode" else "") + shape


@dataclass
class TriplesMap:
    name: str
    subject: Term
    classes: list[str] = field(default_factory=list)
    class_templates: list[str] = field(default_factory=list)  # rdf:type whose object is a template or a column
    properties: list[tuple[str, Term]] = field(default_factory=list)


_PLACEHOLDER = re.compile(r"(?<!\\)\{[^{}]*\}")


def template_shape(template: str) -> str:
    """A template with its column references blanked: ``http://x/well/{id}`` -> ``http://x/well/{}``."""
    return _PLACEHOLDER.sub("{}", template)


def _one(graph: Graph, node, *predicates) -> tuple[URIRef, object] | None:
    found = [(p, o) for p in predicates for o in graph.objects(node, p)]
    if len(found) > 1:
        raise MappingError(f"term map {node} has several of {[str(p).split('#')[-1] for p, _ in found]}")
    return found[0] if found else None


def _term(graph: Graph, node, position: str, where: str) -> Term:
    """The term map at ``node``; ``position``: subject | object (sets the default term type)."""
    spec = _one(graph, node, RR.template, RR.column, RR.constant)
    if spec is None:
        raise MappingError(f"{where}: term map without rr:template, rr:column or rr:constant")
    pred, value = spec
    kind = str(pred).split("#")[-1]
    declared = graph.value(node, RR.termType)
    datatype, language = graph.value(node, RR.datatype), graph.value(node, RR.language)
    if kind == "constant":
        if isinstance(value, Literal):
            return Term("constant", str(value), "Literal", _literal_datatype(value))
        if isinstance(value, BNode):
            raise MappingError(f"{where}: constant blank node")
        return Term("constant", str(value), "IRI")
    if declared is not None:
        term_type = str(declared).split("#")[-1]
        if term_type not in ("IRI", "BlankNode", "Literal"):
            raise MappingError(f"{where}: unknown rr:termType {declared}")
    elif position == "object" and (kind == "column" or datatype is not None or language is not None):
        term_type = "Literal"  # R2RML default for column-valued and typed object maps
    else:
        term_type = "IRI"
    if term_type != "Literal":
        if datatype is not None or language is not None:
            raise MappingError(f"{where}: rr:datatype or rr:language on a non-literal term map")
        return Term(kind, str(value), term_type)
    if position == "subject":
        raise MappingError(f"{where}: a subject cannot be a literal")
    return Term(kind, str(value), "Literal", LANG_STRING if language is not None else str(datatype or ""))


def _literal_datatype(value: Literal) -> str:
    if value.language:
        return LANG_STRING
    return str(value.datatype) if value.datatype else str(XSD.string)


def parse_r2rml(paths: Iterable[Path]) -> tuple[list[TriplesMap], Graph]:
    """Every triples map of the mapping files, normalised; raises :class:`MappingError` on anything unknown."""
    graph = Graph()
    for path in paths:
        graph.parse(path, format="turtle")
    unknown = sorted({str(p) for p in graph.predicates() if str(p).startswith(str(RR)) and p not in _RR_KNOWN})
    if unknown:
        raise MappingError(f"R2RML properties this builder does not cover: {unknown}")
    names = set(graph.subjects(RR.logicalTable)) | set(graph.subjects(RR.subjectMap)) | set(graph.subjects(RR.subject))
    names |= set(graph.subjects(RR.predicateObjectMap))
    maps: dict[object, TriplesMap] = {}
    referencing: list[tuple[TriplesMap, str, object, str]] = []
    for tm in sorted(names, key=str):
        where = str(tm).rsplit("#", 1)[-1] or str(tm)
        if graph.value(tm, RR.logicalTable) is None:
            raise MappingError(f"{where}: triples map without rr:logicalTable")
        subject_map, shortcut = graph.value(tm, RR.subjectMap), graph.value(tm, RR.subject)
        if (subject_map is None) == (shortcut is None):
            raise MappingError(f"{where}: needs exactly one of rr:subjectMap and rr:subject")
        if subject_map is None:
            entry = TriplesMap(where, Term("constant", str(shortcut), "IRI"))
        else:
            entry = TriplesMap(where, _term(graph, subject_map, "subject", where),
                               classes=sorted(str(c) for c in graph.objects(subject_map, RR["class"])))
        maps[tm] = entry
        for pom in graph.objects(tm, RR.predicateObjectMap):
            predicates = [p for p in graph.objects(pom, RR.predicate)]
            for pm in graph.objects(pom, RR.predicateMap):
                constant = graph.value(pm, RR.constant)
                if constant is None:
                    raise MappingError(f"{where}: predicate map without rr:constant (a predicate computed from the "
                                       f"data is not covered)")
                predicates.append(constant)
            objects: list[Term | tuple] = []
            for o in graph.objects(pom, RR.object):
                objects.append(Term("constant", str(o), "Literal", _literal_datatype(o)) if isinstance(o, Literal)
                               else Term("constant", str(o), "IRI"))
            for om in graph.objects(pom, RR.objectMap):
                parent = graph.value(om, RR.parentTriplesMap)
                objects.append(("parent", parent) if parent is not None else _term(graph, om, "object", where))
            if not predicates or not objects:
                raise MappingError(f"{where}: predicate-object map without a predicate or without an object")
            for predicate in predicates:
                for obj in objects:
                    if isinstance(obj, tuple):
                        referencing.append((entry, str(predicate), obj[1], where))
                    elif predicate == RDF.type:
                        if obj.term_type == "Literal":
                            raise MappingError(f"{where}: rdf:type with a literal object")
                        if obj.kind == "constant":
                            entry.classes.append(obj.value)
                        else:  # the class is computed from the data
                            entry.class_templates.append(obj.value if obj.kind == "template" else "{}")
                    else:
                        entry.properties.append((str(predicate), obj))
    for entry, predicate, parent, where in referencing:  # a referencing object map: the object is the parent's subject
        if parent not in maps:
            raise MappingError(f"{where}: rr:parentTriplesMap {parent} is not a triples map of this mapping")
        if predicate == str(RDF.type):
            raise MappingError(f"{where}: rdf:type with a referencing object map")
        entry.properties.append((predicate, maps[parent].subject))
    for entry in maps.values():
        entry.classes = sorted(set(entry.classes))
    return list(maps.values()), graph


# -- which subjects can be the same resource --------------------------------------------------------------

# Characters a column value keeps in an IRI template (everything else is percent-encoded), so a
# placeholder can never produce "/", "#", ":" and the like.
_VALUE_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~%")


def _segments(shape: str) -> list[str]:
    out, current, i = [], "", 0
    while i < len(shape):
        if shape.startswith("{}", i):
            current += "\0"
            i += 2
            continue
        if shape[i] in _VALUE_CHARS:
            current += shape[i]
        else:
            out += [current, shape[i]]
            current = ""
        i += 1
    return out + [current]


def _globs_meet(a: str, b: str) -> bool:
    """Whether two patterns, with ``\\0`` standing for any run of value characters, share a string."""
    seen: dict[tuple[int, int], bool] = {}

    def go(i: int, j: int) -> bool:
        if (i, j) in seen:
            return seen[i, j]
        if i == len(a) and j == len(b):
            result = True
        elif i < len(a) and a[i] == "\0":
            result = go(i + 1, j) or (j < len(b) and go(i, j + 1))
        elif j < len(b) and b[j] == "\0":
            result = go(i, j + 1) or (i < len(a) and go(i + 1, j))
        else:
            result = i < len(a) and j < len(b) and a[i] == b[j] and go(i + 1, j + 1)
        seen[i, j] = result
        return result

    return go(0, 0)


_compatible_cache: dict[tuple[str, str], bool] = {}


def compatible(a: str, b: str) -> bool:
    """Whether two nodes (see :attr:`Term.node`) can be the same resource. Exact for templates under IRI-safe
    encoding; a column-valued IRI can be anything, so it is compatible with every IRI node."""
    if a == b:
        return True
    key = (a, b) if a <= b else (b, a)
    if key not in _compatible_cache:
        if a.startswith("_:") != b.startswith("_:"):
            result = False
        elif a.startswith("?") or b.startswith("?"):
            result = True
        else:
            sa, sb = _segments(a), _segments(b)
            result = len(sa) == len(sb) and all(_globs_meet(x, y) for x, y in zip(sa, sb, strict=True))
        _compatible_cache[key] = result
    return _compatible_cache[key]


# -- the ontology: what an OWL 2 QL endpoint infers ---------------------------------------------------------


def _closure(direct: dict[str, set[str]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for start in direct:
        seen, stack = set(), list(direct[start])
        while stack:
            item = stack.pop()
            if item != start and item not in seen:
                seen.add(item)
                stack.extend(direct.get(item, ()))
        out[start] = seen
    return out


def existential_superclasses(existentials: dict[str, set[tuple[str, bool]]], super_properties: dict[str, set[str]],
                             inverses: dict[str, set[str]], domains: dict[str, set[str]],
                             ranges: dict[str, set[str]]) -> dict[str, set[str]]:
    """What "every C has some p" makes C a subclass of: the domains of p and of every property p is below, and
    the ranges of their inverses. A role is ``(property, inverted)``; ``super_properties`` is transitive."""
    def above(role: tuple[str, bool]) -> set[tuple[str, bool]]:
        seen, stack = {role}, [role]
        while stack:
            prop, inverted = stack.pop()
            for other in ({(q, inverted) for q in super_properties.get(prop, ())}
                          | {(q, not inverted) for q in inverses.get(prop, ())}) - seen:
                seen.add(other)
                stack.append(other)
        return seen

    out: dict[str, set[str]] = defaultdict(set)
    for cls, roles in existentials.items():
        for role in roles:
            for prop, inverted in above(role):
                out[cls] |= (ranges if inverted else domains).get(prop, set())
    return {cls: classes - {cls} for cls, classes in out.items() if classes - {cls}}


@dataclass
class Ontology:
    super_classes: dict[str, set[str]]  # class -> every (strict) superclass, equivalents included
    super_properties: dict[str, set[str]]
    inverses: dict[str, set[str]]
    domains: dict[str, set[str]]
    ranges: dict[str, set[str]]  # object properties only: classes
    classes: set[str]
    individuals: list[TriplesMap]
    graph: Graph
    # the stated subclass and equivalence links between named classes, and the roles (property, inverted) a class
    # is stated to have some value of: what super_classes is computed from (riddle_baseline.schema_sql computes it again
    # with the property axioms an endpoint applies)
    class_edges: dict[str, set[str]] = field(default_factory=dict)
    existentials: dict[str, set[tuple[str, bool]]] = field(default_factory=dict)

    @classmethod
    def load(cls, paths: Iterable[Path]) -> Ontology:
        graph = Graph()
        for path in paths:
            graph.parse(path, format="xml" if path.suffix in (".owl", ".rdf") else "turtle")
        return cls.from_graph(graph)

    @classmethod
    def from_graph(cls, graph: Graph) -> Ontology:
        sub_c: dict[str, set[str]] = defaultdict(set)
        sub_p: dict[str, set[str]] = defaultdict(set)
        inverses: dict[str, set[str]] = defaultdict(set)
        domains: dict[str, set[str]] = defaultdict(set)
        ranges: dict[str, set[str]] = defaultdict(set)
        datatypes = {str(d) for d in graph.subjects(RDF.type, RDFS.Datatype)}

        def is_class(node) -> bool:
            return (isinstance(node, URIRef) and not str(node).startswith(str(XSD)) and str(node) not in datatypes
                    and node not in (RDFS.Literal, RDF.langString, RDF.PlainLiteral, OWL.Thing, RDFS.Resource))

        existentials: dict[str, set[tuple[str, bool]]] = defaultdict(set)

        def role_of(restriction) -> tuple[str, bool] | None:
            prop = graph.value(restriction, OWL.onProperty)
            if isinstance(prop, URIRef):
                return str(prop), False
            inverse = graph.value(prop, OWL.inverseOf) if prop is not None else None
            return (str(inverse), True) if isinstance(inverse, URIRef) else None

        def is_a(cls: str, expression) -> None:
            """``cls`` is stated to be below ``expression``: a class, an intersection, or "has some p"."""
            if is_class(expression):
                sub_c[cls].add(str(expression))
            elif isinstance(expression, BNode):
                members = graph.value(expression, OWL.intersectionOf)
                if members is not None:
                    for member in Collection(graph, members):
                        is_a(cls, member)
                elif graph.value(expression, OWL.someValuesFrom) is not None and role_of(expression):
                    existentials[cls].add(role_of(expression))

        def has_some(restriction, cls: str) -> None:
            """Everything that has a p (whatever its value) is a ``cls``: a domain, for an inverse a range."""
            role = role_of(restriction)
            if role and graph.value(restriction, OWL.someValuesFrom) in (None, OWL.Thing, RDFS.Resource):
                (ranges if role[1] else domains)[role[0]].add(cls)

        for s, o in graph.subject_objects(RDFS.subClassOf):
            if is_class(s):
                is_a(str(s), o)
            elif isinstance(s, BNode) and is_class(o):
                has_some(s, str(o))
        for s, o in graph.subject_objects(OWL.equivalentClass):
            for a, b in ((s, o), (o, s)):
                if is_class(a):
                    is_a(str(a), b)
                    if isinstance(b, BNode) and graph.value(b, OWL.intersectionOf) is None:
                        has_some(b, str(a))
        for s, o in graph.subject_objects(RDFS.subPropertyOf):
            if isinstance(s, URIRef) and isinstance(o, URIRef):
                sub_p[str(s)].add(str(o))
        for s, o in graph.subject_objects(OWL.equivalentProperty):
            if isinstance(s, URIRef) and isinstance(o, URIRef):
                sub_p[str(s)].add(str(o))
                sub_p[str(o)].add(str(s))
        for s, o in graph.subject_objects(OWL.inverseOf):
            if isinstance(s, URIRef) and isinstance(o, URIRef):
                inverses[str(s)].add(str(o))
                inverses[str(o)].add(str(s))
        for s in graph.subjects(RDF.type, OWL.SymmetricProperty):
            if isinstance(s, URIRef):
                inverses[str(s)].add(str(s))
        for s, o in graph.subject_objects(RDFS.domain):
            if isinstance(s, URIRef) and is_class(o):
                domains[str(s)].add(str(o))
        for s, o in graph.subject_objects(RDFS.range):
            if isinstance(s, URIRef) and is_class(o):
                ranges[str(s)].add(str(o))

        classes = set(sub_c) | {c for cs in sub_c.values() for c in cs}
        classes |= {c for cs in domains.values() for c in cs} | {c for cs in ranges.values() for c in cs}
        classes |= {str(c) for kind in (OWL.Class, RDFS.Class) for c in graph.subjects(RDF.type, kind) if is_class(c)}

        schema_terms = {s for kind in (OWL.Class, RDFS.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
                                       OWL.AnnotationProperty, RDF.Property, OWL.Ontology, RDFS.Datatype,
                                       OWL.FunctionalProperty, OWL.SymmetricProperty, OWL.TransitiveProperty)
                        for s in graph.subjects(RDF.type, kind)}
        individuals = []
        for s in sorted({s for s in graph.subjects(RDF.type) if isinstance(s, URIRef) and s not in schema_terms},
                        key=str):
            types = sorted(str(t) for t in graph.objects(s, RDF.type)
                           if isinstance(t, URIRef) and not str(t).startswith(_META_NAMESPACES))
            if not types:
                continue
            entry = TriplesMap(f"ontology individual {s}", Term("constant", str(s), "IRI"), classes=types)
            for p, o in graph.predicate_objects(s):
                if p == RDF.type or isinstance(o, BNode):
                    continue
                entry.properties.append((str(p), Term("constant", str(o), "Literal", _literal_datatype(o))
                                         if isinstance(o, Literal) else Term("constant", str(o), "IRI")))
            individuals.append(entry)
        super_properties = _closure(sub_p)
        edges: dict[str, set[str]] = defaultdict(set, {c: set(upper) for c, upper in sub_c.items()})
        for c, upper in existential_superclasses(existentials, super_properties, inverses, domains, ranges).items():
            edges[c] |= upper
        classes |= {c for upper in edges.values() for c in upper} | set(edges)
        return cls(_closure(edges), super_properties, dict(inverses), dict(domains), dict(ranges), classes,
                   individuals, graph, {c: set(upper) for c, upper in sub_c.items()}, dict(existentials))


# -- candidates -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Range:
    """What a property's value is: ``literal`` with a datatype ("" = follows the SQL type), or a link
    (``iri``/``bnode``) to the resources of ``node``."""

    kind: str
    datatype: str = ""
    node: str = ""


@dataclass
class Candidates:
    pairs: dict[str, dict[str, set[Range]]]  # class -> property -> the ranges the mapping can give it
    class_nodes: dict[str, set[str]]  # class -> the nodes it is asserted on
    untyped: dict[str, dict[str, set[Range]]]  # node without any class -> property -> ranges
    dynamic_classes: list[str]  # templates of classes computed from the data (expanded to ontology classes)
    predicates: dict[str, set[Range]] = field(default_factory=dict)  # every predicate -> all its ranges
    # where a statement comes from (names of triples maps): questions that need the same sources cost the same
    class_sources: dict[str, frozenset[str]] = field(default_factory=dict)
    pair_sources: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)


def candidates(maps: list[TriplesMap], ontology: Ontology) -> Candidates:
    """Every (class, property, range) the mapping and the ontology can produce: a superset of what exists."""
    class_on: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))  # node -> class -> sources
    props_on: dict[str, dict[str, set[Range]]] = defaultdict(lambda: defaultdict(set))
    prop_src: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    dynamic: list[str] = []
    counter = 0

    def node_of(term: Term) -> str:
        nonlocal counter
        node = term.node
        if node == "?":  # a column-valued IRI: its own node, compatible with every other
            counter += 1
            return f"?{counter}"
        return node

    for tm in list(maps) + ontology.individuals:
        subject = node_of(tm.subject)
        for c in tm.classes:
            class_on[subject][c].add(tm.name)
        for template in tm.class_templates:
            dynamic.append(template)
            pattern = re.compile("^" + "(.*)".join(re.escape(part) for part in _PLACEHOLDER.split(template)) + "$")
            for c in ontology.classes:
                if pattern.match(c):
                    class_on[subject][c].add(tm.name)
        for predicate, obj in tm.properties:
            prop_src[subject][predicate].add(tm.name)
            if obj.term_type == "Literal":
                props_on[subject][predicate].add(Range("literal", obj.datatype))
            else:
                props_on[subject][predicate].add(Range("bnode" if obj.term_type == "BlankNode" else "iri",
                                                       node=node_of(obj)))

    changed = True
    while changed:  # what the ontology adds, to a fixpoint
        changed = False

        def add(target: set, items) -> None:
            nonlocal changed
            before = len(target)
            target.update(items)
            changed = changed or len(target) != before

        for node in list(props_on):
            for predicate in list(props_on[node]):
                ranges = set(props_on[node][predicate])
                sources = set(prop_src[node][predicate])
                links = {r for r in ranges if r.kind != "literal"}
                for upper in ontology.super_properties.get(predicate, ()):
                    add(props_on[node][upper], ranges)
                    add(prop_src[node][upper], sources)
                for inverse in ontology.inverses.get(predicate, ()):
                    for link in links:
                        add(props_on[link.node][inverse], {Range("bnode" if node.startswith("_:") else "iri", node=node)})
                        add(prop_src[link.node][inverse], sources)
                for domain in ontology.domains.get(predicate, ()):
                    add(class_on[node][domain], sources)
                for link in links:
                    for target in ontology.ranges.get(predicate, ()):
                        add(class_on[link.node][target], sources)
        for node in list(class_on):
            for c in list(class_on[node]):
                for upper in ontology.super_classes.get(c, ()):
                    add(class_on[node][upper], class_on[node][c])

    typed = {node: classes for node, classes in class_on.items() if classes}
    pairs: dict[str, dict[str, set[Range]]] = defaultdict(lambda: defaultdict(set))
    class_nodes: dict[str, set[str]] = defaultdict(set)
    class_sources: dict[str, set[str]] = defaultdict(set)
    pair_sources: dict[tuple[str, str], set[str]] = defaultdict(set)
    for node, classes in typed.items():
        for c, sources in classes.items():
            class_nodes[c].add(node)
            class_sources[c].update(sources)
            pairs[c]  # a class without properties is still a class
    untyped: dict[str, dict[str, set[Range]]] = {}
    predicates: dict[str, set[Range]] = defaultdict(set)
    for prop_node, by_predicate in props_on.items():
        for predicate, ranges in by_predicate.items():
            predicates[predicate].update(ranges)
        hosts = [(node, classes) for node, classes in typed.items() if compatible(node, prop_node)]
        # Class-less resources: no class on the node itself and no classed template that can produce the same
        # IRIs. (A classed column-valued subject can be anything; it does not make these resources typed.)
        if not prop_node.startswith("?") and not any(not node.startswith("?") for node, _ in hosts):
            untyped[prop_node] = {p: set(r) for p, r in by_predicate.items()}
        for _, classes in hosts:
            for c in classes:
                for predicate, ranges in by_predicate.items():
                    pairs[c][predicate].update(ranges)
                    pair_sources[c, predicate].update(prop_src[prop_node][predicate])
    return Candidates({c: dict(p) for c, p in pairs.items()}, dict(class_nodes), untyped, sorted(set(dynamic)),
                      dict(predicates), {c: frozenset(s) for c, s in class_sources.items()},
                      {k: frozenset(s) for k, s in pair_sources.items()})


# -- confirmation at the endpoint -----------------------------------------------------------------------------

# An endpoint goes on working on a query its client gave up on, for up to this many seconds, and it has few
# connections: no more than two abandoned queries may be under way at a time.
ABANDONED_QUERY_SECONDS = 130
MAX_ABANDONED = 2
MANY_TARGETS = 3  # a link with more candidate target classes than this is asked for its targets in one question


class Endpoint:
    """ASK and SELECT against one SPARQL endpoint, with the outcome of every question kept in a JSON-lines file.

    ``None`` means the endpoint did not answer (timeout or error): the caller keeps the candidate and lists it as
    unconfirmed. A question that got no answer is remembered and not asked again unless ``retry`` is set, so a
    build can be repeated from the file alone (``url=None``).

    ``database`` (a :class:`riddle_baseline.schema_sql.Database`) answers what the endpoint does not: then there is no
    ``None``, and :attr:`by_database` lists the questions it decided.
    """

    def __init__(self, url: str | None, cache_file: Path | None, timeout: float = 20.0, retry: bool = False,
                 sleep=time.sleep, database=None):
        self.url, self.cache_file, self.timeout, self.retry = url, cache_file, timeout, retry
        self.database = database
        self.by_database: dict[str, object] = {}
        self.cache: dict[str, object] = {}
        self.unanswered: dict[str, str] = {}
        self.failures: dict[str, str] = {}
        self.asked = 0
        self._abandoned: list[float] = []
        self._sleep = sleep
        if cache_file is not None and cache_file.exists():
            for line in cache_file.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                if record.get("a") is None:
                    self.unanswered[record["q"]] = record.get("why", "no answer")
                    self.cache.pop(record["q"], None)
                else:
                    self.cache[record["q"]] = record["a"]
                    self.unanswered.pop(record["q"], None)
        self._client = httpx.Client(timeout=timeout) if url else None

    def _remember(self, query: str, answer: object, why: str = "") -> None:
        if self.cache_file is not None:
            record = {"q": query, "a": answer} | ({"why": why} if answer is None else {})
            with open(self.cache_file, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _run(self, query: str) -> object | None:
        answer = self._ask_endpoint(query)
        if answer is None and self.database is not None:
            answer = self.by_database[query] = self.database.answer(query)
            self.failures.pop(query, None)
        return answer

    def _ask_endpoint(self, query: str) -> object | None:
        if query in self.cache:
            return self.cache[query]
        if query in self.unanswered and not (self.retry and self._client is not None):
            self.failures[query] = self.unanswered[query]
            return None
        if self._client is None:
            self.failures[query] = "not asked: no endpoint, and the file of answers does not have it"
            return None
        now = time.monotonic()
        self._abandoned = [t for t in self._abandoned if now - t < ABANDONED_QUERY_SECONDS]
        if len(self._abandoned) >= MAX_ABANDONED:  # let the endpoint finish what it is still working on
            self._sleep(self._abandoned[0] + ABANDONED_QUERY_SECONDS - now)
            self._abandoned = self._abandoned[1:]
        self.asked += 1
        why = ""
        try:
            r = self._client.post(self.url, data={"query": query},
                                  headers={"Accept": "application/sparql-results+json"})
            if r.status_code != 200:
                why = f"HTTP {r.status_code}: {r.text[:200]}"
                if "Pool empty" in r.text or "PoolExhausted" in r.text:  # the endpoint is busy, not the query wrong
                    self._sleep(30)
        except httpx.ReadTimeout:
            self._abandoned.append(time.monotonic())
            why = f"no answer in {self.timeout:.0f} s"
        if why:
            self.failures[query] = self.unanswered[query] = why
            self._remember(query, None, why)
            return None
        body = r.json()
        answer = body["boolean"] if "boolean" in body else [
            {k: v["value"] for k, v in b.items()} for b in body["results"]["bindings"]]
        self.cache[query] = answer
        self.unanswered.pop(query, None)
        self._remember(query, answer)
        return answer

    def ask(self, pattern: str) -> bool | None:
        return self._run(f"ASK {{ {pattern} }}")  # type: ignore[return-value]

    def select(self, query: str) -> list[dict] | None:
        return self._run(query)  # type: ignore[return-value]


@dataclass
class ClassModel:
    iri: str
    attributes: dict[str, set[str]] = field(default_factory=dict)  # property -> datatypes
    links: dict[str, set[str]] = field(default_factory=dict)  # property -> target classes (or rdfs:Resource)
    has_instances: bool | None = True  # None: the endpoint did not say


@dataclass
class Model:
    classes: dict[str, ClassModel]
    dropped: list[dict]  # candidates the endpoint has no data for
    unconfirmed: list[dict]  # candidates kept although the endpoint did not answer
    mismatches: list[dict]  # the endpoint's datatype differs from the mapping's


def _maximal(classes: set[str], ontology: Ontology) -> set[str]:
    """Without the classes that have a superclass in the set: the most general statement of a link's target."""
    return {c for c in classes if not (ontology.super_classes.get(c, set()) & classes)}


def confirm(cands: Candidates, ontology: Ontology, endpoint: Endpoint, progress=None) -> Model:
    """Keep what the endpoint has data for. A link's targets are the most general classes its objects have.

    When the endpoint has twice not answered a question that needs the same sources (the same triples maps for
    the class and for the property), further pairs from these sources are not asked for: they are kept and
    listed as unconfirmed.
    """
    model = Model({}, [], [], [])
    all_class_nodes = list(cands.class_nodes.items())
    unanswered: dict[tuple[frozenset[str], frozenset[str]], int] = defaultdict(int)
    same_sources = "not asked: two questions that need the same sources got no answer"

    def literal_range(datatype: str) -> str:
        return datatype or str(RDFS.Literal)

    for number, cls in enumerate(sorted(cands.pairs)):
        if progress:
            progress(number, len(cands.pairs), cls)
        entry = ClassModel(cls)
        class_sources = cands.class_sources.get(cls, frozenset())
        entry.has_instances = endpoint.ask(f"?s a <{cls}>")
        if entry.has_instances is None:
            model.unconfirmed.append({"class": cls, "why": "class membership not answered"})
        model.classes[cls] = entry
        for predicate in sorted(cands.pairs[cls]):
            ranges = cands.pairs[cls][predicate]
            base = f"?s a <{cls}> ; <{predicate}> ?o"
            key = (class_sources, cands.pair_sources.get((cls, predicate), frozenset()))
            why = "existence not answered"
            if entry.has_instances is False:
                exists: bool | None = False
            elif entry.has_instances is None or unanswered[key] >= 2:
                exists, why = None, same_sources
            else:
                exists = endpoint.ask(base)
                if exists is None:
                    unanswered[key] += 1
            if exists is False:
                model.dropped.append({"class": cls, "property": predicate})
                continue
            if exists is None:
                model.unconfirmed.append({"class": cls, "property": predicate, "why": why})
            literals = sorted({r.datatype for r in ranges if r.kind == "literal"})
            links = {r.node for r in ranges if r.kind != "literal"}
            # literal values: one declared datatype and nothing else needs no further question
            if literals and exists and (len(literals) > 1 or links or "" in literals):
                confirmed = set()
                for datatype in literals:
                    if datatype == "":
                        rows = endpoint.select(f"SELECT (DATATYPE(?o) AS ?dt) (LANG(?o) AS ?l) WHERE {{ {base} "
                                               f"FILTER(isLiteral(?o)) }} LIMIT 1")
                        if rows is None:
                            confirmed.add(str(RDFS.Literal))
                            model.unconfirmed.append({"class": cls, "property": predicate,
                                                      "why": "datatype of an untyped column not answered"})
                        else:
                            confirmed.update(LANG_STRING if row.get("l") else row.get("dt") or str(XSD.string)
                                             for row in rows)
                        continue
                    test = 'LANG(?o) != ""' if datatype == LANG_STRING else f"DATATYPE(?o) = <{datatype}>"
                    answer = endpoint.ask(f"{base} FILTER({test})")
                    if answer is not False:
                        confirmed.add(datatype)
                    if answer is None:
                        model.unconfirmed.append({"class": cls, "property": predicate, "datatype": datatype,
                                                  "why": "datatype not answered"})
                if confirmed:
                    entry.attributes[predicate] = confirmed
            elif literals:
                entry.attributes[predicate] = {literal_range(d) for d in literals}
            # links: which classes do the objects have?
            if links:
                targets = {c for c, nodes in all_class_nodes if any(compatible(n, m) for n in nodes for m in links)}
                has_link = True if not literals else (endpoint.ask(f"{base} FILTER(!isLiteral(?o))") if exists else None)
                if has_link is False:
                    continue
                found: set[str] = set()
                open_question = not exists or has_link is None
                declared = set(ontology.ranges.get(predicate, ())) & set(cands.pairs)
                # What mapping and ontology say when the endpoint does not: the declared range, and the classes
                # whose resources carry the IRI template of the link's objects (an IRI taken from a column has
                # no template and so names no class).
                named = {c for c, nodes in all_class_nodes
                         if any(compatible(n, m) for n in nodes if not n.startswith("?")
                                for m in links if not m.startswith("?"))}
                unasked = declared | named or (set(targets) if len(targets) <= MANY_TARGETS else set())
                if open_question:
                    found = unasked
                elif len(targets) > MANY_TARGETS:
                    # many possible targets (an IRI taken from a column can be anything): ask for the classes
                    # of the objects in one question instead of one question per class
                    rows = endpoint.select(f"SELECT DISTINCT ?t WHERE {{ {base} . ?o a ?t }} LIMIT 200")
                    if rows is None:
                        open_question, found = True, unasked
                    else:
                        found = {row["t"] for row in rows if "t" in row} & set(cands.pairs)
                else:
                    # most general first: a class below a confirmed one is not listed, so it is not asked for
                    for target in sorted(targets, key=lambda c: (len(ontology.super_classes.get(c, ())), c)):
                        if ontology.super_classes.get(target, set()) & found:
                            continue
                        answer = True if open_question else endpoint.ask(f"{base} . ?o a <{target}>")
                        if answer is None:  # too slow for this pair: keep the remaining targets without asking
                            open_question, answer = True, True
                        if answer:
                            found.add(target)
                if open_question and exists:
                    model.unconfirmed.append({"class": cls, "property": predicate, "why": "link target not answered"})
                entry.links[predicate] = _maximal(found, ontology) or {RESOURCE}
    # resources without a class: their properties, confirmed by the IRI prefix of their template
    resource = ClassModel(RESOURCE)

    def add_untyped(predicate: str, ranges: set[Range]) -> None:
        for r in ranges:
            if r.kind == "literal":
                resource.attributes.setdefault(predicate, set()).add(literal_range(r.datatype))
            else:
                targets = {c for c, nodes in all_class_nodes if any(compatible(n, r.node) for n in nodes)}
                resource.links.setdefault(predicate, set()).update(_maximal(targets, ontology) or {RESOURCE})

    for node in sorted(cands.untyped):
        prefix = node.split("{}", 1)[0]
        scope = f' FILTER(STRSTARTS(STR(?s), "{prefix}"))' if prefix and not node.startswith(("?", "_:")) else ""
        for predicate in sorted(cands.untyped[node]):
            answer = endpoint.ask(f"?s <{predicate}> ?o{scope}")
            if answer is False:
                model.dropped.append({"class": RESOURCE, "node": node, "property": predicate})
                continue
            if answer is None:
                model.unconfirmed.append({"class": RESOURCE, "node": node, "property": predicate,
                                          "why": "existence not answered"})
            add_untyped(predicate, cands.untyped[node][predicate])
    # nothing gets lost: a predicate that ended up on no class and on no class-less template is asked for once
    placed = {p for entry in model.classes.values() for p in (*entry.attributes, *entry.links)}
    placed |= set(resource.attributes) | set(resource.links)
    for predicate in sorted(set(cands.predicates) - placed):
        answer = endpoint.ask(f"?s <{predicate}> ?o")
        if answer is False:
            continue
        if answer is None:
            model.unconfirmed.append({"class": RESOURCE, "property": predicate, "why": "existence not answered"})
        add_untyped(predicate, cands.predicates[predicate])
    if resource.attributes or resource.links:
        model.classes[RESOURCE] = resource
    return model


# -- writing the models ---------------------------------------------------------------------------------------

_LOCAL_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-]*(\.[A-Za-z0-9_\-]+)*$")


class Names:
    """IRIs as prefixed names. Prefixes come from the mapping and the ontology; a namespace neither declares
    gets a prefix derived from its IRI, and the manifest lists it."""

    def __init__(self, graphs: Iterable[Graph]):
        self.by_namespace: dict[str, str] = {}
        self.derived: dict[str, str] = {}
        taken: set[str] = set()
        for graph in graphs:
            for prefix, namespace in graph.namespaces():
                ns = str(namespace)
                if prefix and ns not in self.by_namespace and prefix not in taken:
                    self.by_namespace[ns] = prefix
                    taken.add(prefix)
        self._taken = taken

    def split(self, iri: str) -> tuple[str, str]:
        for ns in sorted(self.by_namespace, key=len, reverse=True):
            if iri.startswith(ns) and _LOCAL_NAME.match(iri[len(ns):]):
                return self.by_namespace[ns], iri[len(ns):]
        cut = max(iri.rfind("#"), iri.rfind("/"), iri.rfind(":")) + 1
        ns, local = iri[:cut], iri[cut:]
        if not ns or not _LOCAL_NAME.match(local):
            raise MappingError(f"{iri} cannot be written as a prefixed name")
        if ns not in self.by_namespace:
            stem = re.sub(r"[^a-z0-9]", "", ns.rstrip("#/:").rsplit("/", 1)[-1].lower()) or "ns"
            stem = stem if stem[0].isalpha() else "n" + stem
            prefix, n = stem, 1
            while prefix in self._taken:
                n += 1
                prefix = f"{stem}{n}"
            self.by_namespace[ns] = self.derived[ns] = prefix
            self._taken.add(prefix)
        return self.by_namespace[ns], local

    def name(self, iri: str) -> str:
        prefix, local = self.split(iri)
        return f"{prefix}:{local}"

    def namespace_of(self, prefix: str) -> str:
        return next(ns for ns, p in self.by_namespace.items() if p == prefix)


SKOS_DEFINITION = URIRef("http://www.w3.org/2004/02/skos/core#definition")


def _annotation(graph: Graph, iri: str, predicates) -> str:
    """The English (or untagged) text of the first predicate that has one, on one line."""
    for predicate in predicates:
        texts = sorted((o for o in graph.objects(URIRef(iri), predicate) if isinstance(o, Literal)),
                       key=lambda o: ((o.language or "") not in ("en", ""), o.language or "", str(o)))
        if texts:
            return " ".join(str(texts[0]).split())
    return ""


def describe(graph: Graph, iri: str, edits: dict[tuple[str, str], str] | None = None) -> tuple[str, str]:
    """``(label, comment)`` of a term from the ontology. ``edits`` replaces a text: ``(iri, "comment") -> new text``
    (an empty text removes it); used to keep statements about other datasets or about the benchmark out."""
    label = _annotation(graph, iri, (RDFS.label,))
    comment = _annotation(graph, iri, (RDFS.comment, SKOS_DEFINITION))
    if edits:
        label = edits.get((iri, "label"), label)
        comment = edits.get((iri, "comment"), comment)
    return label, comment


def render_class(entry: ClassModel, ontology: Ontology, names: Names,
                 edits: dict[tuple[str, str], str] | None = None, untyped_note: list[str] | None = None) -> str:
    """One class as Turtle, in the format :mod:`riddle_baseline.schema` reads: ``class property range`` triples, the
    annotations as comments."""
    used = {entry.iri, str(OWL.Class)}
    ranges_of: dict[str, list[str]] = {}
    order: list[str] = []
    for source in (entry.attributes, entry.links):  # attributes first, then links; each sorted by name
        for qname, iri in sorted((names.name(p), p) for p in source):
            if qname not in ranges_of:
                ranges_of[qname] = []
                order.append(qname)
            ranges_of[qname] += sorted(names.name(r) for r in source[iri])
            used.add(iri)
            used.update(source[iri])
    subject = names.name(entry.iri)
    body = [f"{subject} a owl:Class"] + [f"    {q} {', '.join(ranges_of[q])}" for q in order]
    body = [line + (" ;" if i < len(body) - 1 else " .") for i, line in enumerate(body)]

    notes = []
    label, comment = describe(ontology.graph, entry.iri, edits)
    if label:
        notes.append(f"# label: {label}")
    if comment:
        notes.append(f"# comment: {comment}")
    supers = ontology.super_classes.get(entry.iri, set())
    if supers:
        notes.append(f"# every {subject} is also a: {', '.join(sorted(names.name(c) for c in supers))}")
        used.update(supers)
    if entry.has_instances is False:
        notes.append("# the endpoint holds no instance of this class")
    notes += untyped_note or []

    iri_of = {names.name(p): p for source in (entry.attributes, entry.links) for p in source}
    described = []
    for qname in order:
        label, comment = describe(ontology.graph, iri_of[qname], edits)
        if label or comment:
            described.append(f"# {qname}")
            if label:
                described.append(f"#   label: {label}")
            if comment:
                described.append(f"#   comment: {comment}")

    prefixes = sorted({names.split(iri)[0] for iri in used})
    text = [f"@prefix {p}: <{names.namespace_of(p)}> ." for p in prefixes] + [""] + notes + body
    if described:
        text += [""] + described
    return "\n".join(text) + "\n"


def file_name(iri: str, names: Names) -> str:
    prefix, local = names.split(iri)
    return f"{prefix}_{local}.ttl"


def write_models(model: Model, cands: Candidates, ontology: Ontology, names: Names, out_dir: Path,
                 edits: dict[tuple[str, str], str] | None = None, keep_empty: bool = True) -> dict[str, str]:
    """Write one file per class into ``out_dir`` (emptied first); returns ``class IRI -> file name``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.ttl"):
        old.unlink()
    written: dict[str, str] = {}
    for iri in sorted(model.classes):
        entry = model.classes[iri]
        if entry.has_instances is False and not keep_empty:
            continue
        note = None
        if iri == RESOURCE:
            note = ["# Resources that have no class. They are reached through a link or by their IRI; a query on",
                    "# them has no type triple."]
            for node in sorted(cands.untyped):
                properties = sorted(names.name(p) for p in cands.untyped[node]
                                    if p in entry.attributes or p in entry.links)
                if properties:
                    note.append(f"# IRIs like {node.replace('{}', '{…}')} carry: {', '.join(properties)}")
        name = file_name(iri, names)
        if name in written.values():
            raise MappingError(f"two classes would be written to {name}")
        (out_dir / name).write_text(render_class(entry, ontology, names, edits, note), encoding="utf-8", newline="\n")
        written[iri] = name
    return written


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
