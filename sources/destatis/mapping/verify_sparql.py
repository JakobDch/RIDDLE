# -*- coding: utf-8 -*-
"""Verifies the destatis Ontop endpoint via SPARQL against the SQL truth.

Every check asks the same question twice — once as SPARQL to Ontop,
once as SQL to PostgreSQL (or against the source file) — and compares.
Result goes to mapping/VERIFICATION_OUTPUT.txt.

Prerequisite: Ontop endpoint on 127.0.0.1:18146 and PostgreSQL on
127.0.0.1:55432.
"""
import csv
import io
import os
import sys
import urllib.parse
import urllib.request

from decimal import Decimal

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPARQL = "http://127.0.0.1:18146/sparql"
DSN = dict(host="127.0.0.1", port=55432, dbname="destatis",
           user="riddle", password="riddle")

PREFIXES = """
PREFIX qb:    <http://purl.org/linked-data/cube#>
PREFIX dstat: <https://www-genesis.destatis.de/ontology/cube#>
PREFIX skos:  <http://www.w3.org/2004/02/skos/core#>
PREFIX xsd:   <http://www.w3.org/2001/XMLSchema#>
PREFIX sdmx-dimension: <http://purl.org/linked-data/sdmx/2009/dimension#>
PREFIX sdmx-measure:   <http://purl.org/linked-data/sdmx/2009/measure#>
PREFIX sdmx-attribute: <http://purl.org/linked-data/sdmx/2009/attribute#>
"""

RESULTS = []


def sparql(q):
    req = urllib.request.Request(
        SPARQL, data=(PREFIXES + q).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/sparql-query",
                 "Accept": "text/csv"})
    with urllib.request.urlopen(req, timeout=300) as r:
        rows = list(csv.reader(io.StringIO(r.read().decode("utf-8"))))
    return rows[0], rows[1:]


def sparql_scalar(q):
    _, rows = sparql(q)
    return rows[0][0] if rows and rows[0] else None


def sql_scalar(cur, q):
    cur.execute(q)
    r = cur.fetchone()
    return r[0] if r else None


def check(name, got, want, note=""):
    # Numbers are compared numerically: Ontop returns sums as '432128303.0',
    # PostgreSQL as '432128303'.
    if isinstance(got, Decimal) or isinstance(want, Decimal):
        ok = Decimal(str(got)) == Decimal(str(want))
    else:
        ok = str(got) == str(want)
    RESULTS.append((ok, name, got, want, note))
    print(f"[{'OK ' if ok else 'FAIL'}] {name}\n"
          f"        SPARQL={got}  SQL/source={want}"
          + (f"  ({note})" if note else ""))
    return ok


def main():
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    print("=" * 78)
    print("destatis — SPARQL (Ontop :18146) against SQL (PostgreSQL) "
          "and against the source file")
    print("=" * 78)

    # 1. Observations total
    check("1. qb:Observation total",
          sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE { ?o a qb:Observation }"),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM tab_43312_0001)
                                  + (SELECT count(*) FROM tab_43312_0002)"""),
          "including rows without value (with dstat:obsMarker)")

    # 2./3. Observations per DataSet
    for i, (ds, tab) in enumerate(
            [("ds_43312_0001", "tab_43312_0001"),
             ("ds_43312_0002", "tab_43312_0002")], start=2):
        check(f"{i}. Observations in {ds}",
              sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE "
                            "{ ?o qb:dataSet dstat:%s }" % ds),
              sql_scalar(cur, f"SELECT count(*) FROM {tab}"))
        check(f"{i}b. of which with value (obsValue) in {ds}",
              sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE "
                            "{ ?o qb:dataSet dstat:%s ; sdmx-measure:obsValue ?v }" % ds),
              sql_scalar(cur, f"SELECT count(*) FROM {tab} "
                              "WHERE obs_value IS NOT NULL"))
        for mk in (".", "...", "-"):
            check(f"{i}c. of which with marker '{mk}' (without value) in {ds}",
                  sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE { ?o qb:dataSet dstat:%s ; "
                                "dstat:obsMarker '%s' . FILTER NOT EXISTS "
                                "{ ?o sdmx-measure:obsValue ?v } }" % (ds, mk)),
                  sql_scalar(cur, f"SELECT count(*) FROM {tab} "
                                  f"WHERE obs_marker = '{mk}' AND obs_value IS NULL"))

    # 4. Sample value against the source file (not SQL), which also checks
    # the loading path (comma decimal separator).
    want = None
    with open(os.path.join(BASE, "data", "43312-0001.csv"),
              encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if (r["time"] == "2024"
                    and r["1_variable_attribute_code"] == "MONAT12"
                    and r["3_variable_attribute_code"] == "PHOTO-01"
                    and r["value_variable_code"] == "LST013"):
                want = r["value"].replace(",", ".")
                break
    got = sparql_scalar("""
        SELECT ?v WHERE {
          <https://www-genesis.destatis.de/data/43312-0001/PHOTO-01/LST013/2024-12>
            sdmx-measure:obsValue ?v }""")
    check("4. Sample PV net nominal capacity 2024-12 against the SOURCE FILE",
          got, want, "MW, comma decimal separator of the source")

    # 5. NUTS anchor: valid code + live resolution in eu_vocabularies
    # 5a: code-list check against eurostat/data/nuts_codes.txt (codes
    # extracted from the NUTS SKOS file 20260701-0) -- a file check.
    nuts_file = os.path.join(os.path.dirname(BASE), "eurostat", "data",
                             "nuts_codes.txt")
    nuts = {ln.strip() for ln in open(nuts_file, encoding="utf-8")
            if ln.strip() and not ln.startswith("#")}
    _, rows = sparql("""SELECT DISTINCT ?a WHERE
                        { ?o a qb:Observation ; sdmx-dimension:refArea ?a }""")
    areas = [r[0] for r in rows]
    unresolved = [a for a in areas
                  if a.rsplit("/", 1)[-1] not in nuts]
    check("5a. refArea codes valid (NUTS code list, SKOS file 20260701-0)",
          f"{len(areas)} IRI(s), {len(unresolved)} invalid",
          f"{len(areas)} IRI(s), 0 invalid",
          f"{areas[0] if areas else '-'}")

    # 5b: live resolution in the eu_vocabularies store (Ontop variant :18181).
    vals = " ".join(f"<{a}>" for a in areas)
    q = ("PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
         "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { VALUES ?a { " + vals +
         " } ?a skos:inScheme <http://data.europa.eu/nuts> }")
    req = urllib.request.Request(
        "http://127.0.0.1:18181/sparql",
        data=urllib.parse.urlencode({"query": q}).encode(),
        headers={"Accept": "text/csv"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        hit = int(resp.read().decode().splitlines()[1])
    check("5b. refArea IRIs resolved live in eu_vocabularies (:18181)",
          f"{hit}/{len(areas)} resolved",
          f"{len(areas)}/{len(areas)} resolved",
          "skos:inScheme <http://data.europa.eu/nuts>")

    # 6. @de labels of the energy carriers
    check("6. German labels of the energy carriers (language policy)",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?c skos:inScheme
                 <https://www-genesis.destatis.de/vocab/energy-carrier> ;
                 skos:prefLabel ?l . FILTER(LANG(?l) = "de") }"""),
          sql_scalar(cur, "SELECT count(*) FROM codelist_energietraeger"),
          "ontology/mapping English, original term kept as @de")

    # 7. closeMatch to SIEC (eurostat)
    check("7. closeMatch edges to SIEC (eurostat)",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?c skos:closeMatch ?t
              FILTER(STRSTARTS(STR(?t),
                     "https://ec.europa.eu/eurostat/vocab/siec/")) }"""),
          sql_scalar(cur, "SELECT count(siec_code) "
                          "FROM codelist_energietraeger"),
          "the federation anchor destatis -> eurostat")

    # 8. closeMatch to mastr
    check("8. closeMatch edges to mastr",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?c skos:closeMatch ?t
              FILTER(STRSTARTS(STR(?t),
                     "https://marktstammdatenregister.de/ontology/")) }"""),
          sql_scalar(cur, "SELECT count(mastr_class) "
                          "FROM codelist_energietraeger"),
          "the federation anchor destatis -> mastr")

    # 9. time datatype xsd:gYearMonth
    check("9. timePeriod is typed (xsd:gYearMonth)",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?o sdmx-dimension:timePeriod ?t
              FILTER(DATATYPE(?t) = xsd:gYearMonth) }"""),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM tab_43312_0001
                                  )
                                  + (SELECT count(*) FROM tab_43312_0002)"""),
          "literal period despite rdfs:range rdfs:Resource — patch in the build")

    # 10. refYear numerically aggregable
    check("10. refYear is xsd:integer and numerically filterable",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?o dstat:refYear ?y FILTER(?y >= 2024) }"""),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM tab_43312_0001
                                     WHERE jahr>=2024)
                                  + (SELECT count(*) FROM tab_43312_0002
                                     WHERE jahr>=2024)"""),
          "hence kept in addition to the gYearMonth period")

    # 11. Aggregate: sum of electricity fed in 2024 (compared as Decimal)
    got11 = sparql_scalar("""SELECT (SUM(?v) AS ?s) WHERE {
              ?o qb:measureType
                 <https://www-genesis.destatis.de/vocab/measure/SPE001> ;
                 dstat:energyCarrier
                 <https://www-genesis.destatis.de/vocab/energy-carrier/INSGESAMT> ;
                 dstat:refYear 2024 ;
                 sdmx-measure:obsValue ?v }""")
    want11 = sql_scalar(cur, """SELECT sum(obs_value) FROM tab_43312_0001
                                WHERE merkmal_code='SPE001'
                                  AND energietraeger_code='INSGESAMT'
                                  AND jahr=2024""")
    check("11. Aggregate: sum of electricity fed in 2024 (Insgesamt rows only)",
          Decimal(got11), Decimal(want11),
          "MWh, 12 months; numeric comparison (Ontop '…​.0' vs. PG '…')")

    # 12. units are Eurostat IRIs (shared vocabulary)
    _, rows = sparql("""SELECT DISTINCT ?u WHERE {
        ?o a qb:Observation ; sdmx-attribute:unitMeasure ?u }""")
    units = sorted(r[0] for r in rows)
    foreign = [u for u in units
               if not u.startswith("https://ec.europa.eu/eurostat/vocab/unit/")]
    check("12. unitMeasure reuses the Eurostat UNIT IRIs",
          f"{len(units)} units, {len(foreign)} foreign",
          f"{len(units)} units, 0 foreign",
          ", ".join(u.rsplit("/", 1)[-1] for u in units))

    # 13. measure dimension complete
    check("13. every Observation carries qb:measureType (measure dimension)",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?o a qb:Observation ; qb:measureType ?m }"""),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM tab_43312_0001)
                                  + (SELECT count(*) FROM tab_43312_0002)"""))

    # 14. missing values: Observation without value but with marker
    check("14. Observations without value carry exactly one marker",
          sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
              ?o a qb:Observation ; dstat:obsMarker ?mk .
              FILTER NOT EXISTS { ?o sdmx-measure:obsValue ?v } }"""),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM tab_43312_0001 WHERE obs_value IS NULL)
                                  + (SELECT count(*) FROM tab_43312_0002 WHERE obs_value IS NULL)"""),
          "'.' confidential, '...' later, '-' nothing")

    # 15. Concepts in the destatis IRI space only: the reused vocabularies
    # bring their own skos:Concept instances (SDMX code lists, Eurostat UNIT).
    # 74 concepts = 46 energy carriers + 12 months + 10 countries + 6 Merkmale.
    # Class membership comes from the ontology; energy carriers, Merkmale and
    # countries are also mapped (see schema.sql).
    n_expected = sum(sql_scalar(cur, q) for q in (
        "SELECT count(*) FROM codelist_energietraeger",
        "SELECT count(DISTINCT monat_code) FROM tab_43312_0001",
        "SELECT count(DISTINCT land_code) FROM tab_43312_0002",
        """SELECT count(*) FROM (SELECT merkmal_code FROM tab_43312_0001
                                 UNION SELECT merkmal_code
                                 FROM tab_43312_0002) t"""))
    check("15. skos:Concepts in the destatis IRI space (4 code lists)",
          sparql_scalar("""SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {
              ?c a skos:Concept
              FILTER(STRSTARTS(STR(?c),
                     "https://www-genesis.destatis.de/vocab/")) }"""),
          n_expected,
          "46 energy carriers + 12 months + 10 countries + 6 Merkmale; "
          "foreign vocabularies deliberately excluded")

    # 16. labels of the three relational code lists per language
    for scheme, tab in (("energy-carrier", "codelist_energietraeger"),
                        ("measure", "codelist_merkmal"),
                        ("country", "codelist_country")):
        for lang in ("de", "en"):
            check(f"16. prefLabel@{lang} of code list {scheme}",
                  sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
                      ?c skos:inScheme
                         <https://www-genesis.destatis.de/vocab/%s> ;
                         skos:prefLabel ?l . FILTER(LANG(?l) = "%s") }"""
                                % (scheme, lang)),
                  sql_scalar(cur, f"SELECT count(label_{lang}) FROM {tab}"))
        check(f"16. skos:notation of code list {scheme}",
              sparql_scalar("""SELECT (COUNT(*) AS ?n) WHERE {
                  ?c skos:inScheme <https://www-genesis.destatis.de/vocab/%s> ;
                     skos:notation ?x }""" % scheme),
              sql_scalar(cur, f"SELECT count(*) FROM {tab}"))

    # 17. untyped COUNT(*) of the multiply mapped predicates
    # skos:prefLabel/skos:notation come from several TriplesMaps; the
    # unfiltered count must neither duplicate nor lose rows.
    check("17. COUNT(*) skos:prefLabel = rows (de + en, 3 code lists)",
          sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE { ?s skos:prefLabel ?o }"),
          sql_scalar(cur, """SELECT
              (SELECT count(label_de) + count(label_en) FROM codelist_energietraeger)
            + (SELECT count(label_de) + count(label_en) FROM codelist_merkmal)
            + (SELECT count(label_de) + count(label_en) FROM codelist_country)"""))
    check("17. COUNT(*) skos:notation = rows (3 code lists)",
          sparql_scalar("SELECT (COUNT(*) AS ?n) WHERE { ?s skos:notation ?o }"),
          sql_scalar(cur, """SELECT (SELECT count(*) FROM codelist_energietraeger)
                                  + (SELECT count(*) FROM codelist_merkmal)
                                  + (SELECT count(*) FROM codelist_country)"""))

    # 18. every partner country of the trade table has a label
    check("18. Partner countries with prefLabel (dstat:partnerCountry)",
          sparql_scalar("""SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {
              ?o dstat:partnerCountry ?c . ?c skos:prefLabel ?l }"""),
          sql_scalar(cur, "SELECT count(DISTINCT land_code) FROM tab_43312_0002"),
          "Niederlande -> ST148 resolvable without knowledge of GENESIS codes")

    # Summary
    ok = sum(1 for r in RESULTS if r[0])
    print("-" * 78)
    print(f"RESULT: {ok}/{len(RESULTS)} checks passed")

    out = os.path.join(BASE, "mapping", "VERIFICATION_OUTPUT.txt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("destatis — SPARQL verification against the SQL truth\n")
        f.write("Endpoint: Ontop 5.4.0, 127.0.0.1:18146, DB destatis\n")
        f.write("=" * 78 + "\n\n")
        for okk, name, got, want, note in RESULTS:
            f.write(f"[{'OK ' if okk else 'FAIL'}] {name}\n")
            f.write(f"        SPARQL     = {got}\n")
            f.write(f"        SQL/source = {want}\n")
            if note:
                f.write(f"        Note       : {note}\n")
            f.write("\n")
        f.write("-" * 78 + f"\nRESULT: {ok}/{len(RESULTS)} passed\n")
    print(f"[OK] written: {out}")
    cur.close()
    conn.close()
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
