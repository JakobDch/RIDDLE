# TED — Modelling (Ontology + R2RML)

Verified against Ontop 5.4.0.

## ePO reused as backbone

The eProcurement Ontology (ePO, `http://data.europa.eu/a4g/ontology`, v5.2.0,
EUPL-1.2) is the official EU vocabulary for this domain: 150 classes, 400 object
properties, 217 datatype properties, the largest third-party ontology used in this
benchmark. Reused unchanged: `Notice`, `Procedure`,
`Lot`, `Buyer`, `Business`, `Tender`, `LotAwardOutcome`, `AwardDecision`, `Contract`,
`MonetaryValue`, `Purpose`, `hasEstimatedValue`, `hasMainClassification`,
`hasAdditionalClassification`, `hasPurpose`, `concernsLot`, `hasCountryCode`. The main CPV
code of a lot is stated with `hasMainClassification` (7,485), every further code with
`hasAdditionalClassification` (3,891).

The own extension (`epo-ext.ttl`, 33 properties, no new classes) covers only what results
from working with the raw eForms XML rather than the official RML pipeline:

1. Notice-local identifiers. eForms references organisations as `ORG-0001` *within
   one notice*. The official TED mappings resolve these to global IRIs via an external
   hashing service (`digest-api.ted-data.eu`) that is not locally reproducible. The local
   id is therefore kept explicit and the notice scope is part of the IRI, so
   "is the same company behind these two notices?" is a question for the query, not an
   assumption of the mapping.
2. National register number and its scheme as separately queryable properties, the
   link to `../gleif_l1`.
3. Raw code literals (CPV, NUTS, ISO-3 country) alongside the ePO object properties.

## On the official RML mappings

OP-TED publishes 945 RML files. They are RML over XML (XPath), not R2RML, and they
mint IRIs through that external hashing service. They serve as a
specification reference only; the relational extraction and the R2RML mapping
(`endpoints/ted/ted.r2rml.ttl`) are written for this benchmark.

## Schema

The eForms XML has 1,141 distinct element paths; the schema extracts
only the core entities that ePO models and that federation questions need. The package is
one OJ S issue (OJ S 1/2026, 2 January 2026, 1,749 notices, ≈ 0.2 % of ~800,000 notices
per year): a structurally complete sample of the publisher's daily publication unit.

| Table | Rows |
|---|---|
| `ted_organisation` | 8,224 |
| `ted_tender` | 7,605 |
| `ted_lot` | 7,499 |
| `ted_lot_cpv` | 11,376 |
| `ted_lot_result` | 4,780 |
| `ted_notice` | 1,749 |
| `ted_notice_buyer` | 2,767 |
| `ted_lot_result_tender` | 7,601 |
| `ted_tendering_party` | 2,531 |
| `ted_contract` | 4,808 |
| `ted_contract_tender` | 7,395 |
| `ted_lot_result_contract` | 6,181 |
| `ted_legal_basis_celex` | 699 |

Notice mix in the daily package: 973 ContractAwardNotice, 691 ContractNotice,
85 PriorInformationNotice.

## Verification against Ontop 5.4.0

All 61 checks pass (`mapping/verify_sparql.py`,
endpoint `:18127`: the 8 structural checks, the legal-basis anchor, the terms and
loader columns listed below, settled contracts, NUTS IRIs and their resolution in `eu_vocabularies`, and
untyped counts of every predicate mapped by more than one TriplesMap). Both cross-source links work:

- CPV IRIs resolve to `http://data.europa.eu/cpv/cpv/{code}`, the IRIs used
  by the SKOS vocabulary in `../eu_vocabularies`. Since TED stores only *leaf* codes,
  that vocabulary is what makes questions across category levels answerable.
- National register numbers are present on 8,222 of 8,224 organisations (99.98 %),
  e.g. `Tampereen Tilapalvelut Oy / 2863261-6 / FIN`, so a link to GLEIF exists in the
  data; a register-court → RA-code table is not part of the data space.

## Properties of the data

1. TED contains no LEI. Every organisation carries a national register number
   instead; there is no LEI join between GLEIF and TED.
2. Country codes are ISO-3 (`POL`, `FRA`, `HRV`), GLEIF uses ISO-2 (`PL`, `FR`, `HR`).
   Cross-source comparison needs `countries-skos.rdf` from `../eu_vocabularies` as a
   mediator.
3. `CompanyID` sometimes carries a VAT number, not a register number (`FI09880841`
   alongside `2863261-6`). Both live in the same field; distinguishing them requires
   pattern rules per country. This matters for a register-number mapping table.
4. `schemeName` on `CompanyID` is empty in this package, although the eForms schema
   allows it. The register cannot be identified from the notice alone; the country
   code has to serve as a proxy, which weakens the link.
5. Only 1,859 of 7,499 lots (25 %) carry an estimated value. Value-based questions
   therefore have a much smaller basis than the lot count suggests.

## Modelling choices

- Organisations are not deduplicated across notices. Every notice has its
  own `ORG-xxxx` IRIs, so the same company appears many times. Deduplicating on
  (register number, country) would produce a cleaner graph but would remove the
  entity-resolution difficulty of the source.
- Every organisation of a notice is an `org:Organization` (8,224). An organisation that is a
  member of a tendering party is an `epo:Business` as well (2,303, and 13 further ones for
  which the notice states a company size); buyers, review bodies and the other organisations
  are not, since `epo:Business` is defined as a private law company. The role is expressed by
  the relation: `epox:hasBuyerOrganisation` (notice → buyer) and `epo:isSubmittedBy` (tender →
  tenderer).

## Loader

- Tenders. Tenders are read from `efac:NoticeResult/efac:LotTender`;
  `efac:LotResult` and `efac:SettledContract` repeat the tender id as a bare reference.
  Of 7,605 tenders, 7,605 have a lot, 7,393 an offer value and 7,605 a tenderer.
- Tenderers. A tender names a tendering party (`TPA-xxxx`); its organisations are
  listed under `efac:NoticeResult/efac:TenderingParty/efac:Tenderer` and loaded into
  `ted_tendering_party` (2,531 memberships, group-lead flag); `ted_tender.tenderer_org_id`
  holds the group lead or first member.
- Lot results. `tender_count` (received-submissions statistic `tenders`, 3,188
  results), `highest_tender_value` / `lowest_tender_value` (BT-711/BT-710, 1,663
  results), `ted_lot_result_tender` (winning tenders, 7,601 links). `award_value` and
  `award_currency` are always NULL (the columns exist because the partition views select
  them).
- Buyers. `buyer_org_id` is the first `cac:ContractingParty`; all buyers are in
  `ted_notice_buyer` (2,767 for 1,749 notices).
- Notice columns: `contract_folder_id` (procedure identifier, 1,667 notices),
  `procedure_code`, `procedure_title`, `total_value`/`total_currency` (BT-161, 776).
  Organisation column `company_size` (BT-165, 1,990 values).

## Mapped terms beyond the core entities

| Source | Term |
|---|---|
| `ted_notice.contract_folder_id` | `epo:Procedure` (IRI `…/procedure/{id}`, shared across notices), `epo:refersToProcedure`, `epox:hasProcedureIdentifier` |
| `ted_notice` | `epox:hasNoticeLanguage`, `epox:hasFormType`, `epox:hasNoticeTypeCode`, `epox:hasProcedureTypeCode`, `epox:hasProcedureTitle`, `epo:hasTotalValue` |
| `ted_notice_buyer` | `epox:hasBuyerOrganisation` |
| `ted_organisation` | `epox:hasCityName`, `epox:hasPostalCode`, `epox:hasStreetName`, `epox:hasCompanySizeCode` |
| `ted_lot` | `epox:hasDescription`, `epox:hasPlannedStartDate`, `epox:hasPlannedEndDate`, `epo:hasCountryCode` (country IRI, as for organisations) |
| `ted_lot_cpv.is_main` | `epox:isMainClassification` |
| `ted_lot_result` | `epox:hasTenderCount`, `epo:hasHighestReceivedTenderValue`, `epo:hasLowestReceivedTenderValue` |
| `ted_lot_result_tender` | `epo:concernsTender` (result → winning tender) |
| `ted_tender` | `epo:hasFinancialOfferValue`, `epox:hasTenderRank`, `epo:isSubmittedBy` (all members of the tendering party) |

Unmapped columns: `ted_notice.ubl_version` (XML schema version),
`ted_notice.buyer_org_id` (first row of `ted_notice_buyer`), `ted_lot.cpv_code` (the
`is_main` row of `ted_lot_cpv`), `ted_lot_result.award_value/award_currency` (always NULL),
`ted_tender.tenderer_org_id`, `tendering_party_id`, `ted_tendering_party.group_lead`
(grouping expressed by `epo:isSubmittedBy`). One tender has the non-numeric rank code
`si` and no `epox:hasTenderRank`.

Not loaded from the XML (1,141 element paths; the schema is a core extract):
framework agreement maximum/re-estimated values, award criteria, lot-level tendering
terms and deadlines (`TenderSubmissionDeadlinePeriod`, `OpenTenderEvent`), procedure-level
estimated value and CPV codes (procedural detail out of scope; value and CPV are loaded
per lot), contact data (phone, e-mail, website), received-submissions statistics other
than `tenders`, `cbc:IssueTime`, `cac:TenderResult/cbc:AwardDate` (a UBL placeholder,
see below).

## Pitfalls for queries

- One procedure, several notices: 20 procedures appear in two or more notices
  (e.g. contract notice and award notice); 33 lots appear twice under the same
  procedure. Lots, organisations and tenders are notice-scoped, so counts over notices
  overcount procedures. Deduplicate with `epo:refersToProcedure` / `epox:hasProcedureIdentifier`.
- Mixed currencies: tender offers are in RON (4,824), EUR (1,514), PLN (886) and
  seven more currencies; estimated values likewise. Sums need `epox:hasCurrencyCode`.
- Several winning tenders per lot result: 1,194 lot results name more than one
  tender (multi-winner framework agreements); 1,217 lots have several tenders. The sum
  of the offers of a lot is not an award value.
- Consortia: 133 tenders are submitted by more than one organisation; summing offers
  per organisation counts such a tender once per member.
- `ORG-0001` is not always the buyer: the first buyer is `ORG-0001` in 1,430 of
  1,749 notices.

## Ontology

The `rdfs:comment`s of `epox:hasNoticeLocalId`, `hasNationalRegisterNumber`,
`hasRegisterScheme`, `hasCpvCode`, `hasCountryCodeIso3`, `hasTenderCount`, `hasResultCode`
(actual values `selec-w`, `clos-nw`, `open-nw`) and `hasLegalBasisCelex` state only the
meaning of the term. The modelling remarks are kept here: TED has no LEI,
so the register number is the link to `gleif_l1`; ISO-3 country codes need the
`eu_vocabularies` country table to meet the ISO-2 codes of GLEIF; CPV IRIs make questions
across category levels answerable via the SKOS hierarchy; the CELEX literal and the ELI
object answer "which legal basis" as printed code or as act (25 notices carry `other`).
The merged ontology `endpoints/ted/ted_all.ttl` combines ePO core and `epo-ext.ttl`
(built with `sources/_shared/merge_ontology.py`).

## Settled contracts

`efac:NoticeResult/efac:SettledContract` (direct children only; `efac:LotResult` repeats
the contract id as a bare reference): 4,808 contracts in 918 award notices, none in
contract or prior-information notices.

| Source | Table | Term |
|---|---|---|
| `cbc:ID` (CON-0001, notice-local) | `ted_contract.contract_id` | `epo:Contract` (IRI `…/contract/{notice_id}/{contract_id}`), `epox:hasNoticeLocalId`, `epox:appearsInNotice` |
| `efac:ContractReference/cbc:ID` (BT-150) | `contract_number` (4,796) | `epox:hasContractNumber` |
| `cbc:Title` (BT-721) | `title` (1,004; 3 contracts have several titles, the one in the notice language is taken) | `rdfs:label` |
| `cbc:IssueDate` (BT-145) | `conclusion_date` (4,764) | `epo:hasContractConclusionDate` |
| `cbc:AwardDate` (BT-1451, winner decision date) | `award_date` (1,185) | `epo:hasAwardDecisionDate` (ePO defines it on `epo:AwardDecision`; no decision node is minted, the date sits on the contract) |
| `efac:LotTender/cbc:ID` (BT-3202) | `ted_contract_tender` (7,395; 7,399 elements, 4 repeated within a contract) | `epo:includesTender` |
| `efac:LotResult/efac:SettledContract/cbc:ID` | `ted_lot_result_contract` (6,181) | `epo:resultsFromLotAwardOutcome` (contract → lot result) |

All references resolve (0 dangling tenders, contracts or results); 4 contracts are named by
no lot result, 2 include no tender. Contracts carry no amount (`epo:hasContractValue` has
no source element in the package); the value is that of the included tenders. Not loaded
from `SettledContract`: `SignatoryParty` (651), `Funding` (65), `ContractFrameworkIndicator`
(2,814), `cbc:URI` (123), `NoticeDocumentReference` (1,925).

`epo:Contract` has subclasses in ePO (`FrameworkAgreement`, `ConcessionContract`, …); none
is mapped, so no contract IRI receives classes from several TriplesMaps (Ontop 5.4.0
drops rows from aggregates over a class when several TriplesMaps assert classes on the
same subject IRIs).

`cac:TenderResult/cbc:AwardDate` at notice level is not loaded: UBL makes the element
mandatory, eForms does not use it; 801 of 973 award notices carry 2000-01-01, 13
1970-01-01, 1 0001-01-01. The winner decision date of BT-1451 is the award date.

## NUTS IRIs

`epo:hasNutsCode` (ePO: NUTS concept of an address or location) → `http://data.europa.eu/nuts/code/{code}`
on organisations (address, 8,198) and lots (place of performance, 6,958), next to the
literal `epox:hasNutsCode`. The same IRIs as `eurostat`, `cordis` and `eu_fts`;
all 594 distinct IRIs are NUTS concepts in `eu_vocabularies` (checked by `verify_sparql.py`).

## Partitions

`partitions/build_partitions.py` filters all notice-scoped tables by notice; the ten
`p_ted_*` schemas have 13 views each (`ted_notice`: 1,411 of 1,749 notices).

## Reproduction

```bash
python load_ted.py              # full reload (drops the partition views: rebuild them)
python load_ted.py --only ted_contract,ted_contract_tender,ted_lot_result_contract
python verify_sparql.py
```
