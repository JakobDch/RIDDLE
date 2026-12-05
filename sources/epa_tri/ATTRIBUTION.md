# EPA TRI — attribution & license

## 1. TRI Basic Data Files (the bulk of this dataset)

- Source: U.S. Environmental Protection Agency, *Toxics Release Inventory
  (TRI) Basic Data Files*, calendar years 2021, 2022, 2023, geography
  U.S. total (Form R / Form A, "100 most-used data fields").
- Landing page:
  <https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-data-files-calendar-years-1987-present>
- Retrieved: 2026-08-07 via the EPA envirofacts service route
  `https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{YEAR}_US/csv`

### License — verified 2026-08-07

EPA Data License, <https://edg.epa.gov/EPA_Data_License.html>, verbatim:

> "Unless otherwise specified, all data produced by the U.S EPA is by default
> in the public domain and is not subject to domestic copyright protection
> under 17 U.S.C. § 105."

The same page points at the U.S. Government Public Domain label,
<https://www.usa.gov/publicdomain/label/1.0/>. The identical §105 statement is
repeated in the EPA Disclaimers,
<https://www.epa.gov/web-policies-and-procedures/epa-disclaimers>.

TRI is an EPA-authored federal work, so it is public domain: no attribution
requirement, no restriction on redistribution. The frozen CSVs are therefore
redistributed with the benchmark data (see §4 on why freezing matters).

- Attribution (courtesy, not required): "Contains data from the U.S. EPA
  Toxics Release Inventory (TRI) Basic Data Files, reporting years 2021-2023."

## 2. CAMD-EIA Power Sector Data Crosswalk

- Source: U.S. EPA, <https://github.com/USEPA/camd-eia-crosswalk>
  — files `epa_eia_crosswalk.csv` and `data/FRS_ids.csv`, retrieved 2026-08-07.
- **License (checked in the repo's `LICENSE` file via the GitHub API,
  2026-08-07): MIT License, Copyright (c) 2020 U.S. Environmental
  Protection Agency.** GitHub's license detector reports `spdx_id: MIT`.
- MIT permits redistribution provided the copyright notice and permission
  notice are retained; the notice is reproduced in `data/CAMD_EIA_LICENSE.txt`.
- Note the asymmetry: the underlying *data* is an EPA federal work (public
  domain under §105), but the repository additionally carries an MIT notice.
  We honour the stricter of the two, i.e. we ship the MIT notice.

## 3. FRS (Facility Registry Service) — deliberately NOT included

The national FRS "State Combined CSV" ZIP is ~732 MB
(<https://www.epa.gov/frs/epa-state-combined-csv-download-files>), which is out
of proportion to what it would add here: **every TRI record already carries its
`FRS ID` as column 3**, so the cross-program facility key — the only thing this
dataset needs FRS for — is present without the download. The FRS-side master
data (program links, alternative names) is not required by any planned query.
The bridge to `eia860` is served instead by the crosswalk repo's small
`data/FRS_ids.csv` (1 671 rows).

## 4. URL instability — why the files are frozen

EPA download locations have moved repeatedly (the `19january2017snapshot…`
archives are a visible trace of this). Two concrete observations:

- The TRI download page itself exposes no static URLs: the "Download data
  file" button is wired to `void(0);` and the real URL is assembled in
  JavaScript from two dropdowns. Only the `efservice` route is addressable.
- `data.epa.gov/efservice` answers HTTP 500 to HEAD requests while serving
  the same URL correctly over GET — so any fetcher that pre-flights with HEAD
  will wrongly conclude the resource is gone.

Public domain permits redistribution, so the three CSVs are frozen into
`data/tri_basic_2021_2023.zip` (~34 MB) instead of being fetched at build time.
`data/fetch_epa_tri.py` records the exact URLs; the retrieval date is
2026-08-07.

## 5. Data revision cycle

TRI data is revised retroactively: EPA publishes updated releases each
October, and prior years change. The snapshot in this repository is the state
of 2026-08-07 and will not match a fresh download made later. Any published
figure derived from this dataset must cite that date.

## 6. Rebuild from source

```bash
python data/fetch_epa_tri.py     # -> data/tri_basic_2021_2023.zip + crosswalk CSVs
python mapping/load_epa_tri.py   # -> PostgreSQL 'epa_tri'
python mapping/verify_sparql.py  # SPARQL vs. SQL
```

## 7. Ontology

`endpoints/epa_tri/epa_tri.ttl` is a purpose-built TBox: there is no official
OWL/RDF vocabulary for TRI. It deliberately does *not* harmonise with the EU
E-PRTR model in `eea_industrial` — substances stay CAS/SRS-identified,
quantities stay in pounds and grams (QUDT `unit:LB` / `unit:GM`, never
converted to kg), and releases hang off the reporting form rather than off the
facility. That divergence is the point of having both datasets.
