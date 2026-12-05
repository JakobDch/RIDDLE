# -*- coding: utf-8 -*-
"""Verify the cwe_secutable VKG: every class and property, SPARQL vs SQL.

The SQL side is computed by evaluating cwe_secutable.r2rml.ttl directly
against PostgreSQL (logical tables -> rows -> subject/object terms), so the
expected numbers follow the mapping without hand-written SQL per term:

  class     SPARQL COUNT(DISTINCT ?s) { ?s a C }   vs  distinct subjects typed C
            (plus subjects/objects implied by rdfs:domain/rdfs:range of the
            ontology, which Ontop applies; a difference between "asserted"
            and "implied" would reveal resources typed only through a link,
            e.g. label-less phantom resources)
  property  SPARQL COUNT(*) { ?s p ?o } (untyped)    vs  distinct (s, o) pairs
            SPARQL COUNT(DISTINCT ?s)                vs  distinct subjects
  The untyped COUNT(*) checks that Ontop's aggregation over properties produced
  by several TriplesMaps returns the right count; it runs for every property,
  including all properties produced by more than one TriplesMap.

Needs PostgreSQL at 127.0.0.1:55432 and the endpoint at 127.0.0.1:18153.
Usage: python verify_sparql.py
"""
import os
import re
import sys
from collections import defaultdict

import psycopg2
import rdflib
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
EP = "http://127.0.0.1:18153/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="cwe_secutable", user="riddle", password="riddle")
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
RDFS = rdflib.RDFS


def sparql(q):
    r = requests.post(EP, data={"query": q}, timeout=1800,
                      headers={"Accept": "application/sparql-results+json"})
    r.raise_for_status()
    return int(r.json()["results"]["bindings"][0]["n"]["value"])


def fill(tpl, row):
    out = []
    for part in re.split(r"(\{[^}]+\})", tpl):
        if part.startswith("{"):
            v = row[part[1:-1]]
            if v is None:
                return None
            out.append(str(v))
        else:
            out.append(part)
    return "".join(out)


def materialise():
    g = rdflib.Graph().parse(os.path.join(HERE, "cwe_secutable.r2rml.ttl"), format="turtle")
    con = psycopg2.connect(**PG)
    cur = con.cursor()
    classes = defaultdict(set)
    pairs = defaultdict(set)
    nmaps = defaultdict(int)
    for tm in g.subjects(rdflib.RDF.type, RR.TriplesMap):
        lt = g.value(tm, RR.logicalTable)
        tn, q = g.value(lt, RR.tableName), g.value(lt, RR.sqlQuery)
        cur.execute(str(q) if q else f'SELECT * FROM "{tn}"')
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        sm = g.value(tm, RR.subjectMap)
        stpl, cls = str(g.value(sm, RR.template)), g.value(sm, RR["class"])
        poms = []
        for pom in g.objects(tm, RR.predicateObjectMap):
            om = g.value(pom, RR.objectMap)
            p = str(g.value(pom, RR.predicate))
            nmaps[p] += 1
            poms.append((p, g.value(om, RR.column), g.value(om, RR.template)))
        for row in rows:
            s = fill(stpl, row)
            if s is None:
                continue
            if cls is not None:
                classes[str(cls)].add(s)
            for p, col, otpl in poms:
                o = row[str(col)] if col is not None else fill(str(otpl), row)
                if o is not None:
                    pairs[p].add((s, ("lit", o) if col is not None else ("iri", o)))
    con.close()
    return classes, pairs, nmaps


def implied(classes, pairs):
    onto = rdflib.Graph().parse(os.path.join(HERE, "..", "ontology", "cwe_secutable.ttl"))
    out = defaultdict(set, {c: set(v) for c, v in classes.items()})
    for p, prs in pairs.items():
        for d in onto.objects(rdflib.URIRef(p), RDFS.domain):
            out[str(d)] |= {s for s, _ in prs}
        for r in onto.objects(rdflib.URIRef(p), RDFS.range):
            if str(r).startswith("http://www.w3.org/2001/XMLSchema#"):
                continue
            out[str(r)] |= {o for _, (k, o) in prs if k == "iri"}
    return out


def main():
    classes, pairs, nmaps = materialise()
    impl = implied(classes, pairs)
    ok = True
    print(f"{'class':60s} {'SQL':>8s} {'implied':>8s} {'SPARQL':>8s}")
    for c in sorted(impl):
        n_sql, n_impl = len(classes.get(c, ())), len(impl[c])
        n_sp = sparql(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{c}> }}")
        good = n_sql == n_impl == n_sp
        ok &= good
        print(f"[{'OK ' if good else 'BAD'}] {c.split('#')[-1]:54s} {n_sql:8d} {n_impl:8d} {n_sp:8d}")
    print()
    print(f"{'property (maps)':60s} {'pairs':>8s} {'COUNT*':>8s} {'subj':>8s} {'DISTs':>8s}")
    for p in sorted(pairs):
        n_pairs = len(pairs[p])
        n_subj = len({s for s, _ in pairs[p]})
        n_cnt = sparql(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o }}")
        n_ds = sparql(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s <{p}> ?o }}")
        good = n_pairs == n_cnt and n_subj == n_ds
        ok &= good
        name = re.split(r"[#/]", p)[-1] + f" ({nmaps[p]})"
        print(f"[{'OK ' if good else 'BAD'}] {name:54s} {n_pairs:8d} {n_cnt:8d} {n_subj:8d} {n_ds:8d}")
    print("\nALL OK" if ok else "\nMISMATCHES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
