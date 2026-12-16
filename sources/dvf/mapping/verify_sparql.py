# -*- coding: utf-8 -*-
"""Verifies the DVF VKG via SPARQL against the SQL ground truth.

Usage:  python3 verify_sparql.py
"""
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("DVF_ENDPOINT", "http://127.0.0.1:18141/sparql")
# Whole-table checks scan the 7.3-million-row table, so they only run with
# DVF_FULL=1; the default run checks code lists,
# samples and one commune (indexed paths only).
FULL = os.environ.get("DVF_FULL") == "1"
PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", 55432)),
          dbname="dvf", user="riddle", password="riddle")

PFX = """
PREFIX dvf:     <https://w3id.org/benchmark/dvf#>
PREFIX realign: <https://w3id.org/benchmark/real-estate-alignment#>
PREFIX geo:     <http://www.opengis.net/ont/geosparql#>
PREFIX skos:    <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs:    <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:     <http://www.w3.org/2001/XMLSchema#>
"""

_conn = None


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    global _conn
    if _conn is None:
        _conn = psycopg2.connect(**PG)
    cur = _conn.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    return v


def one(rows, key="c"):
    if not rows:
        return 0
    return rows[0][key]["value"]


RESULTS = []


def check(label, sq, qq, numeric=True, tol=0.01):
    """Compares ONE scalar from SPARQL with ONE from SQL."""
    sp = one(sparql(sq))
    dbv = sql(qq)[0][0]
    if numeric:
        a, b = float(sp or 0), float(dbv or 0)
        ok = abs(a - b) <= tol
        shown = (f"SPARQL={a:,.2f}  SQL={b:,.2f}" if a % 1 or b % 1
                 else f"SPARQL={int(a):,}  SQL={int(b):,}")
    else:
        ok = str(sp) == str(dbv)
        shown = f"SPARQL={sp}  SQL={dbv}"
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'FAIL'}] {label:58s} {shown}")
    return ok


def check_true(label, cond, detail=""):
    RESULTS.append(bool(cond))
    print(f"[{'OK ' if cond else 'FAIL'}] {label:58s} {detail}")
    return cond


print("=" * 104)
print("DVF — STRUCTURE VERIFICATION (SPARQL via Ontop vs. SQL ground truth)")
print("=" * 104)

if FULL:
    # 1-2. core entities
    check("Mutations in total",
          "SELECT (COUNT(*) AS ?c) WHERE { ?m a dvf:Mutation }",
          "SELECT COUNT(*) FROM dvf_mutation")
    check("Raw rows (dispositions) in total",
          "SELECT (COUNT(*) AS ?c) WHERE { ?d a dvf:Disposition }",
          "SELECT COUNT(*) FROM dvf_disposition")

    # 3-4. transaction count per year
    for y in (2023, 2024):
        check(f"Mutations year {y}",
              f"SELECT (COUNT(*) AS ?c) WHERE {{ ?m a dvf:Mutation ; "
              f"dvf:vintage \"{y}\"^^xsd:gYear }}",
              f"SELECT COUNT(*) FROM dvf_mutation WHERE annee={y}")

    # 5-6. price aggregates: the two readings
    check("Price sum 2023 over MUTATIONS (correct)",
          "SELECT (SUM(?v) AS ?c) WHERE { ?m a dvf:Mutation ; dvf:landValue ?v ; "
          "dvf:vintage \"2023\"^^xsd:gYear }",
          "SELECT SUM(valeur_fonciere) FROM dvf_mutation WHERE annee=2023")
    check("Price sum 2023 over ROWS (the trap)",
          "SELECT (SUM(?v) AS ?c) WHERE { ?d a dvf:Disposition ; dvf:landValue ?v ; "
          "dvf:vintage \"2023\"^^xsd:gYear }",
          "SELECT SUM(valeur_fonciere) FROM dvf_disposition WHERE annee=2023")

    # 7. the ratio mutation : row
    rows_sp = float(one(sparql(
        "SELECT (SUM(?n) AS ?c) WHERE { ?m a dvf:Mutation ; dvf:rowCount ?n }")))
    rows_sql = float(sql("SELECT SUM(n_lignes) FROM dvf_mutation")[0][0])
    disp_sql = float(sql("SELECT COUNT(*) FROM dvf_disposition")[0][0])
    check_true("Sum rowCount == number of dispositions",
               abs(rows_sp - rows_sql) < 1 and abs(rows_sql - disp_sql) < 1,
               f"SPARQL={rows_sp:,.0f}  SQL={rows_sql:,.0f}  disp={disp_sql:,.0f}")

    # 8. mutations whose price is repeated across rows
    check("Mutations with repeated price (n_lignes>1)",
          "SELECT (COUNT(*) AS ?c) WHERE { ?m dvf:priceIsRepeatedAcrossRows true }",
          "SELECT COUNT(*) FROM dvf_mutation WHERE n_lignes>1")
    check("Mutations with exactly ONE row",
          "SELECT (COUNT(*) AS ?c) WHERE { ?m dvf:priceIsRepeatedAcrossRows false }",
          "SELECT COUNT(*) FROM dvf_mutation WHERE n_lignes=1")

    # 9. price per mutation is constant (basic assumption of the model)
    multi = sql("""SELECT COUNT(*) FROM (
                     SELECT id_mutation FROM dvf_disposition
                     WHERE valeur_fonciere IS NOT NULL
                     GROUP BY id_mutation HAVING COUNT(DISTINCT valeur_fonciere) > 1) x""")[0][0]
    check_true("No mutation carries >1 distinct price (model assumption)",
               multi == 0, f"mutations with several prices: {multi}")

    # 10. NUTS resolution
    check("Départements with NUTS3 IRI",
          "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a dvf:Departement ; "
          "realign:nutsRegion ?n }",
          "SELECT COUNT(*) FROM dvf_departement WHERE nuts3_code IS NOT NULL")
    # NUTS3 and NUTS1 hang off the mutation (FR is 100 % valid on both
    # levels), so the distinct count is the sum of both levels.
    check("distinct NUTS regions over mutations (NUTS3 + NUTS1)",
          "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?m a dvf:Mutation ; "
          "realign:nutsRegion ?n }",
          """SELECT (SELECT COUNT(DISTINCT d.nuts3_code) FROM dvf_mutation m
                     JOIN dvf_departement d ON d.code_departement=m.code_departement)
                  + (SELECT COUNT(DISTINCT d.nuts1_code) FROM dvf_mutation m
                     JOIN dvf_departement d ON d.code_departement=m.code_departement)""")
    check("Mutations WITH NUTS anchor (join completeness)",
          "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a dvf:Mutation ; "
          "realign:nutsRegion ?n }",
          """SELECT COUNT(*) FROM dvf_mutation m
             JOIN dvf_departement d ON d.code_departement=m.code_departement""")

    # 11. geometry
    check("Parcels with geometry",
          "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a geo:Geometry ; geo:asWKT ?w }",
          """SELECT COUNT(DISTINCT id_parcelle) FROM dvf_disposition
             WHERE id_parcelle IS NOT NULL AND longitude IS NOT NULL
               AND latitude IS NOT NULL""")
    wkt = sparql("SELECT ?w WHERE { ?g a geo:Geometry ; geo:asWKT ?w } LIMIT 200")
    bad = [b["w"]["value"] for b in wkt
           if not (b["w"]["value"].startswith("POINT(")
                   and b["w"]["value"].endswith(")")
                   and len(b["w"]["value"][6:-1].split()) == 2)]
    typed = all(b["w"].get("datatype", "").endswith("wktLiteral") for b in wkt)
    check_true("WKT well-formed + typed as geo:wktLiteral",
               not bad and typed and len(wkt) == 200,
               f"{len(wkt)} checked, {len(bad)} defective, typed={typed}")


# 12. code lists
check("nature_mutation concepts (SKOS)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a dvf:NatureMutation }",
      "SELECT COUNT(*) FROM dvf_nature_mutation")
check("type_local concepts (SKOS)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a dvf:TypeLocal }",
      "SELECT COUNT(*) FROM dvf_type_local")
if FULL:
  check("Mutations of category 'Vente'",
      "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a dvf:Mutation ; dvf:hasNature "
      "<https://w3id.org/benchmark/dvf/code/nature-mutation/Vente> }",
      "SELECT COUNT(*) FROM dvf_mutation WHERE nature_mutation='Vente'")
lbl = sparql("""SELECT ?l WHERE {
    <https://w3id.org/benchmark/dvf/code/nature-mutation/Vente> skos:prefLabel ?l .
    FILTER(LANG(?l)='en') }""")
check_true("Code list resolves (Vente -> 'Sale'@en)",
           lbl and lbl[0]["l"]["value"] == "Sale",
           f"prefLabel@en={lbl[0]['l']['value'] if lbl else 'MISSING'}")
check("skos:prefLabel untyped (fr + en, both code lists)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k skos:prefLabel ?l }",
      """SELECT (SELECT COUNT(label_fr) + COUNT(label_en) FROM dvf_nature_mutation)
              + (SELECT COUNT(type_local) + COUNT(label_en) FROM dvf_type_local)""")

if FULL:
    # 13. parcels / communes
    check("distinct cadastral parcels",
          "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a dvf:CadastralParcel }",
          "SELECT COUNT(DISTINCT id_parcelle) FROM dvf_disposition "
          "WHERE id_parcelle IS NOT NULL")
    check("distinct communes",
          "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a dvf:Commune }",
          "SELECT COUNT(DISTINCT code_commune) FROM dvf_disposition "
          "WHERE code_commune IS NOT NULL")

# 14. spot check against the raw file
# One concrete mutation, value drawn independently from the DB and found
# again in the graph. Catches IRI/datatype errors that aggregates swallow.
sample = sql("""SELECT id_mutation, valeur_fonciere, n_lignes
                FROM dvf_mutation
                WHERE valeur_fonciere IS NOT NULL AND n_lignes >= 3
                ORDER BY id_mutation LIMIT 1""")[0]
mid, mval, mrows = sample
got = sparql(f"""SELECT ?v ?n WHERE {{
    <https://w3id.org/benchmark/dvf/data/mutation/{mid}> dvf:landValue ?v ;
        dvf:rowCount ?n }}""")
check_true(f"Spot check {mid} (price+rows)",
           got and abs(float(got[0]["v"]["value"]) - float(mval)) < 0.01
           and int(got[0]["n"]["value"]) == mrows,
           f"SPARQL={got[0]['v']['value'] if got else '-'}/{got[0]['n']['value'] if got else '-'}"
           f"  SQL={mval}/{mrows}")
# The dispositions of the mutation carry the same price.
disp = sparql(f"""SELECT (COUNT(?d) AS ?c) WHERE {{
    ?d dvf:dispositionOf <https://w3id.org/benchmark/dvf/data/mutation/{mid}> }}""")
check_true(f"  -> {mrows} dispositions hang off the mutation",
           int(one(disp)) == mrows, f"SPARQL={one(disp)}  SQL={mrows}")

# 15. alignment: the mutation is a PropertyTransaction
if FULL:
  check("visible via the alignment (realign:transactionPrice)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?m a dvf:Mutation ; "
      "realign:transactionPrice ?v ; realign:registerJurisdiction \"FR\" }",
      "SELECT COUNT(*) FROM dvf_mutation WHERE valeur_fonciere IS NOT NULL")

  # 15b. alignment on the mutation only
  # Untyped COUNT(*) per predicate against SQL rows: catches subproperty
  # inference from the row (dvf:landValue/mutationDate on dvf:Disposition)
  # and Ontop's ungrouped COUNT with several maps per subject.
  check("realign:transactionPrice untyped (mutation only)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t realign:transactionPrice ?v }",
      "SELECT COUNT(*) FROM dvf_mutation WHERE valeur_fonciere IS NOT NULL")
  check("realign:transactionDate untyped (mutation only)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t realign:transactionDate ?v }",
      "SELECT COUNT(*) FROM dvf_mutation WHERE date_mutation IS NOT NULL")
  check("realign:PropertyTransaction == mutations",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a realign:PropertyTransaction }",
      "SELECT COUNT(*) FROM dvf_mutation")
  check("realign:nutsRegion untyped (NUTS3 + NUTS1 + départements)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t realign:nutsRegion ?n }",
      """SELECT 2 * (SELECT COUNT(*) FROM dvf_mutation m
                     JOIN dvf_departement d ON d.code_departement=m.code_departement)
                + (SELECT COUNT(*) FROM dvf_departement WHERE nuts3_code IS NOT NULL)""")
  check("realign:involvesProperty (mutation -> parcel, distinct)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t realign:involvesProperty ?p }",
      """SELECT COUNT(*) FROM (SELECT DISTINCT id_mutation, id_parcelle
         FROM dvf_disposition WHERE id_parcelle IS NOT NULL) x""")
  # Postcode and nature also on the row: mutation (MIN) + rows.
  for pred, mcol, dcol in (("dvf:postalCode", "code_postal", "code_postal"),
                           ("<http://www.w3.org/ns/locn#postCode>", "code_postal", "code_postal"),
                           ("dvf:hasNature", "nature_mutation", "nature_mutation")):
      check(f"{pred} untyped (mutation + row)",
            f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {pred} ?o }}",
            f"""SELECT (SELECT COUNT(*) FROM dvf_mutation WHERE {mcol} IS NOT NULL)
                     + (SELECT COUNT(*) FROM dvf_disposition WHERE {dcol} IS NOT NULL)""")
  check("Mutations with a further postcode on a row",
      """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
           ?m a dvf:Mutation ; dvf:postalCode ?pm .
           ?d dvf:dispositionOf ?m ; dvf:postalCode ?pd . FILTER(?pd != ?pm) }""",
      """SELECT COUNT(DISTINCT d.id_mutation) FROM dvf_disposition d
         JOIN dvf_mutation m USING (id_mutation)
         WHERE d.code_postal IS NOT NULL AND m.code_postal IS NOT NULL
           AND d.code_postal <> m.code_postal""")


# 16. row details, lots, local units per mutation
# Restricted to one commune (Cholet, 49099), indexed paths only.
COM = "49099"
MUT_SQL = f"SELECT id_mutation FROM dvf_mutation WHERE code_commune = '{COM}'"
CIRI = f"<https://w3id.org/benchmark/dvf/data/commune/{COM}>"
check("Rows with street name (commune 49099)",
      f"SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} . "
      f"?d dvf:dispositionOf ?m ; dvf:streetName ?s }}",
      f"""SELECT COUNT(*) FROM dvf_disposition d JOIN dvf_disposition_detail x USING (ligne_id)
          WHERE d.id_mutation IN ({MUT_SQL}) AND x.adresse_nom_voie IS NOT NULL""")
check("Rows with special land use (commune 49099)",
      f"SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} . "
      f"?d dvf:dispositionOf ?m ; dvf:specialNatureCultureCode ?s }}",
      f"""SELECT COUNT(*) FROM dvf_disposition d JOIN dvf_disposition_detail x USING (ligne_id)
          WHERE d.id_mutation IN ({MUT_SQL}) AND x.code_nature_culture_speciale IS NOT NULL""")
check("Rows with disposition number and land-use code (commune 49099)",
      f"SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} . "
      f"?d dvf:dispositionOf ?m ; dvf:dispositionNumber ?n ; dvf:natureCultureCode ?k }}",
      f"""SELECT COUNT(*) FROM dvf_disposition WHERE id_mutation IN ({MUT_SQL})
          AND numero_disposition IS NOT NULL AND code_nature_culture IS NOT NULL""")
check("Co-ownership lots (commune 49099)",
      f"SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} . "
      f"?d dvf:dispositionOf ?m ; dvf:concernsLot ?l . ?l a dvf:Lot }}",
      f"""SELECT COUNT(*) FROM (SELECT DISTINCT l.id_parcelle, l.lot_numero
          FROM dvf_disposition d JOIN dvf_disposition_lot l USING (ligne_id)
          WHERE d.id_mutation IN ({MUT_SQL})) x""")
check("  of which with Carrez area",
      f"SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} . "
      f"?d dvf:dispositionOf ?m ; dvf:concernsLot ?l . ?l dvf:carrezArea ?a }}",
      f"""SELECT COUNT(*) FROM (SELECT DISTINCT l2.id_parcelle, l2.lot_numero
          FROM dvf_disposition d JOIN dvf_disposition_lot l USING (ligne_id)
          JOIN dvf_disposition_lot l2 ON l2.id_parcelle = l.id_parcelle AND l2.lot_numero = l.lot_numero
          WHERE d.id_mutation IN ({MUT_SQL}) AND l2.surface_carrez IS NOT NULL) x""")
check("Sum localCount (commune 49099)",
      f"SELECT (SUM(?n) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} ; dvf:localCount ?n }}",
      f"SELECT SUM(n_locaux) FROM dvf_mutation WHERE code_commune = '{COM}'")
check("Sum builtArea per mutation (commune 49099)",
      f"SELECT (SUM(?a) AS ?c) WHERE {{ ?m dvf:inCommune {CIRI} ; a dvf:Mutation ; dvf:builtArea ?a }}",
      f"SELECT SUM(surface_reelle_bati_totale) FROM dvf_mutation WHERE code_commune = '{COM}'")
# A house (203 m2) on a parcel with two land-use rows appears twice in the
# source; the mutation counts it once (the raw rows carry it twice).
got = sparql("""SELECT ?n ?a (COUNT(?d) AS ?rows) WHERE {
    <https://w3id.org/benchmark/dvf/data/mutation/2024-23> dvf:localCount ?n ; dvf:builtArea ?a .
    ?d dvf:dispositionOf <https://w3id.org/benchmark/dvf/data/mutation/2024-23> ;
       dvf:hasTypeLocal ?t } GROUP BY ?n ?a""")
check_true("Mutation 2024-23: 3 local units / 203 m2 (6 local-unit rows)",
           got and int(got[0]["n"]["value"]) == 3 and float(got[0]["a"]["value"]) == 203
           and int(got[0]["rows"]["value"]) == 6,
           f"SPARQL={[(b['n']['value'], b['a']['value'], b['rows']['value']) for b in got]}")

print("=" * 104)
n_ok, n = sum(RESULTS), len(RESULTS)
print(f"RESULT: {n_ok}/{n} checks passed")
print("=" * 104)
sys.exit(0 if n_ok == n else 1)
