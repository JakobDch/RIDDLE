# Chinook (Postgres)

Digital media shop (accounting): 11 tables / 64 columns, self-reference
`employee.reports_to` (hierarchical paths). 15,607 rows.

## Files
| Artefact | Contents |
|---|---|
| Data | `chinook_postgres.sql` (distributed with the benchmark's raw data) → 11 tables, 64 columns, 15,607 rows |
| Ontology | `endpoints/chinook/chinook_all.ttl` (own vocabulary + W3C `org`) |
| Mapping | `endpoints/chinook/chinook.r2rml.ttl`; `mapping/verify_sparql.py`. All 11 tables and 64 columns are mapped; 10 classes and 32 properties equal their SQL counts. Modelling: [MODELING.md](MODELING.md) |

## Note
Column naming differs between Chinook versions (older: PascalCase `ReportsTo`; this one:
snake_case `reports_to`); the version is pinned by the file below.

## Source

Luis Rocha, Chinook Database v1.4.5 (2024-02-12, MIT), `Chinook_PostgreSql.sql`; the data
file is byte-identical to the upstream release and loaded unchanged.
