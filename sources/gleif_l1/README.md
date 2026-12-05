# GLEIF LEI Level 1 (LEI-CDF 3.1)

Global company register (Legal Entity Identifier). Full LEI Level 1 golden copy of the
publish 2026-11-04 08:00 UTC: 3,484,093 records (3,216,922 entities ACTIVE;
registrations: 1,216,879 LAPSED), CSV with 338 columns (deterministically flattened CDF
structure), normalised into 7 tables. Join anchor (LEI) to procurement data (TED),
relationship data (GLEIF L2), charity and company registers (uk_charity, npd, mastr).

## Contents

| Artefact | Content |
|---|---|
| `data/` | `DOWNLOAD.md` (URL, sha256, record count of the golden copy, 508 MB zip) + `csv_structure.txt` (all 338 headers) |
| ontology | official GLEIF OWL ontology (L1 + Base + EntityLegalForm + RegistrationAuthority + Geocoding) + `gleif-ext.ttl` for the CDF 3.1 gaps; served merged as `endpoints/gleif_l1/gleif_l1_all.ttl` |
| `mapping/` | `schema.sql` (7 tables), `load_gleif_l1.py` (streaming, COPY), `verify_sparql.py` (28 checks); R2RML in `endpoints/gleif_l1/gleif_l1.r2rml.ttl` (50 TriplesMaps) |

Loaded rows (golden copy 2026-11-04): `lei_entity` 3,484,093 · `lei_address` 7,227,561 ·
`lei_other_name` 665,559 · `lei_event` 1,314,529 · `lei_event_field` 48,538 ·
`lei_successor` 53,701 · `lei_other_validation_authority` 322,706. PostgreSQL size ≈ 3.4 GB
(the L1 tables of the shared `gleif` database).

Modelling decisions, verification result and Ontop pitfalls are in
[MODELING.md](MODELING.md).

## Endpoint

The endpoint `gleif_l1` (:18160) serves the full golden copy of the 2026-11-04 publish
from the PostgreSQL database `gleif`, which also holds the full Level 2 files of the same
publish (endpoint `gleif_l2`, :18161). The ten partition views `p_gleif_l1_*` (one per LEI
issuer, see `partitions/partitions.yaml`) select from both GLEIF table sets and hold
16,737–494,999 entities each; they are dropped by either loader and rebuilt with
`partitions/build_partitions.py gleif_l1`.

## Notes

- The ontology is dated to CDF 2.1 while the data are CDF 3.1 → `gleif-ext.ttl` adds the missing parts (ConformityFlag, LegalEntityEvents).
- Golden-copy URLs change several times a day → the loaded publish is pinned by date, URL and sha256 in `data/DOWNLOAD.md`.
- The CSV flavour caps repeatable elements at 5 repetitions; the XML flavour is the lossless form.
- Not loaded: `OtherValidationAuthority.{1..5}.OtherValidationAuthorityID` (131 values in the golden copy; no column in `lei_other_validation_authority`). `Entity.AssociatedEntity.*` and `Entity.EntityExpiration*` are empty in the whole golden copy, so the associated-entity maps produce no triples.
