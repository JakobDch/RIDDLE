# -*- coding: utf-8 -*-
"""Verifies Agribalyse + demonstrates the alignment case against TRACI."""
import requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

AG = "http://127.0.0.1:18171/sparql"
TR = "http://127.0.0.1:18170/sparql"
PFX = """
PREFIX oriont:  <https://orienting.eu/oriont#>
PREFIX ext:     <https://orienting.eu/oriont-ext#>
PREFIX agriext: <https://orienting.eu/oriont-agri-ext#>
PREFIX lciaext: <https://orienting.eu/oriont-lcia-ext#>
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
def check(label, q, sqlq):
    global ok
    b = sp(AG, q); a = int(b[0]["c"]["value"]) if b else 0
    e = sql("agribalyse", sqlq)[0][0]
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:46s} SPARQL={a:>9,}  SQL={e:>9,}")

print("=" * 84)
print("AGRIBALYSE STRUCTURE VERIFICATION")
print("=" * 84)
check("FoodProducts", "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a agriext:FoodProduct }",
      "SELECT COUNT(*) FROM agb_product")
check("ImpactCategories",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a oriont:ImpactCategory }",
      "SELECT COUNT(*) FROM agb_impact_category")
# ORIONT ships 7 predefined LCStage individuals (Design-R&D, Manufacturing,
# End-of-life, ...), so the count is filtered on the Agribalyse instances.
check("LCStages (from data)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
           ?s a oriont:LCStage .
           FILTER(STRSTARTS(STR(?s), "https://agribalyse.ademe.fr/")) }""",
      "SELECT COUNT(*) FROM agb_stage")
check("Ingredients", "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a agriext:Ingredient }",
      "SELECT COUNT(*) FROM agb_ingredient")
check("Results total (all levels)",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a agriext:CharacterisedResult }",
      """SELECT (SELECT COUNT(*) FROM agb_product_impact)
              +(SELECT COUNT(*) FROM agb_product_stage_impact)
              +(SELECT COUNT(*) FROM agb_ingredient_impact)""")
check("  of which per life cycle stage",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r agriext:forLifeCycleStage ?s }",
      "SELECT COUNT(*) FROM agb_product_stage_impact")
# Results without a stage exist on two levels, product total and ingredient;
# only the product level carries resultOf.
check("Climate change results (product level)",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
           ?r a agriext:CharacterisedResult ;
              agriext:resultOf ?p ;
              agriext:forImpactCategory <https://agribalyse.ademe.fr/data/impactcategory/climate_change> .
           FILTER NOT EXISTS { ?r agriext:forLifeCycleStage ?s } }""",
      "SELECT COUNT(*) FROM agb_product_impact WHERE category_code='climate_change'")

# toxicity categories, DQR criteria, ingredient links
IC = "https://agribalyse.ademe.fr/data/impactcategory/"
for cat in ("human_toxicity_cancer", "human_toxicity_noncancer"):
    check(f"Product results {cat}",
          f"""SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {{ ?r agriext:resultOf ?p ;
               agriext:forImpactCategory <{IC}{cat}> . FILTER NOT EXISTS {{ ?r agriext:forLifeCycleStage ?s }} }}""",
          f"SELECT COUNT(*) FROM agb_product_impact WHERE category_code = '{cat}'")
check("Stage results eutrophication_marine",
      f"SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {{ ?r agriext:forLifeCycleStage ?s ; agriext:forImpactCategory <{IC}eutrophication_marine> }}",
      "SELECT COUNT(*) FROM agb_product_stage_impact WHERE category_code = 'eutrophication_marine'")
check("Products with stage results (incl. codes 1-6)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?r agriext:resultOf ?p ; agriext:forLifeCycleStage ?s . ?p a agriext:FoodProduct }",
      "SELECT COUNT(*) FROM agb_product")
check("Ingredient results with ingredient link",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r agriext:resultOfIngredient ?i . ?i a agriext:Ingredient }",
      "SELECT COUNT(*) FROM agb_ingredient_impact")
check("Air freight (boolean true)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p agriext:isAirFreighted true }",
      "SELECT COUNT(*) FROM agb_product WHERE code_avion = '1'")
check("DQR criteria (P, TiR, GR, TeR)",
      """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p agriext:hasDqrPrecision ?a ;
           agriext:hasDqrTimeRepresentativeness ?b ; agriext:hasDqrGeographicalRepresentativeness ?g ;
           agriext:hasDqrTechnologicalRepresentativeness ?t }""",
      "SELECT COUNT(*) FROM agb_product WHERE dqr_p IS NOT NULL AND dqr_tir IS NOT NULL AND dqr_gr IS NOT NULL AND dqr_ter IS NOT NULL")
b = sp(AG, f"SELECT (SUM(?v) AS ?c) WHERE {{ ?r agriext:resultOf ?p ; agriext:forImpactCategory <{IC}human_toxicity_cancer> ; agriext:hasResultValue ?v . FILTER NOT EXISTS {{ ?r agriext:forLifeCycleStage ?s }} }}")
a = float(b[0]["c"]["value"]); e = float(sql("agribalyse", "SELECT SUM(value) FROM agb_product_impact WHERE category_code = 'human_toxicity_cancer'")[0][0])
good = abs(a - e) <= 1e-9 * max(1.0, abs(e)); ok &= good
print(f"[{'OK ' if good else 'MISMATCH'}] {'Sum human_toxicity_cancer (aggregation)':46s} SPARQL={a:.6e}  SQL={e:.6e}")

print()
print("=" * 84)
print("DOMAIN: most climate-intensive products (French labels!)")
print("=" * 84)
for r in sp(AG, """
  SELECT ?name ?v WHERE {
    ?p a agriext:FoodProduct ; ext:hasActivityName ?name .
    ?res agriext:resultOf ?p ;
         agriext:forImpactCategory <https://agribalyse.ademe.fr/data/impactcategory/climate_change> ;
         agriext:hasResultValue ?v .
    FILTER NOT EXISTS { ?res agriext:forLifeCycleStage ?s }
  } ORDER BY DESC(?v) LIMIT 6"""):
    print(f"   {r['name']['value'][:52]:54s} {float(r['v']['value']):>9.2f} kg CO2 eq")

print()
print("=" * 84)
print("LIFE CYCLE STAGES: where does the footprint arise?")
print("=" * 84)
for r in sp(AG, """
  SELECT ?stage (SUM(?v) AS ?total) WHERE {
    ?res agriext:forLifeCycleStage ?st ;
         agriext:forImpactCategory <https://agribalyse.ademe.fr/data/impactcategory/climate_change> ;
         agriext:hasResultValue ?v .
    ?st rdfs:label ?stage . FILTER(LANG(?stage)="en")
  } GROUP BY ?stage ORDER BY DESC(?total)"""):
    print(f"   {r['stage']['value']:28s} {float(r['total']['value']):>12,.0f} kg CO2 eq (sum)")

print()
print("=" * 84)
print("ALIGNMENT CASE: same environmental impact, two methods, NO key join")
print("=" * 84)
ag = sp(AG, """SELECT ?en ?fr ?u WHERE {
    ?c a oriont:ImpactCategory ; rdfs:label ?en ; agriext:hasCategoryNameFrench ?fr ;
       agriext:hasCategoryUnit ?u . FILTER(LANG(?en)="en") } ORDER BY ?en""")
tr = sp(TR, """SELECT ?n ?u WHERE {
    ?c a oriont:ImpactCategory ; rdfs:label ?n ; lciaext:hasReferenceUnitLabel ?u }""")
trmap = {r["n"]["value"]: r["u"]["value"] for r in tr}
print(f"   Agribalyse (EF 3.0): {len(ag)} categories | TRACI 2.2: {len(trmap)} categories\n")
print(f"   {'EF category (EN)':38s} {'Unit':16s} {'TRACI counterpart':28s}")
print("   " + "-" * 84)
MANUAL = {"Climate change": "Global warming",
          "Ozone depletion": "Ozone depletion",
          "Acidification": "Acidification",
          "Eutrophication, freshwater": "Eutrophication (Freshwater)",
          "Eutrophication, marine": "Eutrophication (Marine)",
          "Ecotoxicity, freshwater": "Freshwater ecotoxicity",
          "Human toxicity, cancer": "Human health - cancer",
          "Human toxicity, non-cancer": "Human health - non-cancer",
          "Particulate matter": "Human health - particulate matter",
          "Photochemical ozone formation": "Smog formation"}
n_match = 0
for r in ag:
    en, u = r["en"]["value"], r["u"]["value"]
    t = MANUAL.get(en)
    if t and t in trmap:
        n_match += 1
        same = "same unit" if u == trmap[t] else f"!= {trmap[t]}"
        print(f"   {en[:36]:38s} {u[:14]:16s} {t[:26]:28s} {same}")
    else:
        print(f"   {en[:36]:38s} {u[:14]:16s} {'— no counterpart —':28s}")
print(f"\n   {n_match} of {len(ag)} EF categories have a TRACI counterpart.")
print("   The comparison is ONLY possible semantically (different methods,")
print("   different names, partly different units) — exactly the")
print("   alignment case this dataset is meant to represent in the benchmark.")

print()
print("=" * 84)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 84)
