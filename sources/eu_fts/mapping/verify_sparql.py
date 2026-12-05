# -*- coding: utf-8 -*-
"""Verifies the EU FTS VKG via SPARQL against the SQL ground truth.

Expects the Ontop endpoint on 127.0.0.1:18144 and PostgreSQL on
127.0.0.1:55432.

As in uk_charity, every check opens its own PG connection and catches errors
individually: a failed SPARQL query leaves the connection in the Ontop pool
in an aborted transaction, and all subsequent checks would report errors.
"""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18144/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="eu_fts",
          user="riddle", password="riddle")

PFX = """
PREFIX fts:  <https://ec.europa.eu/budget/financial-transparency-system/ontology#>
PREFIX org:  <http://www.w3.org/ns/org#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX fibo-fnd-acc-cur:  <https://spec.edmcouncil.org/fibo/ontology/FND/Accounting/CurrencyAmount/>
PREFIX fibo-fnd-acc-4217: <https://spec.edmcouncil.org/fibo/ontology/FND/Accounting/ISO4217-CurrencyCodes/>
"""

_n = [0, 0]


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=3600)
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


def check(label, sq, qq, cast=int):
    _n[1] += 1
    try:
        rows = sparql(sq)
        a = cast(rows[0]["c"]["value"]) if rows else cast(0)
        b = cast(sql(qq)[0][0])
    except Exception as e:                       # noqa: BLE001
        print(f"[ERROR   ] {label:58s} {str(e)[:90]}")
        return
    ok = a == b
    _n[0] += ok
    print(f"[{'OK ' if ok else 'MISMATCH':8s}] {label:58s} "
          f"SPARQL={a:>16}  SQL={b:>16}")


def check_val(label, got, want):
    _n[1] += 1
    ok = got == want
    _n[0] += ok
    print(f"[{'OK ' if ok else 'MISMATCH':8s}] {label:58s} "
          f"GOT={got!r:>20}  WANT={want!r:>20}")


print("=" * 108)
print("EU FINANCIAL TRANSPARENCY SYSTEM — STRUCTURE VERIFICATION")
print("=" * 108)

# 1-4 entities
check("1. Beneficiary shares (= rows of the source file)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a fts:BeneficiaryShare }",
      "SELECT count(*) FROM fts_commitment")
check("2. Legal commitments (distinct LC references)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a fts:LegalCommitment }",
      """SELECT count(DISTINCT commitment_reference) FROM fts_commitment
         WHERE commitment_reference IS NOT NULL""")
check("3. Beneficiary organisations (name+country)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
           ?s a org:Organization .
           FILTER(CONTAINS(STR(?s), '/organisation/')) }""",
      """SELECT count(DISTINCT replace(replace(replace(lower(
           beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
           ' ','_'),'/','-'),'''',''))
         FROM fts_commitment WHERE beneficiary_name IS NOT NULL""")
# Shares carry fts:shareSite, not org:hasSite (whose domain is
# org:Organization). org:Organization = beneficiaries + departments, no shares.
check("3b. org:Organization in total (beneficiaries + departments)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a org:Organization }",
      """SELECT (SELECT count(DISTINCT replace(replace(replace(lower(
           beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
           ' ','_'),'/','-'),'''',''))
         FROM fts_commitment WHERE beneficiary_name IS NOT NULL)
       + (SELECT count(DISTINCT responsible_department) FROM fts_commitment
          WHERE responsible_department IS NOT NULL)""")
check("3c. Beneficiary shares typed as org:Organization",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
           ?s a fts:BeneficiaryShare . ?s a org:Organization }""",
      "SELECT 0")
check("4. Sites (one per row)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a org:Site }",
      """SELECT count(*) FROM fts_commitment
         WHERE address IS NOT NULL OR city IS NOT NULL
            OR beneficiary_country IS NOT NULL""")

check("4b. Share -> site (fts:shareSite, untyped COUNT(*))",
      "SELECT (COUNT(*) AS ?c) WHERE { ?sh fts:shareSite ?site }",
      "SELECT count(*) FROM fts_commitment")

# 5-6 unpivot of the seven amount columns
print("-" * 108)
AMT = ["beneficiary_contracted_amount",
       "beneficiary_estimated_contracted_amount",
       "beneficiary_estimated_consumed_amount",
       "commitment_contracted_amount", "additional_reduced_amount",
       "commitment_total_amount", "commitment_consumed_amount"]
UNP = " UNION ALL ".join(
    f"SELECT count({c}) n FROM fts_commitment" for c in AMT)
check("5. Amount nodes in total (unpivot of the 7 columns)",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a fts:AmountItem }",
      f"SELECT sum(n) FROM ({UNP}) t")
check("6. All amounts carry EUR",
      """SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {
           ?i a fts:AmountItem ;
              fibo-fnd-acc-cur:hasCurrency fibo-fnd-acc-4217:EUR }""",
      f"SELECT sum(n) FROM ({UNP}) t")

# 7-8 financial aggregates against SQL
# Set semantics: every amount node has its own IRI (rid + kind), so equal
# amounts do not collapse.
check("7. Sum 'beneficiary_contracted' (EUR)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a fts:AmountItem ;
              fts:amountKind <https://ec.europa.eu/budget/fts/data/amountkind/beneficiary_contracted> ;
              fibo-fnd-acc-cur:hasAmount ?a }""",
      "SELECT COALESCE(round(sum(beneficiary_contracted_amount)),0) FROM fts_commitment",
      cast=lambda v: int(float(v)))
check("8. Sum 'commitment_total' (EUR)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a fts:AmountItem ;
              fts:amountKind <https://ec.europa.eu/budget/fts/data/amountkind/commitment_total> ;
              fibo-fnd-acc-cur:hasAmount ?a }""",
      "SELECT COALESCE(round(sum(commitment_total_amount)),0) FROM fts_commitment",
      cast=lambda v: int(float(v)))

# 9-12 code lists
print("-" * 108)
check("9. Amount kinds (code list)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a fts:AmountKind }",
      "SELECT count(*) FROM amount_kind")
check("10. Programme",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a fts:Programme }",
      """SELECT count(DISTINCT programme_name) FROM fts_commitment
         WHERE programme_name IS NOT NULL""")
check("11. Budget lines",
      "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a fts:BudgetLine }",
      """SELECT count(DISTINCT budget_line_number) FROM fts_commitment
         WHERE budget_line_number IS NOT NULL""")
check("12. Responsible departments (as organisation)",
      "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a fts:Department }",
      """SELECT count(DISTINCT responsible_department) FROM fts_commitment
         WHERE responsible_department IS NOT NULL""")

# Code list resolution (not just counting)
rows = sparql("""SELECT ?l WHERE {
  <https://ec.europa.eu/budget/fts/data/amountkind/commitment_total>
    skos:prefLabel ?l }""")
check_val("13. Amount kind resolves",
          rows[0]["l"]["value"] if rows else None,
          "Commitment total amount (A+B)")

# 14-15 non-profit flags
print("-" * 108)
check("14. Not-for-profit organisations (NFPO)",
      "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a fts:NotForProfitOrganisation }",
      """SELECT count(DISTINCT replace(replace(replace(lower(
           beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
           ' ','_'),'/','-'),'''',''))
         FROM fts_commitment WHERE beneficiary_name IS NOT NULL AND is_nfpo""")
check("15. Non-governmental organisations (NGO)",
      "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a fts:NonGovernmentalOrganisation }",
      """SELECT count(DISTINCT replace(replace(replace(lower(
           beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
           ' ','_'),'/','-'),'''',''))
         FROM fts_commitment WHERE beneficiary_name IS NOT NULL AND is_ngo""")

# 16-17 NUTS: the edge to eurostat/cordis
print("-" * 108)
check("16. Sites with official NUTS IRI",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s fts:nuts2Region ?r }""",
      "SELECT count(*) FROM fts_commitment WHERE nuts2_code IS NOT NULL")
check("17. Distinct NUTS regions",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?s fts:nuts2Region ?r }""",
      "SELECT count(DISTINCT nuts2_code) FROM fts_commitment WHERE nuts2_code IS NOT NULL")

# The NUTS IRI has to be the official one (join with eurostat/cordis)
rows = sparql("""SELECT ?r WHERE { ?s fts:nuts2Region ?r } LIMIT 1""")
uri = rows[0]["r"]["value"] if rows else ""
check_val("18. NUTS IRI is the official EU IRI",
          uri.startswith("http://data.europa.eu/nuts/code/"), True)

# 19 empty source columns documented
print("-" * 108)
# Supports the modelling decision "no project class":
# Project ID / Acronym / Call ID are 100 % empty in 2023+2024.
_n[1] += 1
empty = sql("""SELECT count(*) FILTER (WHERE project_id IS NOT NULL)
                    + count(*) FILTER (WHERE project_acronym IS NOT NULL)
                    + count(*) FILTER (WHERE call_id IS NOT NULL)
               FROM fts_commitment""")[0][0]
ok = empty == 0
_n[0] += ok
print(f"[{'OK ' if ok else 'MISMATCH':8s}] "
      f"{'19. Project/call columns empty (no project class)':58s} "
      f"filled values={empty} (expected 0)")

# 20 domain join
check("20. Domain join: NFPO beneficiaries with share > 1 million EUR",
      """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
           ?sh a fts:BeneficiaryShare ; fts:beneficiary ?o ; fts:hasAmountItem ?i .
           ?o a fts:NotForProfitOrganisation .
           ?i fts:amountKind <https://ec.europa.eu/budget/fts/data/amountkind/beneficiary_contracted> ;
              fibo-fnd-acc-cur:hasAmount ?a .
           FILTER(?a > 1000000) }""",
      """SELECT count(DISTINCT replace(replace(replace(lower(
           beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
           ' ','_'),'/','-'),'''',''))
         FROM fts_commitment
         WHERE is_nfpo AND beneficiary_name IS NOT NULL
           AND beneficiary_contracted_amount > 1000000""")

# 21 spot check against the raw file
print("-" * 108)
name = sql("""SELECT beneficiary_name FROM fts_commitment
              WHERE row_id = 1""")[0][0]
slug = sql("""SELECT replace(replace(replace(lower(
                beneficiary_name || '|' || COALESCE(beneficiary_country,'')),
                ' ','_'),'/','-'),'''','')
              FROM fts_commitment WHERE row_id = 1""")[0][0]
rows = sparql("""SELECT ?n WHERE {
  <https://ec.europa.eu/budget/fts/data/share/1> fts:beneficiary ?o .
  ?o rdfs:label ?n }""")
check_val("21. Spot check row 1 (beneficiary name)",
          rows[0]["n"]["value"] if rows else None, name)

# 22 consortia: several shares per commitment
check("22. Commitments with more than one beneficiary share",
      """SELECT (COUNT(DISTINCT ?lc) AS ?c) WHERE {
           ?s1 fts:ofCommitment ?lc . ?s2 fts:ofCommitment ?lc .
           FILTER(?s1 != ?s2) }""",
      """SELECT count(*) FROM (SELECT commitment_reference FROM fts_commitment
         WHERE commitment_reference IS NOT NULL
         GROUP BY commitment_reference HAVING count(*) > 1) t""")

# 23-28 further columns and data caveats
print("-" * 108)
check("23. Sites with street address",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a org:Site ; fts:streetAddress ?a }",
      "SELECT count(address) FROM fts_commitment")
check("24. Shares for reporting year 2024",
      'SELECT (COUNT(*) AS ?c) WHERE { ?s fts:reportingYear "2024"^^xsd:gYear }',
      "SELECT count(*) FROM fts_commitment WHERE year = 2024")
check("25. Shares with source of the amounts",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a fts:BeneficiaryShare ; fts:amountSource ?x }",
      "SELECT count(amount_source) FROM fts_commitment")
check("26. Shares with undisclosed amount (Art. 38(3)(d))",
      """SELECT (COUNT(*) AS ?c) WHERE { ?s fts:amountSource ?x
           FILTER(STRSTARTS(?x, "In compliance with Article 38")) }""",
      "SELECT count(*) FROM fts_commitment WHERE amount_source LIKE 'In compliance with Article 38%'")
check("27. Sites with NUTS level 0 (country instead of region)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s fts:nuts2Region ?r . ?r fts:nutsLevel 0 }",
      """SELECT count(*) FROM fts_commitment f JOIN nuts_region n
         ON n.nuts_code = f.nuts2_code WHERE n.nuts_level = 0""")
check("28. Commitments in both reporting years",
      """SELECT (COUNT(*) AS ?c) WHERE { { SELECT ?lc WHERE { ?lc a fts:LegalCommitment ; fts:year ?y }
           GROUP BY ?lc HAVING (COUNT(DISTINCT ?y) > 1) } }""",
      """SELECT count(*) FROM (SELECT commitment_reference FROM fts_commitment
         WHERE commitment_reference IS NOT NULL
         GROUP BY 1 HAVING count(DISTINCT year) > 1) t""")

print("=" * 108)
print(f"RESULT: {_n[0]}/{_n[1]} checks passed")
print("=" * 108)
sys.exit(0 if _n[0] == _n[1] else 1)
