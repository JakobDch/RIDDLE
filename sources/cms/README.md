# CMS Medicare — US hospitals (Medicare)

Public provider data of the Centers for Medicare & Medicaid Services on
hospitals enrolled in Medicare: enrolments, ownership structures, changes
of ownership with the owners of buyer and seller, and aggregated inpatient
care metrics per hospital and data year: 219,271 rows in 5 tables.

The dataset is the real-world counterpart to [`synthea`](../synthea/), which is
synthetic.

## Scope

| Source file (data.cms.gov) | Release / years | Table | Rows |
|---|---|---|---:|
| Hospital Enrollments | July 2026 release (extract 2026-07-17) | `cms_enrollment` | 9,162 |
| Hospital All Owners | July 2026 release (extract 2026-07-17) | `cms_owner` | 146,886 |
| Hospital Change of Ownership (`HOSPITAL_CHOW`) | release of 2026-07-17 (catalogue period Q2 2026) | `cms_change_of_ownership` | 772 |
| Hospital Change of Ownership – Owner Information (`HOSPITAL_CHOW_OWNERS`) | same release as `HOSPITAL_CHOW` | `cms_chow_owner` | 23,857 |
| Medicare Inpatient Hospitals – by Provider | all 12 data years 2013–2024 | `cms_inpatient_provider` | 38,594 |

- Release of the enrolment, owner and change-of-ownership files: one
  monthly PECOS release, July 2026 (fetched 2026-07-29). The four files
  are byte-identical to the catalogue
  distributions `Hospital_Enrollments_2026.07.17.csv`,
  `Hospital_All_Owners_2026.07.17.csv`, `Hospital_CHOW_2026.07.17.csv` and
  `Hospital_CHOW_Owners_2026.07.17.csv`; the catalogue lists the first two as
  release "2026-07-01" (period July 2026, modified 2026-07-27), the
  change-of-ownership pair as the quarterly release for April–June 2026, all
  four from the PECOS extract of 2026-07-17. Each release is a current
  snapshot; it contains no enrolment history. Changes of ownership cover
  effective dates 2016-01-01 … 2026-04-12.
- Inpatient data years: one source file per year, 3,044 (2024) to 3,381
  (2013) hospitals per year, 3,616 distinct CCNs overall. The years
  2013–2016 carry no chronic-condition shares (32 instead of 57 columns).
- Hospitals only. CMS publishes the same file family (enrolments, all
  owners, changes of ownership) for skilled nursing facilities, hospices, home
  health agencies, federally qualified health centers and rural health
  clinics. They are out of scope: they add volume but no new structure.
- Not loaded: `HOSPITAL_CHOW_NPIS` (the additional NPIs of buyer and
  seller enrolments) and the additional-NPIs file of the enrolment release.
  Both are bare identifier lists (enrolment ID → further NPI); the enrolment and change-of-ownership tables keep the
  multiple-NPI flags.

## Contents

| Artefact | Description |
|---|---|
| `data/` | `fetch_cms.py` downloads 16 CSV.gz (11.4 MB: 4 PECOS files, 12 inpatient years) via the DCAT catalogue, with a pinned PECOS release |
| `mapping/` | `schema.sql` (5 tables), `load_cms.py`, `verify_sparql.py` |
| R2RML | `../../endpoints/cms/cms.r2rml.ttl` (37 TriplesMaps) |
| ontology | `../../endpoints/cms/cms_all.ttl`, with `cms:Hospital ⊑ syn:Organization` |

Modelling decisions are described in [MODELING.md](MODELING.md). `verify_sparql.py`
checks every class and every predicate of the mapping against SQL.

## Properties relevant for questions

- Individual case versus aggregate: `synthea` computes per claim, `cms` per
  provider and data year, the same pattern as `bsee` versus `npd`/`nsta`.
- Twelve data years: an inpatient question without a year has twelve
  candidate answers.
- Three amounts for the same transaction (list price / paid / Medicare);
  in 3,021 of the 3,044 hospitals of 2024 the list price is the higher one.
- Ownership interests (146,886) with a percentage and 15 type flags:
  138 private equity, 6 REIT interests.
  The owners of buyer and seller of each change of ownership come as a second,
  partly overlapping owner file.
- Hospital type as 13 flags: 1,845 hospitals carry more than one type.
- Anti-join: enrolments without any inpatient aggregate.

## Notes

- Licence public domain (`usa.gov/government-works`) on every catalogue
  distribution. See `ATTRIBUTION.md`.
- Ontop fails on wide UNION unpivots; the mapping uses
  `CROSS JOIN LATERAL (VALUES …)` instead.
- The source owner tables contain the names of natural persons (a
  deliberate publication by the agency); `load_cms.py` sets them to NULL for
  individual owners (see `ATTRIBUTION.md`).
