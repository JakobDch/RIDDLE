# -*- coding: utf-8 -*-
"""Verify the uslci VKG against the SQL ground truth.

1. every class: COUNT(DISTINCT) via SPARQL vs SQL
2. every mapped predicate (except rdf:type), derived from the R2RML file:
   untyped SELECT (COUNT(*)) { ?s <p> ?o } vs the summed SQL row counts of all
   triples maps that produce it (covers every object and datatype property,
   including those produced by more than one triples map)
3. class-filtered aggregates without DISTINCT (Ontop aggregates over class-filtered
   patterns are checked separately from COUNT(DISTINCT))
4. content checks (references resolved, library objects, allocation, chaining)
   and two ORIONT competency questions

    python verify_sparql.py [endpoint]       (default http://127.0.0.1:18169/sparql)
    USLCI_DB=<database> selects another PostgreSQL database (default uslci)
"""
import collections
import os
import re
import sys

import psycopg2
import requests
from rdflib import Graph, Namespace, RDF

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
EP = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18169/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname=os.environ.get("USLCI_DB", "uslci"),
          user="riddle", password="riddle")
PFX = """
PREFIX oriont:  <https://orienting.eu/oriont#>
PREFIX ext:     <https://orienting.eu/oriont-ext#>
PREFIX lciext:  <https://orienting.eu/oriont-lci-ext#>
PREFIX agrilci: <https://orienting.eu/oriont-agrilci-ext#>
PREFIX rdfs:    <http://www.w3.org/2000/01/rdf-schema#>
"""
_conn = psycopg2.connect(**PG)


def sparql(q, t=900):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    cur = _conn.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    return v


n_ok = n_all = 0


def report(label, a, e, fmt="{:>9,}"):
    global n_ok, n_all
    good = a == e if isinstance(e, int) else abs(a - e) <= 1e-6 * max(1.0, abs(e))
    n_all += 1
    n_ok += good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:58s} SPARQL={fmt.format(a)}  SQL={fmt.format(e)}")


def check(label, sq, sqlq):
    b = sparql(sq)
    a = int(b[0]["c"]["value"]) if b else 0
    report(label, a, sql(sqlq)[0][0])


print("=" * 100)
print("1. CLASSES")
print("=" * 100)
FT = "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='{}'"
CLASSES = [
    ("oriont:Activity", "SELECT COUNT(*) FROM lci_process"),
    ("lciext:Exchange", "SELECT COUNT(*) FROM lci_exchange"),
    # Flow = flow definitions (/data/flow/) + one ORIONT flow instance per
    # exchange (/data/flowinstance/, typed through the domain of isInputOf/isOutputOf)
    ("oriont:Flow", "SELECT (SELECT COUNT(*) FROM lci_flow) + (SELECT COUNT(*) FROM lci_exchange WHERE is_input IS NOT NULL)"),
    ("oriont:ProductFlow", FT.format("PRODUCT_FLOW")),
    ("oriont:ElementaryFlow", FT.format("ELEMENTARY_FLOW")),
    ("oriont:WasteFlow", FT.format("WASTE_FLOW")),
    ("oriont:OtherFlow", "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) "
                         "WHERE f.flow_type NOT IN ('PRODUCT_FLOW','ELEMENTARY_FLOW','WASTE_FLOW')"),
    ("oriont:FlowObject", "SELECT COUNT(*) FROM lci_flow"),
    ("oriont:EFCategorisation", "SELECT COUNT(DISTINCT category) FROM lci_flow WHERE flow_type='ELEMENTARY_FLOW'"),
    ("oriont:FlowClassification", "SELECT COUNT(DISTINCT category) FROM lci_flow WHERE flow_type<>'ELEMENTARY_FLOW'"),
    ("oriont:Location", "SELECT COUNT(*) FROM lci_location"),
    ("oriont:Agent", "SELECT COUNT(*) FROM lci_actor"),
    ("lciext:Source", "SELECT COUNT(*) FROM lci_source"),
    ("lciext:Unit", "SELECT COUNT(*) FROM lci_unit"),
    ("lciext:UnitGroup", "SELECT COUNT(*) FROM (SELECT unit_group_id FROM lci_unit UNION "
                         "SELECT unit_group_id FROM lci_flow_property) t WHERE unit_group_id IS NOT NULL"),
    ("lciext:FlowProperty", "SELECT COUNT(*) FROM lci_flow_property"),
    ("lciext:FlowPropertyFactor", "SELECT COUNT(*) FROM lci_flow_property_factor"),
    ("agrilci:Parameter", "SELECT COUNT(*) FROM lci_parameter"),
    ("agrilci:AllocationFactor", "SELECT COUNT(*) FROM lci_allocation_factor"),
]
for cls, q in CLASSES:
    check(cls, f"SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {{ ?x a {cls} }}", q)

print()
print("=" * 100)
print("2. EVERY MAPPED PREDICATE: untyped COUNT(*) { ?s <p> ?o } vs SQL rows")
print("=" * 100)
RR = Namespace("http://www.w3.org/ns/r2rml#")
g = Graph()
g.parse(os.path.join(HERE, "uslci.r2rml.ttl"), format="turtle")
expected = collections.defaultdict(int)
nmaps = collections.defaultdict(list)
for tm in g.subjects(RR.logicalTable, None):
    lt = g.value(tm, RR.logicalTable)
    src = g.value(lt, RR.tableName)
    src = str(src) if src is not None else f"({g.value(lt, RR.sqlQuery)}) q"
    stmpl = str(g.value(g.value(tm, RR.subjectMap), RR.template))
    scols = re.findall(r"\{(\w+)\}", stmpl)
    for pom in g.objects(tm, RR.predicateObjectMap):
        p = g.value(pom, RR.predicate)
        if p == RDF.type:
            continue
        om = g.value(pom, RR.objectMap)
        col = g.value(om, RR.column)
        ocols = [str(col)] if col is not None else re.findall(r"\{(\w+)\}", str(g.value(om, RR.template)))
        cond = " AND ".join(f"{c} IS NOT NULL" for c in scols + ocols)
        expected[p] += sql(f"SELECT COUNT(*) FROM {src} WHERE {cond}")[0][0]
        nmaps[p].append(str(tm).split("#")[-1])


def short(p):
    s = str(p)
    for k, v in [("oriont:", "https://orienting.eu/oriont#"), ("ext:", "https://orienting.eu/oriont-ext#"),
                 ("lciext:", "https://orienting.eu/oriont-lci-ext#"),
                 ("agrilci:", "https://orienting.eu/oriont-agrilci-ext#"),
                 ("rdfs:", "http://www.w3.org/2000/01/rdf-schema#")]:
        s = s.replace(v, k)
    return s


for p in sorted(expected, key=str):
    b = sparql(f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{p}> ?o }}")
    a = int(b[0]["c"]["value"])
    tag = f" [{len(nmaps[p])} maps]" if len(nmaps[p]) > 1 else ""
    report(short(p) + tag, a, expected[p])
# the dynamic rdf:type template of FlowInstanceMap
check("rdf:type of flow instances (dynamic template)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?f a ?t .
           VALUES ?t { oriont:ProductFlow oriont:ElementaryFlow oriont:WasteFlow oriont:OtherFlow }
           FILTER(STRSTARTS(STR(?f), "https://www.lcacommons.gov/data/flowinstance/")) }""",
      "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id)")

print()
print("=" * 100)
print("3. CLASS-FILTERED AGGREGATES (no DISTINCT)")
print("=" * 100)
check("COUNT(?n) { ?a a Activity ; hasActivityName ?n }",
      "SELECT (COUNT(?n) AS ?c) WHERE { ?a a oriont:Activity ; ext:hasActivityName ?n }",
      "SELECT COUNT(name) FROM lci_process")
check("COUNT(?v) { ?e a Exchange ; hasAmount ?v }",
      "SELECT (COUNT(?v) AS ?c) WHERE { ?e a lciext:Exchange ; lciext:hasAmount ?v }",
      "SELECT COUNT(amount) FROM lci_exchange")
check("COUNT(?v) { ?f a ElementaryFlow ; hasMeasureValue ?v }",
      "SELECT (COUNT(?v) AS ?c) WHERE { ?f a oriont:ElementaryFlow ; ext:hasMeasureValue ?v }",
      "SELECT COUNT(e.amount) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='ELEMENTARY_FLOW'")
check("COUNT(?n) { ?f a Flow ; hasFlowName ?n } (flows + instances)",
      "SELECT (COUNT(?n) AS ?c) WHERE { ?f a oriont:Flow ; ext:hasFlowName ?n }",
      "SELECT (SELECT COUNT(name) FROM lci_flow) + (SELECT COUNT(f.name) FROM lci_exchange e JOIN lci_flow f USING (flow_id))")
check("COUNT(?v) { ?p a Parameter ; hasParameterValue ?v }",
      "SELECT (COUNT(?v) AS ?c) WHERE { ?p a agrilci:Parameter ; agrilci:hasParameterValue ?v }",
      "SELECT COUNT(value) FROM lci_parameter")
check("COUNT(?v) { ?x a AllocationFactor ; hasAllocationFactorValue ?v }",
      "SELECT (COUNT(?v) AS ?c) WHERE { ?x a agrilci:AllocationFactor ; agrilci:hasAllocationFactorValue ?v }",
      "SELECT COUNT(value) FROM lci_allocation_factor")
b = sparql("SELECT (SUM(?v) AS ?c) WHERE { ?x a agrilci:AllocationFactor ; agrilci:hasAllocationType \"PHYSICAL\" ; "
           "agrilci:hasAllocationFactorValue ?v }")
report("SUM physical allocation factors (class-filtered)", float(b[0]["c"]["value"]),
       float(sql("SELECT SUM(value) FROM lci_allocation_factor WHERE allocation_type='PHYSICAL'")[0][0]), "{:>14.6f}")
b = sparql("SELECT (SUM(?m) AS ?c) WHERE { ?x a lciext:Exchange ; lciext:hasUncertaintyGeometricSd ?m }")
report("SUM geom. sd of exchanges (class-filtered)", float(b[0]["c"]["value"]),
       float(sql("SELECT SUM(uncertainty_geom_sd) FROM lci_exchange")[0][0]), "{:>14.4f}")
b = sparql("SELECT (SUM(?v) AS ?c) WHERE { ?f a oriont:ElementaryFlow ; oriont:isOutputOf ?a ; "
           "ext:hasMeasureValue ?v ; ext:hasMeasureUnit \"kg\" }")
report("SUM elementary outputs in kg (decimal view)", float(b[0]["c"]["value"]),
       float(sql("SELECT SUM(e.amount::numeric) FROM lci_exchange e JOIN lci_flow f USING (flow_id) "
                 "WHERE f.flow_type='ELEMENTARY_FLOW' AND NOT e.is_input AND e.unit_name='kg'")[0][0]),
       "{:>14.4f}")

print()
print("=" * 100)
print("4. CONTENT CHECKS")
print("=" * 100)
check("Exchanges whose flow has no record (dangling)",
      "SELECT (COUNT(?e) AS ?c) WHERE { ?e lciext:exchangedFlow ?f . FILTER NOT EXISTS { ?f ext:hasFlowName ?n } }",
      "SELECT COUNT(*) FROM lci_exchange e LEFT JOIN lci_flow f USING (flow_id) WHERE f.flow_id IS NULL")
check("Default providers without a process record (dangling)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?e lciext:hasDefaultProvider ?p . FILTER NOT EXISTS { ?p ext:hasActivityName ?n } }",
      "SELECT COUNT(DISTINCT default_provider_id) FROM lci_exchange e LEFT JOIN lci_process p "
      "ON p.process_id = e.default_provider_id WHERE e.default_provider_id IS NOT NULL AND p.process_id IS NULL")
check("Activity locations without a location record (dangling)",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?a a oriont:Activity ; oriont:hasLocation ?l . FILTER NOT EXISTS { ?l lciext:hasLocationName ?n } }",
      "SELECT COUNT(DISTINCT p.location_id) FROM lci_process p LEFT JOIN lci_location l USING (location_id) "
      "WHERE p.location_id IS NOT NULL AND l.location_id IS NULL")
check("Activities from the library (hasLibrary)",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a oriont:Activity ; lciext:hasLibrary ?l }",
      "SELECT COUNT(*) FROM lci_process WHERE library IS NOT NULL")
check("Flow definitions from the library (hasLibrary)",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f lciext:hasLibrary ?l ; oriont:hasObjectType ?o }",
      "SELECT COUNT(*) FROM lci_flow WHERE library IS NOT NULL")
check("Flow definitions (/data/flow/)",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a oriont:Flow .
           FILTER(STRSTARTS(STR(?f), "https://www.lcacommons.gov/data/flow/")) }""",
      "SELECT COUNT(*) FROM lci_flow")
check("Flow instances (/data/flowinstance/)",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a oriont:Flow .
           FILTER(STRSTARTS(STR(?f), "https://www.lcacommons.gov/data/flowinstance/")) }""",
      "SELECT COUNT(*) FROM lci_exchange")
check("Causal allocation factors pointing to an exchange",
      "SELECT (COUNT(?x) AS ?c) WHERE { ?x agrilci:hasAllocationType \"CAUSAL\" ; agrilci:allocatedExchange ?e . ?e a lciext:Exchange }",
      "SELECT COUNT(*) FROM lci_allocation_factor WHERE allocation_type='CAUSAL'")
check("Activities with allocation factors",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a agrilci:hasAllocationFactor ?x }",
      "SELECT COUNT(DISTINCT process_id) FROM lci_allocation_factor")
check("Activities with parameters",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a agrilci:hasParameter ?x }",
      "SELECT COUNT(DISTINCT process_id) FROM lci_parameter")
check("Calculated parameters (with formula)",
      "SELECT (COUNT(?p) AS ?c) WHERE { ?p agrilci:isInputParameter false ; agrilci:hasParameterFormula ?f }",
      "SELECT COUNT(*) FROM lci_parameter WHERE NOT is_input_parameter AND formula IS NOT NULL")
check("Process chaining (suppliedBy)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?a lciext:suppliedBy ?b }",
      "SELECT COUNT(*) FROM (SELECT DISTINCT process_id, default_provider_id FROM lci_exchange "
      "WHERE default_provider_id IS NOT NULL AND is_input) t")
check("Reference exchanges (functional unit)",
      "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a lciext:Exchange ; lciext:isQuantitativeReference true }",
      "SELECT COUNT(*) FROM lci_exchange WHERE is_quantitative_reference")
check("Activities located in the United States (code US)",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a a oriont:Activity ; oriont:hasLocation ?l . ?l lciext:hasLocationCode \"US\" }",
      "SELECT COUNT(*) FROM lci_process p JOIN lci_location l USING (location_id) WHERE l.code = 'US'")
check("Elementary flows with CAS number emitted to air",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?e lciext:exchangedFlow ?f ; lciext:isInput false . "
      "?f lciext:hasCasNumber ?cas ; ext:hasCategoryPath ?p . FILTER(STRSTARTS(?p, \"Elementary flows/emission/air\")) }",
      "SELECT COUNT(DISTINCT f.flow_id) FROM lci_exchange e JOIN lci_flow f USING (flow_id) "
      "WHERE NOT e.is_input AND f.cas IS NOT NULL AND f.category LIKE 'Elementary flows/emission/air%'")
check("Agents (multi-domain correction effective)",
      "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a oriont:Agent }",
      "SELECT COUNT(*) FROM lci_actor")

print()
print("CQ1: input flows of an activity with amount and unit (LIMIT 6)")
for r in sparql("""SELECT ?n ?v ?u WHERE {
        ?f oriont:isInputOf <https://www.lcacommons.gov/data/activity/029f1865-6057-381d-9bd3-f8ac60343035> ;
           ext:hasFlowName ?n ; ext:hasMeasureValue ?v ; ext:hasMeasureUnit ?u } LIMIT 6"""):
    print(f"   {r['n']['value'][:58]:60s} {float(r['v']['value']):>12.4g} {r['u']['value']}")
print("CQ2: output flow instances by ORIONT flow type")
for r in sparql("""SELECT ?t (COUNT(*) AS ?n) WHERE { ?f oriont:isOutputOf ?a ; a ?t .
        VALUES ?t { oriont:ProductFlow oriont:WasteFlow oriont:ElementaryFlow } } GROUP BY ?t"""):
    print(f"   {r['t']['value'].split('#')[-1]:18s} {int(r['n']['value']):>9,}")
print("Process chaining (suppliedBy), LIMIT 5")
for r in sparql("""SELECT ?d ?u WHERE { ?a lciext:suppliedBy ?b ; ext:hasActivityName ?d .
        ?b ext:hasActivityName ?u } LIMIT 5"""):
    print(f"   {r['d']['value'][:48]:50s} <- {r['u']['value'][:48]}")

print()
print("=" * 100)
print(f"RESULT: {n_ok}/{n_all} checks passed")
print("=" * 100)
sys.exit(0 if n_ok == n_all else 1)
