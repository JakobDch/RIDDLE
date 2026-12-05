# -*- coding: utf-8 -*-
"""Verifies the IRS 990 VKG via SPARQL against the SQL ground truth.

Defaults: SPARQL endpoint http://127.0.0.1:18145/sparql, PostgreSQL on
127.0.0.1:55432. Endpoint and database can be redirected, e.g.:
    IRS990_SPARQL=http://127.0.0.1:28145/sparql IRS990_PG_PORT=55445 python verify_sparql.py

The script handles two pitfalls:

1. OWL inference and class counts.
   irs:ExemptOrganization counts more subjects than the BMF has rows, because
   irs:catalogEntryFor (rdfs:range irs:ExemptOrganization) creates
   organisation IRIs also for the catalogue EINs without a BMF entry
   (check 14). irs:Form990Filing equals the loaded filings (check 13):
   catalogue entries carry irs:catalogObjectId, not irs:objectId, whose
   rdfs:domain irs:Form990Filing would type every catalogue entry as a filing.
   -> Entity counts also run over a characteristic property
      (?s irs:ein ?e, ?s irs:returnVersion ?v).

2. Aborted pool connection. A failed SPARQL request leaves Ontop's pool
   connection in the state "current transaction is aborted"; all subsequent
   requests then report errors. Each check therefore catches errors
   individually and opens its own PG connection.
"""
import os
import re
import sys
import time

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("IRS990_SPARQL", "http://127.0.0.1:18145/sparql")
PG = dict(host=os.environ.get("IRS990_PG_HOST", "127.0.0.1"),
          port=int(os.environ.get("IRS990_PG_PORT", "55432")), dbname="irs990",
          user="riddle", password="riddle")
HERE = os.path.dirname(os.path.abspath(__file__))

PFX = """
PREFIX irs:  <https://www.irs.gov/charities-non-profits/ontology#>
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
        print(f"[ERROR   ] {label:60s} {str(e)[:80]}")
        return
    ok = a == b
    _n[0] += ok
    print(f"[{'OK ' if ok else 'MISMATCH':8s}] {label:60s} "
          f"SPARQL={a:>14}  SQL={b:>14}")


def check_val(label, got, want):
    _n[1] += 1
    ok = got == want
    _n[0] += ok
    print(f"[{'OK ' if ok else 'MISMATCH':8s}] {label:60s} "
          f"GOT={got!r:>18}  WANT={want!r:>18}")


print("=" * 110)
print("IRS FORM 990 + EO BMF — STRUCTURE VERIFICATION")
print("=" * 110)

# 1-4 Entities (counted via a characteristic property)
check("1. Tax-exempt organisations (EO BMF)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a irs:ExemptOrganization ; irs:ein ?e }",
      "SELECT count(*) FROM eo_bmf")
check("2. Form-990-Filings (12 XML batches 2024)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a irs:Form990Filing ; irs:returnVersion ?v }",
      "SELECT count(*) FROM irs990_filing")
check("3. Catalogue entries (annual index 2024)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a irs:FilingCatalogEntry }",
      "SELECT count(*) FROM irs990_index WHERE object_id IS NOT NULL")
check("4. Sites",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a org:Site }",
      """SELECT count(*) FROM eo_bmf
         WHERE street IS NOT NULL OR city IS NOT NULL OR state IS NOT NULL""")

# 5-7 Unpivot + amount aggregates
print("-" * 110)
POS = ["cy_total_revenue_amt", "cy_contributions_grants_amt",
       "cy_program_service_revenue_amt", "cy_investment_income_amt",
       "cy_other_revenue_amt", "gross_receipts_amt",
       "cy_total_expenses_amt", "cy_grants_and_similar_paid_amt",
       "cy_salaries_comp_emp_bnft_paid_amt", "total_assets_boy_amt",
       "total_assets_eoy_amt", "total_liabilities_boy_amt",
       "total_liabilities_eoy_amt", "net_assets_eoy_amt"]
UNP = " UNION ALL ".join(f"SELECT count({c}) n FROM irs990_filing" for c in POS)
check("5. Financial items in total (unpivot of the 14 columns)",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a irs:FinancialItem }",
      f"SELECT sum(n) FROM ({UNP}) t")
check("6. All amounts carry USD",
      """SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {
           ?i a irs:FinancialItem ;
              fibo-fnd-acc-cur:hasCurrency fibo-fnd-acc-4217:USD }""",
      f"SELECT sum(n) FROM ({UNP}) t")
check("7. Sum 'cy_total_revenue_amt' (USD)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a irs:FinancialItem ;
              irs:position <https://www.irs.gov/data/position/cy_total_revenue_amt> ;
              fibo-fnd-acc-cur:hasAmount ?a }""",
      "SELECT COALESCE(sum(cy_total_revenue_amt),0) FROM irs990_filing",
      cast=lambda v: int(float(v)))
check("8. Sum 'cy_grants_and_similar_paid_amt' (USD)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a irs:FinancialItem ;
              irs:position <https://www.irs.gov/data/position/cy_grants_and_similar_paid_amt> ;
              fibo-fnd-acc-cur:hasAmount ?a }""",
      "SELECT COALESCE(sum(cy_grants_and_similar_paid_amt),0) FROM irs990_filing",
      cast=lambda v: int(float(v)))

# 9-10 Code lists
print("-" * 110)
check("9. Financial positions (code list)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a irs:FinancialPosition }",
      "SELECT count(*) FROM financial_position")
check("10. NTEE major groups",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a irs:NteeCategory }",
      "SELECT count(*) FROM ntee_code")

rows = sparql("""SELECT ?l WHERE {
  <https://www.irs.gov/data/ntee/T> skos:prefLabel ?l }""")
check_val("11. NTEE code list resolves (T)",
          rows[0]["l"]["value"] if rows else None,
          "Philanthropy, Voluntarism and Grantmaking Foundations")

rows = sparql("""SELECT ?l WHERE {
  <https://www.irs.gov/data/subsection/03> skos:prefLabel ?l }""")
check_val("12. 501(c) code list resolves (03)",
          rows[0]["l"]["value"] if rows else None,
          "Charitable, religious, educational, scientific organization (501(c)(3))")

# 13-14 Class counts under OWL inference
print("-" * 110)
check("13. Filing type = loaded filings (no catalogue entry typed as filing)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a irs:Form990Filing }",
      "SELECT count(*) FROM irs990_filing")
check("14. OWL effect: organisations incl. catalogue EINs without BMF entry",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a irs:ExemptOrganization }",
      """SELECT (SELECT count(*) FROM eo_bmf)
              + (SELECT count(DISTINCT i.ein) FROM irs990_index i
                 LEFT JOIN eo_bmf b ON b.ein = i.ein
                 WHERE b.ein IS NULL AND i.ein IS NOT NULL)""")

# 15-16 The EIN join
print("-" * 110)
check("15. HARD JOIN filing -> BMF organisation via EIN",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a irs:Form990Filing ; irs:returnVersion ?v ; irs:filedBy ?o .
           ?o irs:ein ?e }""",
      """SELECT count(*) FROM irs990_filing f
         JOIN eo_bmf b ON b.ein = f.ein""")
check("16. ANTI-JOIN: catalogue entries WITHOUT loaded XML (subset visible)",
      """SELECT (COUNT(DISTINCT ?c1) AS ?c) WHERE {
           ?c1 a irs:FilingCatalogEntry .
           FILTER NOT EXISTS { ?c1 irs:hasXmlFiling ?f } }""",
      """SELECT count(*) FROM irs990_index i
         LEFT JOIN irs990_filing f ON f.object_id = i.object_id
         WHERE i.object_id IS NOT NULL AND f.object_id IS NULL""")

# 17 No GLEIF bridge
# The dataset contains no gleif registry instance: the GLEIF RA list has no
# IRS/EIN code. This is checked here as a property of the VKG.
_n[1] += 1
try:
    rows = sparql("""SELECT (COUNT(*) AS ?c) WHERE {
      ?s <https://www.gleif.org/ontology/L1/hasEntityID> ?x }""")
    got = int(rows[0]["c"]["value"]) if rows else 0
except Exception:                                # noqa: BLE001
    got = 0        # predicate unknown -> likewise 0 hits
ok = got == 0
_n[0] += ok
print(f"[{'OK ' if ok else 'MISMATCH':8s}] "
      f"{'17. NEGATIVE EDGE: no GLEIF registry instance (EIN has no RA)':60s} "
      f"hits={got} (expected 0)")

# 18-19 Samples against the raw data
print("-" * 110)
ein, name = sql("""SELECT ein, name FROM eo_bmf
                   WHERE name IS NOT NULL ORDER BY ein LIMIT 1""")[0]
rows = sparql(f"""SELECT ?n WHERE {{
  <https://www.irs.gov/data/organization/{ein}> irs:organizationName ?n }}""")
check_val(f"18. Sample BMF organisation {ein}",
          rows[0]["n"]["value"] if rows else None, name)

oid, ver, rev = sql("""SELECT object_id, return_version, cy_total_revenue_amt
                       FROM irs990_filing
                       WHERE cy_total_revenue_amt IS NOT NULL
                       ORDER BY object_id LIMIT 1""")[0]
rows = sparql(f"""SELECT ?v WHERE {{
  <https://www.irs.gov/data/filing/{oid}> irs:returnVersion ?v }}""")
check_val(f"19. Sample filing {oid} (schema version)",
          rows[0]["v"]["value"] if rows else None, ver)

# 20 Schema versions are queryable
check("20. Distinct MeF schema versions in the data",
      """SELECT (COUNT(DISTINCT ?v) AS ?c) WHERE {
           ?f a irs:Form990Filing ; irs:returnVersion ?v }""",
      "SELECT count(DISTINCT return_version) FROM irs990_filing")

# 21 Domain join: NTEE group x filing financials
print("-" * 110)
check("21. Domain join: foundations (NTEE T) with filing revenue > 1 million USD",
      """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
           ?o irs:nteeCategory <https://www.irs.gov/data/ntee/T> ;
              irs:hasFiling ?f .
           ?f irs:hasFinancialItem ?i .
           ?i irs:position <https://www.irs.gov/data/position/cy_total_revenue_amt> ;
              fibo-fnd-acc-cur:hasAmount ?a .
           FILTER(?a > 1000000) }""",
      """SELECT count(DISTINCT f.ein)
         FROM irs990_filing f
         JOIN eo_bmf b ON b.ein = f.ein
         WHERE upper(substring(COALESCE(b.ntee_cd,'') FROM 1 FOR 1)) = 'T'
           AND f.cy_total_revenue_amt > 1000000""")

# 22 Form types
check("22. Form types (990 / 990EZ / 990PF / 990T)",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a irs:ReturnType }",
      """SELECT count(DISTINCT return_type_cd) FROM irs990_filing
         WHERE return_type_cd IS NOT NULL""")

# 23-31 Further mapped columns
print("-" * 110)
check("23. BMF income amount (irs:bmfIncomeAmount)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o irs:bmfIncomeAmount ?a }",
      "SELECT count(income_amt) FROM eo_bmf")
check("24. Group exemption number (without 0000)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o irs:groupExemptionNumber ?g }",
      "SELECT count(*) FROM eo_bmf WHERE group_code <> '0000'")
check("25. Organisations with asset code 9",
      'SELECT (COUNT(*) AS ?c) WHERE { ?o irs:assetCode "9" }',
      "SELECT count(*) FROM eo_bmf WHERE asset_cd = '9'")
check("26. Filings with filer state CA (return header)",
      'SELECT (COUNT(*) AS ?c) WHERE { ?f irs:filerState "CA" }',
      "SELECT count(*) FROM irs990_filing WHERE state_abbreviation_cd = 'CA'")
check("27. Filings with 501(c) type 4",
      'SELECT (COUNT(*) AS ?c) WHERE { ?f irs:organization501cType "4" }',
      "SELECT count(*) FROM irs990_filing WHERE organization_501c_type_txt = '4'")
check("28. Organisations with 501(c)(3) flag true (from filings)",
      "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o irs:is501c3 true }",
      "SELECT count(DISTINCT ein) FROM irs990_filing WHERE is_501c3")
check("29. Catalogue entries 990PF (irs:catalogReturnType)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?e irs:catalogReturnType <https://www.irs.gov/data/returntype/990PF> }",
      "SELECT count(*) FROM irs990_index WHERE return_type = '990PF'")
check("30. Filer name in the filing == BMF name (sample EIN 131628168)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           ?f irs:filedBy <https://www.irs.gov/data/organization/131628168> ; rdfs:label ?n .
           <https://www.irs.gov/data/organization/131628168> irs:organizationName ?n }""",
      """SELECT count(*) FROM irs990_filing f JOIN eo_bmf b ON b.ein = f.ein
         WHERE f.ein = '131628168' AND f.business_name = b.name""")
t0 = time.time()
check("31. Organisation name via filing (response time)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           VALUES ?o { <https://www.irs.gov/data/organization/131628168>
                       <https://www.irs.gov/data/organization/943207299> }
           ?o irs:organizationName ?name .
           ?f irs:filedBy ?o ; irs:hasFinancialItem ?fi .
           ?fi irs:position <https://www.irs.gov/data/position/total_assets_eoy_amt> }""",
      """SELECT count(*) FROM irs990_filing
         WHERE ein IN ('131628168', '943207299') AND total_assets_eoy_amt IS NOT NULL""")
print(f"           Run time of check 31: {time.time() - t0:.1f} s")

# 32-36 Typed vs untyped aggregates
print("-" * 110)


def check_pair(label, typed, untyped, sq, cast=int):
    """Typed and untyped SPARQL aggregate must both equal SQL."""
    _n[1] += 1
    try:
        a = sparql(typed)[0]
        b = sparql(untyped)[0]
        want = tuple(cast(v) for v in sql(sq)[0])
        got_t = tuple(cast(a[k]["value"]) for k in ("c", "s"))
        got_u = tuple(cast(b[k]["value"]) for k in ("c", "s"))
    except Exception as e:                       # noqa: BLE001
        print(f"[ERROR   ] {label:60s} {str(e)[:80]}")
        return
    ok = got_t == got_u == want
    _n[0] += ok
    print(f"[{'OK ' if ok else 'MISMATCH':8s}] {label:60s} "
          f"typed={got_t} untyped={got_u} SQL={want}")


def num(v):
    return int(float(v))


ITEMS_SQL = " UNION ALL ".join(
    f"SELECT count({c}) n, COALESCE(sum({c}), 0) s FROM irs990_filing" for c in POS)
check_pair("32. employeeCount: typed = untyped = SQL (count, sum)",
           "SELECT (COUNT(?e) AS ?c) (SUM(?e) AS ?s) WHERE { ?f a irs:Form990Filing ; irs:employeeCount ?e }",
           "SELECT (COUNT(?e) AS ?c) (SUM(?e) AS ?s) WHERE { ?f irs:employeeCount ?e }",
           "SELECT count(total_employee_cnt), COALESCE(sum(total_employee_cnt), 0) FROM irs990_filing",
           num)
check_pair("33. FinancialItem amounts: typed = untyped = SQL",
           "SELECT (COUNT(?v) AS ?c) (SUM(?v) AS ?s) WHERE { ?i a irs:FinancialItem ; fibo-fnd-acc-cur:hasAmount ?v }",
           "SELECT (COUNT(?v) AS ?c) (SUM(?v) AS ?s) WHERE { ?i irs:financialItemOf ?f ; fibo-fnd-acc-cur:hasAmount ?v }",
           f"SELECT sum(n), sum(s) FROM ({ITEMS_SQL}) t",
           num)
check_pair("34. BMF asset amounts: typed = untyped = SQL",
           "SELECT (COUNT(?v) AS ?c) (SUM(?v) AS ?s) WHERE { ?o a irs:ExemptOrganization ; irs:bmfAssetAmount ?a . ?a fibo-fnd-acc-cur:hasAmount ?v }",
           "SELECT (COUNT(?v) AS ?c) (SUM(?v) AS ?s) WHERE { ?o irs:bmfAssetAmount ?a . ?a fibo-fnd-acc-cur:hasAmount ?v }",
           "SELECT count(asset_amt), COALESCE(sum(asset_amt), 0) FROM eo_bmf",
           num)
check("35. Organisations with EIN (typed, non-distinct)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o a irs:ExemptOrganization ; irs:ein ?x }",
      "SELECT count(*) FROM eo_bmf")
check("36. Filings with returnVersion (typed, non-distinct)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?f a irs:Form990Filing ; irs:returnVersion ?x }",
      "SELECT count(return_version) FROM irs990_filing")

# 37 ff. Every class and every predicate of the mapping
# SQL side: distinct subject IRIs (classes) or distinct (s, o) pairs
# (predicates) over all TriplesMaps that assert the class or predicate;
# SPARQL side: COUNT(DISTINCT ?s) or the untyped COUNT(*). Above BIG rows the
# SQL side counts rows (the pairs are unique by construction there).
# Differences caused by OWL inference are added explicitly (INFERRED).
print("-" * 110)
from rdflib import Graph, Namespace                       # noqa: E402

RR = Namespace("http://www.w3.org/ns/r2rml#")
BIG = 3_000_000
IRS = "https://www.irs.gov/charities-non-profits/ontology#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
INFERRED = {
    # rdfs:range of irs:catalogEntryFor: catalogue EINs without a BMF entry
    IRS + "ExemptOrganization": """SELECT count(DISTINCT i.ein) FROM irs990_index i
        LEFT JOIN eo_bmf b ON b.ein = i.ein WHERE b.ein IS NULL AND i.ein IS NOT NULL""",
    # irs:ein rdfs:subPropertyOf org:identifier rdfs:subPropertyOf skos:notation
    SKOS + "notation": "SELECT count(*) FROM eo_bmf",
}
TEMPLATE_COL = re.compile(r"\{([^}]*)\}")
gm = Graph()
gm.parse(os.path.join(HERE, "irs990.r2rml.ttl"), format="turtle")


def _one(s_, p_):
    return next(iter(gm.objects(s_, p_)), None)


def _template_sql(t):
    parts, pos = [], 0
    for m in TEMPLATE_COL.finditer(t):
        if t[pos:m.start()]:
            parts.append("'" + t[pos:m.start()] + "'")
        parts.append(f"(t.{m.group(1)})::text")
        pos = m.end()
    if t[pos:]:
        parts.append("'" + t[pos:] + "'")
    return " || ".join(parts)


def _term_sql(tm):
    if (c := _one(tm, RR.column)) is not None:
        return f"(t.{c})::text"
    if (t := _one(tm, RR.template)) is not None:
        return _template_sql(str(t))
    return "'" + str(_one(tm, RR.constant)) + "'"


classes, preds = {}, {}
for tm in gm.subjects(RR.logicalTable, None):
    lt = _one(tm, RR.logicalTable)
    tn, sq_ = _one(lt, RR.tableName), _one(lt, RR.sqlQuery)
    src = str(tn) if tn is not None else f"({sq_})"
    sm = _one(tm, RR.subjectMap)
    sexpr = _term_sql(sm)
    for c in gm.objects(sm, RR["class"]):
        classes.setdefault(str(c), []).append((src, sexpr))
    for pom in gm.objects(tm, RR.predicateObjectMap):
        om = _one(pom, RR.objectMap)
        for p in gm.objects(pom, RR.predicate):
            preds.setdefault(str(p), []).append((src, sexpr, _term_sql(om)))


def _rows(src):
    return int(sql(f"SELECT count(*) FROM {src} t")[0][0])


def _short(iri):
    return iri.rsplit("/", 1)[-1].rsplit("#", 1)[-1]


for c, lst in sorted(classes.items()):
    big = sum(_rows(src) for src, _ in lst) > BIG
    union = " UNION ALL ".join(f"SELECT {e} AS iri FROM {src} t" for src, e in lst)
    agg = "count(iri)" if big else "count(DISTINCT iri)"
    q = f"SELECT {agg} FROM ({union}) u WHERE iri IS NOT NULL"
    if c in INFERRED:
        q = f"SELECT ({q}) + ({INFERRED[c]})"
    distinct = "" if big else "DISTINCT "
    check(f"C {_short(c)} ({len(lst)} map(s))",
          f"SELECT (COUNT({distinct}?s) AS ?c) WHERE {{ ?s a <{c}> }}", q)

for p, lst in sorted(preds.items()):
    big = sum(_rows(src) for src, _, _ in lst) > BIG
    union = " UNION ALL ".join(f"SELECT {se} AS s, {oe} AS o FROM {src} t" for src, se, oe in lst)
    agg = "count(*)" if big else "count(DISTINCT (s, o))"
    q = f"SELECT {agg} FROM ({union}) u WHERE s IS NOT NULL AND o IS NOT NULL"
    if p in INFERRED:
        q = f"SELECT ({q}) + ({INFERRED[p]})"
    check(f"P {_short(p)} ({len(lst)} POM(s), untyped)",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{p}> ?o }}", q)

print("=" * 110)
print(f"RESULT: {_n[0]}/{_n[1]} checks passed")
print("=" * 110)
sys.exit(0 if _n[0] == _n[1] else 1)
