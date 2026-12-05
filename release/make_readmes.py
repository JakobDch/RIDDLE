#!/usr/bin/env python3
"""Write README.md of the two Zenodo records from manifest.json (output of build_zenodo_package.py).
Usage: make_readmes.py OUT  (OUT holds manifest.json, raw/, kg/)"""
import json, sys
from pathlib import Path

out = Path(sys.argv[1])
m = json.load(open(out / "manifest.json", encoding="utf-8"))
VERSION = "1.0.0"
GITHUB = "https://github.com/JakobDch/RIDDLE"
LIC_NAMES = {
    "CC0-1.0": "CC0 1.0", "CC-BY-4.0": "CC BY 4.0", "PD-US-Gov": "public domain (U.S. Gov.)",
    "OGL-UK-3.0": "OGL v3.0", "NLOD-2.0": "NLOD 2.0", "DL-DE-BY-2.0": "DL-DE-BY 2.0",
    "etalab-2.0": "Licence Ouverte 2.0", "MIT": "MIT", "Apache-2.0": "Apache 2.0",
    "ODbL-1.0": "ODbL 1.0", "DbCL-1.0": "DbCL 1.0", "CRTM-LDA": "CRTM open-data licence (LDA)",
}
lic = lambda ids: ", ".join(LIC_NAMES.get(i, i) for i in ids)
n_sources = sum(len(p["datasets"]) for p in m)
n_rows = sum(p["rows"] for p in m)
n_triples = sum(sum(v or 0 for v in p["graphs"].values()) for p in m)
n_graphs = sum(len(p["graphs"]) for p in m)

LICENCE_TEXT = f"""## Licences

There is **no single licence** for this record. Each source keeps the licence of its
publisher. The table below names it, `ATTRIBUTION.md` of each source gives the source,
version, retrieval date, the required attribution text and the changes we made, and
`LICENSES.zip` holds the licence texts and the upstream LICENSE/NOTICE files.

- **Share-alike:** `openfoodfacts` (ODbL 1.0, contents DbCL 1.0) and `gtfs` (CRTM
  open-data licence: the raw data may only be shared under the same licence). These two are
  offered only under their own licence.
- **Attribution:** most licences require the attribution text given in `ATTRIBUTION.md`.
  Keep it when you redistribute or publish results built on a source.
- No publisher endorses this reuse.
- Our own additions (documentation, derived auxiliary tables) are licensed under CC BY 4.0
  where the source licence allows this.

### Changes made for publication

- Personal data are not republished: names of individual owners (`cms`), the "in care of"
  field (`irs990`), street addresses of parties (`ocds`), contact e-mail and telephone of
  charities (`uk_charity`), names of natural-person patent assignees (`uspto`), trustees
  (`uk_charity`) and officers (`irs990`) are removed or were never loaded.
- `agribalyse_lci`: the 142 processes marked "Restricted ACYVIA" are removed.
- `eurostat`: only EU27, EFTA and candidate countries (other countries are restricted to
  non-commercial reuse).
- `uk_price_paid`: no address fields (third-party rights of Royal Mail / Ordnance Survey).
- **`dvf` is not included.** Its reuse conditions forbid re-identification, and parcel and
  address precision is potentially identifying. The repository contains a script that rebuilds
  the same database from the primary source.
"""


def table(kind):
    rows = []
    for p in m:
        if kind == "raw":
            rows.append(f"| `{p['package']}.tar` | {', '.join(p['datasets'])} | {', '.join(p['databases'])} "
                        f"| {p['tables']} | {p['rows']:,} | {lic(p['licences'])} |")
        else:
            for g, n in p["graphs"].items():
                nn = f"{n:,}" if n is not None else "–"
                rows.append(f"| `{g}.nt.gz` | {', '.join(p['datasets'])} | {nn} | {lic(p['licences'])} |")
    head = ("| file | source | databases | tables | rows | licence |\n|---|---|---|---|---|---|" if kind == "raw"
            else "| file | source | triples | licence |\n|---|---|---|---|")
    return head + "\n" + "\n".join(rows)


raw = f"""# RIDDLE — source databases (version {VERSION})

RIDDLE (Resolving Intent in Dialogue over a Data space of Linked Endpoints) is a benchmark for
ambiguous questions in knowledge graph question answering (KGQA) and virtual KGQA (VKGQA) over a
federated data space. This record holds the **relational source data** of its {n_sources} sources:
{len(m)} packages, {sum(p['tables'] for p in m):,} tables, {n_rows:,} rows.

The materialised knowledge graphs are in the companion record **RIDDLE — knowledge graphs**
(https://doi.org/10.5281/zenodo.24338730). Code, ontologies, R2RML mappings, the endpoint catalogue and the question
blocks are on GitHub: {GITHUB}

## Contents

- `<package>.tar` — one per source (catena_x and gleif hold several databases). Inside, per database:
  - `schema_pre.sql` — tables, views (including the partition views `p_*` used by the partition endpoints)
  - `tables/<schema>.<table>.csv.gz` — one CSV per base table, with header; NULL is an unquoted empty field, the empty string is `""`
  - `schema_post.sql` — primary keys, foreign keys, indexes
  - `row_counts.tsv` — expected rows per table
  - `ATTRIBUTION.md` and `LICENSES/` of the source
- `manifest.json` — packages, databases, licences, row and triple counts
- `LICENSES.zip` — all licence texts and upstream notices
- `SHA256SUMS.txt` — checksums of all files

## Loading

Requires PostgreSQL 16 with the contrib extensions `pg_trgm`, `tablefunc`, `uuid-ossp`.

```bash
python release/load_raw.py --drop mastr.tar cms.tar ...   # script from the GitHub repository
```

The script creates each database under the name of its folder (the Ontop property files refer to
these names), loads the CSVs, adds keys and indexes and checks the row counts. An Ontop endpoint
over a loaded database returns the same graph as the corresponding file of the KG record.

## Packages

{table('raw')}

{LICENCE_TEXT}
## Citation

Please cite the RIDDLE paper (ESWC 2027, Resources Track; reference follows) and this record.
"""

kg = f"""# RIDDLE — knowledge graphs (version {VERSION})

RIDDLE (Resolving Intent in Dialogue over a Data space of Linked Endpoints) is a benchmark for
ambiguous questions in knowledge graph question answering (KGQA) and virtual KGQA (VKGQA) over a
federated data space. This record holds the **materialised knowledge graphs**: {n_graphs} graphs,
{n_triples:,} triples in N-Triples (gzip).

Each graph is the graph that the corresponding Ontop endpoint of the benchmark exposes, materialised
with Ontop 5.4.0 from the relational data of the companion record **RIDDLE — source databases**
(https://doi.org/10.5281/zenodo.24338728),
the R2RML mapping and the ontology (both on GitHub: {GITHUB}). It includes the class and property
assertions that follow from the ontology's subclass and subproperty axioms, so a SPARQL query over a
graph returns the same answers as over the endpoint. Load the ontology from GitHub alongside a graph
if your system needs the schema. Blank node labels differ between materialisation runs.
Exception: `ontop materialize` fails on the mappings of `dwd`, `eea_airquality` and `eurostat`
(ClassCastException during mapping saturation, while the endpoints themselves work), so these three
graphs were exported from the running Ontop 5.4.0 endpoints with one `CONSTRUCT` query per predicate
(duplicates removed).

The 50 partition endpoints of the benchmark are views over five of these sources and are not
materialised separately; the repository documents how to derive them.

## Contents

- `<graph>.nt.gz` — one graph per endpoint (`catena_x` has five, one per company tier; `gleif` has two levels)
- `manifest.json`, `ATTRIBUTION.zip` (attribution of every source), `LICENSES.zip`, `SHA256SUMS.txt`

## Graphs

{table('kg')}

{LICENCE_TEXT}
## Citation

Please cite the RIDDLE paper (ESWC 2027, Resources Track; reference follows) and this record.
"""
(out / "raw" / "README.md").write_text(raw, encoding="utf-8")
(out / "kg" / "README.md").write_text(kg, encoding="utf-8")
print("written", n_sources, "sources", n_rows, "rows", n_triples, "triples")
