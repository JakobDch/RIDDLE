# TED — Tenders Electronic Daily (EU procurement)

EU-wide calls for tender (eForms UBL XML). Cross-source joins run via
CPV and NUTS (IRIs, → `eu_vocabularies`), buyer identities (→ `gleif_l1`, soft) and the
legal basis (→ `eurlex`, hard).

Scope: one OJ S issue (OJ S 1/2026 of 2 January 2026, 1,749 notices, ≈ 0.2 % of the
~800,000 notices TED publishes per year), loaded as a structurally complete sample of the
publisher's daily publication unit (every notice of the issue, all three notice types).
Within the issue, the core entities that ePO
models are extracted (notices, procedures, buyers and other organisations, lots with CPV and
place of performance, lot results, tenders, settled contracts, legal basis); procedural
detail is out of scope (see "Not loaded" below).

## Contents
| Artefact | Content |
|---|---|
| source data | Daily package `daily_202600001.tar.gz` (OJ S 1/2026, 9.3 MB, 1,749 XML notices: 973 award, 691 contract, 85 prior-information notices). One issue as a structurally complete sample of the daily publication unit. Download locations in `data/DOWNLOAD.md` |
| `data/build_legal_basis_crosswalk.py` | builds `legal_basis_crosswalk.csv` (699 CELEX→ELI pairs) from the `eurlex` snapshot |
| ontology (`endpoints/ted/ted_all.ttl`) | ePO v5.2.0 (`ePO_core.ttl`: 150 classes / 617 properties) + `epo-ext.ttl`. Licence of ePO: EUPL-1.2 (not CC BY) |
| `mapping/` | `schema.sql` + `load_ted.py` + `verify_sparql.py` (61 checks against SQL, all pass; endpoint `:18127`); R2RML in `endpoints/ted/ted.r2rml.ttl`. Details in [MODELING.md](MODELING.md) |

The official OP-TED RML mappings (OP-TED/ted-rdf-mapping for legacy F03, OP-TED/ted-rdf-mapping-eforms,
945 RML files in total) serve as a specification reference.

## Federation anchors

| Anchor | Target | Kind | State |
|---|---|---|---|
| CPV codes | `eu_vocabularies` | hard (IRI) | resolves |
| NUTS codes | `eu_vocabularies` | hard (IRI `http://data.europa.eu/nuts/code/{code}` via `epo:hasNutsCode` on organisations (address) and lots (place of performance); the code also stays as literal `epox:hasNutsCode`) | 594/594 distinct IRIs are NUTS concepts (NUTS 2021/2024 codes; 15,156 links) |
| Legal basis (BT-01) | `eurlex` | hard (CELEX→ELI) | 1,724/1,749 notices |
| National register numbers | `gleif_l1` | soft (no register → RA code table) | no direct join |

### Legal basis → EUR-Lex

`cbc:RegulatoryDomain` (BT-01) carries a pure CELEX number, not free text, in 1,749 of 1,749
notices of the daily package:

| CELEX | Notices | ELI IRI |
|---|---:|---|
| `32014L0024` | 1,512 | `http://data.europa.eu/eli/dir/2014/24/oj` |
| `32014L0025` | 179 | `.../eli/dir/2014/25/oj` |
| `other` | 25 | — (no CELEX, no edge) |
| `32009L0081` | 11 | `.../eli/dir/2009/81/oj` |
| `32014L0023` | 11 | `.../eli/dir/2014/23/oj` |
| `32007R1370` | 8 | `.../eli/reg/2007/1370/oj` |
| `32024R2509` | 3 | `.../eli/reg/2024/2509/oj` |

A crosswalk table is used instead of an IRI template, because a CELEX number does not
determine the ELI IRI.
`32014L0024` becomes `.../eli/dir/2014/24/oj`, `32007R1370` becomes
`.../eli/reg/2007/1370/oj`: the sector/type letter turns into a word, the sequential
number loses leading zeros. Only the publisher knows the assignment, so it is
looked up in the `eurlex` snapshot (`data/build_legal_basis_crosswalk.py` →
`ted_legal_basis_celex`), not computed.

Two properties exist side by side: `epo:hasLegalBasis` (ObjectProperty, ePO original)
carries the resolved ELI IRI and federates with `eurlex`; `epox:hasLegalBasisCelex` carries
the code exactly as it appears in the notice, including for the 25 notices with `other`, which
would otherwise lose their legal basis entirely. "Which legal basis does this call for tender
name?" therefore has two defensible readings: the printed code or the legal act
that it designates.

`verify_sparql.py` queries the six resolved IRIs
against the `eurlex` endpoint (`:18131`) and gets all 6 full titles back, so the chain
call for tender → directive runs across two separate VKGs.

`cac:ProcurementLegislationDocumentReference` (480 notices) is not usable as an anchor: it is
free text or national codes (`vgv`, `sektvo`, `134/2016 Sb.`), with only 7 ELI URIs.

## Settled contracts

Award notices list the contracts concluded for their lots (`efac:SettledContract`):
4,808 contracts in 918 award notices, typed `epo:Contract`, with conclusion date
(`epo:hasContractConclusionDate`, BT-145, 4,764), winner decision date
(`epo:hasAwardDecisionDate`, BT-1451, 1,185), the buyer's contract number
(`epox:hasContractNumber`, BT-150, 4,796), title (`rdfs:label`, BT-721, 1,004), the
tenders the contract includes (`epo:includesTender`, 7,395) and the lot results it results
from (`epo:resultsFromLotAwardOutcome`, 6,181; one contract can cover several lots).
Contracts carry no amount of their own; the value is that of the included tenders.

## Not loaded (procedural detail out of scope)

- Award criteria (1,440 notices): how tenders were to be scored; procedural detail, not
  an entity of the procurement itself.
- Framework agreement maximum and re-estimated values: procedural detail; the amounts
  of lots, tenders and notices are loaded.
- Submission deadlines and tendering terms (`TenderSubmissionDeadlinePeriod`,
  `OpenTenderEvent`): procedural detail.
- Procedure-level estimated value and CPV codes: procedural detail; value and CPV are
  loaded per lot, where every notice carries them.
- Notice-level `cac:TenderResult/cbc:AwardDate`: a placeholder required by the UBL
  schema and not used by eForms (801 of 973 award notices: 2000-01-01, 13: 1970-01-01);
  the award date of a contract is BT-1451 above.
- Contact data, signatory parties and funding of contracts, other received-submissions
  statistics, `cbc:IssueTime`.

## Notes
- Lots, organisations and tenders are notice-scoped; 20 procedures appear in several
  notices. Count procedures via `epo:refersToProcedure`. Amounts are in several
  currencies (RON, EUR, PLN …).
- Legacy XML (before ~2023) and eForms are two separate formats; the benchmark uses eForms only.
- The official RML templates use an external hashing service (digest-api.ted-data.eu) for IRIs; this mapping uses its own deterministic IRI strategy, see the header of `endpoints/ted/ted.r2rml.ttl`.
- SPARQL reference endpoint (CELLAR): https://publications.europa.eu/webapi/rdf/sparql
