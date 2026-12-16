# -*- coding: utf-8 -*-
"""Verify the agribalyse_lci VKG against the SQL ground truth.

1. every class: COUNT(DISTINCT) via SPARQL vs SQL
2. every mapped predicate (except rdf:type), derived from the R2RML file:
   untyped SELECT (COUNT(*)) { ?s <p> ?o } vs the summed SQL row counts of all
   triples maps that produce it (covers all object properties and all data
   properties, including those produced by more than one triples map)
3. class-filtered aggregates (COUNT / SUM without DISTINCT, a pattern that
   Ontop 5.4 under-counts over unions of triples maps sharing a subject)
4. content checks and two ORIONT competency questions

    python verify_sparql.py [endpoint]       (default http://127.0.0.1:18173/sparql)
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
EP = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18173/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="agribalyse_lci", user="riddle", password="riddle")
B = "https://agribalyse.ademe.fr/lci/data/"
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
CLASSES = [
    ("oriont:Activity", "SELECT COUNT(*) FROM lci_process"),
    ("lciext:Exchange", "SELECT COUNT(*) FROM lci_exchange"),
    # Flow = flows themselves + one ORIONT flow instance per exchange (subclasses)
    ("oriont:Flow", "SELECT (SELECT COUNT(*) FROM lci_flow) + (SELECT COUNT(*) FROM lci_exchange)"),
    ("oriont:ProductFlow", "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='PRODUCT_FLOW'"),
    ("oriont:ElementaryFlow", "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='ELEMENTARY_FLOW'"),
    ("oriont:WasteFlow", "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='WASTE_FLOW'"),
    ("oriont:FlowObject", "SELECT COUNT(*) FROM lci_flow"),
    ("oriont:EFCategorisation", "SELECT COUNT(DISTINCT category) FROM lci_flow WHERE flow_type='ELEMENTARY_FLOW'"),
    ("oriont:FlowClassification", "SELECT COUNT(DISTINCT category) FROM lci_flow WHERE flow_type<>'ELEMENTARY_FLOW'"),
    ("oriont:Location", "SELECT COUNT(*) FROM lci_location"),
    ("oriont:Agent", "SELECT 0"),
    ("lciext:Source", "SELECT COUNT(*) FROM lci_source"),
    ("lciext:Unit", "SELECT COUNT(*) FROM lci_unit"),
    ("lciext:UnitGroup", "SELECT COUNT(*) FROM lci_unit_group"),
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
g.parse(os.path.join(HERE, "agribalyse_lci.r2rml.ttl"), format="turtle")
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
      "SELECT COUNT(*) FROM lci_exchange e JOIN lci_flow f USING (flow_id) WHERE f.flow_type='ELEMENTARY_FLOW'")
check("COUNT(?n) { ?f a Flow ; hasFlowName ?n } (flows + instances)",
      "SELECT (COUNT(?n) AS ?c) WHERE { ?f a oriont:Flow ; ext:hasFlowName ?n }",
      "SELECT (SELECT COUNT(*) FROM lci_flow) + (SELECT COUNT(*) FROM lci_exchange)")
check("COUNT(?v) { ?p a Parameter ; hasParameterValue ?v }",
      "SELECT (COUNT(?v) AS ?c) WHERE { ?p a agrilci:Parameter ; agrilci:hasParameterValue ?v }",
      "SELECT COUNT(value) FROM lci_parameter")
b = sparql("SELECT (SUM(?v) AS ?c) WHERE { ?e a lciext:Exchange ; lciext:isInput false ; "
           "lciext:hasUncertaintyGeometricSd ?v }")
report("SUM geom. sd of output exchanges (class-filtered)", float(b[0]["c"]["value"]),
       float(sql("SELECT SUM(uncertainty_geom_sd) FROM lci_exchange WHERE NOT is_input")[0][0]), "{:>14.4f}")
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
WHEAT = "Soft wheat grain, conventional, breadmaking quality, 15% moisture, at farm gate {FR} U"
check("Exchanges of '" + WHEAT[:40] + "...'",
      f"""SELECT (COUNT(?e) AS ?c) WHERE {{ ?a ext:hasActivityName "{WHEAT}" .
           ?e lciext:exchangeOf ?a }}""",
      f"SELECT COUNT(*) FROM lci_exchange e JOIN lci_process p USING (process_id) WHERE p.name = '{WHEAT}'")
check("  of which inputs (CQ1 pattern isInputOf)",
      f"""SELECT (COUNT(?f) AS ?c) WHERE {{ ?a ext:hasActivityName "{WHEAT}" .
           ?f oriont:isInputOf ?a ; ext:hasFlowName ?n ; ext:hasMeasureValue ?v ; ext:hasMeasureUnit ?u }}""",
      f"SELECT COUNT(*) FROM lci_exchange e JOIN lci_process p USING (process_id) WHERE p.name = '{WHEAT}' AND e.is_input")
check("Placeholder ([Dummy]) activities",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a agrilci:isPlaceholderDataset true }",
      "SELECT COUNT(*) FROM lci_process WHERE is_placeholder")
check("Activities with a Ciqual code",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a agrilci:hasCiqualCode ?k }",
      "SELECT COUNT(*) FROM lci_process WHERE ciqual_code IS NOT NULL")
check("Activities for Ciqual code 12112",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a agrilci:hasCiqualCode \"12112\" }",
      "SELECT COUNT(*) FROM lci_process WHERE ciqual_code = '12112'")
check("Activities located in France (code FR)",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a a oriont:Activity ; oriont:hasLocation ?l . ?l lciext:hasLocationCode \"FR\" }",
      "SELECT COUNT(*) FROM lci_process p JOIN lci_location l USING (location_id) WHERE l.code = 'FR'")
check("Activities 'Adapted from WFLDB' (name)",
      "SELECT (COUNT(?a) AS ?c) WHERE { ?a ext:hasActivityName ?n . FILTER(CONTAINS(?n, \"Adapted from WFLDB\")) }",
      "SELECT COUNT(*) FROM lci_process WHERE name LIKE '%Adapted from WFLDB%'")
check("Reference exchanges (functional unit) = activities",
      "SELECT (COUNT(?e) AS ?c) WHERE { ?e lciext:isQuantitativeReference true }",
      "SELECT COUNT(*) FROM lci_exchange WHERE is_quantitative_reference")
check("Causal allocation factors pointing to an exchange",
      "SELECT (COUNT(?x) AS ?c) WHERE { ?x agrilci:hasAllocationType \"CAUSAL\" ; agrilci:allocatedExchange ?e . ?e a lciext:Exchange }",
      "SELECT COUNT(*) FROM lci_allocation_factor WHERE allocation_type='CAUSAL'")
check("Elementary flows with CAS number used as emission to air",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?e lciext:exchangedFlow ?f ; lciext:isInput false . "
      "?f lciext:hasCasNumber ?cas ; ext:hasCategoryPath ?p . FILTER(STRSTARTS(?p, \"Elementary flows/Emission to air\")) }",
      "SELECT COUNT(DISTINCT f.flow_id) FROM lci_exchange e JOIN lci_flow f USING (flow_id) "
      "WHERE NOT e.is_input AND f.cas IS NOT NULL AND f.category LIKE 'Elementary flows/Emission to air%'")
b = sparql(f"""SELECT (SUM(?v) AS ?c) WHERE {{ ?a ext:hasActivityName "{WHEAT}" .
               ?e lciext:exchangeOf ?a ; lciext:hasAmount ?v ; lciext:hasUnit ?u . ?u lciext:hasUnitName "kg" }}""")
report("Sum of kg amounts of the wheat activity", float(b[0]["c"]["value"]),
       float(sql(f"SELECT SUM(amount) FROM lci_exchange e JOIN lci_process p USING (process_id) "
                 f"WHERE p.name = '{WHEAT}' AND e.unit_name='kg'")[0][0]), "{:>14.6f}")

print()
print("CQ1: input flows of the wheat activity with amount and unit (LIMIT 5)")
for r in sparql(f"""SELECT ?n ?v ?u WHERE {{ ?a ext:hasActivityName "{WHEAT}" .
        ?f oriont:isInputOf ?a ; ext:hasFlowName ?n ; ext:hasMeasureValue ?v ; ext:hasMeasureUnit ?u }}
        ORDER BY DESC(?v) LIMIT 5"""):
    print(f"   {r['n']['value'][:60]:62s} {float(r['v']['value']):>12.5g} {r['u']['value']}")
print("CQ2: output flow instances by ORIONT flow type")
for r in sparql("""SELECT ?t (COUNT(*) AS ?n) WHERE { ?f oriont:isOutputOf ?a ; a ?t .
        VALUES ?t { oriont:ProductFlow oriont:WasteFlow oriont:ElementaryFlow } } GROUP BY ?t"""):
    print(f"   {r['t']['value'].split('#')[-1]:18s} {int(r['n']['value']):>9,}")

print()
print("=" * 100)
print(f"RESULT: {n_ok}/{n_all} checks passed")
print("=" * 100)
sys.exit(0 if n_ok == n_all else 1)
