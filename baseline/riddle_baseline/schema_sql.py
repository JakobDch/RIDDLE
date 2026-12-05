"""Answer the questions of :func:`riddle_baseline.schema_build.confirm` from the source database.

A class semantic model needs a definite answer for every candidate: is there a resource of class C with
property p, and which classes do the objects of p have? The endpoint is asked first; it is the authority,
but a virtual knowledge graph engine does not finish some of these joins in time. This module computes the
same answers in the database the mapping reads.

Why that is exact. By the R2RML semantics every triple of the virtual graph is produced by one triples map
from one row of its logical table (a referencing object map: from one pair of rows). The ontology adds
what an OWL 2 QL endpoint infers: a triple of a sub-property is one of the super-property, an inverse swaps
subject and object, a domain or range makes the subject or object an instance, a subclass instance is an
instance of the superclass. So the resources of a class and the triples of a property are unions of
*generators* (:class:`Unary`, :class:`Binary`): a logical table and the term maps evaluated on its rows.
"Is there a C with a p whose object is a T" holds iff for one generator of C, one of p and one of T there
are rows that produce the same subject and the same object. That is a join of at most three logical
tables, evaluated on all rows: nothing is sampled, and the database always answers.

Every "yes" comes with a *witness*: the statement does not ask whether a row exists, it returns one, and
with it the subject and the object of a triple that makes the answer true. The witnesses of a family are a
small graph (:func:`witness_graph`) in which every statement of the class semantic models occurs once, and
each can be put to the endpoint as a question with nothing left open (:func:`bound_question`,
:func:`verify`): an endpoint answers that quickly, also where the open question took it too long. So every
statement of the models is shown at the endpoint itself; that there is *no* witness rests on the database
having looked at all rows, and is compared with what the endpoints answered "no" to (:func:`check`).

The questions are taken as the SPARQL text :class:`riddle_baseline.schema_build.Endpoint` sends, so every answer an
endpoint gave can be compared with the answer computed here (:func:`check`). Generic for R2RML over SQL;
the SQL is written for PostgreSQL (string concatenation ``||``, ``CAST(x AS text)``, ``replace``).
An engine-specific extension that changes the graph must be translated before it is used here: Ontop's basic
lenses are (:func:`read_lenses`); anything else raises :class:`riddle_baseline.schema_build.MappingError`.
"""

from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD
from rdflib.plugins.serializers.nt import _quoteLiteral

from riddle_baseline.schema_build import (
    LANG_STRING,
    RR,
    MappingError,
    Ontology,
    Term,
    _closure,
    _literal_datatype,
    _term,
    compatible,
    existential_superclasses,
    template_shape,
)

# -- what Ontop does to a column value inside an IRI template (R2RMLIRISafeEncoder, Ontop 5.4.0) ---------------
# "%" first, then the reserved characters of basic latin; everything else stays as it is.
IRI_SAFE = (("%", "%25"), (" ", "%20"), ("!", "%21"), ('"', "%22"), ("#", "%23"), ("$", "%24"), ("&", "%26"),
            ("'", "%27"), ("(", "%28"), (")", "%29"), ("*", "%2A"), ("+", "%2B"), (",", "%2C"), ("/", "%2F"),
            (":", "%3A"), (";", "%3B"), ("<", "%3C"), ("=", "%3D"), (">", "%3E"), ("?", "%3F"), ("@", "%40"),
            ("[", "%5B"), ("\\", "%5C"), ("]", "%5D"), ("^", "%5E"), ("`", "%60"), ("{", "%7B"), ("|", "%7C"),
            ("}", "%7D"))
_ENCODED = frozenset(ch for ch, _ in IRI_SAFE) - {"%"}  # characters a value never keeps: they separate values

# The datatype of a literal taken from a column without rr:datatype follows the SQL type of the column
# (R2RML natural mapping, as the endpoints serve it). Only types whose datatype was confirmed against endpoint
# answers are listed; another type raises instead of being guessed.
NATURAL_DATATYPE = {
    "int2": XSD.integer, "int4": XSD.integer, "int8": XSD.integer, "numeric": XSD.decimal,
    "float4": XSD.double, "float8": XSD.double, "bool": XSD.boolean, "date": XSD.date,
    "timestamp": XSD.dateTime, "text": XSD.string, "varchar": XSD.string, "bpchar": XSD.string,
}

# Inside an IRI the endpoint writes a timestamp in ISO 8601 form ("2009-01-14T00:00:00", with a time zone
# "...+00:00"), not as the database prints it ("2009-01-14 00:00:00"). For a column of these SQL types the IRI is
# built from a text column in the endpoint's form, added to the logical table (PostgreSQL: to_json).
ISO_TEXT_TYPES = ("timestamp", "timestamptz")
ISO_TEXT_SQL = "to_json(t.{column}) #>> '{{}}'"

MAX_BATCH = 16  # statements sent in one round trip ...
FAST_SECONDS = 1.0  # ... as long as a round trip stays below this

Side = tuple[str, Term]  # a term map on the rows of the child ("c") or of the parent ("p") logical table


class _HashedOnce:
    """Generators are compared by the thousand; their hash (over long SQL texts) is computed once."""

    def __hash__(self) -> int:
        try:
            return self._hash  # type: ignore[attr-defined]
        except AttributeError:
            value = hash(tuple(getattr(self, name) for name in self.__dataclass_fields__))  # type: ignore[attr-defined]
            object.__setattr__(self, "_hash", value)
            return value


@dataclass(frozen=True)
class Rows(_HashedOnce):
    """The rows a generator runs over: a logical table, for a referencing object map joined with the parent's."""

    child: str | None  # what follows FROM: a table name as the mapping writes it, or a query in parentheses;
    #                    None for a statement of the ontology (one row, no table)
    parent: str | None = None
    join: tuple[tuple[str, str], ...] = ()  # (child column, parent column)
    needs: tuple[Side, ...] = ()  # term maps that must not be NULL for the row to produce the statement
    equals: tuple[tuple[Side, str], ...] = ()  # a class computed from the data: the term must be this IRI

    __hash__ = _HashedOnce.__hash__


@dataclass(frozen=True)
class Unary(_HashedOnce):
    """Resources of a class: ``term`` on every row of ``rows``."""

    rows: Rows
    term: Side

    __hash__ = _HashedOnce.__hash__


@dataclass(frozen=True)
class Binary(_HashedOnce):
    """Triples of a property: subject ``s`` and object ``o`` on every row of ``rows``."""

    rows: Rows
    s: Side
    o: Side

    __hash__ = _HashedOnce.__hash__


@dataclass
class Generators:
    types: dict[str, set[Unary]]
    props: dict[str, set[Binary]]


# -- which axioms about properties an endpoint applies ------------------------------------------------------------
#
# An endpoint reads the ontology as OWL: an axiom about a property counts only when the property is an object or
# a data property. Ontop reads the file with the OWL API, which takes the kind of a property from its
# declaration, gives an undeclared property the kind its range calls for (a datatype: data property, anything
# else: object property) or the kind of the property it is a sub- or super-property of, and files every axiom it
# cannot place under annotations, where it has no effect on answers. Found by comparing with the endpoints:
# ``qb:dataSet owl:equivalentProperty scovo:dataset`` (scovo:dataset undeclared) adds no scovo:dataset triples;
# a data property below an annotation property (``dct:title``) adds none of the latter; the objects of
# ``eiastat:plant`` (an rdf:Property with range eia:Plant, a class the ontology does not declare) and of
# ``sdmx-dimension:freq`` (range sdmx-code:Freq) are instances of the range.

_OBJECT_PROPERTY_TYPES = (OWL.ObjectProperty, OWL.SymmetricProperty, OWL.TransitiveProperty,
                          OWL.InverseFunctionalProperty, OWL.ReflexiveProperty, OWL.IrreflexiveProperty,
                          OWL.AsymmetricProperty)
_BUILT_IN_ANNOTATIONS = (RDFS.label, RDFS.comment, RDFS.seeAlso, RDFS.isDefinedBy, OWL.versionInfo, OWL.deprecated,
                         OWL.priorVersion, OWL.backwardCompatibleWith, OWL.incompatibleWith)


def property_kinds(graph: Graph) -> dict[str, set[str]]:
    """``object`` / ``data`` / ``annotation`` for every property the ontology lets one tell it for."""
    kinds: dict[str, set[str]] = defaultdict(set)
    for kind, types in (("object", _OBJECT_PROPERTY_TYPES), ("data", (OWL.DatatypeProperty,)),
                        ("annotation", (OWL.AnnotationProperty,))):
        for declared in types:
            for p in graph.subjects(RDF.type, declared):
                kinds[str(p)].add(kind)
    for p in _BUILT_IN_ANNOTATIONS:
        kinds[str(p)].add("annotation")
    for s, o in graph.subject_objects(OWL.inverseOf):  # only object properties have inverses
        for p in (s, o):
            if isinstance(p, URIRef):
                kinds[str(p)].add("object")
    datatypes = set(graph.subjects(RDF.type, RDFS.Datatype)) | {RDFS.Literal, RDF.langString, RDF.PlainLiteral}
    for s, o in graph.subject_objects(RDFS.range):
        if isinstance(s, URIRef) and not kinds[str(s)]:  # a declared kind stays, an annotation property too
            kinds[str(s)].add("data" if o in datatypes or str(o).startswith(str(XSD)) else "object")
    hierarchy = [(str(s), str(o)) for s, o in graph.subject_objects(RDFS.subPropertyOf)
                 if isinstance(s, URIRef) and isinstance(o, URIRef)]
    changed = True
    while changed:
        changed = False
        for lower, upper in hierarchy:
            for known, other in ((upper, lower), (lower, upper)):  # the super-property decides first
                kind = next((k for k in ("object", "data", "annotation") if k in kinds[known]), None)
                if kind is not None:
                    if kind not in kinds[other] and not kinds[other]:
                        kinds[other].add(kind)
                        changed = True
                    break
    return kinds


@dataclass
class Axioms:
    """The axioms that have an effect on what the endpoint answers."""

    super_properties: dict[str, set[str]]
    inverses: dict[str, set[str]]
    domains: dict[str, set[str]]
    ranges: dict[str, set[str]]
    super_classes: dict[str, set[str]]


def applied_axioms(ontology: Ontology) -> Axioms:
    graph, kinds = ontology.graph, property_kinds(ontology.graph)

    def same_kind(a: str, b: str) -> bool:
        return any(kind in kinds[a] and kind in kinds[b] for kind in ("object", "data"))

    direct: dict[str, set[str]] = defaultdict(set)
    for s, o in graph.subject_objects(RDFS.subPropertyOf):
        # the top properties have no triples of their own at an endpoint
        if (isinstance(s, URIRef) and isinstance(o, URIRef) and same_kind(str(s), str(o))
                and o not in (OWL.topObjectProperty, OWL.topDataProperty)):
            direct[str(s)].add(str(o))
    for s, o in graph.subject_objects(OWL.equivalentProperty):
        if isinstance(s, URIRef) and isinstance(o, URIRef) and same_kind(str(s), str(o)):
            direct[str(s)].add(str(o))
            direct[str(o)].add(str(s))
    proper = {p for p, k in kinds.items() if k & {"object", "data"}}
    super_properties = _closure(direct)
    domains = {p: classes for p, classes in ontology.domains.items() if p in proper}
    ranges = {p: classes for p, classes in ontology.ranges.items() if "object" in kinds[p]}
    # "every C has some p" puts C below the domains of p (schema_build.existential_superclasses), with the
    # property axioms that are applied
    edges: dict[str, set[str]] = defaultdict(set, {c: set(upper) for c, upper in ontology.class_edges.items()})
    roles = {c: {role for role in found if role[0] in proper} for c, found in ontology.existentials.items()}
    for c, upper in existential_superclasses(roles, super_properties, ontology.inverses, domains, ranges).items():
        edges[c] |= upper
    return Axioms(super_properties, ontology.inverses, domains, ranges, _closure(edges))


# -- reading the mapping ------------------------------------------------------------------------------------------


def _relation(parts: Iterable[str]) -> tuple[str, ...]:
    return tuple(p[1:-1] if p.startswith('"') and p.endswith('"') else p.lower() for p in parts)


def read_lenses(path: Path | None) -> dict[tuple[str, ...], str]:
    """Ontop lenses as SQL: relation name -> what to put after FROM. Basic lenses only (a base relation with
    added columns and a filter); another kind of lens raises."""
    if path is None:
        return {}
    out = {}
    for lens in json.loads(path.read_text(encoding="utf-8"))["relations"]:
        if lens.get("type") != "BasicLens":
            raise MappingError(f"lens {lens.get('name')}: only basic lenses are translated, not {lens.get('type')}")
        base = ".".join(lens["baseRelation"])
        added = (lens.get("columns") or {}).get("added") or []
        condition = lens.get("filterExpression")
        if not added and not condition:
            out[_relation(lens["name"])] = base
            continue
        columns = "".join(f", {c['expression']} AS {c['name']}" for c in added)
        out[_relation(lens["name"])] = f"(SELECT *{columns} FROM {base}" + (f" WHERE {condition})" if condition else ")")
    return out


def _logical_table(graph: Graph, tm, lenses: dict[tuple[str, ...], str], where: str) -> str:
    table_node = graph.value(tm, RR.logicalTable)
    table, query = graph.value(table_node, RR.tableName), graph.value(table_node, RR.sqlQuery)
    if (table is None) == (query is None):
        raise MappingError(f"{where}: a logical table needs exactly one of rr:tableName and rr:sqlQuery")
    if query is not None:
        text = str(query).strip().rstrip(";").strip()
        if any(".".join(name) in text.replace('"', "").lower() for name in lenses):
            raise MappingError(f"{where}: a lens inside rr:sqlQuery is not translated")
        return f"(\n{text}\n)"  # the line break keeps a trailing "-- comment" from swallowing the parenthesis
    name = str(table).strip()
    return lenses.get(_relation(re.findall(r'"[^"]*"|[^."]+', name)), name)


def generators(graph: Graph, ontology: Ontology, lenses: dict[tuple[str, ...], str] | None = None,
               column_types: Callable[[str], dict[str, str]] | None = None) -> Generators:
    """Every way the mapping and the ontology produce an instance of a class or a triple of a property.
    ``graph`` is the mapping as :func:`riddle_baseline.schema_build.parse_r2rml` returns it (already checked).
    ``column_types`` gives the SQL type of every column of a logical table; with it, IRIs that contain a
    timestamp are written as the endpoint writes them (see ``ISO_TEXT_TYPES``)."""
    lenses = lenses or {}
    types: dict[str, set[Unary]] = defaultdict(set)
    props: dict[str, set[Binary]] = defaultdict(set)
    names = set(graph.subjects(RR.logicalTable)) | set(graph.subjects(RR.subjectMap)) | set(graph.subjects(RR.subject))
    names |= set(graph.subjects(RR.predicateObjectMap))
    source, subject, iso = {}, {}, {}
    prepared: dict[str, tuple[str, dict[str, str]]] = {}

    def in_endpoint_form(table: str) -> tuple[str, dict[str, str]]:
        """The logical table with a text column in the endpoint's form beside every timestamp column, and the
        name of that column for each of them."""
        if table not in prepared:
            stamps = [] if column_types is None else [
                name for name, kind in column_types(table).items() if kind in ISO_TEXT_TYPES]
            added = {name: f'"{name}__iso"' for name in stamps}
            prepared[table] = (table, {}) if not stamps else (
                "(SELECT t.*, " + ", ".join(f'{ISO_TEXT_SQL.format(column=chr(34) + name + chr(34))} AS {added[name]}'
                                            for name in stamps) + f" FROM {table} AS t)", added)
        return prepared[table]

    def resource(term: Term, added: dict[str, str]) -> Term:
        """A term map that produces an IRI or a blank node, reading timestamps from the columns added for it."""
        def renamed(column: str) -> str:
            return added.get(column[1:-1] if column.startswith('"') else column.lower(), column)

        if not added or term.term_type == "Literal" or term.kind == "constant":
            return term
        if term.kind == "column":
            return Term("column", renamed(term.value), term.term_type, term.datatype)
        return Term("template", _PLACEHOLDER.sub(lambda m: "{" + renamed(m.group(1)) + "}", term.value),
                    term.term_type, term.datatype)

    for tm in names:
        where = str(tm).rsplit("#", 1)[-1] or str(tm)
        source[tm], iso[tm] = in_endpoint_form(_logical_table(graph, tm, lenses, where))
        subject_map = graph.value(tm, RR.subjectMap)
        subject[tm] = (Term("constant", str(graph.value(tm, RR.subject)), "IRI") if subject_map is None
                       else resource(_term(graph, subject_map, "subject", where), iso[tm]))

    def computed_class(rows_source: str, s: Side, class_term: Term) -> None:
        if class_term.kind == "column":
            pattern = re.compile(".*", re.S)
        else:
            pattern = re.compile("".join(re.escape(text) if kind == "text" else "(.*)"
                                         for kind, text in _split(class_term.value)), re.S)
        for c in ontology.classes:
            if pattern.fullmatch(c):
                side = ("c", class_term)
                types[c].add(Unary(Rows(rows_source, needs=(s, side), equals=((side, c),)), s))

    for tm in sorted(names, key=str):
        where = str(tm).rsplit("#", 1)[-1] or str(tm)
        s: Side = ("c", subject[tm])
        subject_map = graph.value(tm, RR.subjectMap)
        if subject_map is not None:
            for c in graph.objects(subject_map, RR["class"]):
                types[str(c)].add(Unary(Rows(source[tm], needs=(s,)), s))
        for pom in graph.objects(tm, RR.predicateObjectMap):
            predicates = [str(p) for p in graph.objects(pom, RR.predicate)]
            predicates += [str(graph.value(pm, RR.constant)) for pm in graph.objects(pom, RR.predicateMap)]
            objects: list[Binary] = []
            for o in graph.objects(pom, RR.object):
                term = (Term("constant", str(o), "Literal", _literal_datatype(o)) if isinstance(o, Literal)
                        else Term("constant", str(o), "IRI"))
                objects.append(Binary(Rows(source[tm], needs=(s, ("c", term))), s, ("c", term)))
            for om in graph.objects(pom, RR.objectMap):
                parent = graph.value(om, RR.parentTriplesMap)
                if parent is None:
                    term = resource(_term(graph, om, "object", where), iso[tm])
                    objects.append(Binary(Rows(source[tm], needs=(s, ("c", term))), s, ("c", term)))
                    continue
                join = tuple(sorted((str(graph.value(j, RR.child)), str(graph.value(j, RR.parent)))
                                    for j in graph.objects(om, RR.joinCondition)))
                if not join and source[parent] == source[tm]:  # no join condition: the same row of the same table
                    o_side: Side = ("c", subject[parent])
                    objects.append(Binary(Rows(source[tm], needs=(s, o_side)), s, o_side))
                else:
                    o_side = ("p", subject[parent])
                    objects.append(Binary(Rows(source[tm], source[parent], join, needs=(s, o_side)), s, o_side))
            for predicate in predicates:
                for binary in objects:
                    if predicate != str(RDF.type):
                        props[predicate].add(binary)
                    elif binary.o[1].kind == "constant":
                        types[binary.o[1].value].add(Unary(Rows(source[tm], needs=(s,)), s))
                    else:
                        computed_class(source[tm], s, binary.o[1])
    # Statements of the ontology file about individuals are served as they are, no table involved: the classes of
    # an individual and its object and data properties. An annotation (rdfs:label and any property the ontology
    # does not declare as object or data property) is not part of the graph an endpoint serves
    # (Ontop: ontop.queryOntologyAnnotations is off unless set).
    axioms = applied_axioms(ontology)
    served = {p for p, kinds in property_kinds(ontology.graph).items() if kinds & {"object", "data"}}
    for fact in ontology.individuals:
        s = ("c", fact.subject)
        for c in fact.classes:
            types[c].add(Unary(Rows(None), s))
        for predicate, term in fact.properties:
            if predicate in served:
                props[predicate].add(Binary(Rows(None), s, ("c", term)))

    changed = True
    while changed:  # what the ontology adds, to a fixpoint (as schema_build.candidates, with the applied axioms)
        changed = False

        def add(target: set, items: Iterable) -> None:
            nonlocal changed
            before = len(target)
            target.update(items)
            changed = changed or len(target) != before

        for predicate in list(props):
            triples = set(props[predicate])
            links = {b for b in triples if b.o[1].term_type != "Literal"}
            for upper in axioms.super_properties.get(predicate, ()):
                add(props[upper], triples)
            for inverse in axioms.inverses.get(predicate, ()):
                add(props[inverse], {Binary(b.rows, b.o, b.s) for b in links})
            for domain in axioms.domains.get(predicate, ()):
                add(types[domain], {Unary(b.rows, b.s) for b in triples})
            for target in axioms.ranges.get(predicate, ()):
                add(types[target], {Unary(b.rows, b.o) for b in links})
        for c in list(types):
            for upper in axioms.super_classes.get(c, ()):
                add(types[upper], types[c])
    return Generators(dict(types), dict(props))


# -- terms as SQL ---------------------------------------------------------------------------------------------------

_PLACEHOLDER = re.compile(r"(?<!\\)\{([^{}]*)\}")


@cache
def _split(template: str) -> tuple[tuple[str, str], ...]:
    """A template as ``("text", constant)`` and ``("column", name)`` pieces."""
    def plain(text: str) -> str:
        return re.sub(r"\\([{}\\])", r"\1", text)

    out, position = [], 0
    for match in _PLACEHOLDER.finditer(template):
        if match.start() > position:
            out.append(("text", plain(template[position:match.start()])))
        out.append(("column", plain(match.group(1))))
        position = match.end()
    if position < len(template):
        out.append(("text", plain(template[position:])))
    return tuple(out)


@cache
def _head(template: str) -> str:
    """The constant text every value of a template starts with."""
    pieces = _split(template)
    return pieces[0][1] if pieces and pieces[0][0] == "text" else ""


@cache
def _columns(term: Term) -> tuple[str, ...]:
    if term.kind == "column":
        return (term.value,)
    return tuple(name for kind, name in _split(term.value) if kind == "column") if term.kind == "template" else ()


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _text(alias: str, column: str) -> str:
    return f"CAST({alias}.{column} AS text)"


def _iri_safe(expression: str) -> str:
    for character, code in IRI_SAFE:
        expression = f"replace({expression}, {_quote(character)}, {_quote(code)})"
    return expression


def term_sql(alias: str, term: Term) -> str:
    """The IRI (or blank node label) a term map produces, as an SQL text expression."""
    if term.kind == "constant":
        return _quote(term.value)
    if term.kind == "column":
        return _text(alias, term.value)
    if template_shape(term.value) == "{}" and term.term_type == "IRI":
        raise MappingError(f"template {term.value!r}: an IRI template that is one column only is not covered "
                           f"(use rr:column with rr:termType rr:IRI)")
    pieces = [_quote(value) if kind == "text"
              else (_iri_safe(_text(alias, value)) if term.term_type == "IRI" else _text(alias, value))
              for kind, value in _split(term.value)]
    return " || ".join(pieces) if pieces else "''"


@cache
def _splits_uniquely(template: str) -> bool:
    """Whether the column values can be read back from an IRI of this template: between two columns there is a
    character that a value never keeps (it would be percent-encoded)."""
    pieces = _split(template)
    for i, (kind, _) in enumerate(pieces[:-1]):
        if kind != "column":
            continue
        following = pieces[i + 1]
        if following[0] == "column":
            return False
        if i + 2 < len(pieces) and not (set(following[1]) & _ENCODED):
            return False
    return True


@cache
def _mode(a: Term, b: Term) -> str | None:
    """How two term maps are compared: ``None`` they never produce the same resource; ``columns`` they are the
    same template, so their IRIs are equal iff the column values are; ``text`` the IRIs are compared as texts."""
    if (a.term_type == "BlankNode") != (b.term_type == "BlankNode") or "Literal" in (a.term_type, b.term_type):
        return None
    if not compatible(a.node, b.node):
        return None
    if a.kind == b.kind == "constant":
        return "text" if a.value == b.value else None
    if (a.kind == b.kind == "template" and a.term_type == b.term_type == "IRI" and _columns(a)
            and [p for p in _split(a.value) if p[0] == "text"] == [p for p in _split(b.value) if p[0] == "text"]
            and template_shape(a.value) == template_shape(b.value) and _splits_uniquely(a.value)):
        return "columns"
    return "text"


def _from(rows: Rows, prefix: str) -> tuple[str, list[str]]:
    """``FROM`` item and ``WHERE`` conditions of a generator's rows, with aliases ``<prefix>c`` / ``<prefix>p``."""
    if rows.child is None:
        return f"(SELECT 1) AS {prefix}c", []
    item = f"{rows.child} AS {prefix}c"
    if rows.parent is not None:
        on = " AND ".join(f"{prefix}c.{child} = {prefix}p.{parent}" for child, parent in rows.join) or "TRUE"
        item = f"({item} JOIN {rows.parent} AS {prefix}p ON {on})"
    conditions: list[str] = []
    for alias, term in rows.needs:
        conditions += [f"{prefix}{alias}.{column} IS NOT NULL" for column in _columns(term)]
    for (alias, term), constant in rows.equals:
        conditions.append(f"{term_sql(prefix + alias, term)} = {_quote(constant)}")
    return item, list(dict.fromkeys(conditions))


def _covers(unary: Unary, rows: Rows, side: Side) -> bool:
    """Whether ``side`` has the class of ``unary`` on every row of ``rows``: the same logical table and the same
    term map, so nothing has to be looked up."""
    source = rows.child if side[0] == "c" else rows.parent
    return (unary.rows.child is not None and unary.rows.child == source and unary.rows.parent is None
            and not unary.rows.equals and unary.term == ("c", side[1])
            and all(need == unary.term for need in unary.rows.needs))


# -- one witness per question, few statements -------------------------------------------------------------------------
#
# A statement does not ask "is there a row" but returns one: the subject and the object of a triple that makes
# the answer true (a witness). The witnesses of a family are a small graph in which every element of the class
# semantic models occurs once; each can be put to the endpoint as a question with nothing left open
# (bound_question), which an endpoint answers quickly where the open question took it too long.
#
# A class high in a hierarchy can have hundreds of generators, and so can a property with many sub-properties
# (NPD: 619 and 1,199). One statement per combination would be hundreds of thousands per question. Three steps
# keep it at a handful, each of them exact:
# 1. A generator whose resources another generator of the same class produces anyway is left out (prune): the
#    subjects of a property with a domain are, on the same table, a subset of the class the table asserts.
# 2. "The subject is in the class" is one join: with the union of the keys the generators of the class produce
#    (membership). The joins are written in the order row, subject's class, object's class, each on the full key,
#    and the database is told to keep that order: so no two key sets are ever joined with each other, and the
#    first matching row ends the search.
# 3. The triples of a property that come from the same rows with the same subject are asked for as one
#    (grouped): the row has the property if any of the object columns is not NULL.

UNION_CHUNK = 48  # branches of one UNION ALL; more are nested, so that the statement does not get too deep


def _plain(unary: Unary) -> bool:
    """Every row of the logical table with a subject is a resource of the class: nothing else is required."""
    return (unary.rows.child is not None and unary.rows.parent is None and not unary.rows.equals
            and unary.term[0] == "c" and all(need == unary.term for need in unary.rows.needs))


def prune(unaries: Iterable[Unary]) -> list[Unary]:
    """Without the generators that a plain generator of the same class covers (same logical table, same term)."""
    unaries = list(unaries)
    plain = {(u.rows.child, u.term[1]) for u in unaries if _plain(u)}
    kept = [u for u in unaries
            if _plain(u) or ((u.rows.child if u.term[0] == "c" else u.rows.parent), u.term[1]) not in plain]
    return sorted(kept, key=lambda u: (str(u.rows.child), str(u.rows.parent), u.term[1].value, u.term[0],
                                       str(u.rows.join), str(u.rows.needs), str(u.rows.equals)))


def _union(branches: list[str], level: int = 0) -> str:
    if len(branches) <= UNION_CHUNK:
        return " UNION ALL ".join(branches)
    chunks = [branches[i:i + UNION_CHUNK] for i in range(0, len(branches), UNION_CHUNK)]
    return _union([f"SELECT * FROM ({' UNION ALL '.join(chunk)}) AS q{level}_{i}" for i, chunk in enumerate(chunks)],
                  level + 1)


Joined = tuple[str | None, list[str], list[str]]  # a derived table to join, its ON conditions, WHERE conditions
NOTHING_TO_JOIN: Joined = (None, [], [])


def membership(unaries: list[Unary], rows: Rows, side: Side, name: str) -> list[Joined]:
    """The ways a row of ``rows`` (aliases ``bc``/``bp``) can have ``side`` in the class the ``unaries`` produce.

    ``[NOTHING_TO_JOIN]``: every row has (one generator covers the side: same table, same term). Otherwise up to
    two, each a derived table called ``name`` with its join conditions: the keys of the generators with the
    side's own template, joined by the column values; or the IRIs of the other generators, joined by the IRI of
    the side as text. ``[]``: the class and the side never meet."""
    if any(_covers(u, rows, side) for u in unaries):
        return [NOTHING_TO_JOIN]
    alias, term = side
    here = "b" + alias
    by_columns = [u for u in unaries if _mode(u.term[1], term) == "columns"]
    by_text = [u for u in unaries if _mode(u.term[1], term) == "text"]
    out: list[Joined] = []
    if by_columns:
        branches = []
        for u in by_columns:
            item, where = _from(u.rows, "x")
            keys = ", ".join(f"{_text('x' + u.term[0], column)} AS k{i}" for i, column in enumerate(_columns(u.term[1])))
            branches.append(f"SELECT {keys} FROM {item}" + (f" WHERE {' AND '.join(where)}" if where else ""))
        out.append((f"({_union(branches)}) AS {name}",
                    [f"{name}.k{i} = {_text(here, column)}" for i, column in enumerate(_columns(term))], []))
    if by_text:
        def head(t: Term) -> str:
            return t.value if t.kind == "constant" else (_head(t.value) if t.kind == "template" else "")

        branches, heads = [], set()
        for u in by_text:
            item, where = _from(u.rows, "x")
            u_alias, u_term = u.term
            if u_term.kind == "column" and head(term):  # an IRI column can only meet the side if it starts like it
                where = where + [f"substr({_text('x' + u_alias, u_term.value)}, 1, {len(head(term))}) = "
                                 f"{_quote(head(term))}"]
            heads.add(head(u_term))
            branches.append(f"SELECT {term_sql('x' + u_alias, u_term)} AS k0 FROM {item}"
                            + (f" WHERE {' AND '.join(where)}" if where else ""))
        starts = []
        if term.kind == "column" and "" not in heads:  # ... and the same the other way round
            starts = ["(" + " OR ".join(f"substr({_text(here, term.value)}, 1, {len(h)}) = {_quote(h)}"
                                        for h in sorted(heads)) + ")"]
        out.append((f"({_union(branches)}) AS {name}", [f"{name}.k0 = {term_sql(here, term)}"], starts))
    return out


WITNESS_SEPARATOR = " <|> "  # between subject and object of a witness that comes back as one text


def numbered(unaries: list[Unary], side: Side, mode: str, name: str) -> Joined:
    """The generators side by side as one derived table ``name``, each row with the number ``g`` of its generator
    and its key (once per generator), and the conditions that join it to ``side`` of a row (aliases
    ``bc``/``bp``). ``mode``: ``columns`` (the generators have the side's template) or ``text``."""
    alias, term = side
    here = "b" + alias

    def head(t: Term) -> str:
        return t.value if t.kind == "constant" else (_head(t.value) if t.kind == "template" else "")

    branches, heads = [], set()
    for number, u in enumerate(unaries):
        item, where = _from(u.rows, "x")
        u_alias, u_term = u.term
        if mode == "columns":
            keys = ", ".join(f"{_text('x' + u_alias, column)} AS k{i}" for i, column in enumerate(_columns(u_term)))
        else:
            keys = f"{term_sql('x' + u_alias, u_term)} AS k0"
            if u_term.kind == "column" and head(term):
                where = where + [f"substr({_text('x' + u_alias, u_term.value)}, 1, {len(head(term))}) = "
                                 f"{_quote(head(term))}"]
            heads.add(head(u_term))
        branches.append(f"SELECT DISTINCT {number} AS g, {keys} FROM {item}"
                        + (f" WHERE {' AND '.join(where)}" if where else ""))
    if mode == "columns":
        return (f"({_union(branches)}) AS {name}",
                [f"{name}.k{i} = {_text(here, column)}" for i, column in enumerate(_columns(term))], [])
    starts = []
    if term.kind == "column" and "" not in heads:
        starts = ["(" + " OR ".join(f"substr({_text(here, term.value)}, 1, {len(h)}) = {_quote(h)}"
                                    for h in sorted(heads)) + ")"]
    return f"({_union(branches)}) AS {name}", [f"{name}.k0 = {term_sql(here, term)}"], starts


def grouped(binaries: Iterable[Binary]) -> list[tuple[Rows, Side, list[str], list[Binary]]]:
    """Triples from the same rows with the same subject as one: the rows (without what the objects need), the
    subject, the conditions on the objects of which one must hold (empty: none is needed), and the triples."""
    by_base: dict[tuple, list[Binary]] = defaultdict(list)
    for b in binaries:
        by_base[b.rows.child, b.rows.parent, b.rows.join, b.rows.equals, b.s].append(b)
    out = []
    for (child, parent, join, equals, subject), members in by_base.items():
        members = sorted(members, key=lambda b: (b.o[1].value, b.o[0], b.o[1].term_type, b.o[1].datatype))
        alternatives = sorted({" AND ".join(f"b{b.o[0]}.{column} IS NOT NULL" for column in _columns(b.o[1])) or "TRUE"
                               for b in members})
        out.append((Rows(child, parent, join, needs=(subject,), equals=equals), subject,
                    [] if "TRUE" in alternatives else alternatives, members))
    return sorted(out, key=lambda g: (str(g[0].child), str(g[0].parent), str(g[0].join), g[1][1].value, g[1][0]))


def witness_sql(item: str, where: Iterable[str], subject: str, objects: list[str] | None = None,
                joined: Iterable[Joined] = ()) -> str:
    """One row of ``item`` that fulfils the conditions and has a partner in every joined table: its subject, and
    the object of the first of ``objects`` that is not NULL, marked with its position (``2|value``). No row:
    there is none."""
    if not objects:
        obj = "CAST(NULL AS text)"
    elif len(objects) == 1:
        obj = f"'0|' || {objects[0]}"
    else:
        obj = "COALESCE(" + ", ".join(f"'{i}|' || {o}" for i, o in enumerate(objects)) + ")"
    conditions = list(where)
    for table, on, also in joined:
        if table is not None:
            item += f" JOIN {table} ON {' AND '.join(on)}"
        conditions += also
    conditions = list(dict.fromkeys(conditions))
    return (f"SELECT {subject} AS s, {obj} AS o FROM {item}"
            + (f" WHERE {' AND '.join(conditions)}" if conditions else "") + " LIMIT 1")


# -- the questions ----------------------------------------------------------------------------------------------------

_IRI = r"<([^>]+)>"
_QUESTIONS = [(kind, re.compile(pattern)) for kind, pattern in (
    ("class", rf"ASK \{{ \?s a {_IRI} \}}"),
    ("pair", rf"ASK \{{ \?s a {_IRI} ; {_IRI} \?o \}}"),
    ("pair_lang", rf'ASK \{{ \?s a {_IRI} ; {_IRI} \?o FILTER\(LANG\(\?o\) != ""\) \}}'),
    ("pair_datatype", rf"ASK \{{ \?s a {_IRI} ; {_IRI} \?o FILTER\(DATATYPE\(\?o\) = {_IRI}\) \}}"),
    ("pair_link", rf"ASK \{{ \?s a {_IRI} ; {_IRI} \?o FILTER\(!isLiteral\(\?o\)\) \}}"),
    ("target", rf"ASK \{{ \?s a {_IRI} ; {_IRI} \?o \. \?o a {_IRI} \}}"),
    ("prefix", rf'ASK \{{ \?s {_IRI} \?o FILTER\(STRSTARTS\(STR\(\?s\), "(.*)"\)\) \}}'),
    ("any", rf"ASK \{{ \?s {_IRI} \?o \}}"),
    ("datatype_of", rf"SELECT \(DATATYPE\(\?o\) AS \?dt\) \(LANG\(\?o\) AS \?l\) WHERE \{{ \?s a {_IRI} ; {_IRI} \?o "
                    rf"FILTER\(isLiteral\(\?o\)\) \}} LIMIT 1"),
    ("targets", rf"SELECT DISTINCT \?t WHERE \{{ \?s a {_IRI} ; {_IRI} \?o \. \?o a \?t \}} LIMIT 200"),
)]


def parse(question: str) -> tuple[str, tuple[str, ...]]:
    """A question of the builder as ``(kind, arguments)``; a text that is none of them raises."""
    for kind, pattern in _QUESTIONS:
        match = pattern.fullmatch(question)
        if match:
            return kind, match.groups()
    raise ValueError(f"not a question of the builder: {question}")


class Database:
    """Answers the builder's questions from the source database, each "yes" with a witness.

    ``run`` executes one SQL statement and returns its rows; ``column_types`` gives the SQL type name of every
    column of a FROM item. :attr:`witnesses` holds, for every question answered with yes (or with a list), the
    triple that shows it: ``{"s", "s_type", "o", "o_type", "o_datatype"}``; for a list, one per entry."""

    def __init__(self, gens: Generators, run: Callable[[str], list[tuple]],
                 column_types: Callable[[str], dict[str, str]], answers_file: Path | None = None):
        self.gens, self._run_sql, self._column_types = gens, run, column_types
        self.answers_file = answers_file
        self.answers: dict[str, object] = {}
        self.witnesses: dict[str, object] = {}
        self.decided_by: dict[str, str] = {}  # question -> the statement that found the witness
        self.statements: dict[str, tuple | None] = {}  # statement -> (subject, marked object) or None
        self._of: dict[str, tuple[Side, list[Binary]]] = {}  # statement -> its subject and the triples it covers
        self._classes: dict[str, list[Unary]] = {}
        self._members: dict[tuple, list[Joined]] = {}
        self._generators: list[Unary] | None = None  # every generator of any class, each once
        self._reached: dict[str, dict[int, tuple[str, str]]] = {}  # statement -> generator number -> witness
        self._batch = 1  # statements per round trip
        self.seconds = 0.0
        if answers_file is not None and answers_file.exists():
            for line in answers_file.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                self.answers[record["q"]] = record["a"]
                if record.get("w") is not None:
                    self.witnesses[record["q"]] = record["w"]

    # running statements
    def _all(self, statements: Iterable[str], stop_at_first: bool = False) -> str | None:
        """Run the statements that have not been run, cheapest first. While the database answers fast, the time
        goes into the round trips, so several are sent as one; as soon as a round trip takes long, they are sent
        one by one again. With ``stop_at_first``: until one has a witness; that statement is returned."""
        todo = sorted(set(statements), key=lambda sql: (len(sql), sql))
        position = 0
        while position < len(todo):
            if todo[position] in self.statements:
                if stop_at_first and self.statements[todo[position]] is not None:
                    return todo[position]
                position += 1
                continue
            batch = [sql for sql in todo[position:] if sql not in self.statements][:self._batch]
            started = time.monotonic()
            rows = self._run_sql(" UNION ALL ".join(f"SELECT {i} AS i, s, o FROM ({sql}) AS w{i}"
                                                    for i, sql in enumerate(batch)))
            elapsed = time.monotonic() - started
            self.seconds += elapsed
            found = {row[0]: (row[1], row[2]) for row in rows}
            self.statements.update((sql, found.get(i)) for i, sql in enumerate(batch))
            self._batch = min(MAX_BATCH, self._batch * 2) if elapsed < FAST_SECONDS else 1
        return None

    def _first(self, statements: Iterable[str]) -> str | None:
        return self._all(statements, stop_at_first=True)

    def _witness(self, statement: str) -> dict:
        """The witness a statement found, with what kind of term its subject and object are."""
        subject, marked = self.statements[statement]
        side, triples = self._of[statement]
        witness = {"s": subject, "s_type": side[1].term_type}
        if marked is not None:
            position, _, value = marked.partition("|")
            binary = triples[int(position)]
            witness |= {"o": value, "o_type": binary.o[1].term_type}
            if binary.o[1].term_type == "Literal":
                witness["o_datatype"] = self.datatype(binary)
        return witness

    # the statements of a question
    def _class(self, cls: str) -> list[Unary]:
        if cls not in self._classes:
            self._classes[cls] = prune(self.gens.types.get(cls, ()))
        return self._classes[cls]

    def _member(self, cls: str | Unary, rows: Rows, side: Side, name: str) -> list[Joined]:
        key = (cls, rows.child if side[0] == "c" else rows.parent, side, name)
        if key not in self._members:
            self._members[key] = membership(self._class(cls) if isinstance(cls, str) else [cls], rows, side, name)
        return self._members[key]

    def _statement(self, item: str, where: list[str], subject: Side, triples: list[Binary],
                   joined: Iterable[Joined] = ()) -> str:
        sql = witness_sql(item, where, term_sql("b" + subject[0], subject[1]),
                          [term_sql("b" + b.o[0], b.o[1]) for b in triples], joined)
        self._of[sql] = (subject, triples)
        return sql

    def _of_class(self, cls: str) -> list[str]:
        """Statements of which one has a witness iff the class has a resource."""
        out = []
        for unary in self._class(cls):
            item, where = _from(unary.rows, "b")
            out.append(self._statement(item, where, unary.term, []))
        return out

    def _with_property(self, cls: str | None, binaries: Iterable[Binary], prefix: str = "") -> list[str]:
        """Statements of which one has a witness iff a resource of the class (None: any resource; ``prefix``: one
        whose IRI starts with it) has one of the triples."""
        out = []
        for rows, subject, alternatives, members in grouped(binaries):
            item, where = _from(rows, "b")
            if alternatives:
                where = where + ["(" + " OR ".join(f"({a})" for a in alternatives) + ")"]
            if prefix:
                term = subject[1]
                head = term.value if term.kind == "constant" else (_head(term.value) if term.kind == "template" else "")
                if not head.startswith(prefix):
                    if term.kind == "constant" or not prefix.startswith(head):
                        continue  # the subjects of these rows never start with the prefix
                    where = where + [f"substr({term_sql('b' + subject[0], term)}, 1, {len(prefix)}) = {_quote(prefix)}"]
            for in_class in [NOTHING_TO_JOIN] if cls is None else self._member(cls, rows, subject, "u"):
                out.append(self._statement(item, where, subject, members, [in_class]))
        return out

    def _with_link(self, cls: str, binary: Binary, target: str | Unary | None = None) -> list[str]:
        """Statements of which one has a witness iff a resource of the class has this triple (and its object is
        in the class, or is produced by the generator, ``target``)."""
        item, where = _from(binary.rows, "b")
        objects = [NOTHING_TO_JOIN] if target is None else self._member(target, binary.rows, binary.o, "t")
        return [self._statement(item, where, binary.s, [binary], [in_class, in_target])
                for in_class in self._member(cls, binary.rows, binary.s, "u") for in_target in objects]

    def _object_classes(self, cls: str, binary: Binary) -> dict[Unary, dict]:
        """The generators (of any class) that produce an object of this triple for a resource of the class, each
        with a witness. One statement per way of comparing, with all generators side by side."""
        if self._generators is None:
            self._generators = list(dict.fromkeys(u for c in sorted(self.gens.types) for u in self._class(c)))
        present = next((sql for sql in self._with_link(cls, binary) if self.statements.get(sql)), None)
        if present is None:
            return {}
        out: dict[Unary, dict] = {}
        by_mode: dict[str, list[Unary]] = {"columns": [], "text": []}
        for unary in self._generators:
            if _covers(unary, binary.rows, binary.o):  # same table, same term: every object of the link
                out[unary] = self._witness(present)
            elif _mode(unary.term[1], binary.o[1]):
                by_mode[_mode(unary.term[1], binary.o[1])].append(unary)
        item, where = _from(binary.rows, "b")
        subject = term_sql("b" + binary.s[0], binary.s[1])
        marked = "'0|' || " + term_sql("b" + binary.o[0], binary.o[1])
        for mode, unaries in by_mode.items():
            for in_class in self._member(cls, binary.rows, binary.s, "u") if unaries else ():
                tables, conditions = item, list(where)
                for table, on, also in (in_class, numbered(unaries, binary.o, mode, "t")):
                    if table is not None:
                        tables += f" JOIN {table} ON {' AND '.join(on)}"
                    conditions += also
                sql = (f"SELECT t.g AS g, MIN({subject} || {_quote(WITNESS_SEPARATOR)} || {marked}) AS w "
                       f"FROM {tables}" + (f" WHERE {' AND '.join(dict.fromkeys(conditions))}" if conditions else "")
                       + " GROUP BY t.g")
                if sql not in self._reached:
                    started = time.monotonic()
                    self._reached[sql] = {int(g): tuple(w.split(WITNESS_SEPARATOR, 1)) for g, w in self._run_sql(sql)}
                    self.seconds += time.monotonic() - started
                for number, (s, o) in self._reached[sql].items():
                    out.setdefault(unaries[number], {"s": s, "s_type": binary.s[1].term_type,
                                                     "o": o.partition("|")[2], "o_type": binary.o[1].term_type})
        return out

    def datatype(self, binary: Binary) -> str:
        """The datatype of the literal a generator produces."""
        alias, term = binary.o
        if term.datatype:
            return term.datatype
        if term.kind != "column":  # a template or a constant without a datatype is a plain string
            return str(XSD.string)
        source = binary.rows.child if alias == "c" else binary.rows.parent
        types = self._column_types(source)
        name = term.value[1:-1] if term.value.startswith('"') else term.value.lower()
        if name not in types:
            raise MappingError(f"column {term.value} is not in {source[:80]}")
        if types[name] not in NATURAL_DATATYPE:
            raise MappingError(f"column {term.value}: no confirmed datatype for the SQL type {types[name]}")
        return str(NATURAL_DATATYPE[types[name]])

    def answer(self, question: str) -> object:
        """``True``/``False`` for an ASK, a list of rows for a SELECT; computed once and kept, with its witness."""
        if question in self.answers:
            return self.answers[question]
        kind, args = parse(question)
        decided: str | None = None
        answer: object
        witness: object = None
        triples = self.gens.props.get(args[1], ()) if len(args) > 1 else ()
        links = [b for b in triples if b.o[1].term_type != "Literal"]
        if kind == "class":
            decided = self._first(self._of_class(args[0]))
        elif kind in ("pair", "pair_lang", "pair_datatype", "pair_link"):
            keep = {"pair": lambda b: True,
                    "pair_link": lambda b: b.o[1].term_type != "Literal",
                    "pair_lang": lambda b: b.o[1].term_type == "Literal" and b.o[1].datatype == LANG_STRING,
                    "pair_datatype": lambda b: b.o[1].term_type == "Literal" and self.datatype(b) == args[-1]}[kind]
            decided = self._first(self._with_property(args[0], [b for b in triples if keep(b)]))
        elif kind == "target":
            decided = self._first(sql for b in links for sql in self._with_link(args[0], b, args[2]))
        elif kind in ("any", "prefix"):
            decided = self._first(self._with_property(None, self.gens.props.get(args[0], ()),
                                                      args[1] if kind == "prefix" else ""))
        elif kind == "targets":
            # The links a resource of the class has at all; then, for each of them, the generators (of any
            # class) that produce one of its objects. A class is a target iff one of its generators does.
            self._all(sql for b in links for sql in self._with_link(args[0], b))
            reached: dict[Unary, dict] = {}
            for b in links:
                for unary, shown in self._object_classes(args[0], b).items():
                    reached.setdefault(unary, shown)
            found = {cls: next(reached[u] for u in self._class(cls) if u in reached)
                     for cls in sorted(self.gens.types) if any(u in reached for u in self._class(cls))}
            answer = [{"t": cls} for cls in found]
            witness = found
        else:  # datatype_of: the datatypes of the literals a C has for p
            by_datatype: dict[str, list[Binary]] = defaultdict(list)
            for b in triples:
                if b.o[1].term_type == "Literal":
                    by_datatype[self.datatype(b)].append(b)
            found = {datatype: self._first(self._with_property(args[0], literals))
                     for datatype, literals in sorted(by_datatype.items())}
            answer = [{"dt": datatype, "l": "x" if datatype == LANG_STRING else ""}
                      for datatype, sql in found.items() if sql]
            witness = {datatype: self._witness(sql) for datatype, sql in found.items() if sql}
        if kind not in ("targets", "datatype_of"):
            answer = decided is not None
            witness = self._witness(decided) if decided else None
        self.answers[question] = answer
        if witness:
            self.witnesses[question] = witness
        if decided:
            self.decided_by[question] = decided
        if self.answers_file is not None:
            record = {"q": question, "a": answer} | ({"w": witness} if witness else {})
            if decided and len(decided) <= 4000:  # the statement that found the witness, unless it is very long
                record["sql"] = decided
            with open(self.answers_file, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return answer


def agrees(question: str, endpoint: object, database: object, known_classes: set[str]) -> bool:
    """Whether the database's answer is the endpoint's. A SELECT of the endpoint is one sample (``LIMIT``): its
    datatype must be among the database's, its classes must be the database's (as far as the mapping and the
    ontology know the class)."""
    kind, _ = parse(question)
    if kind == "datatype_of":
        if not endpoint:
            return not database
        row = endpoint[0]  # type: ignore[index]
        shown = LANG_STRING if row.get("l") else row.get("dt") or str(XSD.string)
        return shown in {r["dt"] for r in database}  # type: ignore[union-attr]
    if kind == "targets":
        theirs = {r["t"] for r in endpoint if "t" in r} & known_classes  # type: ignore[union-attr]
        ours = {r["t"] for r in database}  # type: ignore[union-attr]
        return theirs == ours or (len(endpoint) >= 200 and theirs <= ours)  # type: ignore[arg-type]
    return endpoint == database


def check(database: Database, endpoint_answers: Path, progress: Callable[[int, int], None] | None = None) -> dict:
    """Compare every answer an endpoint gave (its file of answers) with the database's answer to the same
    question. Returns the counts and every disagreement."""
    asked: dict[str, object] = {}
    for line in endpoint_answers.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        asked[record["q"]] = record["a"]
    answered = {q: a for q, a in asked.items() if a is not None}
    known = set(database.gens.types)
    report = {"questions": len(asked), "answered_by_endpoint": len(answered), "agree": 0, "disagree": [],
              "by_kind": defaultdict(lambda: [0, 0]), "classes_only_the_endpoint_names": set()}
    for number, (question, theirs) in enumerate(sorted(answered.items())):
        if progress:
            progress(number, len(answered))
        ours = database.answer(question)
        kind = parse(question)[0]
        if kind == "targets":
            report["classes_only_the_endpoint_names"] |= {r["t"] for r in theirs if "t" in r} - known
        if agrees(question, theirs, ours, known):
            report["agree"] += 1
            report["by_kind"][kind][0] += 1
        else:
            report["by_kind"][kind][1] += 1
            report["disagree"].append({"question": question, "endpoint": theirs, "database": ours,
                                       "sql": database.decided_by.get(question)})
    report["by_kind"] = {k: {"agree": v[0], "disagree": v[1]} for k, v in sorted(report["by_kind"].items())}
    report["classes_only_the_endpoint_names"] = sorted(report["classes_only_the_endpoint_names"])
    report["database_seconds"] = round(database.seconds, 1)
    report["statements"] = len(database.statements)
    return report


# -- the witnesses: as a graph, and as questions to the endpoint ------------------------------------------------------

_NOT_IN_AN_IRI = re.compile(r'[<>"{}|^`\\\s]')


def facts(question: str, witness: object) -> list[dict]:
    """What a question's witnesses show, one entry per statement of the class semantic models: the class, the
    property, the class of the object or the datatype it is about (as far as the question names them), and the
    witness itself (``s``, ``s_type``, ``o``, ``o_type``, ``o_datatype``)."""
    kind, args = parse(question)
    if kind == "class":
        return [{"class": args[0]} | witness]  # type: ignore[operator]
    if kind in ("any", "prefix"):
        return [{"property": args[0]} | witness]  # type: ignore[operator]
    about = {"class": args[0], "property": args[1]}
    if kind == "targets":
        return [about | {"target": cls} | w for cls, w in witness.items()]  # type: ignore[union-attr]
    if kind == "datatype_of":
        return [about | {"datatype": datatype} | w for datatype, w in witness.items()]  # type: ignore[union-attr]
    if kind == "target":
        about["target"] = args[2]
    elif kind == "pair_lang":
        about["datatype"] = LANG_STRING
    elif kind == "pair_datatype":
        about["datatype"] = args[2]
    return [about | witness]  # type: ignore[operator]


def bound_question(fact: dict) -> str:
    """The statement a witness shows, as a question with nothing left open: the subject and (if it is a
    resource) the object are the witness's. A blank node, a literal, or an IRI that cannot be written in a query
    stays a variable."""
    def named(value: str | None, term_type: str | None, variable: str) -> str:
        return f"<{value}>" if term_type == "IRI" and value and not _NOT_IN_AN_IRI.search(value) else variable

    s = named(fact["s"], fact["s_type"], "?s")
    o = named(fact.get("o"), fact.get("o_type"), "?o")
    parts = ([f"{s} a <{fact['class']}>"] if "class" in fact else [])
    if "property" in fact:
        parts.append(f"{s} <{fact['property']}> {o}")
    if "target" in fact:
        parts.append(f"{o} a <{fact['target']}>")
    condition = ""
    if "datatype" in fact and o == "?o":
        condition = (' FILTER(LANG(?o) != "")' if fact["datatype"] == LANG_STRING
                     else f" FILTER(DATATYPE(?o) = <{fact['datatype']}>)")
    return f"ASK {{ {' . '.join(parts)}{condition} }}"


def witness_graph(witnesses: dict[str, object]) -> Graph:
    """The witnesses as a graph: a few triples per statement of the class semantic models, each produced by the
    mapping from a row of the source database."""
    def node(value: str, term_type: str):
        return BNode(value) if term_type == "BlankNode" else URIRef(value)

    graph = Graph()
    for question, witness in witnesses.items():
        for fact in facts(question, witness):
            s = node(fact["s"], fact["s_type"])
            if "class" in fact:
                graph.add((s, RDF.type, URIRef(fact["class"])))
            if "property" not in fact or fact.get("o") is None:
                continue
            if fact["o_type"] == "Literal":
                datatype = fact.get("o_datatype") or str(XSD.string)
                # the language of a tagged literal is not part of what is asked for: "und" (undetermined)
                o = Literal(fact["o"], lang="und") if datatype == LANG_STRING else Literal(fact["o"], datatype=URIRef(datatype))
            else:
                o = node(fact["o"], fact["o_type"])
                if "target" in fact:
                    graph.add((o, RDF.type, URIRef(fact["target"])))
            graph.add((s, URIRef(fact["property"]), o))
    return graph


_ESCAPED_IN_N_TRIPLES = re.compile(r'[\x00-\x20<>"{}|^`\\]')


def n_triples(graph: Graph) -> list[str]:
    """The graph as sorted N-Triples lines. A character that may not stand in an IRI as it is (source data hold web
    addresses with "|" in them) is written as its escape, which N-Triples provides for this; the IRI stays the
    one the mapping produced."""
    def term(node) -> str:
        if isinstance(node, URIRef):
            return "<" + _ESCAPED_IN_N_TRIPLES.sub(lambda m: f"\\u{ord(m.group()):04X}", str(node)) + ">"
        return _quoteLiteral(node) if isinstance(node, Literal) else node.n3()

    return sorted(f"{term(s)} {term(p)} {term(o)} ." for s, p, o in graph)


def verify(witnesses: dict[str, object], ask: Callable[[str], bool | None],
           progress: Callable[[int, int], None] | None = None) -> dict:
    """Put every witness to the endpoint. ``ask`` answers an ASK query with True, False or None (no answer).
    Returns how many statements the endpoint confirmed, and every one it refuted or did not answer."""
    questions: dict[str, dict] = {}
    for question, witness in sorted(witnesses.items()):
        for fact in facts(question, witness):
            questions.setdefault(bound_question(fact), fact)
    report = {"statements": len(questions), "confirmed": 0, "refuted": [], "unanswered": []}
    for number, (bound, fact) in enumerate(questions.items()):
        if progress:
            progress(number, len(questions))
        answer = ask(bound)
        if answer is True:
            report["confirmed"] += 1
        else:
            report["refuted" if answer is False else "unanswered"].append({"question": bound, "witness": fact})
    return report
