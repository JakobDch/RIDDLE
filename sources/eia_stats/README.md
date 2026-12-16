# EIA statistics — aggregated US energy statistics (data cube)

Official electricity statistics of the U.S. Energy Information Administration
in three routes, modelled as a W3C RDF Data Cube: 3,059,125 observations
(919,418 annual + 2,139,707 monthly plant values).

`eia_stats` is the macro counterpart to the plant register
[`eia860`](../eia860/), in the "statistical aggregate" (cube) family of the
benchmark. The two form the US micro↔macro pair; the European counterpart is
`mastr`↔`eurostat`.

## Contents

| Folder | Content |
|---|---|
| `data/` | four acquisition scripts (they produce three filtered CSVs, 5.4 MB, and the monthly plant series `facility_fuel_monthly.csv.gz`, 13 MB) + [DOWNLOAD.md](data/DOWNLOAD.md) |
| `mapping/` | `schema.sql` (6 tables), `load_eia_stats.py`, `verify_sparql.py` |
| [`endpoints/eia_stats/`](../../endpoints/eia_stats/) | ontology `eia_stats_all.ttl` (own terms + five reused W3C vocabularies: qb, sdmx-dimension/measure/attribute, skos), mapping `eia_stats.r2rml.ttl` (17 TriplesMaps), Ontop properties |

`verify_sparql.py` compares 35 SPARQL checks with SQL, including the
federation join against the `eia860` endpoint. The endpoint runs Ontop 5.4.0
on the database `eia_stats`.

## The three routes

| DataSet | Observations | Dimensions | Time |
|---|---|---|---|
| `datasetCapability` | 188,719 | State × ProducerType(8) × EnergySource(14) × Measure(4) | 1990–2024 |
| `datasetOperationalData` (EIA-923) | 548,560 | Location(64) × Sector(15) × FuelType(45) × Measure(14) | 2001–2026 (2026 partial) |
| `datasetFacilityFuel` (EIA-923) | 182,139 | plantCode(14,106) only — plant totals (fuel `ALL`, prime mover `ALL`), measure `GEN` (net generation, MWh) | 2001–2025 |
| `datasetFacilityFuelMonthly` (EIA-923) | 2,139,707 | same as `datasetFacilityFuel`, one value per plant and month (`eiastat:refMonth`, no `eiastat:refYear`) | 2001-01–2025-12 |

### Coverage and reductions (as loaded)

- Annual values in the operational-data route (monthly and quarterly series
  not loaded). The facility-fuel route has its annual values and its monthly
  values 2001-01 to 2025-12 (no 2026 months, like the annual series) in a
  separate cube `datasetFacilityFuelMonthly`. Monthly observations carry
  `eiastat:refMonth` (`xsd:gYearMonth`) and no `eiastat:refYear`, so every
  query by `eiastat:refYear` returns only the annual figures. Same API route
  and plant filter as the annual series (2,139,707 rows, 14,106 plants). The
  months of every plant-year sum to its annual value (exact or within API
  rounding, ≤ 0.06 MWh); 7,022 plant-years have fewer than twelve months
  because the API has no row for some months (plant 3 Barry: 2018-05,
  2018-11, 2020-01, 2023-01, 2025-06).
- Operational data: 2001–2026 from the bulk file of 2026-07-24. 2026 is a
  partial year (US total net generation, all sectors, all fuels: 2026
  1,776,483 vs 2025 4,429,502 thousand MWh); 2025 is complete.
- Facility-fuel: plant totals only (fuel `ALL`, prime mover `ALL`), one
  measure (`GEN`, net generation in MWh); the fuel and prime-mover breakdown
  and the consumption / heat-content measures of the route are not loaded.
  Source: EIA API v2 (`electricity/facility-fuel`, annual, retrieved
  2026-11-04, 194,751 rows before the plant filter,
  `data/fetch_facility_fuel.py`): 2001–2025, 2025 complete (13,038 plants),
  no 2026 value (at retrieval the API published no annual 2026 figure).
  Plants per year: 2018 8,887 · 2023 12,271 · 2024 12,854 · 2025 13,038. The
  same series in the bulk file `ELEC.zip` leaves out 1,785 plant-years that
  the API publishes (see "Known gaps").
- Plant filter: restricted to plants in the `eia860` 2023 register (15,068
  codes, of which 14,106 occur); the history of plants retired before 2023 is
  not included, nor are plants added after the 2023 register (e.g. 2018: 306
  plants fewer than EIA publishes, 2025: 1,054 fewer).
- Known gaps: single-year gaps (plant present the year before and after,
  absent in between): 525 (2003: 126, 2023: 32); EIA publishes no value for
  them. The bulk file `ELEC.zip` (issues of 2026-07-24 and 2026-10-23) has
  1,452 such gaps because it leaves out plant-years that API v2 publishes
  (e.g. plant 3 Barry has no 2018, 2020, 2023 or 2025 value there; Martin
  Lake, Big Bend, Bonanza, Hunter have no 2023). Compared with the bulk file,
  the API series has 1,785 more plant-years (2003 +508, 2023 +94, 2024 +112,
  2025 +112) and 67 more plants, and the same values wherever both have one
  (the API rounds to two decimals, the bulk file to three: 11,943 values
  differ by at most 0.005 MWh).

## Properties of the data

- A cube instead of entities: a row is a measured value at a dimension
  combination (`qb:Observation`), not a thing.
- The federation join: the facility-fuel route generates plant IRIs with the
  template of `eia860.r2rml.ttl` (`https://www.eia.gov/data/plant/{plant_code}`).
  14,106 of 14,106 plant IRIs of the statistics are found in the register as
  `eia:Plant` (measured against the `eia860` endpoint). The full match follows
  from the build: the facility series is filtered to the register's plant
  codes.
- Aggregate codes: `US`, `TOT`, `ALL`, `99` are totals over other codes of the
  same scheme and stand next to them in the data; summing over all codes
  counts values several times. `eiastat:isAggregate` marks them (37 of the
  166 codes).
- Several measures per cube: the EIA-923 route carries 14 measures, each with
  its own unit, hence `qb:measureType` as a measure dimension instead of one
  column per measure.
- Hierarchy in the area dimension: `location` mixes 51 states, DC, PR, 11
  census regions and `US` in one column. "All states" and "all rows" are
  different sets.

## Micro and macro figures (measured)

The same question put to both datasets, Texas 2023:

| Energy source | Register `eia860` | Statistics `eia_stats` | Deviation |
|---|---|---|---|
| Wind | 40,303.7 MW | 40,303.7 MW | 0.0000 % |
| Solar | 15,064.3 MW | 15,074.2 MW | 0.07 % |

For wind the aggregate statistic equals the register total; both come from
Form EIA-860. The two differ only where the statistics estimate quantities
that the register does not survey:

- `DPV` (estimated small-scale photovoltaics) has 3,125 observations in the
  statistics and 0 counterparts in the register (de minimis threshold 1 MW).
  The code therefore carries `match_type='noMatch'` and no SKOS match edge.

The agreement therefore depends on the energy source, and "how much solar
does Texas have?" has two defensible answers.

## Vocabulary reuse

Reused (downloaded unmodified, source in the file header and in
[ATTRIBUTION.md](ATTRIBUTION.md)): `qb:` (W3C RDF Data Cube),
`sdmx-dimension:`/`sdmx-measure:`/`sdmx-attribute:` (SDMX-RDF), `skos:`.

Used directly: `qb:Observation`, `qb:DataSet`, `qb:measureType`,
`sdmx-dimension:refArea`, `sdmx-dimension:refPeriod`, `sdmx-measure:obsValue`,
`sdmx-attribute:unitMeasure`.

Own terms only where no standard term exists: 4 DSDs, 4 DataSets, 6
dimensions (`producerType`, `energySource`, `sector`, `fuelType`,
`primeMover`, `plant`), 7 concept schemes and 4 auxiliary properties
(`refYear`, `refMonth`, `isAggregate`, `eia860Code`). All 34 terms used in the
mapping are defined in the ontology.

The cube structure uses the same vocabulary as the dataset `eurostat` (same
`qb:` classes and sdmx anchors, own DSDs per source), so federated questions
over both official statistics need no further alignment.

## Notes

- Licence: public domain (US federal agency), no conditions; see
  [ATTRIBUTION.md](ATTRIBUTION.md).
- `sdmx-dimension:refPeriod` is an object property in SDMX-RDF
  (`rdfs:range rdfs:Resource`). A literal on it makes Ontop fail with
  `MappingOntologyMismatchException`, so the period is an IRI and the year is
  additionally given as `eiastat:refYear`.
- `skos:exactMatch rdfs:subPropertyOf skos:closeMatch`, both symmetric: a
  question for `closeMatch` also returns the exactMatch edges.
- The EIA writes `.` as a placeholder for "no value"; `COPY` aborts on it
  unless it is replaced.
- `DEMO_KEY` of API v2 is a shared quota that can be exhausted for hours; the
  capability route therefore comes from the official XLSX publication (see
  [DOWNLOAD.md](data/DOWNLOAD.md)). The facility-fuel fetch (39 pages) needs a
  registered key (`EIA_API_KEY`; free registration at
  <https://www.eia.gov/opendata/register.php>); no key is stored in the
  repository.
- The bulk file (292 MB ZIP → 1.4 GB text) is not part of the repository;
  `data/filter_elec_bulk.py` reduces it to the filtered CSV.
