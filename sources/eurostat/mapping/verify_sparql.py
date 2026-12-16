# -*- coding: utf-8 -*-
"""Verifies the Eurostat cube VKG via SPARQL against the SQL truth.

Besides the structural counts it checks the qb: cube semantics, the NUTS
federation anchor (code list from the NUTS SKOS file and live against the
eu_vocabularies endpoint :18181), the separation of value and flag, and the
two time datatypes (year vs. month).
"""
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EP = "http://127.0.0.1:18134/sparql"
PG = dict(host="127.0.0.1", port=int(os.environ.get("PGPORT", "55432")), dbname="eurostat",
          user="riddle", password="riddle")

PFX = """
PREFIX qb:    <http://purl.org/linked-data/cube#>
PREFIX estat: <https://ec.europa.eu/eurostat/ontology/cube#>
PREFIX sdmx-dimension: <http://purl.org/linked-data/sdmx/2009/dimension#>
PREFIX sdmx-measure:   <http://purl.org/linked-data/sdmx/2009/measure#>
PREFIX sdmx-attribute: <http://purl.org/linked-data/sdmx/2009/attribute#>
PREFIX skos:  <http://www.w3.org/2004/02/skos/core#>
PREFIX xsd:   <http://www.w3.org/2001/XMLSchema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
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


N = [0, 0]   # [passed, total]


def report(label, good, detail):
    N[1] += 1
    N[0] += bool(good)
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:58s} {detail}")
    return bool(good)


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    return report(label, n_sp == n_sql,
                  f"SPARQL={n_sp:9d}  SQL={n_sql:9d}")


def check_val(label, got, want, tol=1e-9):
    good = abs(float(got) - float(want)) <= tol * max(abs(float(want)), 1.0)
    return report(label, good, f"SPARQL={got}  EXPECTED={want}")


print("=" * 100)
print("EUROSTAT (RDF Data Cube) — STRUCTURAL VERIFICATION  (SPARQL via Ontop vs. SQL truth)")
print("=" * 100)
ok = True

DATASETS = [("nrg_inf_epc", "capacities (macro to mastr/eia860)"),
            ("nrg_cb_pem", "monthly generation"),
            ("demo_r_pjanaggr3", "population NUTS-3"),
            ("nama_10r_2gdp", "GDP NUTS-2"),
            ("hlth_rs_physreg", "physicians NUTS-2")]

# 1-5. observations per qb:DataSet
# The count goes via qb:dataSet, not via the table, so it also shows that
# every row is in the right cube.
for cube, label in DATASETS:
    ok &= check(f"Observations in {cube} ({label})",
                f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
                      ?o a qb:Observation ; qb:dataSet estat:ds_{cube} }}""",
                f"SELECT COUNT(*) FROM {cube} WHERE obs_value IS NOT NULL")

# 6. sum = total (no cube leak, no double counting)
print("-" * 100)
ok &= check("Observations total (across all 5 cubes)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a qb:Observation }",
            "SELECT " + "+".join(
                f"(SELECT COUNT(*) FROM {c} WHERE obs_value IS NOT NULL)"
                for c, _ in DATASETS))

# 7. missing rows are filtered out
# Eurostat ':' with flag (e.g. ': c') is stored in SQL as obs_value NULL.
# These rows produce no Observation. Checked via the difference SQL total vs. cube.
n_null = sql("SELECT " + "+".join(
    f"(SELECT COUNT(*) FROM {c} WHERE obs_value IS NULL)"
    for c, _ in DATASETS))[0][0]
n_obs = int(sparql("SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE "
                   "{ ?o a qb:Observation }")[0]["c"]["value"])
n_all = sql("SELECT " + "+".join(f"(SELECT COUNT(*) FROM {c})"
                                 for c, _ in DATASETS))[0][0]
ok &= report("Missing rows without value filtered out",
             (n_all - n_null) == n_obs and n_null > 0,
             f"SQL={n_all} - {n_null} NULL = {n_all - n_null}, Cube={n_obs}")

# 8. value and flag are separate
ok &= check("Observations WITH flag (value stays clean decimal)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o a qb:Observation ; estat:obsFlag ?f }""",
            "SELECT " + "+".join(
                f"(SELECT COUNT(*) FROM {c} WHERE obs_value IS NOT NULL "
                f"AND obs_flag IS NOT NULL)" for c, _ in DATASETS))
# No flag character is in a measured value: all values are typed as
# xsd:decimal.
r = sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                ?o sdmx-measure:obsValue ?v .
                FILTER(DATATYPE(?v) != xsd:decimal) }""")
ok &= report("Measured values all xsd:decimal (no flag in value)",
             int(r[0]["c"]["value"]) == 0,
             f"deviations={r[0]['c']['value']}")

# 9. domain sample: DE solar PV capacity 2023 against the TSV
print("-" * 100)
# The expected value is read from the bulk TSV, not from the database, so
# that the load is not checked against itself. geo=DE, siec=RA420 (solar PV), plant_tec=CAP_NET_ELC,
# operator=TOTAL, unit=MW, year 2023.
import gzip

want = None
with gzip.open(os.path.join(BASE, "data", "nrg_inf_epc.tsv.gz"),
               "rt", encoding="utf-8") as f:
    head = f.readline().rstrip("\n").split("\t")
    dims = head[0].split("\\")[0].split(",")
    periods = [h.strip() for h in head[1:]]
    yi = periods.index("2023")
    for line in f:
        parts = line.rstrip("\n").split("\t")
        if parts[0].split(",") == ["A", "RA420", "CAP_NET_ELC", "TOTAL", "MW", "DE"]:
            want = parts[1 + yi].split()[0]
            break
r = sparql("""SELECT ?v WHERE {
                ?o qb:dataSet estat:ds_nrg_inf_epc ;
                   estat:siec <https://ec.europa.eu/eurostat/vocab/siec/RA420> ;
                   estat:plantTec <https://ec.europa.eu/eurostat/vocab/plant_tec/CAP_NET_ELC> ;
                   estat:operator <https://ec.europa.eu/eurostat/vocab/operator/TOTAL> ;
                   sdmx-dimension:refArea <http://data.europa.eu/nuts/code/DE> ;
                   sdmx-dimension:timePeriod "2023"^^xsd:gYear ;
                   sdmx-measure:obsValue ?v }""")
got = r[0]["v"]["value"] if r else "(none)"
ok &= check_val("DE solar PV net capacity 2023 (MW) against the TSV",
                got if r else 0, want)

# 10. NUTS anchor: valid codes, and live resolution in eu_vocabularies
print("-" * 100)
# 10a: code-list check against data/nuts_codes.txt (codes extracted from the
# NUTS SKOS file 20260701-0) -- a file check, not an endpoint join.
nuts = {ln.strip() for ln in
        open(os.path.join(BASE, "data", "nuts_codes.txt"), encoding="utf-8")
        if ln.strip() and not ln.startswith("#")}
areas = {b["a"]["value"] for b in sparql(
    """SELECT DISTINCT ?a WHERE {
         ?o a qb:Observation ; sdmx-dimension:refArea ?a }""")}
PRE = "http://data.europa.eu/nuts/code/"
bad = [a for a in areas if not a.startswith(PRE) or a[len(PRE):] not in nuts]
ok &= report("refArea codes valid (NUTS code list, SKOS file 20260701-0)",
             not bad and len(areas) > 1000,
             f"{len(areas) - len(bad)}/{len(areas)} valid codes")

# 10b: live resolution -- every refArea IRI is a NUTS concept in the
# eu_vocabularies store (Ontop endpoint :18181, scheme http://data.europa.eu/nuts).
EUVOC = "http://127.0.0.1:18181/sparql"
srt = sorted(areas)
hit = 0
for i in range(0, len(srt), 400):
    vals = " ".join(f"<{a}>" for a in srt[i:i + 400])
    r = requests.post(EUVOC, data={"query": f"""
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {{ VALUES ?a {{ {vals} }}
          ?a skos:inScheme <http://data.europa.eu/nuts> }}"""},
        headers={"Accept": "application/sparql-results+json"}, timeout=300)
    r.raise_for_status()
    hit += int(r.json()["results"]["bindings"][0]["c"]["value"])
ok &= report("refArea IRIs resolved live in eu_vocabularies (:18181)",
             hit == len(areas),
             f"{hit}/{len(areas)} resolved")

# 11. NUTS levels: the regional join reaches down to NUTS-3
ok &= check("of which NUTS-3 regions (5 characters) in demo_r_pjanaggr3",
            f"""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {{
                  ?o qb:dataSet estat:ds_demo_r_pjanaggr3 ;
                     sdmx-dimension:refArea ?a .
                  FILTER(STRLEN(STRAFTER(STR(?a), "{PRE}")) = 5) }}""",
            "SELECT COUNT(DISTINCT geo) FROM demo_r_pjanaggr3 "
            "WHERE LENGTH(geo)=5 AND obs_value IS NOT NULL")

# 12. two time datatypes: year vs. month
print("-" * 100)
ok &= check("Annual Observations (xsd:gYear, 4 annual cubes)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o a qb:Observation ; sdmx-dimension:timePeriod ?t .
                 FILTER(DATATYPE(?t) = xsd:gYear) }""",
            "SELECT " + "+".join(
                f"(SELECT COUNT(*) FROM {c} WHERE obs_value IS NOT NULL)"
                for c, _ in DATASETS if c != "nrg_cb_pem"))
ok &= check("Monthly Observations (xsd:gYearMonth, nrg_cb_pem only)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o a qb:Observation ; sdmx-dimension:timePeriod ?t .
                 FILTER(DATATYPE(?t) = xsd:gYearMonth) }""",
            "SELECT COUNT(*) FROM nrg_cb_pem WHERE obs_value IS NOT NULL")

# 13. aggregate with flag exclusion
print("-" * 100)
# Sum of the population of all German NUTS-3 districts 2023 (sex=T, age=TOTAL),
# unflagged values only. Of 407 German districts, 400 carry the flag 'b' for
# 2023 (census-2022 break in series), only 7 are unflagged, so the flag
# exclusion changes the result strongly.
# With a plain SUM(?v) Ontop sums the distinct values; with
# COUNT(DISTINCT ?o) in the same projection block the sum is correct.
r = sparql(f"""SELECT (COUNT(DISTINCT ?o) AS ?n) (SUM(?v) AS ?c) WHERE {{
                 ?o qb:dataSet estat:ds_demo_r_pjanaggr3 ;
                    sdmx-dimension:sex <https://ec.europa.eu/eurostat/vocab/sex/T> ;
                    sdmx-dimension:age <https://ec.europa.eu/eurostat/vocab/age/TOTAL> ;
                    sdmx-dimension:timePeriod "2023"^^xsd:gYear ;
                    sdmx-dimension:refArea ?a ;
                    sdmx-measure:obsValue ?v .
                 FILTER NOT EXISTS {{ ?o estat:obsFlag ?f }}
                 FILTER(STRSTARTS(STR(?a), "{PRE}DE") &&
                        STRLEN(STRAFTER(STR(?a), "{PRE}")) = 5) }}""")
s = sql("""SELECT COUNT(*), SUM(obs_value) FROM demo_r_pjanaggr3
           WHERE sex='T' AND age='TOTAL' AND time_period='2023'
             AND geo LIKE 'DE%' AND LENGTH(geo)=5
             AND obs_value IS NOT NULL AND obs_flag IS NULL""")[0]
ok &= check_val("DE districts 2023: population sum WITHOUT flagged values",
                r[0]["c"]["value"], s[1])
ok &= check_val("  Observations included", r[0]["n"]["value"], s[0])

# 14. qb structure: DSD and components are queryable
print("-" * 100)
r = sparql("""SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {
                ?ds a qb:DataSet ; qb:structure ?d }""")
n = int(r[0]["c"]["value"])
ok &= report("qb:DataStructureDefinitions (one per cube)", n == 5,
             f"SPARQL={n:9d}  EXPECTED=        5")

# 15. code lists: the SIEC concepts hang on the Observations
ok &= check("SIEC concepts in nrg_inf_epc (skos:Concept from the DSD)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?o qb:dataSet estat:ds_nrg_inf_epc ; estat:siec ?s }""",
            "SELECT COUNT(DISTINCT siec) FROM nrg_inf_epc "
            "WHERE obs_value IS NOT NULL")
# The IRIs the mapping produces have to be the concepts of the generated
# code lists, and these concepts have to be served by the endpoint, not only
# be in the TTL file.
siec_iris = {b["s"]["value"] for b in sparql(
    """SELECT DISTINCT ?s WHERE {
         ?o qb:dataSet estat:ds_nrg_inf_epc ; estat:siec ?s }""")}
cl = open(os.path.join(BASE, "ontology", "codelist_siec.ttl"),
          encoding="utf-8").read()
missing = [i for i in siec_iris if f"<{i}> a skos:Concept" not in cl]
ok &= report("  every SIEC IRI is a skos:Concept of the code list",
             not missing and len(siec_iris) == 18,
             f"{len(siec_iris) - len(missing)}/{len(siec_iris)} evidenced")

# 15b. the code lists are queryable at the endpoint
# Ontop 5.4.0 does not serve SKOS annotations from the ontology:
# skos:prefLabel/notation/inScheme lie outside OWL 2 QL and are discarded on
# loading without an error. The following checks count the code-list triples
# via SPARQL against the SQL truth, so a missing code-list mapping fails them.
print("-" * 100)
ok &= check("Code-list concepts (skos:Concept, mapped relationally)",
            """SELECT (COUNT(DISTINCT ?con) AS ?c) WHERE {
                 ?con skos:inScheme ?s }""",
            "SELECT COUNT(*) FROM codelist WHERE kind='Concept'")
ok &= check("  skos:prefLabel (en/de/fr across all code lists)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a skos:prefLabel ?l }",
            "SELECT COUNT(*) FROM codelist_label")
ok &= check("  skos:notation (concepts + ConceptSchemes)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a skos:notation ?n }",
            "SELECT COUNT(*) FROM codelist WHERE notation IS NOT NULL")
ok &= check("  skos:inScheme (every concept hangs in its scheme)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a skos:inScheme ?s }",
            "SELECT COUNT(*) FROM codelist "
            "WHERE kind='Concept' AND scheme_iri IS NOT NULL")
# Eurostat code lists are flat (no parent element) -> no skos:broader.
# Checks that the endpoint claims no hierarchy the source does not have.
ok &= check("  skos:broader (code lists flat, expected 0)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a skos:broader ?b }",
            "SELECT COUNT(*) FROM codelist WHERE broader_iri IS NOT NULL")
ok &= check("  skos:ConceptScheme (one per code list)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a a skos:ConceptScheme ; "
            "skos:notation ?n }",
            "SELECT COUNT(*) FROM codelist WHERE kind='ConceptScheme'")

# The relational table is generated from the TTL files; the concept sets
# have to be equal.
ttl_iris = set()
for fn in sorted(os.listdir(os.path.join(BASE, "ontology"))):
    if fn.startswith("codelist_") and fn.endswith(".ttl"):
        for line in open(os.path.join(BASE, "ontology", fn),
                         encoding="utf-8"):
            if " a skos:Concept ;" in line and line.startswith("<"):
                ttl_iris.add(line.split(">")[0][1:])
ep_iris = {b["c"]["value"] for b in sparql(
    "SELECT DISTINCT ?c WHERE { ?c skos:inScheme ?s }")}
ok &= report("  endpoint concepts == TTL concepts (no drift)",
             ep_iris == ttl_iris,
             f"endpoint={len(ep_iris):6d}  TTL={len(ttl_iris):6d}  "
             f"difference={len(ep_iris ^ ttl_iris)}")

# A template that consists of one placeholder only turns a complete IRI into
# a relative IRI behind http://example.com/base/. This check rules it out.
rel = sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                  ?a skos:inScheme ?s
                  FILTER(STRSTARTS(STR(?a), "http://example.com/base/")) }""")
ok &= report("  no relative IRIs (example.com/base) in the code list",
             int(rel[0]["c"]["value"]) == 0,
             f"found={int(rel[0]['c']['value']):9d}")

# 16. licence filter is effective in the cube
print("-" * 100)
# No non-EU/EFTA/candidate country and no Eurostat aggregate is in the cube
# (see ATTRIBUTION.md).
bad_geo = sparql(f"""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {{
                       ?o a qb:Observation ; sdmx-dimension:refArea ?a .
                       FILTER(?a IN (<{PRE}GE>, <{PRE}MD>, <{PRE}XK>,
                                     <{PRE}UK>, <{PRE}EU27_2020>, <{PRE}EA20>)) }}""")
n_bad = int(bad_geo[0]["c"]["value"])
ok &= report("Licence gate: no GE/MD/XK/UK/EU aggregate areas",
             n_bad == 0, f"found={n_bad:9d}")

print("=" * 100)
print(f"RESULT: {N[0]}/{N[1]} — "
      + ("ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above"))
sys.exit(0 if ok else 1)
