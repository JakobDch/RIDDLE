# -*- coding: utf-8 -*-
"""Load the EU vocabularies into PostgreSQL for the Ontop variant of `eu_vocabularies`.

Parses the same four files that the native Fuseki store holds (see
load_fuseki.py and ../data/DOWNLOAD.md; checksums are verified) and writes every
triple as one row into the statement tables of schema.sql:

    rdf_type           rdf:type statements
    iri_statement      statements with an IRI or blank-node object
    literal_statement  statements with a literal object (datatype or language)

The union of the three tables is exactly the source graph: 1,758,163 triples
(264,759 CPV + 40,018 countries + 929,293 NUTS + 524,093 EuroVoc, no overlap).

Blank nodes (1,224 `at:MappedCode` descriptions in the country authority table)
get a stable label: "b" + the first 20 hex digits of the SHA-1 of the sorted
N-Triples of their outgoing statements. The labels are only used to keep the
blank nodes apart; SPARQL sees them as blank nodes. The script stops if two
blank nodes would get the same label (none do).

Each file is parsed on its own (rdflib), so the peak memory is that of the
largest file (NUTS, ~2 GB in rdflib); rows are streamed into COPY.

Usage:

    python load_eu_vocabularies_pg.py                         # database euvoc on 127.0.0.1:55432
    python load_eu_vocabularies_pg.py --port PORT --db NAME    # another port or database

The database must exist, with code-point string order (Ontop computes MIN/MAX/
ORDER BY on strings in PostgreSQL; SPARQL orders strings by code point) and a
UTF-8 character type (so that UCASE/LCASE handle non-ASCII letters):

    CREATE DATABASE euvoc OWNER riddle TEMPLATE template0
           LC_COLLATE 'C' LC_CTYPE 'en_US.utf8';

The script checks this, drops and recreates the three tables (schema.sql),
loads all four files in one transaction, creates the indexes and runs ANALYZE.
"""
import argparse
import hashlib
import io
import os
import sys
import time
import zipfile

import psycopg2
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
SCHEMA = os.path.join(HERE, "schema.sql")

# key -> (file name, format, sha256, expected triples); same table as load_fuseki.py
FILES = {
    "cpv": ("cpv-skos-core.rdf", "xml",
            "d0ad0d33441ed60e61805b83e18f9d3e497ed498b1fc8f012f9a91809238b6f9",
            264759),
    "countries": ("countries-skos.rdf", "xml",
                  "d9eb83c4fb2a63ba0443e9e358035d829d0a809a91ef778508c4018d4ba01723",
                  40018),
    "nuts": ("nuts-skos-ap-eu-20260701-0.rdf", "xml",
             "f1cab7f9e35851616e916bf127e273b1a801a7f310380e2b7fc080284931d635",
             929293),
    "eurovoc": ("eurovoc-skos-core-20260708-0.zip", "zip",
                "26288b340e5f885dc37527691960455497084276144d6814e82642d47dd82057",
                524093),
}
TOTAL = 1758163


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse(key):
    name, fmt, digest, expected = FILES[key]
    path = os.path.join(DATA, name)
    got = sha256(path)
    if got != digest:
        sys.exit(f"{name}: checksum {got} != {digest} (see data/DOWNLOAD.md)")
    g = Graph()
    if fmt == "zip":
        with zipfile.ZipFile(path) as z:
            for m in z.namelist():
                if m.endswith(".rdf"):
                    g.parse(io.BytesIO(z.read(m)), format="xml")
    else:
        g.parse(path, format=fmt)
    if len(g) != expected:
        sys.exit(f"{name}: {len(g)} triples, expected {expected}")
    return g


def bnode_labels(g):
    """Stable label per blank node, derived from its outgoing statements."""
    out = {}
    for s, p, o in g:
        if isinstance(s, BNode):
            out.setdefault(s, []).append(f"{p.n3()} {o.n3() if not isinstance(o, BNode) else '_'}")
    labels, seen = {}, set()
    for b, lines in out.items():
        lab = "b" + hashlib.sha1("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:20]
        if lab in seen:
            sys.exit(f"blank-node label collision {lab}")
        seen.add(lab)
        labels[b] = lab
    for o in g.objects():
        if isinstance(o, BNode) and o not in labels:
            sys.exit("blank node without outgoing statements (not expected in the source files)")
    return labels


def esc(v):
    """Value for COPY text format."""
    return (v.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def term(t, labels):
    if isinstance(t, BNode):
        return labels[t], "t"
    return str(t), "f"


def rows(g, key):
    labels = bnode_labels(g)
    types, links, lits = io.StringIO(), io.StringIO(), io.StringIO()
    n = [0, 0, 0]
    for s, p, o in g:
        sv, sb = term(s, labels)
        if p == RDF.type and not isinstance(o, Literal):
            ov, _ = term(o, labels)
            types.write(f"{esc(sv)}\t{sb}\t{esc(ov)}\t{key}\n"); n[0] += 1
        elif isinstance(o, Literal):
            null = "\\N"
            if o.language:
                dt, lang = null, esc(o.language)
            else:
                dt, lang = esc(str(o.datatype or XSD.string)), null
            lits.write(f"{esc(sv)}\t{sb}\t{esc(str(p))}\t{esc(str(o))}\t{dt}\t{lang}\t{key}\n")
            n[2] += 1
        else:
            ov, ob = term(o, labels)
            links.write(f"{esc(sv)}\t{sb}\t{esc(str(p))}\t{esc(ov)}\t{ob}\t{key}\n"); n[1] += 1
    for buf in (types, links, lits):
        buf.seek(0)
    return (types, links, lits), n, len(labels)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=55432)
    ap.add_argument("--db", default="euvoc")
    ap.add_argument("--user", default="riddle")
    ap.add_argument("--password", default="riddle")
    a = ap.parse_args()

    ddl = open(SCHEMA, encoding="utf-8").read()
    tables_sql, index_sql = ddl.split("-- @indexes", 1)

    con = psycopg2.connect(host=a.host, port=a.port, dbname=a.db,
                           user=a.user, password=a.password)
    cur = con.cursor()
    cur.execute("SELECT datcollate, datctype FROM pg_database WHERE datname = current_database()")
    collate, ctype = cur.fetchone()
    if collate != "C" or "utf" not in ctype.lower().replace("-", ""):
        sys.exit(f"database collation {collate}/{ctype}: create it with LC_COLLATE 'C' "
                 f"LC_CTYPE 'en_US.utf8' (see the docstring)")
    cur.execute(tables_sql)
    total = 0
    for key in FILES:
        t0 = time.time()
        g = parse(key)
        (types, links, lits), n, nb = rows(g, key)
        del g
        cur.copy_expert("COPY rdf_type (subject, subject_is_bnode, class_iri, vocabulary) "
                        "FROM STDIN", types)
        cur.copy_expert("COPY iri_statement (subject, subject_is_bnode, predicate, object, "
                        "object_is_bnode, vocabulary) FROM STDIN", links)
        cur.copy_expert("COPY literal_statement (subject, subject_is_bnode, predicate, value, "
                        "datatype, lang, vocabulary) FROM STDIN", lits)
        total += sum(n)
        print(f"{key}: rdf_type {n[0]:,}, iri_statement {n[1]:,}, literal_statement {n[2]:,}"
              f" (blank nodes {nb:,}) in {time.time() - t0:.0f} s", flush=True)
    if total != TOTAL:
        con.rollback()
        sys.exit(f"{total} rows, expected {TOTAL}")
    cur.execute(index_sql)
    con.commit()
    con.autocommit = True
    cur.execute("ANALYZE rdf_type; ANALYZE iri_statement; ANALYZE literal_statement;")
    cur.execute("SELECT (SELECT COUNT(*) FROM rdf_type) + (SELECT COUNT(*) FROM iri_statement)"
                " + (SELECT COUNT(*) FROM literal_statement)")
    print(f"loaded: {cur.fetchone()[0]:,} triples (expected {TOTAL:,})")
    con.close()


if __name__ == "__main__":
    main()
