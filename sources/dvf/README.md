# DVF — Demandes de valeurs foncières (France)

Real-estate transactions from the French register of the DGFiP: 7,317,357 raw
rows → 2,590,826 mutations for the years 2023 and 2024, with price, cadastral
parcel, object type and point geometry.

2023 and 2024 are the two most recent complete calendar years at the snapshot
date (2026-08-08). The other three years of the publisher's window (2021,
2022, 2025) are recorded with checksums but not loaded (see the rolling window
under Notes).

The dataset is the modelling contrast to [`uk_price_paid`](../uk_price_paid/):
the same subject matter (parcel/object → transaction → price) in two
jurisdictions with independent schemata, following the pattern of
[`npd`](../npd/)/[`nsta`](../nsta/)/[`bsee`](../bsee/) for the real-estate
market.

## Files

| Artefact | Content |
|---|---|
| `data/` | `fetch_dvf.py`, `checksums.txt`, `DOWNLOAD.md`; the data themselves (194 MB gz) are fetched from the primary source, not shipped |
| `../../endpoints/dvf/` | `dvf.ttl` (9 classes / 41 properties of our own), `re-alignment.ttl` (shared with `uk_price_paid`), `dvf.r2rml.ttl` (21 TriplesMaps) |
| `mapping/` | `schema.sql`, `built_units.sql`, `load_dvf.py`, `verify_sparql.py` (42 checks), `verify_federation.py` |

Endpoint: Ontop 5.4.0; the verification scripts expect it at
`http://127.0.0.1:18141/sparql` (override with `DVF_ENDPOINT`). Database: `dvf`.

## One mutation = n rows with a repeated price

The source delivers one mutation as n rows (dispositions × parcels × local
units) and repeats `valeur_fonciere` on every row. This is kept as delivered.

Measured for the year 2023:

| Quantity | Value |
|---|---|
| Raw rows | 3,817,426 |
| distinct mutations | 1,361,455 |
| Rows per mutation | 2.80 |
| Mutations with more than one distinct price | 0 |
| `SUM(valeur_fonciere)` over rows | €2,359,728,802,233 |
| `SUM(valeur_fonciere)` over mutations | €316,081,704,649 |
| Ratio of the two sums | 7.47× |

For 2024 the ratio is 10.37 (€2,902,787,953,479 over rows against
€279,881,905,907 over mutations). The ratio is not constant across years: it
depends on how many objects the mutations of that year bundle together.

Both levels are present in the graph:

- `dvf:Mutation` carries the price once.
- `dvf:Disposition` carries it on every row.
- `dvf:priceIsRepeatedAcrossRows` marks the mutations concerned (1,648,275
  mutations affected, 942,551 single-row).

The same applies to areas: `surface_terrain` is summed at mutation level only
over distinct parcels.

## Geometry

3,825,864 distinct cadastral parcels, of which 3,764,606 (98.4 %) have point
geometry as `geo:asWKT`. Modelled after GeoSPARQL: `geo:hasGeometry` points to
a separate `geo:Geometry` instance, and only that instance carries the WKT.
`uk_price_paid` has no geometry, for licence reasons (without address fields
there is no point).

## Price concepts compared

"Price" does not mean the same thing in the two registers:

| | FR — `valeur_fonciere` | UK — `price` |
|---|---|---|
| Definition | "prix net vendeur" | "the amount stated on the transfer deed" |
| Broker/agency fees | not included | not included |
| Notary/solicitor costs | not included | not included |
| Property transfer tax | — | without Stamp Duty |
| Value-added tax | TVA expressly included | new build de facto incl. VAT, existing stock VAT-exempt |
| Movable property | expressly excluded | not regulated |
| Unit of reference | possibly several objects per price | exactly one property |
| Currency | EUR | GBP (no conversion in the graph) |

Verbatim from the DVF FAQ:

> « Il s'agit d'un prix "net vendeur", c'est-à-dire ne comprenant ni frais
> d'agence immobilière, ni frais de notaire. » — « La TVA est incluse. »

Both are deed prices without ancillary transaction costs; they differ in the
VAT treatment and the unit of reference. A price aggregation across both
sources therefore needs an explicit caveat, which `realign:transactionPrice`
documents.

The categories are not congruent either: FR `nature_mutation` (Vente, VEFA,
Echange, Adjudication, Expropriation, Vente terrain à bâtir) describes the
legal form of the transaction, UK A/B the circumstances of the sale. No
mapping between the two is defined.

## Alignment: querying both sources together

`re-alignment.ttl` (identical in `../../endpoints/uk_price_paid/`) is a thin
shared layer: 3 classes, 6 properties, no assumption about the counting
practice of the sources. [`mapping/verify_federation.py`](mapping/verify_federation.py)
shows that both registers can be queried together through it.

In `dvf` the alignment terms sit on the mutation only: `realign:transactionPrice`,
`transactionDate`, `hasCategory`, `involvesProperty` (mutation → parcel) and
`registerJurisdiction` are asserted on `dvf:Mutation`, and the row-level
properties (`dvf:landValue`, `dvf:mutationDate`, `dvf:hasNature`,
`dvf:concernsParcel`) are not subproperties of them. A query in alignment
terms therefore counts transactions, not raw rows:
`realign:PropertyTransaction` = 2,590,826 mutations (dispositions and
départements are not typed as transactions).

The geographic anchor is the NUTS IRIs of
[`eu_vocabularies`](../eu_vocabularies/), the same IRIs that
[`eurostat`](../eurostat/) uses:

- FR: `code_departement` → NUTS3 (1:1, FR-NUTS3 == département), static
  101-row table from GISCO NUTS 2021. 101/101 resolved, including Corsica
  (2A→FRM01) and the DOM (971→FRY10 … 974→FRY40). Checked against GISCO:
  101/101 NUTS3 and 14/14 NUTS1 valid.
- UK: `postcode_district` → LAD → ITL3 → NUTS via the ONS lookups.

The cross-country join runs at NUTS1. The British ITL structure was recut
after Brexit: only 67 % of the ITL3 codes map onto a valid NUTS3 concept, at
NUTS1 it is 100 %. `dvf` therefore carries both levels under
`realign:nutsRegion` (FR is 100 % valid at both), `uk_price_paid` only NUTS1;
its NUTS3 counterpart is held under the separate predicate
`ukpp:nuts3BestEffort`. For questions within France NUTS3 remains fully
usable.

## Joint query (measured)

`mapping/verify_federation.py` sends one query that uses only terms of the
shared module (no `dvf:`, no `ukpp:`) to both endpoints:

| Jurisdiction | Transactions with NUTS anchor | NUTS regions |
|---|---|---|
| `FR` (dvf) | 2,582,444 | 111 (97× NUTS3 + 14× NUTS1) |
| `EW` (uk_price_paid) | 1,785,372 | 10 (NUTS1) |

The result puts both countries into one ranking, e.g. `FRK` 351,892 · `FR1`
341,982 · `UKJ` 281,167 · `FRJ` 295,005 · `UKD` 238,176 · `UKI` 202,490 …

The price volumes cannot be summed (EUR vs. GBP, different VAT treatment,
different unit of reference). The query shows that both sources can be queried
together, not that the amounts are comparable.

## Notes

- Rolling window: DVF keeps only 5 years online (update in April/October).
  Snapshot date 2026-08-08, checksums in `data/checksums.txt`. The three other
  years of the window (2021, 2022, 2025; retrieved 2026-11-04, 343 MB gz,
  13,065,558 rows) are not loaded; their sizes and SHA-256 are in
  `data/checksums.txt`, which keeps the choice of two years reproducible after
  2021/2022 leave the publisher's window.
- Coverage gap in the source: the DGFiP does not hold the mutations of
  Bas-Rhin (67), Haut-Rhin (68), Moselle (57) (Livre Foncier / droit local)
  and Mayotte (976). The data therefore contain 97 instead of 101
  départements; the anti-join against `dvf_departement` returns exactly these
  four codes, as stated in the FAQ.
- No buyer or seller names. The DVF FAQ prohibits re-uses that enable
  re-identification; this does not apply to the benchmark, see
  [ATTRIBUTION.md](ATTRIBUTION.md).
- Licence: Licence Ouverte / Open Licence 2.0 (Etalab), redistribution
  expressly permitted.
