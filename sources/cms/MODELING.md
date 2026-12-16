# `cms` — modelling

`cms` is the real-world counterpart to [`synthea`](../synthea/), the other healthcare
dataset, which is synthetic.

## Data holdings

| Table | Rows | |
|---|---|---|
| `cms_owner` | 146,886 | Ownership chain with percentage |
| `cms_inpatient_provider` | 38,594 | Care and cost aggregates per hospital and data year (2013–2024) |
| `cms_chow_owner` | 23,857 | Owners of the buyer and seller enrolments of a change of ownership |
| `cms_enrollment` | 9,162 | Hospital master data |
| `cms_change_of_ownership` | 772 | Buyer/seller |
| Total | 219,271 | |

Enrolment, owner and change-of-ownership files: one PECOS release, extract 2026-07-17 (July
2026, fetched 2026-07-29). Inpatient aggregates: all twelve data years 2013–2024 of
*Medicare Inpatient Hospitals – by Provider* (rows per year: 2013 3,381 · 2014 3,359 · 2015
3,316 · 2016 3,287 · 2017 3,257 · 2018 3,249 · 2019 3,198 · 2020 3,156 · 2021 3,134 · 2022
3,120 · 2023 3,093 · 2024 3,044). Scope and the files not loaded: README.md.

### Inpatient data years

- Key `(ccn, data_year)`; subject IRI `.../data/inpatient/{ccn}/{data_year}`, one
  `cms:InpatientProviderSummary` per hospital and year with `cms:dataYear` (xsd:integer).
- Column sets across years: 2017–2024 have the identical 57 columns; 2013–2016 have 32, the
  same names minus the 25 chronic-condition shares (`Bene_CC_*_Pct`). No column differs in
  name between years; the 25 shares are NULL for 2013–2016 (no `cms:shareWith…` triple).
- The data year comes from the catalogue entry (`temporal.startDate`) and is checked against
  `DYxx` in the file name.
- Hospital names and addresses are taken per year from the source, so the label of a summary
  can differ between years of the same CCN.

### Owners of the parties to a change of ownership

`HOSPITAL_CHOW_OWNERS` lists, for the buyer and the seller enrolment of every change of
ownership, the associates with ownership interest or managing control (one row per
enrolment, owner and role; key `(enrollment_id, owner_associate_id, role_code)`, no
duplicates).

- Class `cms:ChangeOfOwnershipPartyInterest`, IRI
  `.../data/chow-party-interest/{enrollment_id}/{owner_associate_id}/{role_code}`, linked
  from the change of ownership by `cms:buyerOwnershipInterest` /
  `cms:sellerOwnershipInterest` (join on the buyer/seller enrolment ID) and to the owner by
  `cms:heldBy` → `.../data/owner/{owner_associate_id}`, the same owner IRIs as for All
  Owners. Role, role code, owner type, association date, title, percentage, category flags
  and other-type text reuse the properties of `cms:OwnershipInterest`; they carry no
  `rdfs:domain` because they occur on two classes.
- Not a subclass of `cms:OwnershipInterest`: the 759 buyer enrolments are current
  enrolments whose owners are already in All Owners (11,044 of the 23,857 rows repeat an All
  Owners row on the same key); the 768 seller enrolments are, except one, not in the
  enrolment file. Counting ownership interests therefore stays a count over All Owners.
- Owner-level facts (name, first/middle/last name, DBA name, address, city, state, ZIP) come
  from both owner files through one UNION per property; 3,840 owners occur only in the CHOW
  owner file (43,982 owners in total).
- The file has 12 of the 15 type flags plus OTHER: no private-equity, REIT,
  chain-home-office or owned-by-another flag.
- Not mapped: `associate_id`, `organization_name`, copies of the buyer/seller values of the
  change of ownership (0 deviations).

## Ontology: aligned to `synthea` where the meaning matches

`cms:Hospital ⊑ syn:Organization`: both are care providers in the form of an organisation;
`?h a syn:Organization` returns the 9,162 hospitals.

`cms:InpatientProviderSummary` is not a `syn:Claim`. A claim is an individual case; the
summary is the sum over all cases of a hospital. Equating them would remove the difference
in level between the two datasets.

## Four contrasts with `synthea`

### 1. Individual case versus aggregate

| | `synthea` | `cms` |
|---|---|---|
| Origin | synthetic | reported |
| Perspective | patient-centred | provider-centred |
| Cost reference | one claim | one provider-year |

"What does treatment X cost?" refers to different levels, the same pattern as `bsee`
(lease/platform) versus `npd`/`nsta` (field).

### 2. Three amounts for the same transaction

List price, actual payment and Medicare share. 38,574 of the 38,594 aggregates carry all
three (data year 2024: all 3,044), and in 38,152 of them (2024: 3,021) the list price
exceeds the actual payment, often by factors. "What does a treatment cost at hospital X?"
is therefore underspecified, as with the three capacities in `eia860`.

### 3. Ownership interests

146,886 ownership interests, 40,142 distinct owners, 57,587 with a percentage. The same kind
of fact also occurs in `npd`, `nsta`, `bsee` and `eia860`.

The owner type is encoded as 15 individual Y/N columns (Corporation, LLC, Holding,
Investment Firm, Private Equity, REIT, Chain Home Office …), and several can be set at once:
35,264 category assignments across 146,886 ownership interests. "Is hospital X owned by a
private equity investor?" is therefore not a query on one field. There are 138 PE
interests and 6 REIT interests.

### 4. Hospital type as 13 flags

There is no type column either, but 13 Y/N fields. 1,845 hospitals carry more than one type
(e.g. acute care and psychiatry). "What kind of hospital is X?" often has more than one
correct answer, structurally like the four operator roles in `nsta`.

## Observations

- Ontop's SQL parser fails on wide UNION unpivots. Resolving the flag columns via
  `SELECT 'X' AS cat ... UNION ALL ...` yields `InvalidMappingSourceQueriesException: The
  placeholder(s) … do(es) not occur in source query`: the alias from the first branch is not
  recognised as an output column, also inside an enclosing `SELECT * FROM (...)`. The mapping
  uses `CROSS JOIN LATERAL (VALUES …) AS v(cat, flag)`, an unpivot with explicitly named
  columns.
- The CCN bridge is incomplete: 9,162 enrolments against 3,616 CCNs with aggregates (3,044
  in 2024), of which 2,403 are linkable (2024: 2,385). 6,759 enrolments have no care
  aggregate in any year (6,777 none for 2024), which supports anti-join questions.
- Data protection: everything is aggregated or concerns organisations; CMS suppresses cells
  with fewer than 11 cases. The two source owner tables contain the names of natural persons
  (a deliberate publication by the agency); `load_cms.py` sets them to NULL for individual
  owners (see `ATTRIBUTION.md`).
- The download URLs contain a date and a UUID and change with each release; only the titles
  are stable, so the files are located through the catalogue.

## Check

`mapping/verify_sparql.py` (endpoint port 18129): 46 targeted checks (including the synthea
alignment, both flag unpivots, the anti-join, the twelve data years and an aggregation over
USD 1,298.4 billion in Medicare payments 2013–2024, 2024: 107.0 billion) plus a generic pass
derived from the mapping: 6/6 classes and 120/120 predicates SQL = SPARQL, and for the 23
predicates mapped by more than one TriplesMap the untyped `COUNT(*)` equals the plain row
count and SQL (Ontop's untyped `COUNT(*)` can deviate when one predicate reaches a subject
from several TriplesMaps).

## Modelling notes on individual classes and properties

These notes document modelling rationale and data-quality caveats; the ontology itself
carries neutral definitions, so that they are not visible to a system under evaluation.
Subject IRIs are given in full.

- `https://data.cms.gov/ontology/medicare#Hospital` (`cms.ttl`): hospital enrolled with
  Medicare, aligned with syn:Organization (both are service providers in the form of an
  organisation). The hospital type is encoded in the source as 13 separate Y/N columns
  (General, Acute Care, Psychiatric, Rehabilitation, ...), not as a single field, and a
  hospital can carry several of them. 'What type of hospital is X?' therefore often has more
  than one correct answer, the same pattern as the four operator roles in nsta.
- `https://data.cms.gov/ontology/medicare#InpatientProviderSummary` (`cms.ttl`): annual
  aggregate of inpatient care for one provider. Not modelled as syn:Claim: a claim is an
  individual case, this is the sum over all cases of a hospital. There are three amount
  fields for the same episode: submittedCoveredCharge = billed list price, totalPayment =
  amount actually paid (including co-payments), medicarePayment = the portion of that covered
  by Medicare. The three differ by factors, so 'What does a treatment at hospital X cost?' is
  underspecified, as with the three capacities in eia860 and the three production-volume
  units in nsta.
- `https://data.cms.gov/ontology/medicare#OwnershipInterest` (`cms.ttl`): ownership interest
  in a hospital, with percentage. Variants of the same fact in the benchmark: npd =
  normalised + historised; nsta = wide repeating group (CURRLIC1..20); bsee = normalised with
  percentage and period; eia860 = normalised with percentage per generator; cms = normalised
  with percentage and 15 type flags. The owner type is encoded as 15 separate Y/N columns
  (Corporation, LLC, Holding, Investment Firm, Private Equity, REIT, Chain Home Office, ...),
  and several can be set at once, so 'Does hospital X belong to a private-equity investor?'
  is not a query on a single field.
- `https://data.cms.gov/ontology/medicare#Owner` (`cms.ttl`): owner, an organisation or a
  natural person. The source publishes first and last names for individual owners (a
  deliberate transparency decision by the agency); `load_cms.py` sets them to NULL.
- `https://data.cms.gov/ontology/medicare#ChangeOfOwnership` (`cms.ttl`): change of
  ownership with buyer and seller; functionally the same as bsee:Assignment (lease transfer)
  and npd's licence_transfer_hst (a transfer event).
- `https://data.cms.gov/ontology/medicare#summaryFor` (`cms.ttl`): join via the CCN (CMS
  Certification Number).
- `https://data.cms.gov/ontology/medicare#ccn` (`cms.ttl`): the key linking enrolment and
  care-aggregate records.
- `https://data.cms.gov/ontology/medicare#hospitalSubgroup` (`cms.ttl`): resolved from the 13
  Y/N columns via an unpivot; a hospital can carry several values.
- `https://data.cms.gov/ontology/medicare#submittedCoveredCharge` (`cms.ttl`): list price,
  regularly a multiple of the payment.
