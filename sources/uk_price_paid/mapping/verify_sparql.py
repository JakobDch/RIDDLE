# -*- coding: utf-8 -*-
"""Verifies the uk_price_paid VKG via SPARQL against the SQL ground truth.

Usage:  python3 verify_sparql.py [path/to/pp-2023.csv]

The optional path enables the sample against the raw file.
"""
import csv
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("UKPP_ENDPOINT", "http://127.0.0.1:18142/sparql")
PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", 55432)),
          dbname="uk_price_paid", user="riddle", password="riddle")

PFX = """
PREFIX ukpp:    <https://w3id.org/benchmark/uk-price-paid#>
PREFIX realign: <https://w3id.org/benchmark/real-estate-alignment#>
PREFIX skos:    <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs:    <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:     <http://www.w3.org/2001/XMLSchema#>
PREFIX locn:    <http://www.w3.org/ns/locn#>
"""

_conn = None
RESULTS = []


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
    return rows[0][key]["value"] if rows else 0


def check(label, sq, qq, tol=0.01):
    sp = one(sparql(sq))
    dbv = sql(qq)[0][0]
    a, b = float(sp or 0), float(dbv or 0)
    ok = abs(a - b) <= tol
    shown = (f"SPARQL={a:,.2f}  SQL={b:,.2f}" if a % 1 or b % 1
             else f"SPARQL={int(a):,}  SQL={int(b):,}")
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'FAIL'}] {label:58s} {shown}")
    return ok


def check_true(label, cond, detail=""):
    RESULTS.append(bool(cond))
    print(f"[{'OK ' if cond else 'FAIL'}] {label:58s} {detail}")
    return cond


print("=" * 104)
print("UK PRICE PAID — STRUCTURE VERIFICATION (SPARQL via Ontop vs. SQL ground truth)")
print("=" * 104)

# 1. Core entity
check("Transactions in total",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction }",
      "SELECT COUNT(*) FROM ukpp_transaction")

# 2-3. per year
for y in (2023, 2024):
    check(f"Transactions year {y}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?t a ukpp:Transaction ; "
          f"ukpp:vintage \"{y}\"^^xsd:gYear }}",
          f"SELECT COUNT(*) FROM ukpp_transaction WHERE annee={y}")

# 4-5. Price aggregates
check("Price sum 2023 (GBP)",
      "SELECT (SUM(?v) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:pricePaid ?v ; "
      "ukpp:vintage \"2023\"^^xsd:gYear }",
      "SELECT SUM(price) FROM ukpp_transaction WHERE annee=2023")
check("Average price 2024 (GBP)",
      "SELECT (AVG(?v) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:pricePaid ?v ; "
      "ukpp:vintage \"2024\"^^xsd:gYear }",
      "SELECT AVG(price) FROM ukpp_transaction WHERE annee=2024", tol=1.0)

# 6-7. The A/B case: "does this count as a sale?"
check("Category A (standard sale)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:hasPPDCategory "
      "<https://w3id.org/benchmark/uk-price-paid/code/ppd-category/A> }",
      "SELECT COUNT(*) FROM ukpp_transaction WHERE ppd_category_type='A'")
check("Category B (repossession/buy-to-let/other)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:hasPPDCategory "
      "<https://w3id.org/benchmark/uk-price-paid/code/ppd-category/B> }",
      "SELECT COUNT(*) FROM ukpp_transaction WHERE ppd_category_type='B'")
a_n = float(sql("SELECT COUNT(*) FROM ukpp_transaction WHERE ppd_category_type='A'")[0][0])
b_n = float(sql("SELECT COUNT(*) FROM ukpp_transaction WHERE ppd_category_type='B'")[0][0])
check_true("A+B == total (no third category)",
           a_n + b_n == float(sql("SELECT COUNT(*) FROM ukpp_transaction")[0][0]),
           f"A={a_n:,.0f} + B={b_n:,.0f}  (B share {b_n/(a_n+b_n)*100:.1f} %)")

# 8. Tenure / Property Type
check("Leasehold transactions",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:hasTenure "
      "<https://w3id.org/benchmark/uk-price-paid/code/tenure/L> }",
      "SELECT COUNT(*) FROM ukpp_transaction WHERE duration='L'")
check("New builds (Old/New = Y)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:isNewBuild true }",
      "SELECT COUNT(*) FROM ukpp_transaction WHERE old_new='Y'")
check("Existing properties (Old/New = N)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; ukpp:isNewBuild false }",
      "SELECT COUNT(*) FROM ukpp_transaction WHERE old_new='N'")

# 9. Code lists
check("PropertyType concepts (SKOS)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a ukpp:PropertyType }",
      "SELECT COUNT(*) FROM ukpp_property_type")
check("Tenure concepts (SKOS)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a ukpp:Tenure }",
      "SELECT COUNT(*) FROM ukpp_tenure")
check("PPD categories (SKOS)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a ukpp:PPDCategory }",
      "SELECT COUNT(*) FROM ukpp_ppd_category")
lbl = sparql("""SELECT ?l WHERE {
    <https://w3id.org/benchmark/uk-price-paid/code/tenure/F> skos:prefLabel ?l }""")
check_true("Code list resolves (F -> 'Freehold')",
           lbl and lbl[0]["l"]["value"] == "Freehold",
           f"prefLabel={lbl[0]['l']['value'] if lbl else 'MISSING'}")

# 10. NUTS resolution
# Three different quantities, all correct:
#   - districts with lookup entry (attributes, regional reference)  2,298
#   - referenced district IRIs                                      2,313
#   - `?d a ukpp:PostcodeDistrict`                                  2,313
# The last value is not 2,298 because ukpp:inPostcodeDistrict carries an
# rdfs:range of ukpp:PostcodeDistrict, so Ontop infers the type for every
# referenced district IRI, including the 15 discontinued codes (W1Y, WD1,
# S30, RG3 ...) that the ONS NSPL does not contain (as in nsta/eia860).
# The SQL ground truth is therefore the number of referenced codes, not
# COUNT(*) of the lookup table.
check("Postcode districts (typed, incl. range inference)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a ukpp:PostcodeDistrict }",
      "SELECT COUNT(DISTINCT postcode_district) FROM ukpp_transaction "
      "WHERE postcode_district IS NOT NULL")
check("  of which WITH NSPL entry (attributes + regional reference)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a ukpp:PostcodeDistrict ; "
      "ukpp:outwardCode ?o }",
      "SELECT COUNT(*) FROM ukpp_postcode_district")
check("referenced district IRIs (incl. 15 discontinued)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?t a ukpp:Transaction ; "
      "ukpp:inPostcodeDistrict ?d }",
      "SELECT COUNT(DISTINCT postcode_district) FROM ukpp_transaction "
      "WHERE postcode_district IS NOT NULL")
stale = sql("""SELECT COUNT(DISTINCT t.postcode_district) FROM ukpp_transaction t
               LEFT JOIN ukpp_postcode_district d
                 ON d.postcode_district = t.postcode_district
               WHERE t.postcode_district IS NOT NULL
                 AND d.postcode_district IS NULL""")[0][0]
check_true("of which without NSPL hit (discontinued codes, documented)",
           stale == 15, f"{stale} districts (expected 15)")
check("distinct NUTS1 regions (the reliable anchor)",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?t a ukpp:Transaction ; "
      "realign:nutsRegion ?n }",
      """SELECT COUNT(DISTINCT d.nuts1_code) FROM ukpp_transaction t
         JOIN ukpp_postcode_district d ON d.postcode_district=t.postcode_district
         WHERE d.nuts1_code IS NOT NULL""")
check("Transactions WITH NUTS1 anchor",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a ukpp:Transaction ; "
      "realign:nutsRegion ?n }",
      """SELECT COUNT(*) FROM ukpp_transaction t
         JOIN ukpp_postcode_district d ON d.postcode_district=t.postcode_district
         WHERE d.nuts1_code IS NOT NULL""")
check("NUTS3 only as best effort (own predicate, not realign:)",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?t a ukpp:Transaction ; "
      "ukpp:nuts3BestEffort ?n }",
      """SELECT COUNT(DISTINCT d.nuts3_code) FROM ukpp_transaction t
         JOIN ukpp_postcode_district d ON d.postcode_district=t.postcode_district
         WHERE d.nuts3_code IS NOT NULL""")
# Transactions without postcode get no regional reference.
nopc = sql("SELECT COUNT(*) FROM ukpp_transaction WHERE postcode_district IS NULL")[0][0]
check_true("Transactions without postcode stay without region (documented)",
           nopc > 0, f"{nopc:,} transactions without postcode")

# 11. best-fit quality of the district assignment
amb = sql("SELECT COUNT(*) FROM ukpp_postcode_district WHERE lad_share < 1.0")[0][0]
tot = sql("SELECT COUNT(*) FROM ukpp_postcode_district")[0][0]
check("Districts with fuzzy LAD assignment (share<1)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a ukpp:PostcodeDistrict ; "
      "ukpp:ladShare ?s . FILTER(?s < 1.0) }",
      "SELECT COUNT(*) FROM ukpp_postcode_district WHERE lad_share < 1.0")
print(f"       -> {amb}/{tot} districts spread over several LADs "
      f"({amb/tot*100:.1f} %) — best fit, documented")

# 12. Licence: the address columns must not appear anywhere
cols = {r[0] for r in sql("""SELECT column_name FROM information_schema.columns
                             WHERE table_schema='public'""")}
forbidden = {"paon", "saon", "street", "locality", "town_city", "district", "county"}
check_true("LICENCE: no address column in the database",
           not (cols & forbidden),
           f"found: {sorted(cols & forbidden) or 'none'}")
# and the postcode really is only the outward code
bad_pc = sql("""SELECT COUNT(*) FROM ukpp_transaction
                WHERE postcode_district LIKE '% %' OR length(postcode_district) > 4""")[0][0]
check_true("LICENCE: postcode only as outward code (<=4, no space)",
           bad_pc == 0, f"violations: {bad_pc}")

# 13. Sample against the database
sample = sql("""SELECT transaction_id, price, date_of_transfer, postcode_district,
                       ppd_category_type
                FROM ukpp_transaction WHERE postcode_district IS NOT NULL
                ORDER BY transaction_id LIMIT 1""")[0]
tid, price, dt, pcd, cat = sample
got = sparql(f"""SELECT ?p ?d ?pc WHERE {{
    <https://w3id.org/benchmark/uk-price-paid/data/transaction/{tid}>
        ukpp:pricePaid ?p ; ukpp:dateOfTransfer ?d ;
        ukpp:inPostcodeDistrict/ukpp:outwardCode ?pc }}""")
check_true(f"Sample {str(tid)[:8]}... (price/date/district)",
           got and float(got[0]["p"]["value"]) == float(price)
           and got[0]["d"]["value"] == str(dt)
           and got[0]["pc"]["value"] == pcd,
           f"SPARQL={got[0]['p']['value'] if got else '-'}/"
           f"{got[0]['d']['value'] if got else '-'}/"
           f"{got[0]['pc']['value'] if got else '-'}  SQL={price}/{dt}/{pcd}")

# 14. Sample against the raw file
raw = sys.argv[1] if len(sys.argv) > 1 else None
if raw and os.path.exists(raw):
    want = str(tid).lower()
    hit = None
    with open(raw, newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f):
            if len(row) > 15 and row[0].strip().strip("{}").lower() == want:
                hit = row
                break
    if hit:
        ok = (float(hit[1]) == float(price)
              and hit[2][:10] == str(dt)
              and hit[3].split()[0] == pcd
              and hit[14].strip() == cat)
        check_true("Sample against the RAW FILE (price/date/postcode/category)",
                   ok, f"raw file: {hit[1]}/{hit[2][:10]}/{hit[3]}/{hit[14]}")
    else:
        check_true("Sample against the raw file", False,
                   f"{want} not found in {raw}")
else:
    print(f"[--- ] {'Sample against the raw file':58s} skipped "
          f"(no path given)")

# 15. Alignment
check("visible via the alignment (realign:transactionPrice)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t a ukpp:Transaction ; "
      "realign:transactionPrice ?v ; realign:registerJurisdiction \"EW\" }",
      "SELECT COUNT(*) FROM ukpp_transaction")

# 16. ITL regions (levels 1-3) as nodes, LAD -> ITL1/2/3
for lvl in (1, 2, 3):
    check(f"ITL{lvl} regions (code + name)",
          f"SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {{ ?r a ukpp:ITLRegion ; "
          f"ukpp:itlLevel {lvl} ; ukpp:itlCode ?k ; rdfs:label ?n }}",
          f"SELECT COUNT(DISTINCT (itl{lvl}_code, itl{lvl}_name)) "
          f"FROM ukpp_postcode_district")
    check(f"LADs with ukpp:inITL{lvl}Region (untyped COUNT(*))",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?l ukpp:inITL{lvl}Region ?r }}",
          f"SELECT COUNT(DISTINCT (lad_code, itl{lvl}_code)) "
          f"FROM ukpp_postcode_district")
# rdfs:label comes from three maps (district, LAD, ITL region) on disjoint
# subjects -> untyped COUNT(*) against the SQL sum (Ontop COUNT trap)
check("rdfs:label untyped = district + LAD + ITL region",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s rdfs:label ?l }",
      """SELECT (SELECT COUNT(*) FROM ukpp_postcode_district)
              + (SELECT COUNT(DISTINCT lad_code) FROM ukpp_postcode_district)
              + (SELECT COUNT(DISTINCT itl1_code) + COUNT(DISTINCT itl2_code)
                      + COUNT(DISTINCT itl3_code) FROM ukpp_postcode_district)""")
check("Transactions in ITL1 'London' (district -> LAD -> ITL1)",
      "SELECT (COUNT(?t) AS ?c) WHERE { ?t ukpp:inPostcodeDistrict/"
      "ukpp:inLocalAuthority/ukpp:inITL1Region/rdfs:label \"London\" }",
      """SELECT COUNT(*) FROM ukpp_transaction t
         JOIN ukpp_postcode_district d ON d.postcode_district=t.postcode_district
         WHERE d.itl1_name = 'London'""")

print("=" * 104)
n_ok, n = sum(RESULTS), len(RESULTS)
print(f"RESULT: {n_ok}/{n} checks passed")
print("=" * 104)
sys.exit(0 if n_ok == n else 1)
