# -*- coding: utf-8 -*-
"""Verifies ghg_factors and the cross-registry comparison."""
import requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

EP = "http://127.0.0.1:18172/sparql"
PFX = """
PREFIX ecfo:  <https://w3id.org/ecfo#>
PREFIX ecfox: <https://w3id.org/ecfo-ext#>
PREFIX rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
"""
def sp(q, t=900):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status(); return r.json()["results"]["bindings"]

def sql(q):
    c = psycopg2.connect(host="127.0.0.1", port=55432, dbname="ghg",
                         user="riddle", password="riddle")
    cur = c.cursor(); cur.execute(q); v = cur.fetchall(); cur.close(); c.close(); return v

ok = True
def check(label, q, sqlq):
    global ok
    b = sp(q); a = int(b[0]["c"]["value"]) if b else 0
    e = sql(sqlq)[0][0]
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:44s} SPARQL={a:>8,}  SQL={e:>8,}")

print("=" * 82)
print("GHG-FACTORS STRUCTURE VERIFICATION")
print("=" * 82)
check("Registries", "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a ecfox:Registry }",
      "SELECT COUNT(*) FROM ghg_registry")
check("Emission factors total",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a ecfo:EmissionConversionFactor }",
      "SELECT COUNT(*) FROM ghg_factor WHERE (level_4 IS NULL OR level_4 <> 'Grid Gross Loss (%)')")
check("  of which DEFRA",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a ecfo:EmissionConversionFactor ;
              ecfox:publishedIn <https://w3id.org/ecfo/data/registry/DEFRA> }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE registry_code='DEFRA'")
check("  of which EPA",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a ecfo:EmissionConversionFactor ;
              ecfox:publishedIn <https://w3id.org/ecfo/data/registry/EPA> }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE registry_code='EPA' AND (level_4 IS NULL OR level_4 <> 'Grid Gross Loss (%)')")
# "Scope 1/2/3" are ECFO's own ecfo:Scope1/2/3,
# "Outside of Scopes" has its own IRI -> ecfo:Scope has exactly 4 instances.
check("Scopes (ecfo:Scope, all)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ecfo:Scope }",
      "SELECT COUNT(DISTINCT scope) FROM ghg_factor WHERE scope IS NOT NULL")
check("Target compounds (CO2e, CH4, ...)",
      "SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE { ?c2 a ecfo:ChemicalCompound }",
      "SELECT COUNT(DISTINCT target_gas) FROM ghg_factor WHERE target_gas IS NOT NULL")
check("Global Warming Potentials",
      "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a ecfox:GlobalWarmingPotential }",
      "SELECT COUNT(*) FROM ghg_gwp")
check("Factors with scope 1",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfo:hasScope ecfo:Scope1 }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE scope='Scope 1'")

# EPA tables parsed position by position
check("EPA Tab. 3: vehicle type x model year (single years included)",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:hasCategoryLevel1 "Mobile Combustion CH4 and N2O for On-Road Gasoline Vehicles" ;
              ecfox:hasCategoryLevel2 ?veh ; ecfox:hasCategoryLevel3 ?year }""",
      """SELECT COUNT(*) FROM ghg_factor WHERE level_1 =
           'Mobile Combustion CH4 and N2O for On-Road Gasoline Vehicles'
           AND level_2 IS NOT NULL AND level_3 IS NOT NULL""")
check("EPA Tab. 6: non-baseload factors distinguishable",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:hasCategoryLevel1 "Electricity" ;
              ecfox:hasCategoryLevel2 "Non-Baseload Emission Factors" }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE level_1='Electricity' AND level_2='Non-Baseload Emission Factors'")
check("EPA Tab. 2/8/10: factors with activity unit",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:publishedIn <https://w3id.org/ecfo/data/registry/EPA> ; ecfo:hasSourceUnit ?u }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE registry_code='EPA' AND activity_unit IS NOT NULL")
check("EPA: GWP tables not typed as emission factors",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a ecfo:EmissionConversionFactor ; ecfox:hasCategoryLevel1 ?l .
           FILTER(STRSTARTS(?l, "Global Warming Potential")) }""",
      "SELECT 0")
check("EPA Tab. 9: waste factors in t CO2e per short ton",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfo:hasTargetUnit <https://w3id.org/ecfo/data/unit/Metric%20Tons%20CO2e%20%2F%20Short%20Ton%20Material> ;
              ecfo:hasEmissionTarget <https://w3id.org/ecfo/data/compound/CO2e> }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE ghg_unit = 'Metric Tons CO2e / Short Ton Material'")

# DEFRA v1.2, flat file vs full set, grid gross loss
check("Factors with scope 'Outside of Scopes'",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfo:hasScope <https://w3id.org/ecfo/data/scope/Outside%20of%20Scopes> }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE scope='Outside of Scopes'")
check("DEFRA v1.2: factors with value 0",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:publishedIn <https://w3id.org/ecfo/data/registry/DEFRA> ; rdf:value ?v .
           FILTER(?v = 0) }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE registry_code='DEFRA' AND value = 0")
check("DEFRA v1.2: factors without value",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:publishedIn <https://w3id.org/ecfo/data/registry/DEFRA> .
           FILTER NOT EXISTS { ?f rdf:value ?v } }""",
      "SELECT COUNT(*) FROM ghg_factor WHERE registry_code='DEFRA' AND value IS NULL")
# Grid gross loss rows are no emission factors; the value
# sits only on the eGRID subregion resource (data/source/{level_3}) under
# ecfox:hasGridGrossLossFraction -- no rdf:value, no class, no factor resource.
check("EPA Tab. 6: Grid Gross Loss as factor rows (none)",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f ecfox:hasCategoryLevel4 "Grid Gross Loss (%)" }""",
      "SELECT 0")
check("EPA Tab. 6: ecfox:hasGridGrossLossFraction",
      "SELECT (COUNT(*) AS ?c) WHERE { ?f ecfox:hasGridGrossLossFraction ?v }",
      "SELECT COUNT(*) FROM ghg_factor WHERE level_4='Grid Gross Loss (%)' AND value IS NOT NULL")
check("EPA Tab. 6: grid gross loss subjects = eGRID subregions",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s ecfox:hasGridGrossLossFraction ?v .
           ?f ecfo:hasEmissionSource ?s ; ecfox:hasCategoryLevel1 "Electricity" }""",
      "SELECT COUNT(DISTINCT level_3) FROM ghg_factor WHERE level_4='Grid Gross Loss (%)' AND value IS NOT NULL")
check("EPA Tab. 6: grid gross loss subjects typed / with rdf:value (none)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s ecfox:hasGridGrossLossFraction ?v .
           { ?s a ?t } UNION { ?s rdf:value ?x } }""",
      "SELECT 0")
# Predicates produced by more than one TriplesMap: untyped COUNT(*) vs rows
check("ecfo:hasScope (2 maps), COUNT(*)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?f ecfo:hasScope ?s }",
      "SELECT COUNT(*) FROM ghg_factor WHERE scope IS NOT NULL")
check("rdf:type ecfo:Scope (2 maps), COUNT(*)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a ecfo:Scope }",
      "SELECT COUNT(DISTINCT scope) FROM ghg_factor WHERE scope IS NOT NULL")
check("rdfs:label (8 maps), COUNT(*)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s rdfs:label ?l }",
      """SELECT (SELECT COUNT(*) FROM ghg_registry WHERE name IS NOT NULL)
              + (SELECT COUNT(*) FROM ghg_factor WHERE level_3 IS NOT NULL AND ghg_unit IS NOT NULL)
              + (SELECT COUNT(DISTINCT level_3) FROM ghg_factor)
              + (SELECT COUNT(DISTINCT target_gas) FROM ghg_factor)
              + (SELECT COUNT(DISTINCT scope) FROM ghg_factor)
              + (SELECT COUNT(DISTINCT u) FROM (SELECT activity_unit u FROM ghg_factor
                   UNION SELECT ghg_unit FROM ghg_factor) x)
              + (SELECT COUNT(*) FROM ghg_gwp)""")
check("qudt:abbreviation (2 maps), COUNT(*)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s <http://qudt.org/schema/qudt/abbreviation> ?l }",
      """SELECT COUNT(DISTINCT u) FROM (SELECT activity_unit u FROM ghg_factor
              UNION SELECT ghg_unit FROM ghg_factor) x""")

print()
print("=" * 82)
print("DEFRA CATEGORY HIERARCHY (four levels)")
print("=" * 82)
for r in sp("""SELECT ?l1 (COUNT(?f) AS ?n) WHERE {
      ?f ecfox:publishedIn <https://w3id.org/ecfo/data/registry/DEFRA> ;
         ecfox:hasCategoryLevel1 ?l1 .
    } GROUP BY ?l1 ORDER BY DESC(?n) LIMIT 8"""):
    print(f"   {r['l1']['value'][:46]:48s} {int(r['n']['value']):>6,}")

print()
print("=" * 82)
print("REGISTRY COMPARISON: same fuel, two sources")
print("=" * 82)
rows = sp("""SELECT ?fuel ?reg ?v ?unit ?gas WHERE {
      ?f ecfo:hasEmissionSource ?src ; rdf:value ?v ;
         ecfox:publishedIn ?r ; ecfox:hasCategoryLevel3 ?fuel .
      OPTIONAL { ?f ecfo:hasTargetUnit ?u . ?u rdfs:label ?unit }
      OPTIONAL { ?f ecfo:hasEmissionTarget ?t . ?t rdfs:label ?gas }
      ?r ecfox:hasRegistryName ?reg .
      VALUES ?fuel { "Butane" "Propane" "Natural Gas" "Diesel" }
    } ORDER BY ?fuel ?reg LIMIT 14""")
print(f"   {len(rows)} hits:")
for r in rows:
    reg = "DEFRA" if "UK" in r["reg"]["value"] else "EPA"
    print(f"   {r['fuel']['value'][:16]:18s} {reg:7s} {float(r['v']['value']):>12.4f} "
          f"{r.get('unit',{}).get('value','-')[:26]:28s} {r.get('gas',{}).get('value','-')}")
if not rows:
    print("   !!! no shared fuel names found")

print()
print("=" * 82)
print("GWP DISCREPANCY (EPA uses AR5, TRACI in ../traci uses AR4)")
print("=" * 82)
for r in sp("""SELECT ?gas ?v WHERE {
      ?g a ecfox:GlobalWarmingPotential ; ecfox:hasGas ?gas ; ecfox:hasGwpValue ?v }
    ORDER BY ?gas"""):
    print(f"   {r['gas']['value']:8s} GWP100 = {float(r['v']['value']):>7.1f}   "
          f"(TRACI/AR4: CH4=25, N2O=298)")

print()
print("=" * 82)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 82)
