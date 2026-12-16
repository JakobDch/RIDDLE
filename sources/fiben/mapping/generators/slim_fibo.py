# -*- coding: utf-8 -*-
"""Reduces FIBO to the terms actually used in the FIBEN mapping.

The complete FIBO (133k triples, many OWL constructs outside OWL 2 QL)
crashes Ontop 5.4.0 with an internal ClassCastException. The VKG needs only
the 18 classes and 13 properties that the mapping uses, with their labels.
"""
import os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from rdflib import Graph, OWL, RDF, RDFS, URIRef, Literal

MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "endpoints", "fiben", "fiben.r2rml.ttl")
txt = open(MAP, encoding="utf-8").read()
used = set(re.findall(r"<(https?://[^>]+)>", txt))
used = {u for u in used if "w3.org" not in u and "fiben-benchmark" not in u}
print(f"{len(used)} external terms in the mapping")

fibo = Graph(); fibo.parse(os.environ["FIBO_TTL"], format="turtle")
print(f"FIBO in total: {len(fibo)} triples")

out = Graph()
out.bind("owl", OWL); out.bind("rdfs", RDFS)
kept = 0
for u in used:
    ref = URIRef(u)
    types = list(fibo.objects(ref, RDF.type))
    if not types:
        continue
    kept += 1
    # keep only type, label, comment; no axioms
    for t in types:
        if t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty):
            out.add((ref, RDF.type, t))
    for l in fibo.objects(ref, RDFS.label):
        out.add((ref, RDFS.label, l))
    for c in list(fibo.objects(ref, RDFS.comment))[:1]:
        out.add((ref, RDFS.comment, c))

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fibo_slim.ttl")
out.serialize(destination=OUT, format="turtle")
print(f"Slim FIBO: {kept} terms, {len(out)} triples -> {OUT}")
