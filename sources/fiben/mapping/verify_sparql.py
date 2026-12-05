# -*- coding: utf-8 -*-
"""Verifies the FIBEN VKG: every class and every predicate, SQL vs SPARQL.

    python verify_sparql.py
    FIBEN_EP=http://127.0.0.1:18965/sparql FIBEN_SCHEMA=fiben_stage python verify_sparql.py

Classes:    SQL count(DISTINCT subject IRI) over every TriplesMap asserting the
            class or one of its subclasses (ontology) vs SPARQL COUNT(DISTINCT ?s).
Predicates: SQL count(DISTINCT (s, o)) over every POM of the predicate vs the
            untyped SPARQL COUNT(*) { ?s p ?o } (set semantics). This catches
            Ontop 5.4.0 miscounting aggregates when several maps put the same
            predicate on one subject.
Above BIG rows (only ELEMENTSOFFINANCIALREPORT, 8.1 M) the non-distinct counts
are compared (each link row yields one triple per subject family).
Then: typed vs untyped aggregates on the shared XBRL fact IRIs, the
corporation count, coverage of the report link and example queries.
"""
import os, re, sys, json, time
import requests, psycopg2
from rdflib import Graph, Namespace, RDFS, URIRef

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
EP = os.environ.get("FIBEN_EP", "http://127.0.0.1:18165/sparql")
SCHEMA = os.environ.get("FIBEN_SCHEMA", "public")
BIG = 3_000_000
RR = Namespace("http://www.w3.org/ns/r2rml#")
FIBEN = "https://github.com/IBM/fiben-benchmark/ontology#"
FIBO = "https://spec.edmcouncil.org/fibo/ontology/"
CORP = FIBO + "BE/LegalEntities/CorporateBodies/Corporation"
PFX = f"""PREFIX fiben: <{FIBEN}>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX corp:  <{FIBO}BE/LegalEntities/CorporateBodies/>
PREFIX rel:   <{FIBO}FND/Relations/Relations/>
"""

def sp(q, t=1800):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status(); return r.json()["results"]["bindings"]

def spn(q):
    b = sp(q); return int(b[0]["n"]["value"]) if b else 0

_C = psycopg2.connect(host="127.0.0.1", port=55432, dbname="fiben", user="riddle",
                      password="riddle", options=f"-c search_path={SCHEMA}")
_C.autocommit = True
def sql(q):
    cur = _C.cursor(); cur.execute(q); v = cur.fetchall(); cur.close(); return v

ok = True
def report(label, a, e):
    global ok
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:58s} SPARQL={a:>11,}  SQL={e:>11,}", flush=True)

# Mapping
g = Graph(); g.parse(os.path.join(HERE, "fiben.r2rml.ttl"), format="turtle",
                     publicID="http://verify.local/map")
onto = Graph()
for f in ("fiben-ext.ttl", "fibo-subset.ttl"):
    onto.parse(os.path.join(HERE, "..", "ontology", f), format="turtle")

def one(s, p): return next(iter(g.objects(s, p)), None)

def texpr(t):
    """R2RML template -> SQL text expression."""
    parts, pos = [], 0
    for m in re.finditer(r"\{([^}]*)\}", t):
        if t[pos:m.start()]: parts.append("'" + t[pos:m.start()] + "'")
        parts.append(f"(t.{m.group(1)})::text"); pos = m.end()
    if t[pos:]: parts.append("'" + t[pos:] + "'")
    return " || ".join(parts)

maps = []
for tm in set(g.subjects(RR.logicalTable, None)):
    lt = one(tm, RR.logicalTable)
    tn, sq = one(lt, RR.tableName), one(lt, RR.sqlQuery)
    sm = one(tm, RR.subjectMap)
    m = {"id": str(tm).split("#")[-1],
         "src": str(tn) if tn is not None else f"({sq})",
         "s": texpr(str(one(sm, RR.template))),
         "classes": [str(c) for c in g.objects(sm, RR["class"])], "poms": []}
    for pom in g.objects(tm, RR.predicateObjectMap):
        p = str(one(pom, RR.predicate)); om = one(pom, RR.objectMap)
        if one(om, RR.column) is not None:
            o = f"(t.{one(om, RR.column)})::text"
        else:
            o = texpr(str(one(om, RR.template)))
        m["poms"].append((p, o))
    maps.append(m)

_RC = {}
def rows(m):
    if m["id"] not in _RC:
        _RC[m["id"]] = sql(f"SELECT count(*) FROM {m['src']} t")[0][0]
    return _RC[m["id"]]

def subclasses(c):
    out, todo = {c}, [URIRef(c)]
    while todo:
        x = todo.pop()
        for s in onto.subjects(RDFS.subClassOf, x):
            if str(s) not in out:
                out.add(str(s)); todo.append(s)
    return out

print("=" * 96)
print(f"CLASSES  (endpoint {EP}, schema {SCHEMA})")
print("=" * 96)
classes = sorted({c for m in maps for c in m["classes"]} |
                 {str(o) for o in onto.objects(None, RDFS.subClassOf)})
for c in classes:
    sub = subclasses(c)
    ms = [m for m in maps if set(m["classes"]) & sub]
    if not ms:
        continue
    big = sum(rows(m) for m in ms) > BIG
    u = " UNION ALL ".join(f"SELECT {m['s']} AS iri FROM {m['src']} t" for m in ms)
    e = sql(f"SELECT {'count(iri)' if big else 'count(DISTINCT iri)'} FROM ({u}) u")[0][0]
    a = spn(f"SELECT ({'COUNT(?s)' if big else 'COUNT(DISTINCT ?s)'} AS ?n) WHERE {{ ?s a <{c}> }}")
    if c == CORP:
        # own records only: persons reached through a range axiom must not appear
        e = sql("SELECT count(*) FROM corporation")[0][0]
    report(("· " if big else "") + c.replace(FIBEN, "fiben:").replace(FIBO, "fibo:"), a, e)

print()
print("=" * 96)
print("PREDICATES  (untyped COUNT(*) vs distinct (s,o) in SQL)")
print("=" * 96)
preds = {}
for m in maps:
    for p, o in m["poms"]:
        preds.setdefault(p, []).append((m, o))
multi = []
for p, lst in sorted(preds.items()):
    if len(lst) > 1: multi.append(p)
    big = sum(rows(m) for m, _ in lst) > BIG
    u = " UNION ALL ".join(f"SELECT {m['s']} AS s, {o} AS o FROM {m['src']} t" for m, o in lst)
    e = sql(f"SELECT {'count(*)' if big else 'count(DISTINCT (s, o))'} FROM ({u}) u "
            f"WHERE s IS NOT NULL AND o IS NOT NULL")[0][0]
    a = spn(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o }}")
    lab = p.replace(FIBEN, "fiben:").replace(FIBO, "fibo:").replace(
        "http://www.w3.org/2000/01/rdf-schema#", "rdfs:")
    report(("· " if big else "") + lab + (f"  [{len(lst)} maps]" if len(lst) > 1 else ""), a, e)
print(f"   {len(preds)} predicates, {len(multi)} mapped by more than one POM")

print()
print("=" * 96)
print("SHARED XBRL FACT IRIs: typed vs untyped aggregates")
print("=" * 96)
# The 126 concept tables type the DISCLOSURE / ELEMENTOFFINANCIALSTATEMENT IRI.
for cls, tab, pk in (("DISCLOSURE", "disclosure", "disclosureid"),
                     ("ELEMENTOFFINANCIALSTATEMENT", "elementoffinancialstatement",
                      "elementoffinancialstatementid")):
    e_n, e_sum = sql(f"SELECT count(hasmetricvalue), sum(hasmetricvalue) FROM {tab}")[0]
    for label, pat in (("typed", f"?s a fiben:{cls} ; fiben:hasMetricvalue ?v ."),
                       ("typed + isMemberof", f"?s a fiben:{cls} ; fiben:isMemberof ?r ; "
                                              "fiben:hasMetricvalue ?v .")):
        b = sp(f"SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?t) WHERE {{ {pat} }}")[0]
        report(f"{cls} {label}: COUNT(value)", int(b["n"]["value"]), e_n)
        good = abs(float(b["t"]["value"]) - e_sum) <= 1e-6 * abs(e_sum); ok &= good
        print(f"[{'OK ' if good else 'MISMATCH'}] {cls} {label}: SUM(value) "
              f"{float(b['t']['value']):,.0f} vs SQL {e_sum:,.0f}")
e = sql("SELECT count(*) FROM revenue")[0][0]
report("REVENUE: COUNT(?v) over typed concept + value",
       spn("SELECT (COUNT(?v) AS ?n) WHERE { ?s a fiben:REVENUE ; fiben:hasMetricvalue ?v }"),
       sql("SELECT count(s.hasmetricvalue) FROM revenue r JOIN elementoffinancialstatement s "
           "ON s.elementoffinancialstatementid = r.revenueid")[0][0])
report("DisclosureConcept: COUNT(?s) non-distinct",
       spn("SELECT (COUNT(?s) AS ?n) WHERE { ?s a fiben:DisclosureConcept }"),
       spn("SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE { ?s a fiben:DisclosureConcept }"))

print()
print("=" * 96)
print("REPORT LINK COVERAGE  (fact -> report -> corporation)")
print("=" * 96)
for cls, tab, pk in (("DISCLOSURE", "disclosure", "disclosureid"),
                     ("ELEMENTOFFINANCIALSTATEMENT", "elementoffinancialstatement",
                      "elementoffinancialstatementid")):
    e = sql(f"SELECT count(DISTINCT x.{pk}) FROM {tab} x JOIN elementsoffinancialreport l "
            f"ON l.elementsoffinancialreportid = x.{pk} JOIN financialreport r "
            f"ON r.financialreportid = l.ismemberof JOIN corporation c "
            f"ON c.corporationid = r.isprovidedby")[0][0]
    a = spn(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a fiben:{cls} ; "
            f"fiben:isMemberof ?r . ?r fiben:isProvidedby ?c . ?c a corp:Corporation }}")
    tot = sql(f"SELECT count(*) FROM {tab}")[0][0]
    report(f"{cls} reaching a corporation (of {tot:,})", a, e)

print()
print("=" * 96)
print("REAL QUERIES")
print("=" * 96)
rows_ = sp("""SELECT ?name ?ticker WHERE {
      ?c a corp:Corporation ; rel:hasLegalName ?name ; fiben:hasTickersymbol ?ticker .
    } ORDER BY ?ticker LIMIT 4""")
for r in rows_:
    print(f"   {r['ticker']['value']:10s} {r['name']['value'][:48]}")
ok &= bool(rows_)
print("   -- SalesRevenueNet of Apple (AAPL), full fiscal years:")
rows_ = sp("""SELECT ?fy ?start ?end ?v ?unit WHERE {
      ?c fiben:hasTickersymbol "AAPL" . ?r fiben:isProvidedby ?c .
      ?e fiben:isMemberof ?r ; a fiben:REVENUE ; fiben:hasName "SalesRevenueNet" ;
         fiben:hasMetricvalue ?v ; fiben:hasUnit ?unit ; fiben:hasMetricyearfiscal ?fy ;
         fiben:hasMetricstartdate ?start ; fiben:hasMetricenddate ?end ;
         fiben:Applicableperiod "yearly" .
    } ORDER BY ?fy""")
for r in rows_:
    print(f"   FY{r['fy']['value']} {r['start']['value']} .. {r['end']['value']}  "
          f"{float(r['v']['value']):>18,.0f} {r['unit']['value']}")
ok &= bool(rows_)

print()
print("=" * 96)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 96)
