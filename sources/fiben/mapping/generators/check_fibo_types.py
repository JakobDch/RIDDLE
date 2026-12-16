# -*- coding: utf-8 -*-
"""Which FIBO terms are ObjectProperties and collide with FIBEN columns?"""
import sys, re, os, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from rdflib import Graph, OWL, RDF

g = Graph(); g.parse(os.environ["FIBO_TTL"], format="turtle")
op = {str(s) for s in g.subjects(RDF.type, OWL.ObjectProperty)}
dp = {str(s) for s in g.subjects(RDF.type, OWL.DatatypeProperty)}

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "endpoints", "fiben", "fiben.r2rml.ttl")
txt = open(P, encoding="utf-8").read()

# all blocks: <URI> as predicate with rr:column (= datatype use)
bad, good = collections.Counter(), collections.Counter()
for m in re.finditer(r"rr:predicate <([^>]+)> ;\s*\n\s*rr:objectMap \[ (rr:column|rr:template)",
                     txt):
    uri, kind = m.group(1), m.group(2)
    if kind == "rr:column" and uri in op:
        bad[uri] += 1
    elif kind == "rr:template" and uri in dp:
        bad[uri] += 1
    else:
        good[uri] += 1

print(f"FIBO terms in the mapping: {len(good)+len(bad)} distinct")
print(f"  type-conform: {len(good)}")
print(f"  COLLISION   : {len(bad)}")
for u, n in bad.most_common():
    typ = "ObjectProperty" if u in op else "DatatypeProperty"
    print(f"     {u.split('/')[-1]:26s} is {typ:16s} ({n} uses)")
    print(f"       {u}")
