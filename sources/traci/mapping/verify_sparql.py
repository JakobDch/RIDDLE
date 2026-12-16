# -*- coding: utf-8 -*-
"""Verifies TRACI + the federated join to USLCI (CQ3 pattern of the paper)."""
import requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

TR = "http://127.0.0.1:18170/sparql"
US = "http://127.0.0.1:18169/sparql"
PFX = """
PREFIX oriont:  <https://orienting.eu/oriont#>
PREFIX ext:     <https://orienting.eu/oriont-ext#>
PREFIX lciaext: <https://orienting.eu/oriont-lcia-ext#>
PREFIX lciext:  <https://orienting.eu/oriont-lci-ext#>
PREFIX rdfs:    <http://www.w3.org/2000/01/rdf-schema#>
"""
def sp(ep, q, t=900):
    r = requests.post(ep, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status(); return r.json()["results"]["bindings"]

def sql(db, q):
    c = psycopg2.connect(host="127.0.0.1", port=55432, dbname=db,
                         user="riddle", password="riddle")
    cur = c.cursor(); cur.execute(q); v = cur.fetchall(); cur.close(); c.close(); return v

ok = True
def check(label, q, sqlq, db="traci"):
    global ok
    b = sp(TR, q)
    a = int(b[0]["c"]["value"]) if b else 0
    e = sql(db, sqlq)[0][0]
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:48s} SPARQL={a:>9,}  SQL={e:>9,}")

print("=" * 86)
print("TRACI STRUCTURE VERIFICATION")
print("=" * 86)
check("Methods", "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a oriont:Method }",
      "SELECT COUNT(*) FROM lcia_method")
check("ImpactCategories",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a oriont:ImpactCategory }",
      "SELECT COUNT(*) FROM lcia_category")
check("Indicators",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a oriont:ImpactCategoryIndicator }",
      "SELECT COUNT(*) FROM lcia_category")
check("Characterisation factors (CF)",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a oriont:CF }",
      "SELECT COUNT(*) FROM lcia_factor")
check("FlowObjects",
      "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a oriont:FlowObject }",
      "SELECT COUNT(DISTINCT flow_id) FROM lcia_factor")
check("EFCategorisations (compartments)",
      "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a oriont:EFCategorisation }",
      "SELECT COUNT(DISTINCT flow_category) FROM lcia_factor WHERE flow_category IS NOT NULL")
check("CF for Global warming",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a oriont:CF ; lciaext:characterisesFlowIn ?cat .
           ?cat rdfs:label "Global warming" }""",
      """SELECT COUNT(*) FROM lcia_factor f JOIN lcia_category c
         ON c.category_id=f.category_id WHERE c.name='Global warming'""")
check("regionalised factors",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f lciaext:hasValidLocation ?l }",
      "SELECT COUNT(*) FROM lcia_factor WHERE location_id IS NOT NULL")


# Locations, source, versions
check("Locations with ISO code",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a oriont:Location ; lciaext:hasLocationCode ?k }",
      "SELECT COUNT(*) FROM lcia_location WHERE code IS NOT NULL")
check("US states (location category)",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l lciaext:hasLocationCategory 'Subdivision/United States of America' }",
      "SELECT COUNT(*) FROM lcia_location WHERE category = 'Subdivision/United States of America'")
check("Locations with coordinates",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l lciaext:hasLatitude ?a ; lciaext:hasLongitude ?b }",
      "SELECT COUNT(*) FROM lcia_location WHERE latitude IS NOT NULL AND longitude IS NOT NULL")
check("Method with source (year)",
      "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a oriont:Method ; lciaext:hasSource ?s . ?s a lciaext:Source ; lciaext:hasSourceYear ?y }",
      "SELECT COUNT(*) FROM lcia_method m JOIN lcia_source s USING (source_id) WHERE s.year IS NOT NULL")
check("Categories with version and change date",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a oriont:ImpactCategory ; lciaext:hasCategoryVersion ?v ; lciaext:hasLastChange ?t }",
      "SELECT COUNT(*) FROM lcia_category WHERE version IS NOT NULL AND last_change IS NOT NULL")
check("regionalised eutrophication factors in US states",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f lciaext:hasValidLocation ?l .
           ?l lciaext:hasLocationCategory 'Subdivision/United States of America' }""",
      """SELECT COUNT(*) FROM lcia_factor f JOIN lcia_location l USING (location_id)
         WHERE l.category = 'Subdivision/United States of America'""")

print()
print("=" * 86)
print("CATEGORIES WITH REFERENCE UNIT")
print("=" * 86)
for r in sp(TR, """SELECT ?n ?u (COUNT(?f) AS ?cnt) WHERE {
      ?cat a oriont:ImpactCategory ; rdfs:label ?n ; lciaext:hasReferenceUnitLabel ?u .
      ?f lciaext:characterisesFlowIn ?cat .
    } GROUP BY ?n ?u ORDER BY DESC(?cnt)"""):
    print(f"   {r['n']['value']:38s} {r['u']['value']:14s} {int(r['cnt']['value']):>8,} factors")

print()
print("=" * 86)
print("FEDERATED JOIN USLCI <-> TRACI  (CQ3 pattern of the paper, UUID instead of name)")
print("=" * 86)
# Climate factors from TRACI
gw = {}
for r in sp(TR, """SELECT ?uuid ?v WHERE {
      ?f a oriont:CF ; ext:hasCFValue ?v ;
         oriont:hasReferenceFlow ?o ; lciaext:characterisesFlowIn ?cat .
      ?cat rdfs:label "Global warming" .
      ?o lciaext:hasFlowUuid ?uuid . }"""):
    gw[r["uuid"]["value"]] = float(r["v"]["value"])
print(f"   TRACI: {len(gw):,} climate factors loaded")

# Outputs of a process from USLCI: PVC roofing membrane, a process with combustion
# emissions ("soybeans, at farm" has only 3 outputs, all without a climate factor,
# and would give a zero total).
PROC = "https://www.lcacommons.gov/data/activity/662f589e-3363-3b4d-92a4-c98f68bc3339"
rows = sp(US, f"""SELECT ?name ?amount ?uuid WHERE {{
      ?e a lciext:Exchange ; lciext:exchangeOf <{PROC}> ;
         lciext:isInput false ; lciext:hasAmount ?amount ;
         lciext:exchangedFlow ?fl .
      ?fl oriont:hasObjectType ?o ; ext:hasFlowName ?name .
      ?o lciext:hasFlowUuid ?uuid . }}""")
print(f"   USLCI: {len(rows)} output flows of the example process")

total, hits = 0.0, []
for r in rows:
    u = r["uuid"]["value"]
    if u in gw:
        c = float(r["amount"]["value"]) * gw[u]
        total += c
        hits.append((r["name"]["value"], float(r["amount"]["value"]), gw[u], c))
print(f"\n   {len(hits)} flows with climate factor:")
for n, a, cf, c in sorted(hits, key=lambda x: -abs(x[3]))[:6]:
    print(f"      {n[:38]:40s} {a:>12.5g} x CF {cf:>7.4g} = {c:>12.5g}")
print(f"\n   AGGREGATED CLIMATE CHANGE IMPACT: {total:.6f} kg CO2 eq")
if not hits:
    print("   !!! NO hit — the join does not work")
    ok = False

print()
print("=" * 86)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 86)
