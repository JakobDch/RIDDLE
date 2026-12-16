# EU Financial Transparency System (FTS) — money flows state → organisation

Who receives money from the EU budget? 224,689 beneficiary shares from the
reporting years 2023 and 2024, with NFPO/NGO flags — the bridge between the
procurement branch ([`ted`](../ted/), [`ocds`](../ocds/)) and the nonprofit
branch ([`uk_charity`](../uk_charity/), [`irs990`](../irs990/)) of family F7.

## Contents

| Artefact | Content |
|---|---|
| Source files | `2023_FTS_dataset_en.xlsx` (20.2 MB) + `2024_FTS_dataset_en.xlsx` (18.2 MB), download URL in [ATTRIBUTION.md](ATTRIBUTION.md) |
| `endpoints/eu_fts/eu_fts_all.ttl` | merged ontology: own terms (`eu-fts`) + reused W3C ORG and a FIBO subset |
| `endpoints/eu_fts/eu_fts.r2rml.ttl` | R2RML mapping (21 TriplesMaps) |
| `mapping/` | `schema.sql` (3 tables + 1 view), `load_eu_fts.py`, `verify_sparql.py`, `nuts_label2code.json` |

`verify_sparql.py` runs 31 SPARQL checks against the SQL truth (see
[MODELING.md](MODELING.md)). Endpoint: `eu_fts-ontop` (Ontop), port 18144.

## Tables

| Table | Rows |
|---|---:|
| `fts_commitment` | 224,689 (2023: 118,331 / 2024: 106,358) × 39 columns |
| `nuts_region` | 315 NUTS regions actually matched |
| `amount_kind` (code list) | 7 |

Derived: 57,362 legal commitments, 38,011 beneficiary organisations,
1,561,227 amount nodes, 113 programmes, 442 budget lines, 50 departments.

## Scope: two reporting years

FTS publishes one annual file per reporting year from 2007 to 2025. This
dataset loads the files for 2023 and 2024 (retrieved 2026-08-08) completely,
as a two-year sample of recent years; the other years are not loaded. The 2025
file was most likely already published at retrieval time (the FTS site was last
updated on 30 June 2026, the legal publication deadline for the 2025 data); it is
not included. The publisher re-issues the annual files: in the release of
1 October 2026 all files from 2019 to 2025 share one column layout, which differs
from the loaded release in two columns (`Beneficiary Group Code` dropped, `Count`
added), and the 2023 and 2024 files have 118,323 and 106,337 instead of
118,331 and 106,358 rows. The loaded figures
refer to the release of August 2026.

## Why this dataset

- There are seven amounts for the same transaction: contracted, estimated and
  consumed, each as the beneficiary share and as the total commitment. "How
  much did organisation X receive?" therefore has seven defensible answers.
  The amount kinds are the SKOS code list `fts:AmountKind`.
- A commitment is not a beneficiary share. 57,362 commitments are distributed over
  224,689 shares; 27,471 commitments have more than one beneficiary
  (consortia). Whoever sums at commitment level counts consortium money
  multiple times.
- NFPO/NGO flags mark 15,096 not-for-profit and 6,815 non-governmental
  organisations. They link the dataset to the kind of organisation that
  `uk_charity` and `irs990` describe.
- The region information is resolved against the
  official NUTS classification and output as `data.europa.eu/nuts/code/{CODE}` —
  the same IRIs as in [`eurostat`](../eurostat/) and [`cordis`](../cordis/); all 315
  resolve to NUTS concepts in [`eu_vocabularies`](../eu_vocabularies/).
  The matched codes include superseded ones (38 are not in NUTS 2021, e.g. FR23, IT12,
  PL12; for 35 the last valid version is NUTS 2013 or earlier); the store records
  validity and status per code. This dataset additionally publishes its own `skos:prefLabel` for the
  315 regions (the source spelling).

## NUTS resolution

The column `NUTS2` contains region names, not codes, and the spelling
varies between the reporting years ("Region de Bruxelles-Capitale / …" 2023 vs.
"Région de Bruxelles-Capitale/…" 2024). The loader matches accent-normalised
against `prefLabel` and `altLabel` of the official NUTS SKOS file:

| | Count |
|---|---:|
| populated NUTS2 values (excluding "-"/"N/A") | 183,404 |
| of which resolved | 181,460 (98.9 %) |
| not resolved | 1,944 (20 distinct names) |

Unresolvable names are retained as `fts:nuts2Label`.

## Ontology reuse

| Level | in the mapping | of which reused |
|---|---:|---:|
| Classes | 16 | 3 (`org:Organization`, `org:Site`, `skos:Concept`) |
| Object/structural predicates | 17 | 4 (`fibo:hasAmount`, `fibo:hasCurrency`, `skos:*`) |
| Datatype properties | 17 | 1 |

In addition there are the NUTS IRIs of the EU vocabulary as object values
(not counted as terms) and the ISO 4217 individuals (EUR) from FIBO. The 16 own
datatype properties are leaf fields of the source; every own term carries a
justification in the ontology (`endpoints/eu_fts/eu_fts_all.ttl`).

## Modelling decisions

- There is no project class. The columns `Project ID`, `Project Acronym` and
  `Call ID` are 100 % empty in both reporting years (0 of 224,689
  populated — `verify_sparql.py` check 19). An `fts:Project` class
  would be an assertion without an instance. Duration and subject matter
  therefore hang directly on the commitment.
- Organisation identity is an assumption. FTS has no stable organisation
  key: `Main registration number` is likewise 100 % empty, the VAT number
  populated in 195,808 of 224,689 rows (87 %). The organisation IRI is formed
  from normalised name + country. Where a VAT number is present, it is additionally exposed as
  `fts:vatNumber`; it is the more robust anchor.
- The site belongs to the share, not to the organisation. Address, city,
  postal code and region are published with every row and differ between the
  shares of one organisation (5,215 of 38,011 organisations). The share links to
  its site with the own property `fts:shareSite`; `org:hasSite` is not used,
  because its domain `org:Organization` would make every share an organisation.
  `a org:Organization` therefore counts the 38,011 beneficiary organisations plus
  the 50 departments (see [MODELING.md](MODELING.md) §10).
- A department is an organisation, not a code, so it can be connected to the
  buyer side of `ted`/`ocds`.
- "N/A - Not applicable" is normalised to NULL on loading, so that the
  placeholder does not appear as a value.

## Personal data

The data contain no natural persons. The beneficiaries are organisations; in the case of
natural persons the Commission does not publish names. The ontology accordingly
contains no person class.

## Notes

- The XLSX column titles deviate from the documentation
  (`Reference of the Legal Commitment (LC)`, `Commitment contracted amount
  (EUR) (A)`, `Source of (estimated) detailed amount`, narrow apostrophe
  U+2019, double spaces). The loader aborts if a column is missing, so that
  no column is loaded as NULL.
- There is no stable identifier shared with `ted`; a match works only via
  name + country (fuzzy).

Licence: CC BY 4.0 (Decision 2011/833/EU) — see [ATTRIBUTION.md](ATTRIBUTION.md).
