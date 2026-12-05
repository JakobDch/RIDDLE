"""Building class semantic models from a mapping and an ontology: every R2RML construct is read or refused,
the candidates are a superset, the endpoint decides what stays, and the result is what riddle_baseline.schema reads."""

from __future__ import annotations

import pytest
from rdflib import Graph

from riddle_baseline.schema import load_dataset_schema
from riddle_baseline.schema_build import (
    RESOURCE,
    Endpoint,
    MappingError,
    Names,
    Ontology,
    candidates,
    compatible,
    confirm,
    parse_r2rml,
    write_models,
)

EX = "http://example.org/"
XSD = "http://www.w3.org/2001/XMLSchema#"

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
    rr:predicateObjectMap [ rr:predicate ex:remark ; rr:objectMap [ rr:column "remark" ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:inField ;
                            rr:objectMap [ rr:template "http://example.org/field/{field_id}" ] ] ;
    rr:predicateObjectMap [ rr:predicate ex:status ; rr:object ex:Active ] ;
    rr:predicateObjectMap [ rr:predicate ex:source ; rr:object "register" ] .

# no class of its own: the same subject template as <#Well>
<#WellOperator> rr:logicalTable [ rr:sqlQuery "SELECT id, company FROM well_operator" ] ;
    rr:subjectMap [ rr:template "http://example.org/well/{id}" ] ;
    rr:predicateObjectMap [ rr:predicate ex:operator ; rr:objectMap [ rr:parentTriplesMap <#Company> ;
                            rr:joinCondition [ rr:child "company" ; rr:parent "id" ] ] ] .

<#Company> rr:logicalTable [ rr:tableName "company" ] ;
    rr:subjectMap [ rr:template "http://example.org/company/{id}" ] ;
    rr:predicateObjectMap [ rr:predicate rdf:type ; rr:object ex:Company ] ;
    rr:predicateObjectMap [ rr:predicateMap [ rr:constant ex:name ] ;
                            rr:objectMap [ rr:template "{first} {last}" ; rr:termType rr:Literal ] ] .

<#Field> rr:logicalTable [ rr:tableName "field" ] ;
    rr:subjectMap [ rr:column "field_iri" ; rr:class ex:Field ] ;
    rr:predicateObjectMap [ rr:predicate ex:area ; rr:objectMap [ rr:column "area" ; rr:datatype xsd:decimal ] ] .

# a code list without any class
<#StatusCode> rr:logicalTable [ rr:tableName "status" ] ;
    rr:subjectMap [ rr:template "http://example.org/code/{code}" ] ;
    rr:predicateObjectMap [ rr:predicate ex:notation ; rr:objectMap [ rr:column "code" ; rr:datatype xsd:string ] ] .
"""

ONTOLOGY = """
@prefix ex: <http://example.org/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:Well rdfs:subClassOf ex:Facility ; rdfs:label "well"@en ; rdfs:comment "A hole  drilled\\ninto the ground." .
ex:operator rdfs:subPropertyOf ex:responsibleParty ; owl:inverseOf ex:operates ; rdfs:range ex:Organisation .
ex:depth rdfs:label "depth in metres" .
"""


@pytest.fixture()
def built(tmp_path):
    mapping = tmp_path / "tiny.r2rml.ttl"
    mapping.write_text(MAPPING, encoding="utf-8")
    maps, mapping_graph = parse_r2rml([mapping])
    ontology = Ontology.from_graph(Graph().parse(data=ONTOLOGY, format="turtle"))
    return maps, mapping_graph, ontology, candidates(maps, ontology)


class FakeEndpoint(Endpoint):
    """Answers from a rule instead of an endpoint; ``None`` stands for "no answer in time"."""

    def __init__(self, rule):
        super().__init__(None, None)
        self.rule, self.questions = rule, []

    def _run(self, query):
        self.questions.append(query)
        answer = self.rule(query)
        if query.startswith("SELECT") and isinstance(answer, bool):  # a rule that only says yes or no
            return [{"dt": XSD + "string", "l": ""}] if answer else []
        return answer


def test_every_construct_is_read(built):
    maps, _, _, _ = built
    by_name = {m.name: m for m in maps}
    well = by_name["Well"]
    assert well.classes == [EX + "Well"] and well.subject.node == EX + "well/{}"
    objects = {p.rsplit("/", 1)[-1].rsplit("#", 1)[-1]: t for p, t in well.properties}
    assert (objects["depth"].term_type, objects["depth"].datatype) == ("Literal", XSD + "double")
    assert objects["label"].datatype.endswith("langString")
    assert (objects["remark"].term_type, objects["remark"].datatype) == ("Literal", "")  # follows the SQL type
    assert (objects["inField"].term_type, objects["inField"].node) == ("IRI", EX + "field/{}")
    assert (objects["status"].term_type, objects["status"].kind) == ("IRI", "constant")
    assert objects["source"].datatype == XSD + "string"
    # a referencing object map points at the subject of its parent; rdf:type as a predicate is a class
    assert by_name["WellOperator"].properties[0][1].node == EX + "company/{}"
    assert by_name["Company"].classes == [EX + "Company"]
    assert by_name["Company"].properties[0][1].term_type == "Literal"
    assert by_name["Field"].subject.node == "?"  # an IRI taken from a column can be any IRI


@pytest.mark.parametrize("fragment, message", [
    ('rr:predicateObjectMap [ rr:predicateMap [ rr:column "p" ] ; rr:object ex:x ]', "predicate computed from the data"),
    ("rr:graphMap [ rr:constant ex:g ]", "does not cover"),
    ('rr:predicateObjectMap [ rr:predicate ex:p ; rr:objectMap [ rr:termType rr:IRI ] ]', "without rr:template"),
])
def test_an_unknown_construct_is_refused(tmp_path, fragment, message):
    text = ('@prefix rr: <http://www.w3.org/ns/r2rml#> . @prefix ex: <http://example.org/> .\n'
            '<#M> rr:logicalTable [ rr:tableName "t" ] ; rr:subjectMap [ rr:template "http://example.org/{id}" ] ;\n'
            f"  {fragment} .")
    path = tmp_path / "bad.r2rml.ttl"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(MappingError, match=message):
        parse_r2rml([path])


def test_templates_that_can_produce_the_same_iri_are_compatible():
    assert compatible("http://x/charity/{}-{}", "http://x/charity/{}-0")
    assert compatible("http://x/A-{}", "http://x/{}") and compatible("http://x/well/7", "http://x/well/{}")
    assert not compatible("http://x/well/{}", "http://x/field/{}")
    assert not compatible("http://x/a/{}", "http://x/a/{}/{}")  # a value cannot contain "/"
    assert compatible("?1", "http://x/a/{}") and not compatible("_:b{}", "http://x/b{}")


def test_candidates_cover_what_mapping_and_ontology_can_produce(built):
    _, _, _, cands = built
    well = cands.pairs[EX + "Well"]
    assert {p.rsplit("/", 1)[-1] for p in well} >= {"depth", "remark", "inField", "status", "source", "operator",
                                                    "responsibleParty"}  # incl. the class-less map and the super-property
    assert EX + "Facility" in cands.pairs and set(cands.pairs[EX + "Facility"]) == set(well)  # superclass
    assert EX + "operates" in cands.pairs[EX + "Company"]  # inverse
    assert EX + "Organisation" in cands.pairs and EX + "name" in cands.pairs[EX + "Organisation"]  # range
    # the column-valued subject can be any IRI: its property is a candidate for every class
    assert all(EX + "area" in props for props in cands.pairs.values())
    assert list(cands.untyped) == [EX + "code/{}"] and EX + "notation" in cands.untyped[EX + "code/{}"]


def test_the_endpoint_decides_what_stays(built, tmp_path):
    _, mapping_graph, ontology, cands = built

    def rule(query: str):
        if "/area>" in query and "/Field>" not in query:
            return False  # only fields have an area
        if "/remark>" in query and "DATATYPE" in query:
            return [{"dt": XSD + "integer", "l": ""}]
        if "/source>" in query:
            return None  # no answer in time
        if "/operator>" in query and "?o a" in query:
            return "/Organisation>" in query or "/Company>" in query
        return True

    endpoint = FakeEndpoint(rule)
    model = confirm(cands, ontology, endpoint)
    well = model.classes[EX + "Well"]
    assert EX + "area" not in well.attributes and {"class": EX + "Well", "property": EX + "area"} in model.dropped
    assert EX + "area" in model.classes[EX + "Field"].attributes
    assert well.attributes[EX + "remark"] == {XSD + "integer"}  # the datatype the endpoint serves
    assert well.attributes[EX + "source"] == {XSD + "string"}  # kept although unconfirmed ...
    assert any(u.get("property") == EX + "source" for u in model.unconfirmed)  # ... and listed
    assert well.links[EX + "operator"] == {EX + "Organisation", EX + "Company"}
    assert well.links[EX + "inField"] == {EX + "Field"}
    assert model.classes[RESOURCE].attributes == {EX + "notation": {XSD + "string"}}
    assert {"class": EX + "Field", "property": EX + "notation"} not in model.dropped  # true here: the rule says yes

    names = Names([mapping_graph, ontology.graph])
    out = tmp_path / "TINY" / "class_semantic_models"
    written = write_models(model, cands, ontology, names, out)
    text = (out / written[EX + "Well"]).read_text(encoding="utf-8")
    assert "# comment: A hole drilled into the ground." in text and "# every ex:Well is also a: ex:Facility" in text
    assert "#   label: depth in metres" in text
    # what the agent's parser makes of it
    schema = load_dataset_schema(out, "TINY")
    cls = schema.classes["ex:Well"]
    ranges = {(p.qname, p.range, p.is_object) for p in cls.properties}
    assert ("ex:depth", "xsd:double", False) in ranges and ("rdfs:label", "rdf:langString", False) in ranges
    assert ("ex:operator", "ex:Company", True) in ranges and ("ex:operator", "ex:Organisation", True) in ranges
    assert not any(p.qname in ("rdf:type", "rdfs:subClassOf") for p in cls.properties)
    assert {c for c in schema.classes} >= {"ex:Well", "ex:Facility", "ex:Company", "ex:Field", "rdfs:Resource"}


def test_a_link_whose_target_the_endpoint_does_not_name_keeps_the_classes_of_its_template(tmp_path):
    """Five classes share the IRI template of the link's objects: the endpoint is asked once for the classes of
    the objects, does not answer, and the model lists what the mapping says (the most general classes)."""
    kinds = ("Organisation", "Company", "Agency", "School", "Person")
    parties = "\n".join(
        f'<#{k}> rr:logicalTable [ rr:tableName "{k.lower()}" ] ;\n'
        f'    rr:subjectMap [ rr:template "http://example.org/party/{{id}}" ; rr:class ex:{k} ] .' for k in kinds)
    mapping = tmp_path / "roles.r2rml.ttl"
    mapping.write_text(
        "@prefix rr: <http://www.w3.org/ns/r2rml#> . @prefix ex: <http://example.org/> .\n"
        '<#Role> rr:logicalTable [ rr:tableName "role" ] ;\n'
        '    rr:subjectMap [ rr:template "http://example.org/role/{id}" ; rr:class ex:Role ] ;\n'
        "    rr:predicateObjectMap [ rr:predicate ex:roleOf ;\n"
        '        rr:objectMap [ rr:template "http://example.org/party/{party}" ] ] .\n' + parties, encoding="utf-8")
    maps, _ = parse_r2rml([mapping])
    ontology = Ontology.from_graph(Graph().parse(format="turtle", data=(
        "@prefix ex: <http://example.org/> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "ex:Company rdfs:subClassOf ex:Organisation . ex:Agency rdfs:subClassOf ex:Organisation .\n"
        "ex:School rdfs:subClassOf ex:Organisation .")))
    endpoint = FakeEndpoint(lambda q: None if q.startswith("SELECT DISTINCT ?t") else True)
    model = confirm(candidates(maps, ontology), ontology, endpoint)
    assert model.classes[EX + "Role"].links[EX + "roleOf"] == {EX + "Organisation", EX + "Person"}
    assert {"class": EX + "Role", "property": EX + "roleOf", "why": "link target not answered"} in model.unconfirmed


def test_a_class_without_data_is_marked_or_left_out(built, tmp_path):
    _, mapping_graph, ontology, cands = built
    model = confirm(cands, ontology, FakeEndpoint(lambda q: "/Organisation>" not in q))
    assert model.classes[EX + "Organisation"].has_instances is False
    names = Names([mapping_graph, ontology.graph])
    kept = write_models(model, cands, ontology, names, tmp_path / "a")
    assert "holds no instance" in (tmp_path / "a" / kept[EX + "Organisation"]).read_text(encoding="utf-8")
    assert EX + "Organisation" not in write_models(model, cands, ontology, names, tmp_path / "b", keep_empty=False)
