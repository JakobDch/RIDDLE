# -*- coding: utf-8 -*-
"""Merges ontology files for one Ontop endpoint and removes all owl:imports.

Ontop fails at start-up on an `owl:imports` it cannot dereference; ePO_core
alone imports nine external vocabularies, and `http://www.w3.org/ns/adms` is
not served (`UnloadableImportException`). In Turtle the imports are often a
comma-separated list over several lines with prefixed names, so the pattern
reads up to the closing `;` or `.`.

Usage:
    python merge_ontology.py out.ttl in1.ttl in2.ttl ...
"""
import re, sys


IMPORTS = re.compile(
    r"""owl:imports\s+          # predicate
        (?:                     # object list:
          <[^>]*>               #   full IRI
          | [A-Za-z][\w.-]*:[\w.-]*   #   or prefixed short form (dcterms:, skos:)
        )
        (?:\s*,\s*(?:<[^>]*>|[A-Za-z][\w.-]*:[\w.-]*))*   # further ones, comma-separated
        \s*;?                   # closing semicolon of the property
    """,
    re.VERBOSE,
)


def strip_imports(ttl):
    """Removes all owl:imports statements, including multi-line lists."""
    return IMPORTS.sub("", ttl)


def merge(paths):
    parts, removed = [], 0
    for p in paths:
        t = open(p, encoding="utf-8", errors="replace").read()
        n = len(IMPORTS.findall(t))
        removed += n
        parts.append(strip_imports(t))
        print(f"   {p:58s} owl:imports removed: {n}")
    return "\n\n".join(parts), removed


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    out, ins = sys.argv[1], sys.argv[2:]
    merged, removed = merge(ins)
    rest = merged.count("owl:imports")
    open(out, "w", encoding="utf-8").write(merged)
    print(f"[{'OK ' if rest == 0 else 'WARN'}] {out}  "
          f"{len(merged)/1e6:.2f} MB, {removed} imports removed, {rest} remaining")
    sys.exit(0 if rest == 0 else 1)
