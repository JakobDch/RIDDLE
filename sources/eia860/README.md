# EIA-860 — US power plant register

Annual report of the U.S. Energy Information Administration covering all
generating facilities ≥1 MW. EIA-860 survey year 2023 (final release,
workbooks 2024-09-20); the publisher's current release is 2025 final
(2026-09-10). All 30 data sheets of the 2023 release are loaded: 109,952 rows
in 21 tables plus an energy source code list.

`eia860` is the modelling counterpart to [`mastr`](../mastr/), the other
facility register in the benchmark.

## Contents

| Folder | Content |
|---|---|
| `data/` | `fetch_eia860.py` (downloads `eia860_2023.zip`, 21 MB) |
| `mapping/` | `schema.sql` (21 tables + code list), `load_eia860.py`, `verify_sparql.py` |
| [`endpoints/eia860/`](../../endpoints/eia860/) | ontology `eia860_all.ttl` (the same OEO anchors as `mastr`), mapping `eia860.r2rml.ttl` (66 TriplesMaps, every loaded column with a meaning is mapped), Ontop properties |

Modelling is described in [MODELING.md](MODELING.md). `verify_sparql.py` runs
targeted checks plus SQL = SPARQL for all 15 classes and every mapped
predicate, and typed = untyped for every property on the generator IRI.

## Properties of the data

- Ownership interests with a percentage (5,380); MaStR has only one operator
  per facility. This is one of four forms of the ownership pattern in the
  benchmark. 22,745 of 26,010 operable generators have no entry.
- Three levels utility → plant → generator instead of MaStR's flat units.
- Three capacity figures (nameplate/summer/winter); 33,218 generators carry
  all three.
- The life cycle is a sheet structure (Operable/Proposed/Retired) rather than
  a status column, so "how many generators?" is underspecified.
- Boilers and environmental equipment (Schedule 6): 4,490 boilers linked to
  the generators they feed (7,178 links), to cooling systems (1,810),
  particulate, SO2, NOx and mercury controls, stacks/flues (2,397) and 5,504
  pieces of emission control equipment with status, dates and cost. Only
  plants with steam-electric capacity report Schedule 6 (10 MW or 100 MW
  thresholds depending on the part). Emission quantities are not part of
  EIA-860; a link to `traci`/`ghg_factors` goes through the fuels
  (`eia:energySource`, `eia:primaryFuel`), not through measured emissions.
- Fuel switching (3,800 generators): capacity with gas vs. oil, switching
  times and limits.

## Notes

- Licence: public domain (US federal agency), no conditions.
- Only the `/archive/xls/` path returns the ZIP; the obvious path returns
  HTTP 200 with HTML.
- The header is in row 2 (row 1 is a title row).
- With a bare `SUM(?v)`, Ontop sums the distinct values; see MODELING.md.
- `lifecycle "RETIRED"` is the source sheet "Retired and Canceled": it also
  holds 755 cancelled and 116 indefinitely postponed projects that never
  operated (`eia:status` CN / IP).
- `eia:percentOwned` is a fraction (0–1), not a percentage.
