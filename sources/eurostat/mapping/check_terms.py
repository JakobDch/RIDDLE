# -*- coding: utf-8 -*-
"""Checks that every class/property used in the R2RML is defined in the ontology files,
and that every code-list IRI template points to a generated SKOS scheme.
"""
import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R2RML = os.path.join(BASE, "mapping", "eurostat.r2rml.ttl")

PREFIX = {
    "qb":             "http://purl.org/linked-data/cube#",
    "sdmx-dimension": "http://purl.org/linked-data/sdmx/2009/dimension#",
    "sdmx-measure":   "http://purl.org/linked-data/sdmx/2009/measure#",
    "sdmx-attribute": "http://purl.org/linked-data/sdmx/2009/attribute#",
    "estat":          "https://ec.europa.eu/eurostat/ontology/cube#",
}

ONTO_FILES = sorted(glob.glob(os.path.join(BASE, "ontology", "*.ttl")))
ONTO = {os.path.basename(p): open(p, encoding="utf-8").read()
        for p in ONTO_FILES}


def defined_in(pfx, local):
    """Looks up the term definition (subject position) in the ontology files."""
    full = PREFIX[pfx] + local
    pats = [re.compile(rf"^{re.escape(pfx)}:{re.escape(local)}\s", re.M),
            re.compile(rf"^<{re.escape(full)}>\s", re.M)]
    hits = [f for f, txt in ONTO.items() if any(p.search(txt) for p in pats)]
    return hits


def main():
    ttl = open(R2RML, encoding="utf-8").read()
    body = "\n".join(ln for ln in ttl.splitlines()
                     if not ln.lstrip().startswith("#"))

    terms = set()
    for pfx in PREFIX:
        for m in re.finditer(rf"\b{re.escape(pfx)}:([A-Za-z][\w-]*)", body):
            terms.add((pfx, m.group(1)))

    print("=" * 88)
    print("TERM CHECK  R2RML -> ontology/   (every class/property evidenced?)")
    print("=" * 88)
    ok = True
    for pfx, local in sorted(terms):
        if pfx == "rr":
            continue
        hits = defined_in(pfx, local)
        good = bool(hits)
        ok &= good
        print(f"[{'OK ' if good else 'MISSING'}] {pfx}:{local:22s} -> "
              f"{', '.join(hits) if hits else 'NOT defined in ontology/'}")

    # code-list templates: do they point to generated SKOS schemes?
    print("-" * 88)
    for m in sorted(set(re.findall(
            r'"https://ec\.europa\.eu/eurostat/vocab/([a-z_]+)/\{', body))):
        f = f"codelist_{m}.ttl"
        good = f in ONTO and f"<https://ec.europa.eu/eurostat/vocab/{m}>" in ONTO[f]
        ok &= good
        print(f"[{'OK ' if good else 'MISSING'}] codelist template vocab/{m:12s} -> "
              f"{f if good else 'no matching ConceptScheme'}")

    # NUTS anchor: does refArea point to eu_vocabularies IRIs?
    print("-" * 88)
    nuts = 'rr:template "http://data.europa.eu/nuts/code/{geo}"' in body
    n_nuts = body.count("http://data.europa.eu/nuts/code/{geo}")
    ok &= nuts and n_nuts == 5
    print(f"[{'OK ' if nuts and n_nuts == 5 else 'MISSING'}] "
          f"refArea -> NUTS IRIs (eu_vocabularies): {n_nuts}/5 cubes")

    print("=" * 88)
    print("RESULT:", "ALL TERMS EVIDENCED" if ok else "MISSING TERMS — see above")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
