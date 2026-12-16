"""The builder's questions answered from the source database: on a small database every answer must be the one
an independent row-by-row materialisation of the mapping gives (R2RML semantics plus the ontology's rules)."""

from __future__ import annotations

import sqlite3

import pytest
from rdflib import BNode, Graph, URIRef
from rdflib import Literal as RdfLiteral
from rdflib.namespace import OWL, RDF, RDFS, XSD

from riddle_baseline.schema_build import RR, Endpoint, MappingError, Ontology, candidates, confirm, parse_r2rml
from riddle_baseline.schema_sql import (
    IRI_SAFE,
    Database,
    _split,
    agrees,
    bound_question,
    check,
    facts,
    generators,
    n_triples,
    parse,
    read_lenses,
    term_sql,
    verify,
    witness_graph,
)

EX = "http://example.org/"

TABLES = """
CREATE TABLE well (id INTEGER, name TEXT, depth REAL, field_id INTEGER, remark TEXT, status_iri TEXT,
                   site_iri TEXT, near_iri TEXT);
INSERT INTO well VALUES (1, 'A', 100.5, 10, NULL, 'http://example.org/code/ON',
                         'http://example.org/site/x%2Fy', NULL);
INSERT INTO well VALUES (2, 'B', NULL, NULL, 'shut in', 'http://elsewhere.org/z', NULL,
                         'http://example.org/site/q/r');
CREATE TABLE well_operator (id INTEGER, company INTEGER);
INSERT INTO well_operator VALUES (1, 7);
INSERT INTO well_operator VALUES (3, 8);
INSERT INTO well_operator VALUES (2, NULL);
CREATE TABLE company (id INTEGER, first TEXT, last TEXT, kind TEXT);
INSERT INTO company VALUES (7, 'Acme', 'Ltd', 'oil');
INSERT INTO company VALUES (8, 'Beta', 'Inc', 'gas');
INSERT INTO company VALUES (9, 'Zed', NULL, 'idle');
CREATE TABLE field (field_iri TEXT, area REAL);
INSERT INTO field VALUES ('http://example.org/field/10', 5.5);
INSERT INTO field VALUES ('http://example.org/field/99', NULL);
CREATE TABLE status (code TEXT);
INSERT INTO status VALUES ('ON');
INSERT INTO status VALUES ('OFF');
CREATE TABLE site (code TEXT, kind TEXT);
INSERT INTO site VALUES ('x/y', 'Pad');
INSERT INTO site VALUES ('q/r', 'Yard');
CREATE TABLE alias (code TEXT, size INTEGER);
INSERT INTO alias VALUES ('W-1', 4);
INSERT INTO alias VALUES ('V-2', 5);
"""
COLUMN_TYPES = {"remark": "text", "size": "int4", "name": "text", "area": "float8"}

MAPPING = """
@prefix rr: <http://www.w3.org/ns/r2rml#> .
@prefix ex: <http://example.org/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<#Well> rr:logicalTable [ rr:tableName "well" ] ;
    rr:subjectMap [ rr:template "http://example.org/well/{id}" ; rr:class ex:Well ] ;
    rr:predicateObjectMap [ rr:predicate ex:depth ; rr:objectMap [ rr:column "depth" ; rr:datatype xsd:double ] ] ;
    rr:predicateObjectMap [ rr:predicate rdfs:label ; rr:objectMap [ rr:column "name" ; rr:language "en" ] ] ;
    rr:predicateObjectMap [ rr:predicate rdfs:label ; rr:objectMap [ rr:column "remark" ; rr:datatype xsd:string ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:remark ; rr:objectMap [ rr:column "remark" ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:inField ;
                            rr:objectMap [ rr:template "http://example.org/field/{field_id}" ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:status ; rr:objectMap [ rr:column "status_iri" ; rr:termType rr:IRI ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:atSite ; rr:objectMap [ rr:column "site_iri" ; rr:termType rr:IRI ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:nearSite ; rr:objectMap [ rr:column "near_iri" ; rr:termType rr:IRI ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:source ; rr:object "register" ] .

# no class of its own; a referencing object map with a join
<#WellOperator> rr:logicalTable [ rr:sqlQuery "SELECT id, company FROM well_operator -- every row" ] ;
    rr:subjectMap [ rr:template "http://example.org/well/{id}" ] ;
    rr:predicateObjectMap [ rr:predicate ex:operator ; rr:objectMap [ rr:parentTriplesMap <#Company> ;
                            rr:joinCondition [ rr:child "company" ; rr:parent "id" ] ] ] .

<#Company> rr:logicalTable [ rr:tableName "company" ] ;
    rr:subjectMap [ rr:template "http://example.org/company/{id}" ] ;
    rr:predicateObjectMap [ rr:predicate rdf:type ; rr:object ex:Company ] ;
    rr:predicateObjectMap [ rr:predicateMap [ rr:constant ex:name ] ;
                            rr:objectMap [ rr:template "{first} {last}" ; rr:termType rr:Literal ] ] .

# classes computed from the data, and a subclass that is a filter on the same table
<#CompanyKind> rr:logicalTable [ rr:tableName "company" ] ;
    rr:subjectMap [ rr:template "http://example.org/company/{id}" ] ;
    rr:predicateObjectMap [ rr:predicate rdf:type ;
                            rr:objectMap [ rr:template "http://example.org/kind/{kind}" ; rr:termType rr:IRI ] ] .
<#IdleCompany> rr:logicalTable [ rr:sqlQuery "SELECT id FROM company WHERE kind = 'idle'" ] ;
    rr:subjectMap [ rr:template "http://example.org/company/{id}" ; rr:class ex:IdleCompany ] .

<#Field> rr:logicalTable [ rr:tableName "field" ] ;
    rr:subjectMap [ rr:column "field_iri" ; rr:class ex:Field ] ;
    rr:predicateObjectMap [ rr:predicate ex:area ; rr:objectMap [ rr:column "area" ; rr:datatype xsd:decimal ] ] .

# a code list without any class
<#StatusCode> rr:logicalTable [ rr:tableName "status" ] ;
    rr:subjectMap [ rr:template "http://example.org/code/{code}" ] ;
    rr:predicateObjectMap [ rr:predicate ex:notation ; rr:objectMap [ rr:column "code" ; rr:datatype xsd:string ] ] .

# a value that is percent-encoded inside the IRI
<#Site> rr:logicalTable [ rr:tableName "site" ] ;
    rr:subjectMap [ rr:template "http://example.org/site/{code}" ; rr:class ex:Site ] ;
    rr:predicateObjectMap [ rr:predicate ex:siteKind ; rr:objectMap [ rr:column "kind" ; rr:datatype xsd:string ] ] .

# two templates of different shape that can give the same IRI
<#Alias> rr:logicalTable [ rr:tableName "alias" ] ;
    rr:subjectMap [ rr:template "http://example.org/thing/{code}" ; rr:class ex:Alias ] .
<#Thing> rr:logicalTable [ rr:tableName "well" ] ;
    rr:subjectMap [ rr:template "http://example.org/thing/W-{id}" ] ;
    rr:predicateObjectMap [ rr:predicate ex:size ; rr:objectMap [ rr:column "id" ; rr:datatype xsd:integer ] ] .
"""

ONTOLOGY = """
@prefix ex: <http://example.org/> .
@prefix kind: <http://example.org/kind/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:Well rdfs:subClassOf ex:Facility .
ex:IdleCompany rdfs:subClassOf ex:Company .
kind:oil a owl:Class ; rdfs:subClassOf ex:Company . kind:gas a owl:Class . kind:coal a owl:Class .
ex:operator rdfs:subPropertyOf ex:responsibleParty ; owl:inverseOf ex:operates ; rdfs:range ex:Organisation ;
    rdfs:domain ex:OperatedThing .
ex:code a owl:DatatypeProperty . ex:borders a owl:ObjectProperty .
# what an endpoint does with properties the ontology does not declare
ex:depth a owl:DatatypeProperty ; rdfs:subPropertyOf ex:measure .
ex:area a owl:DatatypeProperty ; owl:equivalentProperty ex:surface ; rdfs:subPropertyOf ex:note .
ex:note a owl:AnnotationProperty .
ex:siteKind rdfs:domain ex:Described .
ex:atSite rdfs:range ex:Place ; rdfs:domain ex:Located .
# "every site hosts some well" puts ex:Site below the domain of ex:hosts; "every alias has some well" puts
# ex:Alias below the range of ex:inField, the inverse of ex:hasWell
ex:hosts a owl:ObjectProperty ; rdfs:domain ex:Host .
ex:Site rdfs:subClassOf [ a owl:Restriction ; owl:onProperty ex:hosts ; owl:someValuesFrom ex:Well ] .
ex:inField a owl:ObjectProperty ; owl:inverseOf ex:hasWell ; rdfs:range ex:Reservoir .
ex:Alias owl:equivalentClass [ owl:intersectionOf ( ex:Named
    [ a owl:Restriction ; owl:onProperty ex:hasWell ; owl:someValuesFrom ex:Well ] ) ] .
ex:operator rdfs:subPropertyOf owl:topObjectProperty .
ex:note rdfs:range ex:Remarked .
ex:Norway a ex:Country ; ex:code "NO" ; ex:borders ex:Sweden ; rdfs:label "Norway" ; ex:motto "Alt for Norge" .
ex:Sweden a ex:Country .
"""


def iri_safe(value: object) -> str:
    text = str(value)
    for character, code in IRI_SAFE:
        text = text.replace(character, code)
    return text


def materialise(connection: sqlite3.Connection, mapping: Graph, ontology: Graph) -> Graph:
    """The graph the mapping defines, row by row, with what the ontology's rules add. Written independently of
    riddle_baseline.schema_sql: it produces triples and never writes a join."""
    connection.row_factory = sqlite3.Row
    out = Graph()

    def rows(tm) -> list[dict]:
        table = mapping.value(tm, RR.logicalTable)
        name, query = mapping.value(table, RR.tableName), mapping.value(table, RR.sqlQuery)
        return [dict(r) for r in connection.execute(f"SELECT * FROM {name}" if name else str(query))]

    def term(node, row: dict, position: str):
        constant, column, template = (mapping.value(node, p) for p in (RR.constant, RR.column, RR.template))
        kind = mapping.value(node, RR.termType)
        datatype, language = mapping.value(node, RR.datatype), mapping.value(node, RR.language)
        literal = kind == RR.Literal or (kind is None and position == "object" and (
            column is not None or datatype is not None or language is not None))
        if constant is not None:
            return constant
        if column is not None:
            value = row[str(column)]
            if value is None:
                return None
            if not literal:
                return BNode(str(value)) if kind == RR.BlankNode else URIRef(str(value))
            if language is not None:
                return RdfLiteral(str(value), lang=str(language))
            natural = {int: XSD.integer, float: XSD.double, str: XSD.string}[type(value)]
            return RdfLiteral(str(value), datatype=datatype or natural)
        text = ""
        for piece, value in _split(str(template)):
            if piece == "text":
                text += value
            elif row[value] is None:
                return None
            else:
                text += str(row[value]) if literal else iri_safe(row[value])
        return RdfLiteral(text, datatype=datatype or XSD.string) if literal else URIRef(text)

    maps = set(mapping.subjects(RR.logicalTable))
    for tm in maps:
        subject_map = mapping.value(tm, RR.subjectMap)
        for row in rows(tm):
            s = term(subject_map, row, "subject")
            if s is None:
                continue
            for c in mapping.objects(subject_map, RR["class"]):
                out.add((s, RDF.type, c))
            for pom in mapping.objects(tm, RR.predicateObjectMap):
                predicates = list(mapping.objects(pom, RR.predicate))
                predicates += [mapping.value(pm, RR.constant) for pm in mapping.objects(pom, RR.predicateMap)]
                objects = list(mapping.objects(pom, RR.object))
                for om in mapping.objects(pom, RR.objectMap):
                    parent = mapping.value(om, RR.parentTriplesMap)
                    if parent is None:
                        objects.append(term(om, row, "object"))
                        continue
                    conditions = [(str(mapping.value(j, RR.child)), str(mapping.value(j, RR.parent)))
                                  for j in mapping.objects(om, RR.joinCondition)]
                    for other in rows(parent):
                        if all(row[a] is not None and row[a] == other[b] for a, b in conditions):
                            objects.append(term(mapping.value(parent, RR.subjectMap), other, "subject"))
                for p in predicates:
                    for o in objects:
                        if o is not None:
                            out.add((s, p, o))
    # The axioms about properties that an endpoint applies, written out for this ontology by hand (the rule is
    # in riddle_baseline.schema_sql.property_kinds): ex:measure takes the kind of its sub-property ex:depth; the equivalence
    # with the undeclared ex:surface, the annotation super-property ex:note and the domain of the undeclared
    # ex:siteKind have no effect.
    served = set(ontology.subjects(RDF.type, OWL.ObjectProperty)) | set(ontology.subjects(RDF.type, OWL.DatatypeProperty))
    served.add(URIRef(EX + "measure"))  # ex:atSite needs no entry: its range (a class) makes it an object property
    ignored = {(URIRef(EX + "area"), RDFS.subPropertyOf), (URIRef(EX + "siteKind"), RDFS.domain),
               (URIRef(EX + "note"), RDFS.range)}
    # what the class axioms with "has some p" and with an intersection add, by hand
    below = {URIRef(EX + "Site"): [URIRef(EX + "Host")],
             URIRef(EX + "Alias"): [URIRef(EX + "Named"), URIRef(EX + "Reservoir")]}
    for s, p, o in ontology:  # the statements about individuals: classes, object and data properties; no annotations
        if p != RDF.type and p not in served:
            continue
        individual = (s, RDF.type, None) in ontology and not any(
            (s, RDF.type, k) in ontology for k in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty))
        if individual and p not in (RDFS.subClassOf, RDFS.subPropertyOf, OWL.inverseOf, RDFS.domain, RDFS.range):
            out.add((s, p, o))
    changed = True
    while changed:  # the rules of the ontology, to a fixpoint
        before = len(out)
        for s, p, o in list(out):
            for upper in ontology.objects(p, RDFS.subPropertyOf):
                if (p, RDFS.subPropertyOf) not in ignored and upper != OWL.topObjectProperty:
                    out.add((s, upper, o))
            for domain in ontology.objects(p, RDFS.domain):
                if (p, RDFS.domain) not in ignored:
                    out.add((s, RDF.type, domain))
            if not isinstance(o, RdfLiteral) and p != RDF.type:
                for inverse in set(ontology.objects(p, OWL.inverseOf)) | set(ontology.subjects(OWL.inverseOf, p)):
                    out.add((o, inverse, s))
                for target in ontology.objects(p, RDFS.range):
                    if (p, RDFS.range) not in ignored:
                        out.add((o, RDF.type, target))
            if p == RDF.type:
                for upper in list(ontology.objects(o, RDFS.subClassOf)) + below.get(o, []):
                    if isinstance(upper, URIRef):
                        out.add((s, RDF.type, upper))
        changed = len(out) != before
    return out


class Oracle(Endpoint):
    """Answers a question by evaluating its SPARQL text on the materialised graph, and keeps what was asked."""

    def __init__(self, graph: Graph):
        super().__init__(None, None)
        self.graph, self.asked = graph, {}

    def _run(self, query: str):
        result = self.graph.query(query)
        if query.startswith("ASK"):
            answer: object = bool(result.askAnswer)
        else:
            answer = [{str(var): str(row[var]) for var in result.vars if row[var] is not None} for row in result]
        self.asked[query] = answer
        return answer


@pytest.fixture()
def world(tmp_path):
    connection = sqlite3.connect(":memory:")
    connection.executescript(TABLES)
    path = tmp_path / "tiny.r2rml.ttl"
    path.write_text(MAPPING, encoding="utf-8")
    maps, mapping = parse_r2rml([path])
    ontology_graph = Graph().parse(data=ONTOLOGY, format="turtle")
    ontology = Ontology.from_graph(ontology_graph)
    database = Database(generators(mapping, ontology), lambda sql: connection.execute(sql).fetchall(),
                        lambda source: COLUMN_TYPES, tmp_path / "database_answers.jsonl")
    return maps, ontology, database, materialise(connection, mapping, ontology_graph)


def ask(pattern: str) -> str:
    return f"ASK {{ {pattern} }}"


def test_every_question_of_a_build_gets_the_answer_of_the_materialised_graph(world):
    maps, ontology, database, graph = world
    oracle = Oracle(graph)
    confirm(candidates(maps, ontology), ontology, oracle)
    kinds = {parse(q)[0] for q in oracle.asked}
    assert kinds >= {"class", "pair", "pair_lang", "pair_datatype", "target", "targets", "prefix", "datatype_of"}
    known = set(database.gens.types)
    wrong = [(q, a, database.answer(q)) for q, a in oracle.asked.items() if not agrees(q, a, database.answer(q), known)]
    assert not wrong, wrong[:5]
    assert len(oracle.asked) > 100 and sum(a is True for a in oracle.asked.values()) > 30
    assert sum(a is False for a in oracle.asked.values()) > 30  # both answers occur: the agreement says something


@pytest.mark.parametrize("pattern, expected", [
    ("?s a <{ex}Well> ; <{ex}operator> ?o", True),  # the class and the property come from different triples maps
    ("?s a <{ex}Facility> ; <{ex}responsibleParty> ?o", True),  # superclass, super-property
    ("?s a <{ex}Company> ; <{ex}operates> ?o", True),  # inverse of a referencing object map
    ("?s a <{ex}IdleCompany> ; <{ex}operates> ?o", False),  # company 9 operates nothing
    ("?s a <{ex}kind/gas> ; <{ex}operates> ?o", True),  # a class computed from the data
    ("?s a <{ex}kind/coal>", False),
    ("?s a <{ex}OperatedThing>", True),  # domain: well/3 has an operator and is no ex:Well
    ("?s a <{ex}Well> ; <{ex}operator> ?o . ?o a <{ex}Organisation>", True),  # range
    ("?s a <{ex}Well> ; <{ex}operator> ?o . ?o a <{ex}IdleCompany>", False),
    ("?s a <{ex}Well> ; <{ex}inField> ?o . ?o a <{ex}Field>", True),  # template against an IRI taken from a column
    ("?s a <{ex}Well> ; <{ex}atSite> ?o . ?o a <{ex}Site>", True),  # .../site/x%2Fy: the value is percent-encoded
    ("?s a <{ex}Well> ; <{ex}nearSite> ?o . ?o a <{ex}Site>", False),  # .../site/q/r is not the IRI of site q/r
    ("?s a <{ex}Alias> ; <{ex}size> ?o", True),  # thing/{{code}} with W-1 and thing/W-{{id}} with 1
    ("?s a <{ex}Well> ; <{ex}remark> ?o FILTER(DATATYPE(?o) = <http://www.w3.org/2001/XMLSchema#string>)", True),
    ("?s a <{ex}Well> ; <{ex}depth> ?o FILTER(DATATYPE(?o) = <http://www.w3.org/2001/XMLSchema#integer>)", False),
    ("?s a <{ex}Country> ; <{ex}borders> ?o . ?o a <{ex}Country>", True),  # statements of the ontology
    ("?s a <{ex}Country> ; <{ex}code> ?o", True),
    ("?s a <{ex}Country> ; <http://www.w3.org/2000/01/rdf-schema#label> ?o", False),  # an annotation is not served
    ("?s a <{ex}Country> ; <{ex}motto> ?o", False),  # nor is a property the ontology does not declare
    ("?s a <{ex}Well> ; <{ex}measure> ?o", True),  # an undeclared super-property of a data property
    ("?s <{ex}surface> ?o", False),  # equivalent to a declared property, but itself undeclared: no effect
    ("?s <{ex}note> ?o", False),  # a data property below an annotation property
    ("?s a <{ex}Described>", False),  # the domain of a property the ontology does not declare
    ("?s a <{ex}Place>", True),  # ... but a range makes it an object property, declared class or not
    ("?s a <{ex}Located>", True),  # ... and then its domain counts as well
    ("?s a <{ex}Remarked>", False),  # the range of an annotation property has no effect
    ("?s a <{ex}Host> ; <{ex}siteKind> ?o", True),  # every site has some ex:hosts, whose domain is ex:Host
    ("?s a <{ex}Reservoir> ; <{ex}size> ?o", True),  # ... and through the inverse of a property with a range
    ("?s a <{ex}Named> ; <{ex}size> ?o", True),  # a member of an intersection
    ("?s <http://www.w3.org/2002/07/owl#topObjectProperty> ?o", False),  # the top property has no triples
    ('?s <{ex}notation> ?o FILTER(STRSTARTS(STR(?s), "http://example.org/code/"))', True),
    ('?s <{ex}notation> ?o FILTER(STRSTARTS(STR(?s), "http://example.org/code/OFF"))', True),  # into the value
    ('?s <{ex}notation> ?o FILTER(STRSTARTS(STR(?s), "http://example.org/code/X"))', False),
])
def test_single_questions(world, pattern, expected):
    _, _, database, graph = world
    question = ask(pattern.format(ex=EX))
    assert bool(graph.query(question).askAnswer) is expected  # the expectation itself is what the graph says
    assert database.answer(question) is expected


def test_targets_and_datatypes_are_listed_in_full(world):
    _, _, database, _ = world
    targets = database.answer(f"SELECT DISTINCT ?t WHERE {{ ?s a <{EX}Well> ; <{EX}operator> ?o . ?o a ?t }} LIMIT 200")
    assert {r["t"] for r in targets} == {EX + "Company", EX + "Organisation", EX + "kind/oil"}
    assert database.answer(f"SELECT DISTINCT ?t WHERE {{ ?s a <{EX}Well> ; <{EX}status> ?o . ?o a ?t }} LIMIT 200") == []
    datatypes = database.answer(f"SELECT (DATATYPE(?o) AS ?dt) (LANG(?o) AS ?l) WHERE {{ ?s a <{EX}Well> ; "
                                f"<{EX}remark> ?o FILTER(isLiteral(?o)) }} LIMIT 1")
    assert datatypes == [{"dt": str(XSD.string), "l": ""}]


def test_nothing_is_looked_up_where_the_mapping_already_says_it(world):
    _, _, database, _ = world
    gens = database.gens
    depth = [b for b in gens.props[EX + "depth"]]
    statements = database._with_property(EX + "Well", depth)
    assert len(statements) == 1 and " JOIN " not in statements[0]  # same table, same subject: every row is a well
    assert "FROM well AS bc WHERE bc.id IS NOT NULL AND ((bc.depth IS NOT NULL)) LIMIT 1" in statements[0]
    (operator,) = gens.props[EX + "operator"]
    (sql,) = database._with_link(EX + "Well", operator)
    assert "bc.company = bp.id" in sql  # the join of the referencing object map
    # the class comes from another table with the same template: the row is joined with the keys of that table
    assert "JOIN (SELECT CAST(xc.id AS text) AS k0 FROM well AS xc" in sql and "u.k0 = CAST(bc.id AS text)" in sql
    assert "replace(" not in sql.split(" FROM ", 1)[1]  # equal templates are compared by their columns, unencoded
    assert database._with_property(EX + "Well", gens.props[EX + "notation"]) == []  # well/{id}, code/{code}: never


def test_every_yes_has_a_witness_that_is_true_in_the_materialised_graph(world):
    """The witness is the proof of a statement: asked with nothing left open, the graph must say yes. The
    witnesses together are a small graph that is part of the full one (resources and links; a literal is in the
    full graph with the same subject and property)."""
    maps, ontology, database, graph = world
    oracle = Oracle(graph)
    confirm(candidates(maps, ontology), ontology, oracle)
    for question in oracle.asked:
        database.answer(question)
    yes = [q for q, a in oracle.asked.items() if a is True or (isinstance(a, list) and a)]
    assert set(database.witnesses) == set(yes) and len(yes) > 40
    bound = {bound_question(fact) for q in yes for fact in facts(q, database.witnesses[q])}
    assert len(bound) > 60 and all("?s" not in q for q in bound)  # the subject is always the witness's
    wrong = [q for q in sorted(bound) if not graph.query(q).askAnswer]
    assert not wrong, wrong[:3]
    small = witness_graph(database.witnesses)
    assert 30 < len(small) < len(graph)  # many statements share a witness row
    for s, p, o in small:
        assert (s, p, o) in graph or (isinstance(o, RdfLiteral) and any(
            isinstance(x, RdfLiteral) and str(x) == str(o) for x in graph.objects(s, p))), (s, p, o)
    # the endpoint check counts what is confirmed and lists the rest
    report = verify(database.witnesses, lambda q: bool(graph.query(q).askAnswer))
    assert report["statements"] == len(bound) == report["confirmed"] and not report["refuted"]
    one = sorted(bound)[0]
    report = verify(database.witnesses, lambda q: None if q == one else True)
    assert [u["question"] for u in report["unanswered"]] == [one] and report["confirmed"] == len(bound) - 1


def test_a_witness_names_the_row_it_comes_from(world):
    _, _, database, _ = world
    question = ask(f"?s a <{EX}Well> ; <{EX}atSite> ?o . ?o a <{EX}Site>")
    assert database.answer(question) is True
    assert database.witnesses[question] == {"s": EX + "well/1", "s_type": "IRI", "o": EX + "site/x%2Fy", "o_type": "IRI"}
    (fact,) = facts(question, database.witnesses[question])
    assert bound_question(fact) == (f"ASK {{ <{EX}well/1> a <{EX}Well> . <{EX}well/1> <{EX}atSite> <{EX}site/x%2Fy> . "
                                    f"<{EX}site/x%2Fy> a <{EX}Site> }}")
    literal = ask(f"?s a <{EX}Well> ; <{EX}depth> ?o FILTER(DATATYPE(?o) = <{XSD.double}>)")
    assert database.answer(literal) is True
    (fact,) = facts(literal, database.witnesses[literal])
    assert fact["o"] == "100.5" and fact["o_datatype"] == str(XSD.double)
    assert bound_question(fact) == (f"ASK {{ <{EX}well/1> a <{EX}Well> . <{EX}well/1> <{EX}depth> ?o "
                                    f"FILTER(DATATYPE(?o) = <{XSD.double}>) }}")
    assert ask(f"?s a <{EX}kind/coal>") not in database.witnesses and database.answer(ask(f"?s a <{EX}kind/coal>")) is False


def test_the_witness_file_keeps_an_iri_that_holds_a_character_a_file_may_not_show_as_it_is(world):
    _, _, database, graph = world
    confirm(candidates(world[0], world[1]), world[1], Oracle(graph))
    small = witness_graph(database.witnesses)
    # for everything else the lines are those of the library's own writer
    assert n_triples(small) == sorted(line for line in small.serialize(format="nt").splitlines() if line)
    page = "http://example.org/Default.aspx?nav1=facility&nav2=PageView|Fixed|All&nav3=279393"  # as in NPD
    witness = {"s": EX + "well/1", "s_type": "IRI", "o": page, "o_type": "IRI"}
    (line,) = n_triples(witness_graph({ask(f"?s <{EX}page> ?o"): witness}))
    assert line == (f"<{EX}well/1> <{EX}page> "
                    "<http://example.org/Default.aspx?nav1=facility&nav2=PageView\\u007CFixed\\u007CAll&nav3=279393> .")
    assert "|" not in line and line.count("\\u007C") == 2
    # the question to the endpoint leaves such an object open and names the subject
    (fact,) = facts(ask(f"?s <{EX}page> ?o"), witness)
    assert bound_question(fact) == f"ASK {{ <{EX}well/1> <{EX}page> ?o }}"


def test_answers_are_kept_and_checked_against_an_endpoints_file(world, tmp_path):
    maps, ontology, database, graph = world
    oracle = Oracle(graph)
    confirm(candidates(maps, ontology), ontology, oracle)
    answers = tmp_path / "endpoint_answers.jsonl"
    import json
    lines = [json.dumps({"q": q, "a": a}) for q, a in oracle.asked.items()]
    wrong_question = ask(f"?s a <{EX}Well> ; <{EX}depth> ?o")
    lines.append(json.dumps({"q": wrong_question, "a": False}))  # an endpoint that is wrong once
    lines.append(json.dumps({"q": ask(f"?s a <{EX}Nothing>"), "a": None, "why": "no answer in 20 s"}))
    answers.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = check(database, answers)
    assert report["answered_by_endpoint"] == len(oracle.asked) and report["agree"] == len(oracle.asked) - 1
    assert [d["question"] for d in report["disagree"]] == [wrong_question]
    assert report["disagree"][0]["sql"].startswith("SELECT ")
    again = Database(database.gens, lambda sql: pytest.fail("asked the database again"), lambda source: {},
                     tmp_path / "database_answers.jsonl")
    assert again.answer(wrong_question) is True  # read from the file of answers


def test_a_timestamp_in_an_iri_is_written_as_the_endpoint_writes_it(tmp_path):
    """As the endpoints write it: .../payhistory/id/1/2009-01-14T00%3A00%3A00, where the database prints the value
    with a space. The IRI is built from a text column in the endpoint's form, added to the logical table."""
    path = tmp_path / "pay.r2rml.ttl"
    path.write_text(
        "@prefix rr: <http://www.w3.org/ns/r2rml#> . @prefix ex: <http://example.org/> .\n"
        '<#Pay> rr:logicalTable [ rr:tableName "pay" ] ;\n'
        '    rr:subjectMap [ rr:template "http://example.org/pay/{id}/{changed}" ; rr:class ex:Pay ] ;\n'
        '    rr:predicateObjectMap [ rr:predicate ex:at ; rr:objectMap [ rr:column "changed" ] ] .\n', encoding="utf-8")
    _, mapping = parse_r2rml([path])
    ontology = Ontology.from_graph(Graph())
    gens = generators(mapping, ontology, column_types=lambda table: {"id": "int4", "changed": "timestamp"})
    (pay,) = gens.types[EX + "Pay"]
    assert pay.rows.child == """(SELECT t.*, to_json(t."changed") #>> '{}' AS "changed__iso" FROM pay AS t)"""
    assert pay.term[1].value == 'http://example.org/pay/{id}/{"changed__iso"}'
    (at,) = gens.props[EX + "at"]
    assert at.o[1].value == "changed"  # the literal keeps the column: its datatype follows the SQL type
    assert generators(mapping, ontology).types[EX + "Pay"] != gens.types[EX + "Pay"]  # without types: as it is


def test_what_is_not_covered_raises(tmp_path):
    lenses = tmp_path / "lenses.json"
    lenses.write_text('{"relations": [{"name": ["\\"lenses\\"", "\\"obs\\""], "baseRelation": ["\\"obs\\""], '
                      '"type": "BasicLens", "columns": {"added": [], "hidden": []}}]}', encoding="utf-8")
    assert read_lenses(lenses) == {("lenses", "obs"): '"obs"'}
    lenses.write_text('{"relations": [{"name": ["v"], "type": "JoinLens"}]}', encoding="utf-8")
    with pytest.raises(MappingError, match="only basic lenses"):
        read_lenses(lenses)
    with pytest.raises(ValueError, match="not a question of the builder"):
        parse("ASK { ?s ?p ?o }")
    from riddle_baseline.schema_build import Term
    with pytest.raises(MappingError, match="one column only"):
        term_sql("c", Term("template", "{iri}", "IRI"))
