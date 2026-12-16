# Marktstammdatenregister (MaStR) — energy facility register

A real authority register of the Bundesnetzagentur, taken from the open-MaStR CSV conversion
on Zenodo (record 14783581, `bnetza_open_mastr_2025-02-09.zip`, 25 CSVs, February 2025
snapshot). The tables are very wide (wind 152, biomass 148, solar 144 columns), which makes
this source the largest test of Ontop's query translation in the benchmark.

## Scope of the endpoint (`mastr-ontop`, port 18164)

All 20 in-scope tables are loaded in full: electricity generation including solar, all storage
units (battery, pumped hydro, hydrogen, flywheel, compressed air), grid connection points,
market actors, locations and the administrative tables.

| Table | Rows |
|---|---:|
| wind / biomass / combustion / hydro / gsgk / nuclear | 38,325 / 23,359 / 90,658 / 8,731 / 432 / 6 |
| solar | 4,953,448 |
| storage (units) | 1,755,316 (battery 1,754,659, pumped 206, hydrogen 193, flywheel 162, compressed air 93, unspecified 3) |
| grid_connections | 4,437,132 |
| market_actors | 4,391,393 |
| locations_extended | 5,379,349 |
| storage_units (storage plants) | 1,755,232 |
| market_roles / permit / grids / balancing_area / retrofit_units | 13,685 / 33,411 / 1,726 / 1,142 / 1,507 |
| changed_dso_assignment / deleted_units / deleted_market_actors | 136,804 / 173,659 / 168,629 |
| Total | 23,363,944 |

Every table is complete (no row caps). `mastr:Unit` has 6,870,275 instances (the eight unit
tables), `mastr:SolarUnit` 4,953,448, `mastr:StorageUnit` 1,755,316,
`mastr:GridConnectionPoint` 4,438,581 (4,437,132 records + IRIs named by unit and
reassignment records, typed by `rdfs:range`).

Unit links: unit → operator (`operatedBy`) 6,842,128 links, of which 20 (15 solar, 5
storage) name an actor number without a record in the export; unit → location
(`hasLocation`) 6,758,483 links, all resolved.

Not part of the extract: the 5 gas and consumer CSVs (`electricity_consumer`,
`gas_consumer`, `gas_producer`, `gas_storage`, `gas_storage_extended`) — 20 of the 25 CSVs
are in scope.

## Files
| Artefact | Content |
|---|---|
| `data/` | `DOWNLOAD.md` (sources of the full data: 3.1 GB XML or 1.4 GB Zenodo ZIP) and the file listing of the XML export `Gesamtdatenexport_20260727` |
| ontology | [`../../endpoints/mastr/mastr_all.ttl`](../../endpoints/mastr/mastr_all.ttl) (21 classes, 13 object properties, 275 datatype properties). English identifiers, the German original column as `rdfs:label`@de + `skos:notation`. Technology classes aligned to the Open Energy Ontology (OEO) |
| `mapping/` | `schema.sql` (20 tables), `fetch_mastr.py`, `load_mastr.py`, `verify_sparql.py` + `generators/`; the R2RML mapping is [`../../endpoints/mastr/mastr.r2rml.ttl`](../../endpoints/mastr/mastr.r2rml.ttl) (22 TriplesMaps; 19 generated + 3 hand-written). The ontology and the mapping are generated, not handwritten |

Modelling and verification are described in [MODELING.md](MODELING.md). `verify_sparql.py`
compares every class and every predicate mapped more than once against the SQL truth
(full load).

Language: the ontology and the R2RML mapping are in English; the SQL schema keeps the German
original columns, because it mirrors the source data. The mapping connects the two, e.g.
`mastr:hasGrossCapacity` -> column `bruttoleistung`.

## Notes
- GDPR: personal fields (first name, surname, e-mail, telephone, fax, website of market
  actors; contact data of market roles) are neither loaded, modelled nor mapped. Operators that
  are natural persons therefore have an actor record without a name.
- Reproducibility: the data are the Zenodo record (February 2025 snapshot); the daily register export changes every day and cannot reproduce them.
- Column names are German throughout; the ontology gives each property an English label and keeps the German column name as `@de` label.
- The datapackage.json contained in the Zenodo ZIP does not match the CSV headers; the loader uses the headers of the CSVs themselves.
- Pumped storage is always a storage unit in the MaStR, never a hydro unit; the property
  `hasPumpedStorageTechnology` says whether it has natural inflow. The register also lists
  plants abroad that feed the German grid (e.g. pumped storage in Austria and Luxembourg) —
  filter on `hasCountry "Deutschland"` for German capacity.
- 43 register columns are empty in every row of the export; their properties are not
  declared or mapped (list in MODELING.md). The unit → grid operator link exists only via
  `mastr:GridOperatorReassignment` (`newGridOperator` / `formerGridOperator`).
