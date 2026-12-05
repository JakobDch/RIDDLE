# -*- coding: utf-8 -*-
"""Build ontology/eu_vocabularies.ttl, the ontology the Ontop variant loads.

The data already uses the official vocabularies (SKOS, SKOS-XL, DCMI terms and
elements, DCAT, XKOS, ADMS, LOCN, LexInfo; copies in ontology/official/) plus
terms of the Publications Office (authority, euvoc, NUTS namespaces) for which
no machine-readable ontology is published at the namespace IRI.

The Ontop ontology must not entail anything: the endpoint has to return the
same triples as the native store, which does no reasoning. The official files
contain axioms that Ontop would use for query rewriting (skos:prefLabel
rdfs:subPropertyOf rdfs:label, skos:broader owl:inverseOf skos:narrower,
skos:topConceptOf rdfs:subPropertyOf skos:inScheme, rdfs:domain / rdfs:range,
...), each of which would add triples. This script therefore keeps only
declarations: every class and property that occurs in the data, declared as

    owl:Class             classes (objects of rdf:type)
    owl:ObjectProperty    properties with IRI / blank-node objects only
    owl:DatatypeProperty  properties with literal objects only
    owl:AnnotationProperty properties with both kinds of object (dct:format,
                          dct:creator) and the properties the official SKOS
                          file declares as annotation properties

with rdfs:label, skos:definition / rdfs:comment (English) and rdfs:isDefinedBy
copied from the official file where it defines the term. Built-in RDF/RDFS/OWL
terms (rdf:type, rdfs:label, rdfs:comment, rdfs:seeAlso, owl:versionInfo,
owl:deprecated) are not redeclared.

Usage: python build_ontology.py [--port 55432]
"""
import argparse
import glob
import os
import sys

import psycopg2
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, DCTERMS

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
ONT = os.path.join(HERE, "..", "ontology")
OUT = os.path.join(ONT, "eu_vocabularies.ttl")

BUILTIN = {str(RDF.type), str(RDFS.label), str(RDFS.comment), str(RDFS.seeAlso),
           str(OWL.versionInfo), str(OWL.deprecated)}
DOC_PROPS = [RDFS.label, SKOS.definition, RDFS.comment, DCTERMS.description]
ONTOLOGY_IRI = URIRef("https://vkgqa.example.org/ontology/eu_vocabularies")


def official():
    g = Graph()
    for f in sorted(glob.glob(os.path.join(ONT, "official", "*"))):
        fmt = "xml" if f.endswith((".rdf", ".owl")) else "turtle"
        g.parse(f, format=fmt)
    return g


def english(g, s, p):
    vals = [o for o in g.objects(s, p) if isinstance(o, Literal)]
    for o in vals:
        if o.language in ("en", "en-us", "en-gb"):
            return Literal(str(o), lang="en")
    for o in vals:
        if not o.language:
            return Literal(str(o), lang="en")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=55432)
    ap.add_argument("--db", default="euvoc")
    a = ap.parse_args()
    con = psycopg2.connect(host=a.host, port=a.port, dbname=a.db, user="riddle", password="riddle")
    cur = con.cursor()
    cur.execute("SELECT DISTINCT class_iri FROM rdf_type")
    classes = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT DISTINCT predicate FROM iri_statement")
    obj = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT DISTINCT predicate FROM literal_statement")
    lit = {r[0] for r in cur.fetchall()}
    con.close()

    src = official()
    annotation_official = {str(s) for s in src.subjects(RDF.type, OWL.AnnotationProperty)}

    out = Graph()
    for pfx, ns in [("skos", SKOS), ("skosxl", "http://www.w3.org/2008/05/skos-xl#"),
                    ("dct", DCTERMS), ("dc", "http://purl.org/dc/elements/1.1/"),
                    ("xkos", "http://rdf-vocabulary.ddialliance.org/xkos#"),
                    ("dcat", "http://www.w3.org/ns/dcat#"), ("adms", "http://www.w3.org/ns/adms#"),
                    ("locn", "https://www.w3.org/ns/locn#"), ("schema", "http://schema.org/"),
                    ("lexinfo", "http://www.lexinfo.net/ontology/2.0/lexinfo#"),
                    ("eli", "http://data.europa.eu/eli/ontology#"),
                    ("nuts", "http://data.europa.eu/nuts/"),
                    ("at", "http://publications.europa.eu/ontology/authority/"),
                    ("euvoc", "http://publications.europa.eu/ontology/euvoc#"),
                    ("owl", OWL)]:
        out.bind(pfx, Namespace(str(ns)))
    out.add((ONTOLOGY_IRI, RDF.type, OWL.Ontology))
    out.add((ONTOLOGY_IRI, RDFS.comment, Literal(
        "Declarations of the classes and properties used in the EU vocabularies "
        "(CPV, countries, NUTS, EuroVoc) as published by the Publications Office. "
        "Labels and definitions are copied from the official vocabularies in "
        "ontology/official/; their axioms (sub-properties, inverses, domains, "
        "ranges, sub-classes) are left out on purpose so that the virtual graph "
        "contains exactly the published triples and nothing inferred. "
        "Generated by mapping/build_ontology.py.", lang="en")))

    counts = {}
    for iri in sorted(classes | obj | lit):
        if iri in BUILTIN:
            continue
        s = URIRef(iri)
        if iri in classes:
            kind = OWL.Class
        elif (iri in obj and iri in lit) or iri in annotation_official:
            kind = OWL.AnnotationProperty
        elif iri in obj:
            kind = OWL.ObjectProperty
        else:
            kind = OWL.DatatypeProperty
        out.add((s, RDF.type, kind))
        counts[kind] = counts.get(kind, 0) + 1
        found = False
        for p in DOC_PROPS:
            v = english(src, s, p)
            if v is not None:
                out.add((s, p, v))
                found = True
        for d in src.objects(s, RDFS.isDefinedBy):
            out.add((s, RDFS.isDefinedBy, d))
        if not found:
            out.add((s, RDFS.comment, Literal(
                "Term of the published EU vocabulary files; no machine-readable "
                "definition is published at its namespace.", lang="en")))
    header = ("# Generated by mapping/build_ontology.py - do not edit by hand.\n"
              "# Declarations only (no rdfs:subPropertyOf, owl:inverseOf, rdfs:domain,\n"
              "# rdfs:range, rdfs:subClassOf): Ontop must not infer additional triples.\n\n")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + out.serialize(format="turtle"))
    print(OUT, {str(k).split("#")[1]: v for k, v in counts.items()})


if __name__ == "__main__":
    main()
