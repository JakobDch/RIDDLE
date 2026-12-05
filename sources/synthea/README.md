# Synthea — synthetic patient records (CSV export)

Health administration (clinic and billing): 18 tables / 256 columns, Apache 2.0, no
data protection restrictions. The source covers the health domain with freely
distributable data.

The data are synthetically generated but statistically realistic, and the schema is a
real enterprise use case (claims, encounters, payers). Synthea is the one synthetic
health source of the benchmark, because real health data are available only under
access restrictions (PhysioNet).

## Source version

Synthea sample `synthea_sample_data_csv_latest.zip` (files dated 2026-07-22), 108
patients, 216,926 rows in 18 tables. The sample page does not state the generator
version; the ZIP is byte-identical to the file of commit `6be1d129` (2026-07-22) in
`github.com/synthetichealth/synthea-sample-data`, generated from Synthea `master` at
commit `7e08387c` (2026-07-22), a development build after release v4.0.0. The
population size is that of the published sample; the generator produces any size
(`run_synthea -p N`).

## Contents
| Artefact | Content |
|---|---|
| `data/` | `DOWNLOAD.md`: where to obtain `synthea_sample_data_csv_latest.zip` (6.2 MB, the full 18-table schema) and larger cohorts |
| ontology (`endpoints/synthea/synthea_all.ttl`) | 21 classes (20 mapped plus the inference-only `syn:ClinicalEvent`), 11 object properties, 106 datatype properties. A lean own vocabulary with FHIR alignment via `rdfs:seeAlso`; FHIR-RDF is not used because it is reified (every value becomes a node of its own with `fhir:value`/`fhir:index`, an intermediate resource per column) |
| `mapping/` | `schema.sql` (18 tables), `load_synthea.py` (CSV → PostgreSQL incl. the `row_seq` step), `verify_sparql.py`; the R2RML mapping (28 TriplesMaps) and `synthea.properties` are in `endpoints/synthea/` |

Modelling decisions and verification are described in [MODELING.md](MODELING.md); all 53
SPARQL checks pass with 216,926 rows loaded.
Reproducible load: `mapping/load_synthea.py` (see MODELING "Reproduction"). Terminology codes (SNOMED CT,
LOINC, RxNorm, CVX, DICOM) remain literals with a system URI, so that the benchmark
stays freely distributable. `syn:ClinicalEvent` has no mapping of its own; all 105,907
instances arise through `rdfs:subClassOf` reasoning.

## Notes
- The apr2020/nov2021 samples have an older schema (16 tables, no claims); only `latest` or a newly generated cohort has the current schema.
- Synthea-OMOP (AWS) is not used: it has only 10/39 CDM tables and no vocabulary tables (Athena licensing).
