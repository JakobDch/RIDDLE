# -*- coding: utf-8 -*-
"""MaStR consistency check: mapping <-> ontology <-> schema.sql."""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from rdflib import Graph, OWL, RDF

B = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # sources/mastr
MAP = os.path.join(B, "mapping", "mastr.r2rml.ttl")
ONT = os.path.join(B, "ontology", "mastr.ttl")
SQL = os.path.join(B, "mapping", "schema.sql")

g = Graph(); g.parse(MAP, format="turtle")
o = Graph(); o.parse(ONT, format="turtle")
declared = set()
for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty):
    declared |= {str(s) for s in o.subjects(RDF.type, t)}
print(f"[OK] ontology {len(o)} triples, {len(declared)} terms")
print(f"[OK] mapping   {len(g)} triples")

txt = open(MAP, encoding="utf-8").read()
NS = "https://marktstammdatenregister.de/ontology/"
used = {NS + m for m in re.findall(r"mastr:([A-Za-z0-9_]+)", txt)}
missing = sorted(u for u in used if u not in declared)
print(f"\n[TERMS] {len(used)} used, missing: {len(missing)}")
for x in missing[:20]:
    print("   !!!", x)

# columns
sqltxt = open(SQL, encoding="utf-8").read()
tables = {}
for mt in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", sqltxt, re.S):
    cs = set()
    for line in mt.group(2).split("\n"):
        line = line.strip().rstrip(",")
        if line and not line.startswith("--"):
            mm = re.match(r"(\w+)\s+", line)
            if mm:
                cs.add(mm.group(1))
    tables[mt.group(1)] = cs
print(f"\n[SCHEMA] {len(tables)} tables, "
      f"{sum(len(v) for v in tables.values())} columns")

# per TriplesMap: tableName + referenced columns
blocks = re.split(r"\n<#", txt)
bad = 0
for blk in blocks[1:]:
    tm = re.search(r'rr:tableName "(\w+)"', blk)
    if not tm:
        continue
    tname = tm.group(1)
    if tname not in tables:
        print(f"   !!! table missing: {tname}"); bad += 1; continue
    refs = set(re.findall(r'rr:column "(\w+)"', blk)) | set(re.findall(r"\{(\w+)\}", blk))
    unknown = sorted(r for r in refs if r not in tables[tname])
    if unknown:
        bad += 1
        print(f"   !!! {tname}: unknown columns {unknown[:6]}")
if bad == 0:
    print("   All tableName/column references valid.")

# datatype consistency mapping <-> ontology
from rdflib import RDFS, URIRef
rng = {str(s): str(x) for s in o.subjects(RDF.type, OWL.DatatypeProperty)
       for x in o.objects(s, RDFS.range)}
mismatch = []
for mm in re.finditer(r"rr:predicate mastr:(\w+) ;\s*\n\s*rr:objectMap \[ rr:column \"\w+\" ; rr:datatype (xsd:\w+)", txt):
    p, dt = NS + mm.group(1), mm.group(2).replace("xsd:", "http://www.w3.org/2001/XMLSchema#")
    if p in rng and rng[p] != dt:
        mismatch.append((mm.group(1), rng[p].split("#")[-1], mm.group(2)))
print(f"\n[TYPES] mapping vs. ontology: {len(mismatch)} mismatches")
for a, b, c in mismatch[:10]:
    print(f"   !!! {a}: ontology={b} mapping={c}")
