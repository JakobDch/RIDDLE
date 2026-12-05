# -*- coding: utf-8 -*-
"""Verifies the Open Food Facts VKG against the SQL truth.

Every check asks the same question once in SPARQL (via Ontop) and once
in SQL (directly on Postgres); a deviation is a mapping error. The script also
runs the DPP competency questions, including those whose answer is ambiguous.
"""
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("OFF_SPARQL", "http://127.0.0.1:18130/sparql")
PG = dict(host="127.0.0.1", port=55432, dbname="openfoodfacts",
          user="riddle", password="riddle")

PFX = """
PREFIX xsd:    <http://www.w3.org/2001/XMLSchema#>
PREFIX gs1:    <https://ref.gs1.org/voc/>
PREFIX oriont: <https://orienting.eu/oriont#>
PREFIX ext:    <https://orienting.eu/oriont-ext#>
PREFIX offext: <https://world.openfoodfacts.org/oriont-off-ext#>
PREFIX rdfs:   <http://www.w3.org/2000/01/rdf-schema#>
"""


def sparql(q, t=600):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=t)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


ok = True
n_ok = 0
n_bad = 0


def check(label, sq, sqlq):
    global ok, n_ok, n_bad
    try:
        b = sparql(sq)
        a = int(b[0]["c"]["value"]) if b else 0
    except Exception as e:  # noqa: BLE001
        print(f"[ERROR   ] {label:52s} {str(e)[:60]}")
        ok = False
        n_bad += 1
        return
    e = sql(sqlq)[0][0]
    good = a == e
    ok &= good
    n_ok += good
    n_bad += (not good)
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:52s} SPARQL={a:>9,}  SQL={e:>9,}")


print("=" * 96)
print("OPEN FOOD FACTS -- STRUCTURE VERIFICATION (SPARQL against SQL)")
print("=" * 96)

# Product core
check("Products (gs1:FoodBeverageTobaccoProduct)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a gs1:FoodBeverageTobaccoProduct }",
      "SELECT COUNT(*) FROM off_product")

check("GTIN triples",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:gtin ?g }",
      "SELECT COUNT(*) FROM off_product WHERE code IS NOT NULL")

check("Product names",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:productName ?n }",
      "SELECT COUNT(*) FROM off_product WHERE product_name IS NOT NULL")

check("Ingredient text (gs1:ingredientStatement)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:ingredientStatement ?i }",
      "SELECT COUNT(*) FROM off_product WHERE ingredients_text IS NOT NULL")

check("Establishment code (ESPR facility id)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasPlantCode ?e }",
      "SELECT COUNT(*) FROM off_product WHERE emb_codes IS NOT NULL")

# Brand
check("Brands (gs1:Brand)",
      "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a gs1:Brand }",
      "SELECT COUNT(*) FROM off_brand")

check("Product-brand edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:brand ?b }",
      "SELECT COUNT(*) FROM off_product_brand")

# Packaging
check("Packaging components (gs1:PackagingDetails)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a gs1:PackagingDetails }",
      "SELECT COUNT(*) FROM off_packaging")

check("Product-packaging edges (gs1:packaging)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:packaging ?d }",
      "SELECT COUNT(*) FROM off_packaging")

check("Packaging material nodes",
      "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a gs1:PackagingMaterialDetails }",
      "SELECT COUNT(*) FROM off_packaging")

check("Material statements (tag present)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?m offext:hasMaterialTag ?t }",
      "SELECT COUNT(*) FROM off_packaging WHERE material IS NOT NULL")

check("Packaging weights (measured)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?m offext:hasMaterialWeightGram ?w }",
      "SELECT COUNT(*) FROM off_packaging WHERE weight_measured IS NOT NULL")

# Allergens
# A declared allergen (.../allergen/{tag}) and a trace
# statement (.../trace/{tag}) are separate nodes. In 47,971 cases OFF lists the same
# allergen tag for the same product both as contained and as a trace.
check("Allergen nodes (gs1:AllergenDetails)",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a gs1:AllergenDetails }",
      "SELECT COUNT(*) FROM off_allergen")

check("Allergens twice (contained AND traces, per product)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           { SELECT DISTINCT ?p ?t WHERE {
               ?p gs1:hasAllergen ?a1 , ?a2 .
               ?a1 offext:hasAllergenTag ?t ; offext:isTraceAllergen false .
               ?a2 offext:hasAllergenTag ?t ; offext:isTraceAllergen true } } }""",
      """SELECT COUNT(*) FROM (SELECT code, allergen_tag FROM off_allergen
         GROUP BY code, allergen_tag HAVING COUNT(*) > 1) t""")

check("Nodes with both values (must not exist)",
      """SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
           ?a offext:isTraceAllergen true, false }""",
      "SELECT 0")

check("Allergens: contained (not traces)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           ?a offext:isTraceAllergen false }""",
      "SELECT COUNT(*) FROM off_allergen WHERE is_trace = FALSE")

check("Allergens: traces",
      """SELECT (COUNT(*) AS ?c) WHERE {
           ?a offext:isTraceAllergen true }""",
      "SELECT COUNT(*) FROM off_allergen WHERE is_trace = TRUE")

# Taxonomies
check("Category edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasCategory ?k }",
      "SELECT COUNT(*) FROM off_category")

check("Label edges (certificates)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:packagingMarkedLabelAccreditation ?l }",
      "SELECT COUNT(*) FROM off_label")

check("Origin edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasIngredientOrigin ?o }",
      "SELECT COUNT(*) FROM off_origin")

check("Ingredient edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:containsIngredient ?i }",
      "SELECT COUNT(*) FROM off_ingredient")

# LCIA
check("LCIA results (oriont:LCIAResult)",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a oriont:LCIAResult }",
      "SELECT COUNT(*) FROM off_lcia_result")

check("Product-LCIA edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasLCIAResult ?r }",
      "SELECT COUNT(*) FROM off_lcia_result")

check("Activities with ORIONT life cycle stage",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a oriont:Activity }",
      """SELECT COUNT(*) FROM (SELECT DISTINCT code, phase
         FROM off_lcia_result WHERE lc_stage IS NOT NULL) t""")

check("hasLCStage edges",
      "SELECT (COUNT(*) AS ?c) WHERE { ?a oriont:hasLCStage ?s }",
      """SELECT COUNT(*) FROM (SELECT DISTINCT code, phase
         FROM off_lcia_result WHERE lc_stage IS NOT NULL) t""")

check("LCIA without life cycle stage (packaging+total)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           ?r a oriont:LCIAResult ; offext:hasSourcePhase ?ph .
           FILTER(?ph IN ('packaging','total')) }""",
      "SELECT COUNT(*) FROM off_lcia_result WHERE lc_stage IS NULL")

# Agribalyse
check("Agribalyse references",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasAgribalyseReference ?a }",
      "SELECT COUNT(*) FROM off_agribalyse_link")

check("of which PROXY matches",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:isProxyMatch true }",
      "SELECT COUNT(*) FROM off_agribalyse_link WHERE is_proxy = TRUE")

check("of which exact matches",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:isProxyMatch false }",
      "SELECT COUNT(*) FROM off_agribalyse_link WHERE is_proxy = FALSE")

check("distinct Agribalyse reference products",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?p offext:hasAgribalyseReference ?a }",
      "SELECT COUNT(DISTINCT agb_code) FROM off_agribalyse_link")

# Language tags and detail attributes
check("Product name with language tag of the product language (de)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:productName ?n . FILTER(lang(?n) = 'de') }""",
      "SELECT COUNT(*) FROM off_product WHERE lang = 'de' AND product_name IS NOT NULL")
check("Product name without language tag (rare/unknown language)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:productName ?n . FILTER(lang(?n) = '') }""",
      """SELECT COUNT(*) FROM off_product WHERE product_name IS NOT NULL AND (lang IS NULL OR lang NOT IN
         ('fr','en','de','es','it','nl','pt','pl','ru','nb','sv','cs','bg','fi','th','ro','hr'))""")
check("Product language",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasProductLanguage ?l }",
      "SELECT COUNT(*) FROM off_product WHERE lang IS NOT NULL")
check("Brand statement (original spelling)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasBrandStatement ?b }",
      "SELECT COUNT(*) FROM off_product WHERE brands IS NOT NULL")
check("Net content in ml",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasNetContentValue ?v ; offext:hasNetContentUnit 'ml' }",
      "SELECT COUNT(*) FROM off_product WHERE product_quantity IS NOT NULL AND product_quantity_unit = 'ml'")
check("Number of ingredients",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasIngredientCount ?n }",
      "SELECT COUNT(*) FROM off_product WHERE ingredients_n IS NOT NULL")
check("Last change before 2020",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p offext:lastModified ?t .
           FILTER(?t < "2020-01-01T00:00:00Z"^^xsd:dateTime) }""",
      "SELECT COUNT(*) FROM off_product WHERE last_modified_t < 1577836800")
check("Packaging with food contact",
      "SELECT (COUNT(*) AS ?c) WHERE { ?d offext:isFoodContact true }",
      "SELECT COUNT(*) FROM off_packaging WHERE food_contact = 1")
check("Quantity per packaging unit",
      "SELECT (COUNT(*) AS ?c) WHERE { ?d offext:hasQuantityPerUnitValue ?v }",
      "SELECT COUNT(*) FROM off_packaging WHERE quantity_per_unit_value IS NOT NULL")


# Nutrition + Eco-Score
check("Nutrient nodes (gs1:NutritionMeasurementType)",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a gs1:NutritionMeasurementType }",
      "SELECT COUNT(*) FROM off_nutrient")
check("Products with nutrition facts",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p offext:hasNutrientMeasurement ?n }",
      "SELECT COUNT(DISTINCT code) FROM off_nutrient")
check("Sugar > 50 g per 100 g/ml (gs1:sugarsPerNutrientBasis)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:sugarsPerNutrientBasis ?n .
           ?n gs1:value ?v . FILTER(?v > 50) }""",
      "SELECT COUNT(*) FROM off_nutrient WHERE nutrient = 'sugars' AND value > 50")
check("Energy in kcal (unitCode E14)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p gs1:energyPerNutrientBasis ?n .
           ?n gs1:unitCode 'E14' }""",
      "SELECT COUNT(*) FROM off_nutrient WHERE nutrient = 'energy-kcal'")
check("Sum of salt (gs1:value, rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?p gs1:saltPerNutrientBasis ?n . ?n gs1:value ?v }""",
      "SELECT ROUND(SUM(value::float8)) FROM off_nutrient WHERE nutrient = 'salt'")
check("Per 100 ml",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasNutritionBasis '100ml' }",
      "SELECT COUNT(*) FROM off_nutrition WHERE basis = '100ml'")
check("Eco-Score Status unknown",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasEcoscoreStatus 'unknown' }",
      "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE status = 'unknown'")
check("Palm oil malus (threatened species)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p offext:hasEcoscoreThreatenedSpeciesAdjustment ?v . FILTER(?v < 0) }",
      "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE threatened_species_value < 0")

# Every class and every property
# Class: COUNT(DISTINCT ?s) against SQL distinct subjects. Property: untyped
# COUNT(*) against SQL distinct (subject, object) pairs, so that a predicate
# produced by more than one map (rdfs:label, offext:hasNutrientMeasurement via
# its GS1 sub-properties) is counted without duplicates.
NUTR = {"energy": "'energy-kj','energy-kcal','energy'", "fat": "'fat'",
        "saturatedFat": "'saturated-fat'", "transFat": "'trans-fat'",
        "monounsaturatedFat": "'monounsaturated-fat'",
        "polyunsaturatedFat": "'polyunsaturated-fat'", "cholesterol": "'cholesterol'",
        "carbohydrates": "'carbohydrates'", "sugars": "'sugars'", "starch": "'starch'",
        "fibre": "'fiber'", "protein": "'proteins'", "salt": "'salt'", "sodium": "'sodium'",
        "calcium": "'calcium'", "iron": "'iron'", "potassium": "'potassium'",
        "magnesium": "'magnesium'", "phosphorus": "'phosphorus'", "zinc": "'zinc'",
        "manganese": "'manganese'", "copper": "'copper'", "selenium": "'selenium'",
        "vitaminA": "'vitamin-a'", "vitaminC": "'vitamin-c'", "vitaminD": "'vitamin-d'",
        "vitaminE": "'vitamin-e'", "vitaminK": "'vitamin-k'", "niacin": "'vitamin-pp'"}
P = "off_product WHERE {} IS NOT NULL"
CLASSES = {
    "gs1:FoodBeverageTobaccoProduct": "SELECT COUNT(*) FROM off_product",
    "gs1:Brand": "SELECT COUNT(*) FROM off_brand",
    "gs1:PackagingDetails": "SELECT COUNT(*) FROM off_packaging",
    "gs1:PackagingMaterialDetails": "SELECT COUNT(*) FROM off_packaging",
    "gs1:AllergenDetails": "SELECT COUNT(*) FROM off_allergen",
    "oriont:LCIAResult": "SELECT COUNT(*) FROM off_lcia_result",
    "oriont:Activity": "SELECT COUNT(*) FROM (SELECT DISTINCT code, phase FROM off_lcia_result WHERE lc_stage IS NOT NULL) t",
    "oriont:FlowObject": "SELECT COUNT(DISTINCT agb_code) FROM off_agribalyse_link",
    "gs1:NutritionMeasurementType": "SELECT COUNT(*) FROM off_nutrient",
}
LCS = "SELECT COUNT(*) FROM (SELECT DISTINCT code, phase FROM off_lcia_result WHERE lc_stage IS NOT NULL) t"
PROPS = {
    "gs1:gtin": "SELECT COUNT(*) FROM off_product",
    "rdfs:label": """SELECT (SELECT COUNT(*) FROM off_product WHERE product_name IS NOT NULL)
                   + (SELECT COUNT(*) FROM off_brand WHERE brand_name IS NOT NULL)
                   + (SELECT COUNT(*) FROM (SELECT DISTINCT agb_code, name_fr FROM off_agribalyse_link
                                            WHERE name_fr IS NOT NULL) t)""",
    "gs1:productName": "SELECT COUNT(*) FROM " + P.format("product_name"),
    "gs1:ingredientStatement": "SELECT COUNT(*) FROM " + P.format("ingredients_text"),
    "offext:hasNetContentStatement": "SELECT COUNT(*) FROM " + P.format("quantity"),
    "offext:hasManufacturingPlace": "SELECT COUNT(*) FROM " + P.format("manufacturing_places"),
    "offext:hasPlantCode": "SELECT COUNT(*) FROM " + P.format("emb_codes"),
    "offext:hasEcoscoreGrade": "SELECT COUNT(*) FROM " + P.format("ecoscore_grade"),
    "offext:hasEcoscoreValue": "SELECT COUNT(*) FROM " + P.format("ecoscore_score"),
    "offext:hasNutriscoreGrade": "SELECT COUNT(*) FROM " + P.format("nutriscore_grade"),
    "offext:hasNovaGroup": "SELECT COUNT(*) FROM " + P.format("nova_group"),
    "offext:hasProductLanguage": "SELECT COUNT(*) FROM " + P.format("lang"),
    "offext:hasBrandStatement": "SELECT COUNT(*) FROM " + P.format("brands"),
    "offext:hasNetContentValue": "SELECT COUNT(*) FROM " + P.format("product_quantity"),
    "offext:hasNetContentUnit": "SELECT COUNT(*) FROM " + P.format("product_quantity_unit"),
    "offext:hasIngredientCount": "SELECT COUNT(*) FROM " + P.format("ingredients_n"),
    "offext:lastModified": "SELECT COUNT(*) FROM " + P.format("last_modified_t"),
    "gs1:brandName": "SELECT COUNT(*) FROM off_brand WHERE brand_name IS NOT NULL",
    "gs1:brand": "SELECT COUNT(*) FROM off_product_brand",
    "gs1:packaging": "SELECT COUNT(*) FROM off_packaging",
    "gs1:packagingMaterial": "SELECT COUNT(*) FROM off_packaging",
    "offext:hasPackagingShapeTag": "SELECT COUNT(*) FROM off_packaging WHERE shape IS NOT NULL",
    "offext:hasRecyclingTag": "SELECT COUNT(*) FROM off_packaging WHERE recycling IS NOT NULL",
    "offext:hasNumberOfUnits": "SELECT COUNT(*) FROM off_packaging WHERE number_of_units IS NOT NULL",
    "offext:hasMaterialTag": "SELECT COUNT(*) FROM off_packaging WHERE material IS NOT NULL",
    "offext:hasMaterialWeightGram": "SELECT COUNT(*) FROM off_packaging WHERE weight_measured IS NOT NULL",
    "offext:hasQuantityPerUnitValue": "SELECT COUNT(*) FROM off_packaging WHERE quantity_per_unit_value IS NOT NULL",
    "offext:hasQuantityPerUnitUnit": "SELECT COUNT(*) FROM off_packaging WHERE quantity_per_unit_unit IS NOT NULL",
    "offext:isFoodContact": "SELECT COUNT(*) FROM off_packaging WHERE food_contact IN (0, 1)",
    "gs1:hasAllergen": "SELECT COUNT(*) FROM off_allergen",
    "offext:hasAllergenTag": "SELECT COUNT(*) FROM off_allergen",
    "offext:isTraceAllergen": "SELECT COUNT(*) FROM off_allergen",
    "offext:hasCategory": "SELECT COUNT(*) FROM off_category",
    "gs1:packagingMarkedLabelAccreditation": "SELECT COUNT(*) FROM off_label",
    "offext:hasIngredientOrigin": "SELECT COUNT(*) FROM off_origin",
    "offext:isSoldInCountry": "SELECT COUNT(*) FROM off_country",
    "offext:containsIngredient": "SELECT COUNT(*) FROM off_ingredient",
    "offext:hasLCIAResult": "SELECT COUNT(*) FROM off_lcia_result",
    "offext:hasImpactValue": "SELECT COUNT(*) FROM off_lcia_result WHERE value IS NOT NULL",
    "offext:hasImpactUnit": "SELECT COUNT(*) FROM off_lcia_result",
    "offext:hasIndicatorCode": "SELECT COUNT(*) FROM off_lcia_result",
    "offext:hasSourcePhase": "SELECT COUNT(*) FROM off_lcia_result",
    "oriont:hasLCStage": LCS,
    "ext:hasActivityName": LCS,
    "oriont:hasLCIAResult": "SELECT COUNT(*) FROM off_lcia_result WHERE lc_stage IS NOT NULL",
    "offext:hasAgribalyseReference": "SELECT COUNT(*) FROM off_agribalyse_link",
    "offext:hasAgribalyseCode": "SELECT COUNT(*) FROM off_agribalyse_link",
    "offext:isProxyMatch": "SELECT COUNT(*) FROM off_agribalyse_link",
    "offext:hasDataQualityRating": "SELECT COUNT(*) FROM off_agribalyse_link WHERE dqr IS NOT NULL",
    # nutrition + Eco-Score
    "gs1:value": "SELECT COUNT(*) FROM off_nutrient",
    "gs1:unitCode": "SELECT COUNT(*) FROM off_nutrient WHERE unit_code IS NOT NULL",
    "offext:hasNutrientKey": "SELECT COUNT(*) FROM off_nutrient",
    "offext:hasValueModifier": "SELECT COUNT(*) FROM off_nutrient WHERE modifier IS NOT NULL",
    "offext:hasNutrientMeasurement": "SELECT COUNT(*) FROM off_nutrient",
    "offext:hasNutritionBasis": "SELECT COUNT(*) FROM off_nutrition WHERE basis IS NOT NULL",
    "offext:hasNutritionPreparationState": "SELECT COUNT(*) FROM off_nutrition WHERE preparation IS NOT NULL",
    "offext:hasNoNutritionLabel": "SELECT COUNT(*) FROM off_nutrition WHERE no_nutrition_facts IS NOT NULL",
    "offext:hasEcoscoreStatus": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE status IS NOT NULL",
    "offext:hasEcoscoreOriginsAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE origins_value IS NOT NULL",
    "offext:hasEcoscoreOriginsEPIAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE origins_epi_value IS NOT NULL",
    "offext:hasEcoscoreTransportAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE origins_transportation_value IS NOT NULL",
    "offext:hasEcoscorePackagingAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE packaging_value IS NOT NULL",
    "offext:hasEcoscoreProductionSystemAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE production_system_value IS NOT NULL",
    "offext:hasEcoscoreThreatenedSpeciesAdjustment": "SELECT COUNT(*) FROM off_ecoscore_adjustment WHERE threatened_species_value IS NOT NULL",
}
for g, keys in NUTR.items():
    PROPS[f"gs1:{g}PerNutrientBasis"] = f"SELECT COUNT(*) FROM off_nutrient WHERE nutrient IN ({keys})"

if os.environ.get("OFF_SKIP_FULL") != "1":
    print("-" * 96)
    print("ALL CLASSES AND PROPERTIES")
    for c, q in CLASSES.items():
        check(f"class {c}", f"SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{ ?s a {c} }}", q)
    for pr, q in PROPS.items():
        check(f"prop  {pr}", f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {pr} ?o }}", q)

print("=" * 96)
print(f"STRUCTURE: {n_ok} OK / {n_bad} errors")
print("=" * 96)

# Competency questions
print()
print("=" * 96)
print("COMPETENCY QUESTIONS (DPP)")
print("=" * 96)


cq = [
    ("CQ1  Product passport: identity + packaging material + recycling",
     """SELECT ?gtin ?name ?mat ?rec WHERE {
          ?p a gs1:FoodBeverageTobaccoProduct ; gs1:gtin ?gtin ;
             gs1:productName ?name ; gs1:packaging ?d .
          ?d offext:hasRecyclingTag ?rec ; gs1:packagingMaterial ?m .
          ?m offext:hasMaterialTag ?mat .
        } LIMIT 5"""),

    ("CQ2  CO2 per life cycle stage (ORIONT)",
     """SELECT ?stage ?v WHERE {
          ?p gs1:gtin ?g ; offext:hasLCIAResult ?r .
          ?r offext:hasIndicatorCode 'co2' ; offext:hasImpactValue ?v .
          ?a oriont:hasLCIAResult ?r ; oriont:hasLCStage ?stage .
        } LIMIT 8"""),

    ("CQ3  AMBIG: footprint for a PROXY match (value does not refer to the product)",
     """SELECT ?gtin ?name ?v WHERE {
          ?p gs1:gtin ?gtin ; gs1:productName ?name ;
             offext:isProxyMatch true ; offext:hasLCIAResult ?r .
          ?r offext:hasIndicatorCode 'co2' ; offext:hasSourcePhase 'total' ;
             offext:hasImpactValue ?v .
        } LIMIT 5"""),

    ("CQ4  ANTI-JOIN: packaging without material statement",
     """SELECT (COUNT(*) AS ?c) WHERE {
          ?p gs1:packaging ?d . ?d gs1:packagingMaterial ?m .
          FILTER NOT EXISTS { ?m offext:hasMaterialTag ?t } }"""),

    ("CQ5  Organic-certified products with origin statement",
     """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
          ?p gs1:packagingMarkedLabelAccreditation ?l ;
             offext:hasIngredientOrigin ?o .
          FILTER(CONTAINS(STR(?l), 'organic')) }"""),

    ("CQ6  AMBIG: 'packaging CO2' has NO ORIONT stage",
     """SELECT ?gtin ?v WHERE {
          ?p gs1:gtin ?gtin ; offext:hasLCIAResult ?r .
          ?r offext:hasSourcePhase 'packaging' ; offext:hasIndicatorCode 'co2' ;
             offext:hasImpactValue ?v .
          FILTER NOT EXISTS { ?a oriont:hasLCIAResult ?r } }
        LIMIT 5"""),

    ("CQ7  One reference product, many real products (collision)",
     """SELECT ?agb (COUNT(DISTINCT ?p) AS ?n) WHERE {
          ?p offext:hasAgribalyseReference ?agb }
        GROUP BY ?agb ORDER BY DESC(?n) LIMIT 5"""),
]

for label, q in cq:
    try:
        b = sparql(q)
        print(f"\n[{'OK ' if b else 'EMPTY'}] {label}  -> {len(b)} row(s)")
        for row in b[:5]:
            print("        " + " | ".join(
                f"{k}={row[k]['value'][:46]}" for k in sorted(row)))
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"\n[ERROR] {label}: {str(e)[:120]}")

print()
print("=" * 96)
print("TOTAL:", "ALL STRUCTURE CHECKS OK" if ok else "ERRORS PRESENT")
print("=" * 96)
sys.exit(0 if ok else 1)
