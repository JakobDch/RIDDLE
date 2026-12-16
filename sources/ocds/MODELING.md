# OCDS — Modelling (Ontology + R2RML)

Verified against Ontop: `mapping/verify_sparql.py` passes all 141 checks.

## Design: reuse ePO rather than build a third procurement vocabulary

OCDS has no official OWL ontology; it is a JSON Schema (31 object types, 242 fields).
Two options exist: build an OCDS ontology from the schema, or reuse the ePO
classes used for `../ted`. The model reuses ePO. The difficulty of this dataset is not the
vocabulary but the fact that two standards describe the same reality with different keys,
different classification catalogues and different granularity. Two vocabularies for one
concept would make cross-source questions impossible to phrase and hide that difficulty.

Reused from ePO: `Procedure`, `Lot`, `Business`, `AwardDecision`, `MonetaryValue`,
`hasEstimatedValue`, `Contract`, `Tender`. Every contracting process is additionally typed
`epo:Procedure`, the class of ePO for a procedure as a whole, and its lots hang on it with
`epo:hasProcurementScopeDividedIntoLot`. A process is not an `epo:Notice`: a notice is one
published document, a process covers planning, tender, award and contract. Every party is an
`org:Organization`; a party with a role on the supplier side (supplier, tenderer, enquirer,
candidate, subcontractor, payee, notified supplier, submitter) is an `epo:Business` as well.
Buyers, procuring entities and payers are organisations only, since `epo:Business` is defined
as a private law company.

The own extension (`epo-ocds-ext.ttl`, 4 classes / 67 properties) adds only what OCDS
models differently (plus neutral terms for what ePO has no term for, e.g. payments):

| OCDS construct | Why ePO does not cover it |
|---|---|
| `ContractingProcess` + `hasOcid` | A globally unique, lifecycle-spanning id, unlike eForms' notice-local `ORG-0001` |
| `hasReleaseTag` | planning → tender → award → contract, accumulating in one object |
| `hasIdentifierScheme` / `hasIdentifierId` | OCDS *mandates* a structured party identifier; eForms only offers it optionally |
| `Item` + classification | OCDS models procurement at item level; eForms stops at the lot |

`ocds_all.ttl` (in `endpoints/ocds/`) is the merge of the ePO core ontology, the ePO
extension of `ted` (`epo-ext.ttl`) and `epo-ocds-ext.ttl`, built with
`sources/_shared/merge_ontology.py`.

The `rdfs:comment`s of the ontology state only the meaning of each term. Modelling
remarks kept outside the ontology: OCDS accumulates one object where eForms publishes a
sequence of notices (the alignment challenge with `ted`); `hasTenderStatus` has no domain
because lots carry it too (with a domain, every lot would be inferred to be a
ContractingProcess); "goods" corresponds to the eForms "supplies"; the OCDS identifier with
mandatory scheme is the cleaner bridge to `gleif_l1`; Paraguay does not use CPV, so
comparisons with `ted` go through descriptions or the UNSPSC additional classification.

## Data: real releases, not just the schema

Source: Dirección Nacional de Contrataciones Públicas (DNCP), Paraguay, OCDS publication 63
on the Open Contracting Data Registry (CC BY 4.0). Loaded is the 2026 year file as of
2026-07-29 (`data/paraguay_sample.jsonl.gz`, one compiled record per line): 5,027
contracting processes, release dates 2026-01-02 – 2026-06-18. The publisher covers
2011–2026 with 246,686 tenders; the 2026 file is ≈ 2 % of them. The fetch cap
(`OCDS_FETCH_LINES`, 20,000) is not reached, so the file is the complete year file at
that date, not a sample of its first records.

| Table | Rows |
|---|---:|
| `ocds_release` | 5,027 |
| `ocds_party` | 32,218 |
| `ocds_party_role` | 51,320 |
| `ocds_lot` | 33,495 |
| `ocds_item` | 485,218 |
| `ocds_item_classification` | 485,461 |
| `ocds_award` | 41,669 |
| `ocds_award_supplier` | 42,011 |
| `ocds_award_lot` | 24,876 |
| `ocds_contract` | 40,689 (13,387 contracts + 27,302 budget entries) |
| `ocds_transaction` | 132,923 |
| `ocds_bid` | 2,797 |
| `ocds_bid_tenderer` | 7,937 |
| `ocds_bid_lot` | 12,564 |

## Comparison with TED

The same query runs against `ocds` and `ted`:

| | OCDS | TED |
|---|---:|---:|
| `epo:Procedure` | 5,027 | 1,632 |
| `epo:Lot` | 33,495 | 7,499 |
| `org:Organization` | 32,218 | 8,224 |
| `epo:Business` | 24,600 | 2,316 |

The answers are not comparable:

- No shared classification: Paraguay classifies all 485,218 items with its own
  five-level catalogue (`catalogoNivel5DNCP`); TED uses CPV. A question like "which
  procurement category" has to go through item descriptions (or the UNSPSC additional
  classification).
- No shared identifier scheme: OCDS parties carry `PY-RUC` (Paraguayan tax register)
  or `DNCP-SICP-CODE`; TED carries unlabelled national register numbers. No overlap.
- Different granularity: OCDS accumulates the whole lifecycle in one object with tags;
  eForms publishes a sequence of separate notices for the same reality.

Together with `../agribalyse`, this is one of the two alignment cases in the benchmark.

## Observations

1. Multi-domain properties have no `rdfs:domain`. Lots carry a tender status as well
   as processes, so a domain `ContractingProcess` on `hasTenderStatus` would type every lot
   as a ContractingProcess. The same holds for `oriont:hasLocation` and
   `agriext:hasLciName`. `rdfs:domain` is declared only when the
   property applies to exactly one class.
2. OCDS records are large: median 23 KB per record, outliers up to 5.7 MB. The
   loader cap `OCDS_MAX` (100,000) is not reached by the 5,027 records.
3. 6,279 items reference 202 lots that the release does not contain (dangling,
   verified in SQL); an anti-join case.
4. Roles are a list, not a class. A party can be `buyer` *and* `procuringEntity`
   simultaneously. ePO would model these as separate role
   classes; the extension keeps the OCDS list form and exposes it as a literal.
5. Only 3,441 of 5,027 processes have awards; many 2026 tenders had not concluded by
   2026-07-29.
6. The Paraguay catalogue is not aligned to CPV. A mapping table would make
   OCDS↔TED comparisons by category possible, but it would remove the alignment
   challenge; the description-level comparison is the more realistic task.

## Loaded and mapped source fields

The database holds 5,027 processes (the whole `paraguay_sample.jsonl.gz`):
485,218 items, 33,495 lots, 32,218 parties, 41,669 awards.

Source fields beyond the core entities:

| Source field | Column / table | Rows |
|---|---|---:|
| `tender.numberOfTenderers` | `ocds_release.number_of_tenderers` | 3,832 |
| `tender.procuringEntity.id` | `ocds_release.procuring_entity_id` | 5,026 |
| `planning.budget.amount/description` | `ocds_release.budget_amount/currency/description` | 4,151 |
| `tender.items[].unit.value` | `ocds_item.unit_value_amount/currency` | 475,587 |
| `tender.items[].additionalClassifications` | `ocds_item_classification` (UNSPSC 485,419, one national food-type scheme 42) | 485,461 |
| `awards[].items[].relatedLot` | `ocds_award_lot` | 24,876 |
| `contracts[]` | `ocds_contract` (382 empty contract objects without id skipped; 1 id-less object merged, see below) | 40,689 |
| `contracts[].implementation.transactions` | `ocds_transaction` | 132,923 |
| `bids.details[]` | `ocds_bid`, `ocds_bid_tenderer`, `ocds_bid_lot` | 2,797 |

Not loaded (procedural detail out of scope; the dataset covers process, lot, item,
award, contract, payment and bid): `auctions` (443 processes; electronic reverse-auction
rounds), `complaints` (569; complaint procedure), `relatedProcesses` (36; links between
procedures), all `documents` (file links), `tender.milestones` and
`contracts[].implementation.milestones`, `contracts[].amendments` (amendment history; the
amended value is the contract value), `tender.tenderers` (the tenderer role is in
`ocds_party_role`, the tenderers of each bid in `ocds_bid_tenderer`), `tender.enquiryPeriod`,
`tender.contractPeriod` and other periods except tender/award/contract period,
`tender.bidOpening`, `tender.notifiedSuppliers`, `tender.eligibilityCriteria`,
`tender.lots[].minValue`, `planning.budget.budgetBreakdown`, `planning.items`,
`awards[].items` (only their lot reference), `contracts[].implementation.financialProgress`
and `purchaseOrders` (budget allocation and order records),
`contracts[].guarantees`/`investmentProjects`, `secondStage`, `parties[].memberOf`,
`parties[].details`, `sources`.

### Mapped terms (beyond the core entities)

| Source | Term |
|---|---|
| `ocds_release` | `ocdsx:hasReleaseId`, `hasTenderId`, `hasTenderStatusDetails`, `hasProcurementMethodDetails` (national procedure type), `hasSubmissionMethod`, `hasDatePublished`, `hasTenderPeriodStart/End`, `hasAwardPeriodStart`, `hasEnquiries`, `hasNumberOfTenderers`, `hasBudgetDescription` |
| `ocds_release.buyer_party_id` / `procuring_entity_id` | `ocdsx:hasBuyer`, `ocdsx:hasProcuringEntity` (party of the same process) |
| `ocds_release.budget_*` | `ocdsx:hasBudgetValue` → `epo:MonetaryValue` |
| `ocds_party.region/street_address` | `ocdsx:hasRegion`, `ocdsx:hasStreetAddress` (street addresses are not republished, see `ATTRIBUTION.md`) |
| `ocds_lot` | `epo:hasProcurementScopeDividedIntoLot` (process → lot), `epo:hasEstimatedValue` (lot value) |
| `ocds_item.unit_value_*` | `ocdsx:hasUnitPrice` → `epo:MonetaryValue` |
| `ocds_item_classification` | `ocdsx:ItemClassification`, `ocdsx:hasAdditionalClassification`, `hasSchemeCode`, `hasCode`, `hasCodeDescription` |
| `ocds_award` | `ocdsx:hasAward` (process → award), `epo:hasAwardedValue` |
| `ocds_award_lot` | `ocdsx:awardsLot` (only to lots present in the tender) |
| `ocds_contract` | `epo:Contract`, `ocdsx:hasContract` (process → contract), `ocdsx:implementsAward`, `epo:hasContractValue`, `epo:hasContractConclusionDate`, `ocdsx:hasContractStatus`, `hasContractStatusDetails`, `hasContractPeriodStart/End` |

Not mapped: `ocds_release.language` (always `es`), `award_period_end`
(empty), `ocds_lot.description` (empty), `ocds_award_supplier.supplier_name` (copy of the
party name, reachable via `ocdsx:hasSupplier`).

### Pitfalls for queries

- Parties are per process: 32,218 party records, 5,059 distinct identifier numbers:
  count companies with `ocdsx:hasIdentifierId`, not party IRIs.
- Five different amounts: planning budget, tender value (`epo:hasEstimatedValue` on
  the process), lot value (`epo:hasEstimatedValue` on the lot), award value and contract
  value all exist; `epo:hasEstimatedValue` without a class restriction returns process
  and lot values together. Amounts are in PYG and USD.
- Budget entries are not contracts: 27,302 of the 40,689 `contracts[]` entries carry
  only a budget code and budget allocation data; they are not typed `epo:Contract` (see
  below).
- Dangling lot references (not mapped): 6,279 items point to 202 lot ids and 128
  award-lot references point to lot ids that the release does not list in `tender.lots`.
  `ocdsx:relatedToLot` and `ocdsx:awardsLot` are mapped only to listed lots, and
  `ItemLotMap` joins `ocds_lot` like `AwardLotMap`, so
  `epo:Lot` = 33,495 = `ocds_lot` (no lot IRI without a lot record).
- Several awards per process (824 processes) and several suppliers per award (183
  awards); a lot can be in several awards (1,786 lots).
- Buyer and procuring entity differ in 977 processes.

## Contract entries without award and value ("budget entries")

`contracts[]` holds 41,072 objects: 383 without id (382 empty, 1 see below), 13,387 contracts
with award and value, and 27,302 entries with only `id` + `implementation.financialProgress`
(budget allocation: budget code, period, amount to be used). Analysis of the file:

- 0 of the 27,302 ids equal the id of a contract object in the same record or anywhere in
  the file (each line is one compiled record per ocid; 0 repeated ocids, 0 repeated
  (ocid, contract id)). They are not split copies of contracts, so nothing is merged.
- They carry 0 transactions; all 132,923 transactions belong to the 13,387 contracts.
- 27,220 have the code prefix `AM`, 78 `AC`, 3 `RC`, 1 `UP`; they sit in 87 processes
  (four processes hold 21,333). 79 of them (78 `AC`, 1 `UP`) appear as
  `amendments[].financialCode` of a contract of the same process, i.e. the budget code of
  a contract amendment; the other 27,223 are referenced nowhere else in the record.
- Mapping: `epo:Contract`, `ocdsx:hasContract` and all contract attributes only for
  entries with an award or a value; the 27,302 entries are reachable as
  `?process ocdsx:hasBudgetEntry ?entry` with `rdfs:label` = budget code, untyped.

One contract is split by the publisher into two objects of the same record
(`ocds-03ad3f-483056-1`): `MN-30176-26-266076` with the signed-contract documents but no
award or value, and an id-less object with `awardID`, value (500,000,000 PYG), period and
status. The documents' URLs contain the award id; the loader merges the pair
(`merge_split_contracts`), so the contract keeps its award and value.

`?k a epo:Contract` = 13,387 (= `ocds_contract` rows with an award or a value; 13,387
with award link and value, 13,386 with status, 10,461 with signature date).

## Payments (`contracts[].implementation.transactions`)

| Term | Source | Count |
|---|---|---:|
| `ocdsx:Transaction` | `ocds_transaction` | 132,923 |
| `ocdsx:hasTransaction` (contract → payment) | `contract_id` of the enclosing contract | 132,923 on 4,220 contracts |
| `ocdsx:hasTransactionValue` → `epo:MonetaryValue` | `value.amount/currency` | 126,581 (6,342 without amount) |
| `ocdsx:hasTransactionDate` / `hasPaymentRequestDate` | `date` / `requestDate` | 132,456 / 132,923 |
| `ocdsx:hasPayer` / `hasPayee` → party of the process | `payer.id` / `payee.id` | 132,795 / 132,923 |
| `ocdsx:hasTransactionId`, `hasSourceSystem` (SIAF 93,800, SICP 39,123), `hasFinancialCode` | `id`, `sourceSystem`, `financialCode` | 132,923 each |

128 payer references point to parties the release does not list (not mapped; id and name in
`ocds_transaction`). `payer_name`/`payee_name` are copies of the party names and unmapped.
Not loaded: `finantialObligations` (invoice and tax retentions per payment). 841 payments
are labelled USD and sum to 1.5 trillion USD; their contracts are labelled USD as well with
values of the same magnitude, so the amounts are most likely guaraníes with a wrong
currency code (source data, not corrected).

## Bids (`bids.details[]`, OCDS bids extension)

The file has `bids.details` only (no `bids.statistics`). 5,685 detail entries in 451
processes; 2,797 with an id are loaded:

| Term | Source | Count |
|---|---|---:|
| `epo:Tender` (as in `ted`) | `ocds_bid` | 2,797 in 451 processes |
| `ocdsx:hasBid` (process → bid) | | 2,797 |
| `ocdsx:hasBidStatus` | `status` (all `valid`) | 2,797 |
| `epo:hasFinancialOfferValue` → `epo:MonetaryValue` | `value` | 11 |
| `ocdsx:hasTenderer` → party of the process | `tenderers[].id` | 6,222 of 7,937 |
| `epo:concernsLot` (as in `ted`) | `relatedLot` of the tender items the bid items refer to | 12,564 (2,261 bids) |

Skipped: 2,888 id-less entries in 3 processes (2,885 with only `items`, 3 with only status and
tenderer); 1,715 tenderer references (62 processes) to parties the release does not list.
Not loaded: bid item prices (`details[].items[].unit.value`, the offered unit prices),
`requirementResponses`, `submissionType`, `validityPeriod`. A bid value exists for 11 bids
only; the offered amounts are at item level.

## Verification

`mapping/verify_sparql.py` (endpoint `:18126`, TED comparison against `:18127`) checks the
structure, the TED comparison, every class and every predicate of the mapping (SQL rows of
all maps vs untyped `COUNT(*)`), and typed vs untyped `COUNT`/`SUM` of award, lot,
contract, payment and bid values; all 141 checks pass. Award values
41,669 / 48,098,247,301,011, lot values 33,488 / 54,772,607,679,727, contract values
13,387 / 44,257,464,308,944, payment values 126,581 / 24,989,054,452,825 (all currencies),
typed = untyped = SQL.

## Reproduction

```bash
python data/fetch_ocds.py        # 2026 year file from the OCP data registry
python mapping/load_ocds.py      # full load; --only-extension (re)creates only the transaction and bid tables
python mapping/verify_sparql.py  # the standard comparison needs TED on :18127
```
