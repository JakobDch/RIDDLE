# -*- coding: utf-8 -*-
"""Generate eu_vocabularies.r2rml.ttl from the loaded statement tables.

R2RML fixes the predicate, the datatype and the language tag of an object map
as constants. The source graph uses 106 predicates with up to 30 datatypes or
134 languages each, so the mapping is generated from the data: one TriplesMap
per combination that actually occurs in the tables of schema.sql:

    rdf_type           one TriplesMap per (class, subject kind)          rr:class
    iri_statement      one TriplesMap per (predicate, subject kind, object kind)
    literal_statement  one TriplesMap per (predicate, subject kind, datatype | language)

Each TriplesMap has exactly one predicate-object map; its logical table is an
rr:sqlQuery that selects the rows of that combination (a literal of a numeric,
boolean or date datatype is cast to the matching SQL type, so the column type
agrees with rr:datatype). Subjects and IRI objects are taken from columns
(rr:termType rr:IRI, or rr:BlankNode for the blank-node labels).

Usage (after load_eu_vocabularies_pg.py):

    python generate_r2rml.py                    # database on 127.0.0.1:55432, writes eu_vocabularies.r2rml.ttl
    python generate_r2rml.py --port PORT        # same from a database on another port
"""
import argparse
import os
import re
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "eu_vocabularies.r2rml.ttl")

XSD = "http://www.w3.org/2001/XMLSchema#"
PREFIXES = [
    ("rr", "http://www.w3.org/ns/r2rml#"),
    ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
    ("rdfs", "http://www.w3.org/2000/01/rdf-schema#"),
    ("xsd", XSD),
    ("owl", "http://www.w3.org/2002/07/owl#"),
    ("skos", "http://www.w3.org/2004/02/skos/core#"),
    ("skosxl", "http://www.w3.org/2008/05/skos-xl#"),
    ("dct", "http://purl.org/dc/terms/"),
    ("dc", "http://purl.org/dc/elements/1.1/"),
    ("xkos", "http://rdf-vocabulary.ddialliance.org/xkos#"),
    ("dcat", "http://www.w3.org/ns/dcat#"),
    ("adms", "http://www.w3.org/ns/adms#"),
    ("locn", "https://www.w3.org/ns/locn#"),
    ("schema", "http://schema.org/"),
    ("lexinfo", "http://www.lexinfo.net/ontology/2.0/lexinfo#"),
    ("eli", "http://data.europa.eu/eli/ontology#"),
    ("nuts", "http://data.europa.eu/nuts/"),
    ("at", "http://publications.europa.eu/ontology/authority/"),
    ("euvoc", "http://publications.europa.eu/ontology/euvoc#"),
    ("atres", "http://publications.europa.eu/resource/authority/"),
]
# SQL type a literal is cast to, by datatype (lexical forms in the source are canonical)
CAST = {
    XSD + "integer": "integer",
    XSD + "positiveInteger": "integer",
    XSD + "boolean": "boolean",
    XSD + "date": "date",
}
LOCAL_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]*$")


def curie(iri):
    for pfx, ns in PREFIXES:
        if iri.startswith(ns) and LOCAL_OK.match(iri[len(ns):]):
            return f"{pfx}:{iri[len(ns):]}"
    return f"<{iri}>"


def ident(*parts):
    """TriplesMap name from IRIs / tags."""
    out = []
    for p in parts:
        c = curie(p) if p.startswith("http") else p
        out.append(re.sub(r"[^A-Za-z0-9]+", "_", c.strip("<>")).strip("_"))
    return "_".join(out)


def sql_str(v):
    return "'" + v.replace("'", "''") + "'"


def kind(is_bnode):
    return "rr:BlankNode" if is_bnode else "rr:IRI"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=55432)
    ap.add_argument("--db", default="euvoc")
    a = ap.parse_args()
    con = psycopg2.connect(host=a.host, port=a.port, dbname=a.db, user="riddle", password="riddle")
    cur = con.cursor()

    cur.execute("SELECT class_iri, subject_is_bnode, COUNT(*) FROM rdf_type "
                "GROUP BY 1, 2 ORDER BY 1, 2")
    types = cur.fetchall()
    cur.execute("SELECT predicate, subject_is_bnode, object_is_bnode, COUNT(*) FROM iri_statement "
                "GROUP BY 1, 2, 3 ORDER BY 1, 2, 3")
    links = cur.fetchall()
    cur.execute("SELECT predicate, subject_is_bnode, datatype, lang, COUNT(*) FROM literal_statement "
                "GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3 NULLS FIRST, 4 NULLS FIRST")
    lits = cur.fetchall()
    con.close()
    # order independent of the database collation (code-point order)
    key = lambda r: tuple("" if v is None else str(v) for v in r[:-1])
    types, links, lits = sorted(types, key=key), sorted(links, key=key), sorted(lits, key=key)

    n_maps = len(types) + len(links) + len(lits)
    total = sum(r[-1] for r in types + links + lits)
    w = []
    for pfx, ns in PREFIXES:
        w.append(f"@prefix {pfx}: <{ns}> .")
    w.append(f"""
# =============================================================================
# R2RML: EU Vocabularies (CPV, countries, NUTS, EuroVoc) -> the source RDF itself
# =============================================================================
# GENERATED by generate_r2rml.py from the loaded tables (schema.sql); do not
# edit by hand.
#
# The tables hold the source triples one per row, so the mapping reproduces the
# source graph triple for triple: {total:,} triples from {n_maps} TriplesMaps.
#
# One TriplesMap per (class) / (predicate, object kind) / (predicate, datatype)
# / (predicate, language) combination present in the data, each with a single
# predicate-object map. A predicate with several datatypes or languages (e.g.
# skos:altLabel in 134 languages) is therefore produced by several TriplesMaps;
# their rows are disjoint (different language tag or datatype), and
# verify_sparql.py checks that the untyped COUNT(*) of every predicate equals
# the row count in SQL.
#
# Literals: rr:datatype is the source datatype (xsd:string for plain literals);
# integer, boolean and date literals are cast to the SQL type in the logical
# table. Language-tagged literals carry their tag through rr:language.
# Blank nodes (country authority table, at:MappedCode) use rr:termType
# rr:BlankNode over a stable label.
# =============================================================================
""")

    w.append("\n# #############################################################################")
    w.append(f"# 1. rdf:type ({sum(r[-1] for r in types):,} triples)")
    w.append("# #############################################################################\n")
    for cls, sb, n in types:
        name = ident("type", cls) + ("_bnode" if sb else "")
        w.append(f"""# {n:,} triples
<#{name}>
    rr:logicalTable [ rr:sqlQuery \"\"\"
        SELECT subject FROM rdf_type
        WHERE class_iri = {sql_str(cls)} AND subject_is_bnode = {str(sb).lower()}
    \"\"\" ] ;
    rr:subjectMap [ rr:column "subject" ; rr:termType {kind(sb)} ; rr:class {curie(cls)} ] .
""")

    w.append("\n# #############################################################################")
    w.append(f"# 2. Statements with an IRI or blank-node object ({sum(r[-1] for r in links):,} triples)")
    w.append("# #############################################################################\n")
    for p, sb, ob, n in links:
        name = ident(p) + ("_sbnode" if sb else "") + ("_obnode" if ob else "")
        w.append(f"""# {n:,} triples
<#{name}>
    rr:logicalTable [ rr:sqlQuery \"\"\"
        SELECT subject, object FROM iri_statement
        WHERE predicate = {sql_str(p)} AND subject_is_bnode = {str(sb).lower()}
          AND object_is_bnode = {str(ob).lower()}
    \"\"\" ] ;
    rr:subjectMap [ rr:column "subject" ; rr:termType {kind(sb)} ] ;
    rr:predicateObjectMap [
        rr:predicate {curie(p)} ;
        rr:objectMap [ rr:column "object" ; rr:termType {kind(ob)} ]
    ] .
""")

    w.append("\n# #############################################################################")
    w.append(f"# 3. Statements with a literal object ({sum(r[-1] for r in lits):,} triples)")
    w.append("# #############################################################################\n")
    for p, sb, dt, lang, n in lits:
        if lang is not None:
            name = ident(p, "lang", lang)
            cond = f"lang = {sql_str(lang)}"
            col = "value"
            om = f'rr:column "value" ; rr:language "{lang}"'
        else:
            name = ident(p, "dt", dt)
            cond = f"datatype = {sql_str(dt)}"
            col = f"CAST(value AS {CAST[dt]}) AS value" if dt in CAST else "value"
            om = f'rr:column "value" ; rr:datatype {curie(dt)}'
        if sb:
            name += "_sbnode"
        w.append(f"""# {n:,} triples
<#{name}>
    rr:logicalTable [ rr:sqlQuery \"\"\"
        SELECT subject, {col} FROM literal_statement
        WHERE predicate = {sql_str(p)} AND subject_is_bnode = {str(sb).lower()}
          AND {cond}
    \"\"\" ] ;
    rr:subjectMap [ rr:column "subject" ; rr:termType {kind(sb)} ] ;
    rr:predicateObjectMap [
        rr:predicate {curie(p)} ;
        rr:objectMap [ {om} ]
    ] .
""")

    names = [l for l in w if l.startswith("<#")]
    if len(names) != len(set(names)):
        sys.exit("duplicate TriplesMap names")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(w))
    print(f"{OUT}: {n_maps} TriplesMaps, {total:,} triples "
          f"(rdf:type {len(types)}, IRI objects {len(links)}, literals {len(lits)})")


if __name__ == "__main__":
    main()
