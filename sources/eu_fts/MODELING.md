# Modelling decisions — eu_fts

## 1. Commitment and beneficiary share are two things

The source has one row per (legal commitment × beneficiary). 57,362
commitments are distributed over 224,689 rows; 27,471 commitments have more
than one beneficiary.

They are modelled as `fts:LegalCommitment` (the budgetary act of commitment) and
`fts:BeneficiaryShare` (the share of one beneficiary in it). Without this
separation, every summation would count consortium money multiple times, since
the commitment amounts appear in every row of the consortium.

## 2. Seven amount kinds as a SKOS code list

For each row the source names seven amounts: beneficiary share (contracted /
estimated / estimated consumed) and total commitment (contracted /
additional-reduced / total / consumed).

The amounts are unpivoted to `fts:AmountItem` (like `ccew:FinancialItem` in
`uk_charity`) with `fts:amountKind → skos:Concept` and
`fts:amountScope ∈ {beneficiary, commitment}`.

"How much did X receive?" has seven defensible answers, and the question
decides which one is meant. The unpivot uses `CROSS JOIN LATERAL (VALUES …)`
with `WHERE v.amt IS NOT NULL`; the code list is the table `amount_kind`.

## 3. Organisation identity is a documented assumption

FTS has no stable organisation key:

| Field | populated (of 224,689) |
|---|---:|
| `Main registration number` | 0 (100 % "N/A") |
| `VAT number` | 195,808 (87 %) |

The organisation IRI is therefore formed from normalised name + country
(38,011 organisations). This is an assumption, not a register key: name
variants of the same organisation fall apart, identically named organisations
in the same country are merged.

The mapping header states this assumption. Where a VAT number is present, it
is additionally exposed as `fts:vatNumber` (`⊑ org:identifier`); it is the
more robust anchor for federation.

## 4. No project class

`Project ID`, `Project Acronym` and `Call ID` are 100 % empty in both
reporting years (0 of 224,689 populated). An `fts:Project` class would be a
class without a single instance. Duration (`fts:startDate`/`endDate`) and subject matter
(`fts:subject`, 100 % populated) therefore hang directly on the commitment.

`verify_sparql.py` checks this emptiness (check 19), so the justification is
reproducible.

## 5. NUTS: official IRIs instead of plain text

The column `NUTS2` contains region names, not codes, and the spelling
varies between the reporting years (accents, separators).

The loader matches accent- and whitespace-normalised against `prefLabel` and
`altLabel` of the official NUTS SKOS file and generates in the mapping
`http://data.europa.eu/nuts/code/{CODE}`, the IRIs that the `eurostat`,
`cordis` and TED mappings use. The join to `eurostat` and `cordis` is
therefore a graph join without string manipulation.

181,460 of 183,404 populated values are resolved (98.9 %), 315 distinct
regions. The 1,944 unresolvable values are retained as `fts:nuts2Label`.

## 6. Department as organisation, not as code

`fts:Department ⊑ org:Organization`. The responsible Commission department
("EACEA — Education, Audiovisual and Culture Executive Agency") is an
organisation. As an organisation it is the counterparty of the beneficiaries
and can be connected to the buyer side of `ted`/`ocds`.

## 7. NFPO/NGO as separate classes

`fts:NotForProfitOrganisation` and `fts:NonGovernmentalOrganisation`
(both `⊑ org:Organization`) link family F7: they make queryable which part of
the EU funds goes to the kind of organisation that `uk_charity` and `irs990`
describe. There are 15,096 NFPO and 6,815 NGO.

The flags are additionally available as booleans (`fts:isNFPO`/`fts:isNGO`), so
that the negation also remains queryable.

## 8. "N/A - Not applicable" becomes NULL

The placeholder is frequent in the source. Unnormalised, it would appear as a
value, for example as the "registration number" of the organisation. The
loader normalises it (together with "-") to NULL; the affected property is
then absent.

## 9. Strict column check on loading

The XLSX column titles deviate from the documentation (narrow apostrophe
U+2019, double spaces, `(LC)`/`(A)` suffixes). The loader aborts if an
expected column is missing, instead of loading NULLs.

## 10. The site belongs to the share, not to the organisation

The source publishes address, city, postal code, country and region with every
row, that is, with every beneficiary share. The site IRI is minted per row
(`…/site/{row_id}`) and the share links to it with the own property
`fts:shareSite` (domain `fts:BeneficiaryShare`, range `org:Site`).

`org:hasSite` is not used for this link. W3C ORG declares
`rdfs:domain org:Organization` for it, so Ontop would type every share as an
organisation, and `a org:Organization` would return 262,750 instead of
38,011 + 50 departments.

The site is not attached to the organisation, because

- the site is not a stable property of the organisation: 5,215 of 38,011
  organisations have different address, city, postal code or region on
  different shares (SQL), and 18,454 organisations have more than
  one share, hence more than one per-row site;
- the organisation would become a shared subject with many `org:hasSite` values
  from one TriplesMap row set, and the link between a share (its year and
  amounts) and the address published with it would be lost.

`fts:shareSite` is not declared a subproperty of `org:hasSite`, because the
domain would be inherited. Queries reach the address of a beneficiary through
the share: `?share fts:beneficiary ?org ; fts:shareSite ?site`.

## 11. Column coverage and data caveats

All 39 source columns of both annual files are loaded. Amounts given as
`*****` in the source (1,910 rows) are loaded as NULL; they are the contracts
whose amount stays undisclosed under Article 38(3)(d) of the Financial
Regulation (see `fts:amountSource`).

Further mapped columns:

| Column | Term |
|---|---|
| `address` | `fts:streetAddress` on the site |
| `amount_source` | `fts:amountSource` on the beneficiary share |
| `year` (per row) | `fts:reportingYear` on the beneficiary share |
| `nuts_region.nuts_level` | `fts:nutsLevel` on the NUTS concept |

Unmapped columns: `beneficiary_registration_no`, `call_id`, `project_id`,
`project_acronym` (100 % empty), `row_id` (row counter, in the share IRI).

Data caveats:

- Commitment amounts repeat per beneficiary row. The four `commitment_*` amount kinds
  are attached to every share of a commitment; summing them over shares counts a
  consortium commitment once per member.
- The beneficiary amount may be the whole commitment. `fts:amountSource` says how the
  beneficiary amounts were obtained: an estimated split (98,836 rows), 100 % shown with
  the coordinator (63,148), a single or invoicing beneficiary (48,198), an equal split
  (11,237), payments so far (1,277), undisclosed (1,910).
- One commitment in both annual files. 1,300 commitments appear in 2023 and 2024
  (10,134 rows), so `fts:year` has two values for them; 10,249 commitments carry
  different commitment totals on different rows. Per-year questions should use
  `fts:reportingYear` of the share.
- "NUTS2" is not always NUTS 2. 30,256 sites resolve to a country (level 0) and 3,614
  to a NUTS 1 region (`fts:nutsLevel`).
- Organisation identity is name + country (no register key, see above).

The ontology's `rdfs:comment`s state only the meaning of each term; counts and
federation remarks are in the README. `endpoints/eu_fts/eu_fts_all.ttl` is the merge
(`../_shared/merge_ontology.py`) of the own `eu-fts` terms, W3C ORG and the FIBO subset.

Verification: 31 checks (`mapping/verify_sparql.py`, endpoint `:18144`),
including `a org:Organization` = 38,061 (38,011 beneficiaries + 50 departments),
0 shares typed `org:Organization`, and 224,689 `fts:shareSite` links.
