# EIA-860 — attribution & license

- Source: U.S. Energy Information Administration, Form EIA-860
  *"Annual Electric Generator Report"*, survey year 2023 (final release,
  workbooks dated 2024-09-20). The publisher's current release is 2025 final
  (2026-09-10).
- License: work of a US federal agency → public domain (17 U.S.C. §105).
  No registration, no attribution requirement.
- Attribution (courtesy): "Contains data from the U.S. Energy Information
  Administration (Form EIA-860)."
- Redistributable on Zenodo without restriction.

## URL trap

The obvious path returns **HTTP 200 with `text/html`** — an error page, not a
404: `https://www.eia.gov/electricity/data/eia860/xls/eia8602023.zip`

Only the archive path serves the ZIP:
`https://www.eia.gov/electricity/data/eia860/archive/xls/eia8602023.zip`

`fetch_eia860.py` therefore checks the ZIP magic bytes, not the status
code.

## Excel structure

The header is in row 2 — row 1 is a title banner. Reading with `header=0`
yields columns named `Unnamed: 3`. `load_eia860.py` parses the structure
explicitly (as the loader of `ghg_factors` does for the EPA sheets).

## Rebuild from the original source

```bash
python data/fetch_eia860.py     # -> data/eia860_2023.zip  (21 MB, 13 files)
python mapping/load_eia860.py   # -> PostgreSQL 'eia860'   (109,952 rows in 21 tables + 38 codes)
```

The loader drops and recreates its tables (`DROP ... CASCADE`). If the
database also holds the partition views `p_eia860_*`, build into another
schema (`load_eia860.py --schema stage`) and copy the tables over.

Set `EIA860_YEAR` to fetch a different survey year; the forms change between
years, so unmatched columns simply stay NULL.

## Ontology

The ontology (`endpoints/eia860/eia860_all.ttl`) reuses the **same OEO anchors as `mastr`**
(`OEO_00000308` wind, `OEO_00000165` solar) so that cross-source technology
questions work without a post-hoc alignment. `mastr:Unit` itself is
deliberately not reused — see the comment in the ontology header.
