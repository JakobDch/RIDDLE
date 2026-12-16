# -*- coding: utf-8 -*-
"""Verify the Ontop variant of eu_vocabularies: SPARQL via Ontop vs. SQL ground truth.

Checks (each SPARQL COUNT against the row count of the statement tables):

  1. total number of triples and of distinct subjects
  2. every class:                 COUNT(*) { ?s a C }
  3. every predicate, untyped:    COUNT(*) { ?s p ?o }            (Ontop undercount check)
  4. every predicate, typed:      COUNT(*) { ?s a C ; p ?o }      for the most frequent
                                                                  class of its subjects
  5. every (predicate, language) and (predicate, datatype) combination:
                                  COUNT(*) { ?s p ?o FILTER(lang(?o) = ...) } etc.
  6. NUTS name lookups used by federated questions (skos:altLabel by NUTS IRI)

With --fuseki URL the class and predicate counts (2-4) are also compared with
the native Fuseki store (the catalogue endpoint); it sends ~250 queries, so
keep it off while the stores are under load.

Defaults: Ontop at http://127.0.0.1:18181/sparql, PostgreSQL at 127.0.0.1:55432
(database euvoc). Other locations via EUVOC_SPARQL, EUVOC_PGHOST, EUVOC_PGPORT
and EUVOC_PGDB, e.g.

    EUVOC_SPARQL=http://127.0.0.1:18181/sparql EUVOC_PGPORT=55432 python verify_sparql.py
"""
import argparse
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("EUVOC_SPARQL", "http://127.0.0.1:18181/sparql")
PG = dict(host=os.environ.get("EUVOC_PGHOST", "127.0.0.1"),
          port=int(os.environ.get("EUVOC_PGPORT", "55432")),
          dbname=os.environ.get("EUVOC_PGDB", "euvoc"), user="riddle", password="riddle")
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
TOTAL = 1758163


def sparql(ep, q):
    r = requests.post(ep, data={"query": q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=1800)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def count(ep, q):
    b = sparql(ep, q)
    return int(b[0]["n"]["value"]) if b and "n" in b[0] else 0


class Checker:
    def __init__(self, fuseki):
        self.con = psycopg2.connect(**PG)
        self.fuseki = fuseki
        self.ok = self.bad = 0

    def sql(self, q, *args):
        cur = self.con.cursor()
        cur.execute(q, args)
        v = cur.fetchall()
        cur.close()
        return v

    def check(self, label, q, sql_n, with_fuseki=False, quiet=False):
        n = count(EP, q)
        f = count(self.fuseki, q) if (with_fuseki and self.fuseki) else None
        good = n == sql_n and (f is None or f == sql_n)
        self.ok += good
        self.bad += not good
        if not good or not quiet:
            extra = f"  Fuseki={f:9d}" if f is not None else ""
            print(f"[{'OK ' if good else 'MISMATCH'}] {label[:70]:70s} SPARQL={n:9d}  SQL={sql_n:9d}{extra}")
        return good


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fuseki", help="SPARQL URL of the native store, e.g. "
                                     "http://127.0.0.1:18180/euvoc/sparql")
    ap.add_argument("--quiet", action="store_true", help="print mismatches only in section 5")
    a = ap.parse_args()
    c = Checker(a.fuseki)

    print("=" * 110)
    print("eu_vocabularies (Ontop variant): SPARQL vs. SQL ground truth")
    print("=" * 110)

    # 1. totals
    sql_total = c.sql("SELECT (SELECT COUNT(*) FROM rdf_type) + (SELECT COUNT(*) FROM iri_statement)"
                      " + (SELECT COUNT(*) FROM literal_statement)")[0][0]
    if sql_total != TOTAL:
        print(f"[MISMATCH] SQL holds {sql_total} triples, the source files {TOTAL}")
        c.bad += 1
    c.check("all triples", "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }", sql_total, True)
    subj = c.sql("SELECT COUNT(*) FROM (SELECT subject, subject_is_bnode FROM rdf_type UNION "
                 "SELECT subject, subject_is_bnode FROM iri_statement UNION "
                 "SELECT subject, subject_is_bnode FROM literal_statement) x")[0][0]
    c.check("distinct subjects", "SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE { ?s ?p ?o }", subj, True)

    # 2. classes
    print("-- classes")
    for cls, n in c.sql("SELECT class_iri, COUNT(*) FROM rdf_type GROUP BY 1 ORDER BY 2 DESC"):
        c.check(f"a <{cls}>", f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{cls}> }}", n, True)
    c.check("rdf:type, untyped", f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{RDF_TYPE}> ?o }}",
            c.sql("SELECT COUNT(*) FROM rdf_type")[0][0], True)

    # 3. + 4. predicates, untyped and typed by the most frequent subject class
    print("-- predicates: untyped COUNT(*), then typed by the most frequent subject class")
    preds = c.sql("""
        SELECT predicate, SUM(n) FROM (
            SELECT predicate, COUNT(*) n FROM iri_statement GROUP BY 1
            UNION ALL SELECT predicate, COUNT(*) FROM literal_statement GROUP BY 1) x
        GROUP BY 1 ORDER BY 1""")
    for p, n in preds:
        c.check(f"<{p}>", f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o }}", int(n), True)
        top = c.sql("""
            SELECT t.class_iri, COUNT(*) FROM (
                SELECT subject FROM iri_statement WHERE predicate = %s
                UNION ALL SELECT subject FROM literal_statement WHERE predicate = %s) x
            JOIN rdf_type t ON t.subject = x.subject
            GROUP BY 1 ORDER BY 2 DESC LIMIT 1""", p, p)
        if top:
            cls, tn = top[0]
            c.check(f"   typed a <{cls.rsplit('/', 1)[-1]}>",
                    f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{cls}> ; <{p}> ?o }}", tn, True)

    # 5. predicate x language / datatype
    print("-- predicate x language / datatype combinations"
          + (" (mismatches only)" if a.quiet else ""))
    for p, lang, n in c.sql("SELECT predicate, lang, COUNT(*) FROM literal_statement "
                            "WHERE lang IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2"):
        c.check(f"<{p}> @{lang}",
                f'SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o FILTER(lang(?o) = "{lang}") }}',
                n, quiet=a.quiet)
    for p, dt, n in c.sql("SELECT predicate, datatype, COUNT(*) FROM literal_statement "
                          "WHERE datatype IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2"):
        c.check(f"<{p}> ^^{dt.rsplit('#', 1)[-1]}",
                f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o FILTER(datatype(?o) = <{dt}>) }}",
                n, quiet=a.quiet)

    # 6. NUTS name lookups (federated questions resolve region names this way)
    print("-- NUTS names")
    for code in ["PL", "PL21", "PL214", "DE11", "UKI"]:
        iri = f"http://data.europa.eu/nuts/code/{code}"
        n = c.sql("SELECT COUNT(*) FROM literal_statement WHERE subject = %s AND "
                  "predicate = 'http://www.w3.org/2004/02/skos/core#altLabel'", iri)[0][0]
        c.check(f"altLabel of {code}",
                f"SELECT (COUNT(*) AS ?n) WHERE {{ <{iri}> <http://www.w3.org/2004/02/skos/core#altLabel> ?o }}",
                n, True)
    n = c.sql("""SELECT COUNT(*) FROM literal_statement l JOIN rdf_type t ON t.subject = l.subject
                 WHERE l.subject LIKE 'http://data.europa.eu/nuts/code/%%'
                   AND l.predicate = 'http://www.w3.org/2004/02/skos/core#altLabel'
                   AND t.class_iri = 'http://www.w3.org/2004/02/skos/core#Concept'""")[0][0]
    c.check("altLabel of all NUTS concepts",
            """SELECT (COUNT(*) AS ?n) WHERE { ?r a <http://www.w3.org/2004/02/skos/core#Concept> ;
                 <http://www.w3.org/2004/02/skos/core#altLabel> ?o
               FILTER(STRSTARTS(STR(?r), "http://data.europa.eu/nuts/code/")) }""", n, True)

    print("=" * 110)
    print(f"{c.ok} OK, {c.bad} mismatches")
    sys.exit(1 if c.bad else 0)


if __name__ == "__main__":
    main()
