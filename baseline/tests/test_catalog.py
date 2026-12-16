"""The catalogue: endpoints vs schemas, resolution, SPARQL over the catalogue, and the tools on top."""

from __future__ import annotations

from riddle_baseline import agent_tools
from riddle_baseline.agent_tools import RunState, build_tools
from riddle_baseline.catalog import get_catalog
from riddle_baseline.schema import SchemaStore
from riddle_baseline.users import AutoProxy


class FakeRanker:
    name = "fake"
    scored = True

    def rank(self, query, instructions, options, *, min_p, top_k):
        keys = list(options)[:top_k]
        n = len(keys)
        return [(k, round((n - i) / (n * (n + 1) / 2), 3)) for i, k in enumerate(keys)]

    def stats(self):
        return {}


def test_without_a_catalogue_every_schema_is_one_endpoint(tiny_dataspace):
    cat = get_catalog()
    assert cat.source is None
    assert [e.id for e in cat.datasets()] == ["tiny"] and cat.get("TINY").schema == "TINY"
    assert cat.get("catalog").kind == "catalog"
    assert "empty" in cat.sparql("SELECT * WHERE { ?s ?p ?o }")["error"]


def test_catalogue_entries_resolve_to_schemas(tiny_catalogued):
    cat = get_catalog()
    assert cat.source is not None
    assert {e.id for e in cat.datasets()} == {"tiny", "tiny__acme"}
    assert [e.id for e in cat.federations()] == ["federation"]
    assert cat.get("tiny").schema == "TINY" and cat.get("tiny__acme").schema == "TINY"
    assert cat.get("federation").schema is None
    assert cat.endpoints_of_schema("TINY") == ["tiny", "tiny__acme"]
    assert cat.get("tiny__acme").publisher == "ACME Drilling"
    assert cat.get("tiny").endpoint_url == "http://127.0.0.1:19901/sparql"
    assert cat.get("tiny").themes == ("ENER",)
    listing = cat.listing()
    assert "tiny__acme: Wells operated by ACME Drilling (ACME Drilling)" in listing
    assert "1 federation endpoint(s)" in listing


SHARED_CATALOG_TTL = """\
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .

<urn:t:dataset:role1> a dcat:Dataset ; dct:identifier "role1" ; dct:title "One role's part of the chain" ;
    dct:conformsTo <http://example.org/chain#> ;
    dcat:distribution [ a dcat:Distribution ; dcat:accessURL <http://127.0.0.1:19911/sparql> ] .
<urn:t:dataset:passport> a dcat:Dataset ; dct:identifier "passport" ; dct:title "Passports" ;
    dct:conformsTo <http://example.org/chain#>, <http://example.org/passport#> ;
    dcat:distribution [ a dcat:Distribution ; dcat:accessURL <http://127.0.0.1:19912/sparql> ] .
"""


def _two_families_sharing_a_vocabulary(root, catalogue):
    from tests.conftest import _reset_caches

    for family, files in (("CHAIN", {"Part.ttl": "ch:Part ch:name xsd:string ."}),
                          ("PASSPORT", {"Part.ttl": "ch:Part ch:name xsd:string .",
                                        "Pass.ttl": "pp:Pass pp:issued xsd:date ; pp:of ch:Part ."})):
        models = root / "datasets" / family / "class_semantic_models"
        models.mkdir(parents=True)
        for name, body in files.items():
            (models / name).write_text("@prefix ch: <http://example.org/chain#> .\n@prefix pp: <http://example.org/passport#> .\n"
                                       "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n" + body + "\n", encoding="utf-8")
    (root / "benchmark" / "catalog" / "endpoints_catalog.ttl").write_text(catalogue, encoding="utf-8")
    _reset_caches()


def test_of_two_families_sharing_a_vocabulary_the_one_the_endpoint_declares_fully(tiny_dataspace):
    """One family reuses classes of another; an endpoint that declares only the shared vocabulary must not be a
    tie between the two that leaves it without a schema."""
    _two_families_sharing_a_vocabulary(tiny_dataspace, SHARED_CATALOG_TTL)
    cat = get_catalog()
    assert cat.get("role1").schema == "CHAIN"  # not named after its family: found by its vocabulary
    assert cat.get("passport").schema == "PASSPORT"
    from riddle_baseline.catalog import endpoints_without_schema, schema_family

    assert endpoints_without_schema() == []
    assert schema_family("role1") == "CHAIN" and schema_family("chain") == "CHAIN"  # 'chain': not in the catalogue


def test_a_catalogue_is_not_extended_by_endpoints_it_does_not_describe(tiny_dataspace):
    """TINY has models but no endpoint in this catalogue: it is not offered as an endpoint of its own."""
    _two_families_sharing_a_vocabulary(tiny_dataspace, SHARED_CATALOG_TTL)
    cat = get_catalog()
    assert {e.id for e in cat.datasets()} == {"role1", "passport"} and cat.get("tiny") is None


def test_sparql_over_the_catalogue(tiny_catalogued):
    cat = get_catalog()
    res = cat.sparql("""
        PREFIX dct: <http://purl.org/dc/terms/>
        PREFIX dcat: <http://www.w3.org/ns/dcat#>
        SELECT ?id ?title WHERE { ?d a dcat:Dataset ; dct:identifier ?id ; dct:title ?title } ORDER BY ?id
    """)
    assert res["columns"] == ["id", "title"]
    assert [b["id"]["value"] for b in res["bindings"]] == ["tiny", "tiny__acme"]
    assert cat.sparql("ASK { ?s a <http://www.w3.org/ns/dcat#DataService> }")["boolean"] is True
    assert "error" in cat.sparql("SELECT ?x WHERE {")


def _tools(monkeypatch, ranker=None):
    executed: list[tuple[str, str]] = []

    def fake_sparql(endpoint, query, timeout=None):
        executed.append((endpoint, query))
        return {"columns": ["n"], "bindings": [{"n": {"value": "3"}}]}

    monkeypatch.setattr(agent_tools, "sparql", fake_sparql)
    state = RunState(ranker=ranker or FakeRanker(), user=AutoProxy(), store=SchemaStore())
    return {t.name: t for t in build_tools(state)}, state, executed


def test_tools_keep_endpoint_and_schema_apart(tiny_catalogued, monkeypatch):
    tools, state, executed = _tools(monkeypatch)
    assert set(tools) == {"list_endpoints", "find_endpoints", "read_endpoint", "find_classes", "read_class",
                          "find_properties", "find_values", "search_entities", "find_path", "run_sparql",
                          "submit_answer", "ask_user"}

    found = tools["find_endpoints"].invoke({"term": "wells"})  # the fake ranker keeps catalogue order
    assert [e["endpoint"] for e in found["endpoints"]] == ["federation", "tiny", "tiny__acme"]
    assert set(found["endpoints"][1]) == {"endpoint", "title", "publisher", "probability"} and "competing" in found

    # no tool says which schema an endpoint speaks or which other endpoints speak it too
    entry = tools["read_endpoint"].invoke({"endpoint": "tiny__acme"})
    assert entry["publisher"] == "ACME Drilling" and "schema" not in entry and "same_schema" not in entry
    # no address either: the URL the system reaches an endpoint by is no address inside the data space
    # (an agent that sees it puts it into SERVICE clauses of federated queries, which fail)
    assert "sparql" not in entry and "127.0.0.1" not in str(entry)
    urls = tools["run_sparql"].invoke({"query": "SELECT ?u WHERE { ?s ?p ?u FILTER(isIRI(?u) && "
                                                "CONTAINS(STR(?u), '127.0.0.1')) }", "endpoint": "catalog"})
    assert urls["row_count"] == 0
    assert "endpointURL" not in tools["list_endpoints"].invoke({})
    classes = tools["find_classes"].invoke({"term": "well", "endpoint": "tiny__acme"})
    assert set(classes["classes"][0]) == {"class", "probability"}
    model = tools["read_class"].invoke({"class_name": "Well", "endpoint": "tiny__acme"})
    assert model["class"] == "ex:Well" and set(model) == {"class", "iri", "model"}
    assert set(tools["find_properties"].invoke({"term": "depth", "class_name": "Well", "endpoint": "tiny"})) \
        >= {"class", "properties"} and "schema" not in tools["find_properties"].invoke(
            {"term": "depth", "class_name": "Well", "endpoint": "tiny"})
    path = tools["find_path"].invoke({"classes": ["Well", "Field"], "endpoint": "tiny"})
    assert path["connected"] is True and "dataset" not in path

    # schema tools take an endpoint that holds data: the federation has no schema of its own
    assert "no schema of its own" in tools["read_class"].invoke({"class_name": "ex:Well", "endpoint": "federation"})["error"]
    assert "no schema of its own" in tools["find_path"].invoke({"classes": ["Well", "Field"],
                                                                "endpoint": "federation"})["error"]
    assert "Unknown endpoint" in tools["find_classes"].invoke({"term": "well", "endpoint": "nope"})["error"]
    assert "this endpoint's schema" in tools["read_class"].invoke({"class_name": "Nope", "endpoint": "tiny"})["error"]

    # data tools go to the endpoint's own URL
    res = tools["run_sparql"].invoke({"query": "SELECT (COUNT(*) AS ?n) WHERE { ?s a ex:Well }",
                                      "endpoint": "tiny__acme"})
    assert res["endpoint"] == "tiny__acme" and executed[-1][0] == "http://127.0.0.1:19902/sparql"
    assert "error" in tools["run_sparql"].invoke({"query": "SELECT 1", "endpoint": "nope"})
    assert "schema, not an endpoint" not in str(tools["run_sparql"].invoke({"query": "SELECT 1", "endpoint": "TINY"}))

    # the catalogue is an endpoint of its own, but never the answer
    cat = tools["run_sparql"].invoke({"query": "SELECT ?id WHERE { ?d <http://purl.org/dc/terms/identifier> ?id }",
                                      "endpoint": "catalog"})
    assert cat["row_count"] == 5 and executed[-1][0] == "http://127.0.0.1:19901/sparql"  # not sent to any URL
    assert "error" in tools["submit_answer"].invoke({"query": "SELECT 1", "endpoint": "catalog", "explanation": ""})

    done = tools["submit_answer"].invoke({"query": "SELECT ?w WHERE { ?w a ex:Well }", "endpoint": "tiny__acme",
                                          "explanation": "ACME's wells."})
    assert done["accepted"] and state.final["endpoint"] == "tiny__acme" and state.final["schema"] == "TINY"


def test_catalogue_identifiers_say_nothing_and_map_to_benchmark_names(tiny_dataspace, monkeypatch):
    """endpoint_public_ids.json maps the benchmark's names to the identifiers the catalogue shows."""
    import json

    from riddle_baseline.benchmark import endpoints
    from tests.conftest import TINY_CATALOG_TTL, _reset_caches

    bench = tiny_dataspace / "benchmark" / "catalog"
    shown = TINY_CATALOG_TTL.replace("tiny__acme", "ep2").replace('"tiny"', '"ep1"')
    shown = shown.replace("dataset:tiny>", "dataset:ep1>").replace("service:tiny>", "service:ep1>")
    (bench / "endpoints_catalog.ttl").write_text(shown, encoding="utf-8")
    (bench / "endpoints.json").write_text(json.dumps({
        "participants": [{"dataset": "tiny", "sparql": "http://127.0.0.1:19901/sparql", "port": 19901,
                          "container": "tiny_ontop"}],
        "partitions": {"endpoints": [{"endpoint": "tiny__acme", "dataset": "tiny", "port": 19902,
                                      "sparql": "http://127.0.0.1:19902/sparql", "container": "p-tiny-acme"}]}}),
        encoding="utf-8")
    monkeypatch.setenv("RIDDLE_PORT_MAP", str(bench / "endpoints.json"))
    (bench / "endpoint_public_ids.json").write_text(json.dumps({"ids": {"tiny": "ep1", "tiny__acme": "ep2"}}),
                                                    encoding="utf-8")
    _reset_caches()
    cat = get_catalog()
    assert {e.id for e in cat.datasets()} == {"ep1", "ep2"}
    assert cat.get("ep2").schema == "TINY" and cat.get("ep1").schema == "TINY"  # known inside, never shown
    assert endpoints.internal_id("ep2") == "tiny__acme" and endpoints.public_id("tiny") == "ep1"
    assert endpoints.internal_id("federation") == "federation"
    assert endpoints.scrub("Pool empty on p-tiny-acme while asking tiny__acme and tiny_ontop") == \
        "Pool empty on ep2 while asking ep2 and ep1"
    tools, state, _ = _tools(monkeypatch)
    assert "ep2: Wells operated by ACME Drilling" in tools["list_endpoints"].invoke({})
    assert "tiny" not in json.dumps(tools["read_endpoint"].invoke({"endpoint": "ep2"})).replace("tiny_", "")
    assert "Unknown endpoint" in tools["read_endpoint"].invoke({"endpoint": "tiny__acme"})["error"]
    tools["submit_answer"].invoke({"query": "SELECT ?w WHERE { ?w a ex:Well }", "endpoint": "ep2", "explanation": "x"})
    assert state.final["endpoint"] == "ep2" and endpoints.internal_id(state.final["endpoint"]) == "tiny__acme"


def test_entity_search_names_unsearchable_endpoints(tiny_catalogued, monkeypatch):
    tools, _, _ = _tools(monkeypatch)
    text = tools["search_entities"].invoke({"keyword": "ACME", "endpoints": ["federation"]})
    assert "COULD NOT SEARCH: federation" in text


def test_baseline_tools_show_the_same_candidates_without_the_signal(tiny_catalogued, monkeypatch):
    from riddle_baseline.rankers.base import UnscoredRanker

    scored, _, _ = _tools(monkeypatch)
    plain, _, _ = _tools(monkeypatch, UnscoredRanker(FakeRanker()))
    for name, args in [("find_endpoints", {"term": "wells"}),
                       ("find_classes", {"term": "well", "endpoint": "tiny"})]:
        with_signal, without = scored[name].invoke(args), plain[name].invoke(args)
        key = "endpoints" if name == "find_endpoints" else "classes"
        assert "competing" in with_signal and "competing" not in without
        assert all("probability" in c for c in with_signal[key])
        assert not any("probability" in c for c in without[key])
        assert [{k: v for k, v in c.items() if k != "probability"} for c in with_signal[key]] == without[key]
    # the tool descriptions are the same in both conditions
    assert {n: t.description for n, t in scored.items()} == {n: t.description for n, t in plain.items()}
