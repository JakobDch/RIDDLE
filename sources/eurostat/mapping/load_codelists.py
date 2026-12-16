# -*- coding: utf-8 -*-
"""Loads the generated SKOS code lists into the relational table ``codelist``.

``mapping/generate_codelists.py`` writes the official Eurostat code lists to
``codelist_*.ttl`` as ``skos:ConceptScheme``/``skos:Concept``, and those files
are handed to Ontop as ontology. Ontop 5.4.0 answers only over the R2RML
mappings plus the OWL 2 QL fragment of the ontology; ``skos:prefLabel``,
``skos:notation`` and ``skos:inScheme`` lie outside OWL 2 QL and are dropped
without an error when the ontology is loaded. Without this table,
``?a skos:prefLabel ?b`` returns 0 at the endpoint although the concepts are
declared in the TTL files. The code lists are therefore also kept
relationally (this script) and mapped in ``eurostat.r2rml.ttl``. The TTL
files stay the source of this table, so the two agree.

The GEO code list is not loaded: the ``geo`` dimension resolves to the NUTS
IRIs of ``sources/eu_vocabularies`` (``http://data.europa.eu/nuts/code/{geo}``).
See README.
"""
import glob
import os
import re
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host="127.0.0.1", port=55432, dbname="eurostat",
           user="riddle", password="riddle")

# One TTL subject block: "<iri> a skos:Concept ; ... ." up to the closing dot.
SUBJECT_RE = re.compile(
    r"<(?P<iri>[^>]+)>\s+a\s+skos:(?P<kind>Concept|ConceptScheme)\s*;"
    r"(?P<body>.*?)\s\.\s*$",
    re.DOTALL | re.MULTILINE)
PREF_RE = re.compile(r'skos:prefLabel\s+"((?:[^"\\]|\\.)*)"@([a-z]+)')
NOTATION_RE = re.compile(r'skos:notation\s+"((?:[^"\\]|\\.)*)"')
INSCHEME_RE = re.compile(r"skos:inScheme\s+<([^>]+)>")
BROADER_RE = re.compile(r"skos:broader\s+<([^>]+)>")


def unescape(s):
    return s.replace('\\"', '"').replace("\\\\", "\\")


def parse(path):
    """Returns (concepts, labels) parsed from one codelist TTL file."""
    text = open(path, encoding="utf-8").read()
    # Strip comment lines so a '#' inside a literal is never confused with one.
    text = "\n".join(l for l in text.splitlines()
                     if not l.lstrip().startswith("#"))
    concepts, labels = [], []
    for m in SUBJECT_RE.finditer(text):
        iri, kind, body = m.group("iri"), m.group("kind"), m.group("body")
        notation = NOTATION_RE.search(body)
        scheme = INSCHEME_RE.search(body)
        broader = BROADER_RE.search(body)
        concepts.append((
            iri, kind,
            unescape(notation.group(1)) if notation else None,
            scheme.group(1) if scheme else None,
            broader.group(1) if broader else None,
        ))
        for lit, lang in PREF_RE.findall(body):
            labels.append((iri, lang, unescape(lit)))
    return concepts, labels


def main():
    files = sorted(glob.glob(os.path.join(BASE, "ontology", "codelist_*.ttl")))
    if not files:
        sys.exit("[ERROR] no ontology/codelist_*.ttl found")

    all_c, all_l = [], []
    for f in files:
        c, l = parse(f)
        n_con = sum(1 for x in c if x[1] == "Concept")
        print(f"  {os.path.basename(f):28s} {n_con:5d} concepts, "
              f"{sum(1 for x in l if x[0] in {y[0] for y in c}):5d} Labels")
        all_c += c
        all_l += l

    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS codelist_label CASCADE")
    cur.execute("DROP TABLE IF EXISTS codelist CASCADE")
    cur.execute("""
        CREATE TABLE codelist (
            concept_iri TEXT PRIMARY KEY,
            kind        TEXT NOT NULL,
            notation    TEXT,
            scheme_iri  TEXT,
            broader_iri TEXT
        )""")
    cur.execute("""
        CREATE TABLE codelist_label (
            concept_iri TEXT NOT NULL,
            lang        TEXT NOT NULL,
            label       TEXT NOT NULL,
            PRIMARY KEY (concept_iri, lang)
        )""")
    cur.executemany(
        "INSERT INTO codelist VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        all_c)
    cur.executemany(
        "INSERT INTO codelist_label VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        all_l)
    cur.execute("CREATE INDEX ix_cl_scheme ON codelist (scheme_iri)")
    cur.execute("CREATE INDEX ix_cll_iri   ON codelist_label (concept_iri)")
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM codelist WHERE kind='Concept'")
    n_con = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM codelist WHERE kind='ConceptScheme'")
    n_sch = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM codelist_label")
    n_lab = cur.fetchone()[0]
    print("-" * 72)
    print(f"{'TOTAL':28s} {n_con:5d} concepts, {n_sch:2d} Schemes, "
          f"{n_lab:6d} Labels")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
