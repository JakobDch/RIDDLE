# UK Price Paid — HM Land Registry (England and Wales)

Property transactions from the British land register: 1,790,398 sales
for the years 2023 and 2024, with price, property type, legal form (freehold/
leasehold) and the A/B category.

The two years are the same calendar years as the paired DVF data
(France, [`dvf`](../dvf/)), so that cross-country questions compare like with
like. The register itself reaches back to 1995 (≈ 31.8 M transactions,
estimated from the size of `pp-complete.csv`); the two loaded years are
≈ 5.6 % of it. Snapshot date and publisher updates: see
[Snapshot and publisher updates](#snapshot-and-publisher-updates).

The source is the modelling counterpart of [`dvf`](../dvf/) (France): the same subject
matter (parcel/object → transaction → price) in two jurisdictions, with independent
schemas, following the pattern of [`npd`](../npd/)/[`nsta`](../nsta/)/[`bsee`](../bsee/).
The two sources meet only in the shared alignment module `ontology/re-alignment.ttl`.

## Contents

| Artefact | Content |
|---|---|
| `data/` | `fetch_uk_price_paid.py`, `build_uk_geo_lookup.py` (builds the postcode-district lookup, 2,298 districts), `DOWNLOAD.md`; the raw data are not in the repository (licence) |
| `mapping/` | `schema.sql` (5 tables), `load_uk_price_paid.py`, `verify_sparql.py` (36 checks, 37 with the raw-file sample), `verify_federation.py` |
| `../../endpoints/uk_price_paid/` | ontology `uk_price_paid.ttl` (8 classes / 20 properties), shared `re-alignment.ttl` (with `dvf`), R2RML mapping `uk_price_paid.r2rml.ttl` (11 TriplesMaps), Ontop properties |

Endpoint: `http://127.0.0.1:18142/sparql` (Ontop 5.4.0); database: `uk_price_paid`.

## Licence: which columns are loaded

The data are published under OGL v3.0, but the address fields carry
Royal Mail / Ordnance Survey third-party rights that the OGL expressly
does not cover. The downloads page lists eight columns as "Address Data"
and permits their use only "for personal and/or non-commercial use" or "to
display for the purpose of providing residential property price information
services". A published benchmark is a redistribution, which this permission does not
clearly cover.

| Source column | Handling | Justification |
|---|---|---|
| Transaction ID | loaded | register key, no address reference |
| Price | loaded | core of the dataset |
| Date of Transfer | loaded | no address reference |
| Postcode | outward code only (`PL6` instead of `PL6 6JX`) | Listed as "Address Data", but without a geographic key there is no NUTS join. The outward code is the coarsest form that supports the join (avg. ~1,180 postcodes per district) and identifies no address. |
| Property Type | loaded | factual attribute |
| Old/New | loaded | factual attribute |
| Duration (Tenure) | loaded | legal form, no address reference |
| PAON | not loaded | house number/name, core of the PAF derivation |
| SAON | not loaded | flat/sub-unit |
| Street | not loaded | street name from PAF |
| Locality | not loaded | locality from PAF |
| Town/City | not loaded | expressly covered by the clause as well |
| District | not loaded | as above |
| County | not loaded | as above |
| PPD Category Type | loaded | A/B classification |
| Record Status | loaded | technical field |

Town/City, District and County fall under the same clause as
PAON/SAON/Street/Locality; the downloads page lists all eight together.
They are therefore dropped as well; the regional reference is derived
instead via the postcode district from the ONS lookups (OGL sources without
a PAF reservation).

The loader enforces this (`DROP_IDX` in `mapping/load_uk_price_paid.py`): the columns do not
exist in the database at all, so the R2RML mapping cannot expose them either.
`verify_sparql.py` checks this separately (checks 20–21).

The full wording of the Royal Mail clause is in
[ATTRIBUTION.md](ATTRIBUTION.md).

## Contrasts with `dvf`

Four structural contrasts to `dvf`, all measured:

1. Counting unit: a UK row is one property; an FR mutation bundles
   2.80 rows on average. "How many sales?" is answered differently in each
   jurisdiction.
2. No price repetition: the UK price appears exactly once. The DVF
   double-counting pitfall (factor 7.47) does not exist here.
3. Category A/B instead of legal form: the UK category describes the
   circumstances of the sale (repossession, buy-to-let, buyer not a private
   individual), the FR `nature_mutation` the legal form of the transaction
   (Vente, VEFA, Echange, Adjudication). The two are not congruent, and no
   mapping between them is made.
4. Tenure (freehold/leasehold): an English legal concept without a
   counterpart in the French register. Measured: 1,366,298 freehold vs.
   424,100 leasehold.

### The "does that count as a sale?" case

Category B (repossessions, buy-to-let, transfers to non-private
individuals, property type "Other") comprises 319,769 of 1,790,398
transactions (17.9 %) and has been recorded only since October 2013. A
question about "all sales" therefore has two legitimate readings, and any
time-series comparison across 2013 is distorted by category B.

## Geographic link: postcode district → NUTS

The regional join runs via two ONS products (both OGL v3):
NSPL (May 2026) and the LAD→ITL lookup (Jan. 2025). The full NSPL
(2,726,477 postcodes) is never downloaded; `build_uk_geo_lookup.py`
has the ONS query service aggregate to the district level.

- 2,298 of 2,313 occurring postcode districts are resolved
  (1,785,372 of 1,790,398 transactions = 99.7 % with a NUTS1 link).
- 15 districts are retired codes (`W1Y`, `WD1`, `S30`, `RG3`,
  `BS17`, `CF2` …) that the ONS NSPL does not contain. Their IRIs exist
  in the graph (transactions refer to them), but carry no attributes
  and no regional reference.
- Best fit: districts respect no administrative boundaries.
  1,249 of 2,298 (54.4 %) spread across several LADs; `ukpp:ladShare`
  makes the imprecision queryable (1.0 = unambiguous).
- 4,975 transactions without a postcode receive no regional reference.

### UK regions in the graph: ITL1 / ITL2 / ITL3

The ONS lookup also supplies the UK's own regional classification, the
International Territorial Levels. These are mapped as region nodes
`ukpp:ITLRegion` (`…/data/itl/{code}`) with `ukpp:itlCode`, `rdfs:label`
(English name) and `ukpp:itlLevel` (1–3): 10 ITL1 regions (e.g. `TLI`
"London", `TLD` "North West (England)", `TLL` "Wales"), 39 ITL2 and
153 ITL3 regions occur (measured, = SQL). Each local authority district
links to exactly one region per level via `ukpp:inITL1Region`,
`ukpp:inITL2Region` and `ukpp:inITL3Region` (318 LADs, each in exactly one
ITL3; the hierarchy is strict). A question about "London" or "the North
West" is thus answerable inside this endpoint:
`transaction → postcode district → LAD → ITL1` (London: 202,490
transactions, = `UKI` in the NUTS1 evidence below). Postcode districts reach
their ITL regions only via their best-fit LAD (`ukpp:ladShare`).

Note: 80 ITL3 regions carry the same name as a LAD (e.g. "Birmingham",
"Leeds"; one-LAD regions), and ITL2 "North Yorkshire" equals a LAD name too;
a lookup by `rdfs:label` alone returns both nodes, and the class tells them apart.

### The link is at NUTS1, not NUTS3

The prefix mirror `TL` ↔ `UK` (`TLG31` ↔ `UKG31`) is syntactically 1:1, but
the geography behind it is not: the ITL structure was redrawn after Brexit.
Measured against the GISCO NUTS 2021 list:

| Level | mirrored codes valid |
|---|---|
| ITL3 → NUTS3 | 122 / 182 (67.0 %) |
| ITL2 → NUTS2 | 31 / 46 (67.4 %) |
| ITL1 → NUTS1 | 12 / 12 (100 %) |

Codes such as `UKC31` or `UKH27` exist as IRIs, but carry no label in
the EU vocabulary. Therefore:

- `realign:nutsRegion` carries the NUTS1 level, the robust shared
  link with `dvf`.
- The NUTS3 counterpart is kept as `ukpp:nuts3BestEffort`
  (its own predicate, not `realign:`), so that a federated query does not
  join at a level that is only partially valid.

In addition, UK NUTS concepts are `owl:deprecated` because of Brexit
(`UKC1` carries `skos:prefLabel "UKC1 Tees Valley and Durham"` and
`owl:deprecated true`). The IRIs exist and carry labels, so the join works.

## Alignment evidence (measured)

`mapping/verify_federation.py` poses one query that uses only
terms of the shared module (no `dvf:`, no `ukpp:`) against both
endpoints:

| Jurisdiction | Transactions with NUTS link | NUTS regions |
|---|---|---|
| `FR` (dvf) | 2,582,444 | 111 (97× NUTS3 + 14× NUTS1) |
| `EW` (uk_price_paid) | 1,785,372 | 10 (NUTS1) |

The result mixes both countries into one ranking, e.g.
`FRK` 351,892 · `FR1` 341,982 · `UKJ` 281,167 · `FRJ` 295,005 ·
`UKD` 238,176 · `UKI` 202,490 …

The volumes cannot be summed (EUR vs. GBP, different VAT
treatment, different unit of reference). The evidence shows that both sources can be
queried together, not that the amounts are comparable.

## Snapshot and publisher updates

The loaded files are the 2026-08-08 snapshot. HM Land Registry re-issues
the yearly files every month (late registrations, corrections), so a later
download of the same year differs. The publisher files with Last-Modified
2026-10-28 compare as follows:

| File | Snapshot 2026-08-08 | Publisher (Last-Modified 2026-10-28) | Growth |
|---|---|---|---|
| `pp-2023.csv` | 150,265,739 B | 150,416,177 B | +0.10 % (≈ +860 transactions) |
| `pp-2024.csv` | 162,072,764 B | 162,559,048 B | +0.30 % (≈ +2,790 transactions) |

The transaction figures are estimates at the average 174.5 B per row, not
counts. Because registrations lag the transfer date, a year's count keeps
growing for months after the year ends; 2024 is the less complete of the
two loaded years.

## Notes

- Coverage: England and Wales, not Scotland (Registers of Scotland
  provides transaction data only for a fee) and not Northern Ireland.
- Price concept: "the amount stated on the transfer deed", without Stamp
  Duty, solicitor's and estate agent's costs.
- No personal data: "Price Paid Data is not personal information about
  individuals but property related information".
- No geometry, unlike `dvf`. This follows from the licence (without address
  fields there is no point), not from the modelling.

### Price concepts compared (short version)

| | UK — `price` | FR — `valeur_fonciere` |
|---|---|---|
| Definition | "amount stated on the transfer deed" | "prix net vendeur" |
| Agent/notary/solicitor | not included | not included |
| Property transfer tax | without Stamp Duty | — |
| Value-added tax | new build de facto incl. VAT, existing stock VAT-exempt | TVA expressly included |
| Unit of reference | exactly one property | possibly several objects per price |
| Currency | GBP | EUR (no conversion in the graph) |

What the two have in common is the deed price without ancillary transaction
costs; what differs is the VAT treatment and the unit of reference. The
detailed comparison including source quotations is in
[`../dvf/README.md`](../dvf/README.md#price-concepts-compared) and in
`realign:transactionPrice`.
