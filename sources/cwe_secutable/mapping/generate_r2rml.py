# -*- coding: utf-8 -*-
"""Generate mapping/cwe_secutable.r2rml.ttl from the SecuTable ground truth.

The mapping follows the SecuTable SEPSES CTA/CPA ground-truth annotations,
extended by the rules below.

Inputs (all in the repository):
  mapping/secutable_gt/cta_target_gt.csv  column-type annotations (CTA)
  mapping/secutable_gt/cpa_target_gt.csv  column-property annotations (CPA)
      both copied unchanged from secutable.zip (HF jiofidelus/SecuTable,
      commit c8eabbe6, path secutable_v2/ground_truth/sepses/targets/, CC BY 4.0)
  data.zip:data/cwe_secutable.sql         CREATE TABLE statements (column order
                                          = upstream CSV column order)

Rules
  1. Annotated part:
     - a table gets a cwe:CWE TriplesMap if CTA types its column 0 as cwe:CWE;
       subject .../CWE/tableN/{cwe_id}.
     - every CPA property on subject column 0 that is a datatype property becomes
       a literal POM (cwe:name -> rdfs:label, otherwise the cwe: term of the CPA).
     - every CPA object property hasX on a column that CTA also annotates becomes
       a link to a detail resource .../X/tableN/{row_id}/c<col> plus a TriplesMap
       typing that resource as cwe:X with the cell as rdfs:label.
  2. The detail class is the rdfs:range of the CPA property (= the
     column header). CTA disagrees only in table14, whose CTA labels are shifted
     by one column (c14 "Common Consequences" typed DetectionMethod, c15
     "Detection Methods" typed PotentialMitigation); CTA typos (AplicablePlatform,
     hRelatedWeakness, missing '#') are irrelevant under this rule.
  3. Links are emitted by their own TriplesMap over
     `WHERE <col> IS NOT NULL`, one predicate per map, so no link points to an
     empty cell (linking every row would create label-less "phantom" resources).
  4. The eight CWE content columns (CONTENT) are mapped by column
     name on the cwe:CWE map of every table that has them, except the tables
     with a column shift (CONTENT_EXCLUDED). These columns are not annotated in
     the SecuTable ground truth; this is a deliberate extension of the
     "ground-truth annotations are the mapping spec" rule.
  5. table9 has no CTA/CPA annotation at all; it is mapped like the
     standard tables from its column names (UNANNOTATED_TABLES).
  All columns are TEXT in PostgreSQL -> rr:datatype xsd:string on every rr:column.

Usage:  python generate_r2rml.py            (writes cwe_secutable.r2rml.ttl next to it)
"""
import csv
import os
import re
import zipfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
GT_DIR = os.path.join(HERE, "secutable_gt")
DUMP = os.path.join(HERE, "..", "data.zip")
OUT = os.path.join(HERE, "cwe_secutable.r2rml.ttl")

BASE = "https://w3id.org/ambiguity/noise/cwe_secutable/resource"
CWE_NS = "http://w3id.org/sepses/vocab/ref/cwe#"

# Rule 4: content columns -> property (no SEPSES T-Box term exists for any
# of them; the neutral terms live in the cwe-ext namespace,
# endpoints/cwe_secutable/cwe_secutable.ttl).
CONTENT = [
    ("description", "cwex:description"),
    ("alternate_terms", "cwex:alternateTerm"),
    ("observed_examples", "cwex:observedExample"),
    ("functional_areas", "cwex:functionalArea"),
    ("affected_resources", "cwex:affectedResource"),
    ("taxonomy_mappings", "cwex:taxonomyMapping"),
    ("related_attack_patterns", "cwex:relatedAttackPattern"),
    ("notes", "cwex:note"),
]
# Tables whose rows are partly shifted by one column (DATA_QUALITY.md):
# table6, table19, table59, table68 (in table6, 8 of 13 rows hold taxonomy
# mappings in affected_resources etc.).
CONTENT_EXCLUDED = {"table6", "table19", "table59", "table68"}

# Rule 5: tables without any CTA/CPA annotation that are mapped anyway.
UNANNOTATED_TABLES = {
    "table9": [("name", "rdfs:label"), ("weakness_abstraction", "cwe:abstraction"),
               ("status", "cwe:status")],
}


def tnum(t):
    return int(t[5:])


def load_columns():
    sql = zipfile.ZipFile(DUMP).read("data/cwe_secutable.sql").decode("utf-8")
    cols = {}
    for m in re.finditer(r'CREATE TABLE "(table\d+)" \((.*?)\);', sql):
        names = re.findall(r'"(\w+)" (?:TEXT|INTEGER)', m.group(2))
        assert names[0] == "row_id", m.group(1)
        cols[m.group(1)] = names[1:]          # index = upstream CSV column index
    return cols


def load_gt():
    cta, cpa = {}, defaultdict(list)
    with open(os.path.join(GT_DIR, "cta_target_gt.csv"), encoding="utf-8") as f:
        for t, c, cls in csv.reader(f):
            cta[(t, int(c))] = cls
    with open(os.path.join(GT_DIR, "cpa_target_gt.csv"), encoding="utf-8") as f:
        for t, s, o, p in csv.reader(f):
            assert p.startswith(CWE_NS), p
            cpa[t].append((int(s), int(o), p[len(CWE_NS):]))
    return cta, cpa


# spelling slips in the CTA file (only used for the consistency report)
CTA_TYPOS = {"AplicablePlatform": "ApplicablePlatform", "hRelatedWeakness": "RelatedWeakness"}


def norm_cta(v):
    v = v.split("#")[-1]
    if v.startswith("http"):                  # IRI with the '#' missing
        v = v[len(CWE_NS) - 1:]
    return CTA_TYPOS.get(v, v)


def lit_pom(pred, col):
    return (f'  rr:predicateObjectMap [ rr:predicate {pred} ; rr:objectMap [ '
            f'rr:column "{col}" ; rr:datatype xsd:string ] ]')


def main():
    cols = load_columns()
    cta, cpa = load_gt()
    out = [
        "# GENERATED by generate_r2rml.py from the SecuTable CTA/CPA ground truth",
        "# (mapping/secutable_gt/) and data.zip -- do not edit by hand.",
        "@prefix rr: <http://www.w3.org/ns/r2rml#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        f"@prefix cwe: <{CWE_NS}> .",
        "@prefix cwex: <http://w3id.org/sepses/vocab/ref/cwe-ext#> .",
        "",
    ]
    report = []
    cwe_tables = sorted({t for (t, c), v in cta.items() if c == 0 and v.endswith("CWE")}
                        | set(UNANNOTATED_TABLES), key=tnum)
    for t in cwe_tables:
        tc = cols[t]
        poms = []
        if t in UNANNOTATED_TABLES:
            poms += [lit_pom(p, c) for c, p in UNANNOTATED_TABLES[t] if c in tc]
        links = []
        for s, o, p in sorted(cpa.get(t, []), key=lambda x: x[1]):
            assert s == 0
            if p.startswith("has"):
                if (t, o) not in cta:
                    continue                  # rule 1: CTA must annotate the column
                links.append((o, p, p[3:]))   # class = range of hasX (rule 2)
                cta_cls = norm_cta(cta[(t, o)])
                if cta_cls != p[3:]:
                    report.append(f"{t} c{o} ({tc[o]}): CTA {cta_cls} -> {p[3:]} (from CPA {p})")
            else:
                poms.append(lit_pom("rdfs:label" if p == "name" else "cwe:" + p, tc[o]))
        if t not in CONTENT_EXCLUDED:
            poms += [lit_pom(p, c) for c, p in CONTENT if c in tc]
        tpl_cwe = f"{BASE}/CWE/{t}/{{cwe_id}}"
        out.append(f"<#tm_{t}_cwe> a rr:TriplesMap ;")
        out.append(f'  rr:logicalTable [ rr:tableName "{t}" ] ;')
        out.append(f'  rr:subjectMap [ rr:template "{tpl_cwe}" ; rr:class cwe:CWE ]'
                   + (" ;" if poms else " ."))
        if poms:
            out.append(" ;\n".join(poms) + " .")
        out.append("")
        for o, p, cls in links:
            col = tc[o]
            tpl_det = f"{BASE}/{cls}/{t}/{{row_id}}/c{o}"
            out += [
                f"<#tm_{t}_{p}_c{o}> a rr:TriplesMap ;",
                f'  rr:logicalTable [ rr:sqlQuery """SELECT "cwe_id", row_id FROM "{t}" '
                f'WHERE "{col}" IS NOT NULL AND "cwe_id" IS NOT NULL""" ] ;',
                f'  rr:subjectMap [ rr:template "{tpl_cwe}" ] ;',
                f'  rr:predicateObjectMap [ rr:predicate cwe:{p} ; rr:objectMap [ '
                f'rr:template "{tpl_det}" ; rr:termType rr:IRI ] ] .',
                "",
                f"<#tm_{t}_{cls}_c{o}> a rr:TriplesMap ;",
                f'  rr:logicalTable [ rr:sqlQuery """SELECT row_id, "{col}" FROM "{t}" '
                f'WHERE "{col}" IS NOT NULL""" ] ;',
                f'  rr:subjectMap [ rr:template "{tpl_det}" ; rr:class cwe:{cls} ] ;',
                lit_pom("rdfs:label", col) + " .",
                "",
            ]
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print(f"wrote {OUT}: {len(cwe_tables)} cwe:CWE maps")
    for r in report:
        print("class corrected:", r)


if __name__ == "__main__":
    main()
