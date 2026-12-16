# Modelling — DVF (FR)

## Source

The source (`full.csv.gz` per year) is a flat CSV with 40 columns and no
normalisation. One row is a combination of disposition × parcel × local unit;
the transaction itself (`id_mutation`) spans several rows, and `valeur_fonciere`
is repeated on every one of them.

## Two levels: mutation and row

| | `dvf_mutation` / `dvf:Mutation` | `dvf_disposition` / `dvf:Disposition` |
|---|---|---|
| Rows | 2,590,826 | 7,317,357 |
| Price | once | repeated |
| Role | aggregation level for prices | one row of the source |

The repetition is kept because it is the property for which the dataset is in
the benchmark. "What was the transaction volume in 2023?" has two
syntactically obvious translations that differ by a factor of 7.47:

```
2023:  SUM over rows           2,359,728,802,233 EUR
       SUM over mutations        316,081,704,649 EUR   -> factor  7.47
2024:  SUM over rows           2,902,787,953,479 EUR
       SUM over mutations        279,881,905,907 EUR   -> factor 10.37
```

The factor is not constant (7.47 vs. 10.37) and cannot be divided out
afterwards: it depends on how many objects the mutations of the respective
year bundle together.

Both levels are present in the graph, and `dvf:priceIsRepeatedAcrossRows`
makes the repetition queryable.

There are 0 mutations with more than one distinct price (checked across all
7.3 million rows). The price is constant per mutation, so `MIN(valeur_fonciere)`
is the price and not an arbitrary selection; check 10 in `verify_sparql.py`
records this.

Areas behave the same way: `surface_terrain` is summed at mutation level only
over distinct parcels (subquery with `DISTINCT`), otherwise the row repetition
is summed along with it.

## Ontology

There is no free OWL ontology for real-estate transactions. INSPIRE `cp`
(Cadastral Parcels) would be closest in subject matter, but it is marked as a
"draft", was never finalised and carries no discernible licence file; it is
therefore only cited as a conceptual template in a comment, not imported.

Established vocabularies are reused where they exist:

| Purpose | Vocabulary | Use |
|---|---|---|
| Geometry | GeoSPARQL 1.1 | `geo:Feature`, `geo:hasGeometry`, `geo:asWKT` |
| Address/geometry | W3C Core Location `locn:` | `locn:postCode`, `locn:geometry` |
| Date | `dct:` | `realign:transactionDate ⊑ dct:date` |
| Code lists | SKOS | `nature_mutation`, `type_local` |
| Region | NUTS IRIs | `http://data.europa.eu/nuts/code/…` |

Own terms: 9 classes and 41 properties, only where the source carries
something that no standard vocabulary covers (the mutation/disposition split,
cadastral keys, the count metrics).

`geo:asWKT` does not hang directly off the feature: `geo:hasGeometry` points to
a separate `geo:Geometry` instance, and only that instance carries the WKT, as
GeoSPARQL requires. The WKT is built in SQL via `CONCAT` so that `geo:asWKT`
remains a plain column mapping; `geo:wktLiteral` as `rr:datatype` is
mandatory.

## R2RML design rules

1. `rr:datatype` is set everywhere; otherwise Ontop raises
   `UnknownDatatypeException`.
2. PostgreSQL columns are lowercase and referenced that way throughout.
3. No `rr:languageColumn` (that is RML). For the bilingual SKOS labels there is
   one TriplesMap per language with a constant `rr:language "fr"` / `"en"`;
   no predicate repeats within a map.
4. Foreign IRIs are not typed: the NUTS IRIs are only referenced, never given
   an `rr:class`. The target vocabulary (`eu_vocabularies`) brings its own
   `skos:Concept` assertions.
5. `priceIsRepeatedAcrossRows` comes from two views (`n_lignes > 1` / `= 1`)
   instead of a CASE column, because a CASE alias and `CROSS JOIN LATERAL` do
   not work together within the same logical table in Ontop.
6. Indexes on all template components and filter columns, because aggregates
   over template IRIs are otherwise expensive.

## Alignment terms only on the mutation

`realign:transactionPrice`, `realign:transactionDate`, `realign:hasCategory`
and `realign:registerJurisdiction` are asserted explicitly in the
`MutationMap`; `realign:involvesProperty` links the mutation to its distinct
parcels (`MutationParcelMap`, 4,642,740 pairs). The dvf properties that also
hang off the raw row (`dvf:landValue`, `dvf:mutationDate`, `dvf:hasNature`,
`dvf:concernsParcel`, `dvf:concernsBuiltUnit`) are not declared as
subproperties of the alignment terms. Those terms have
`rdfs:domain realign:PropertyTransaction`; with subproperty links, Ontop would
infer every `dvf:Disposition` to be a transaction carrying a
`realign:transactionPrice` (9,827,135 instead of 2,582,444 triples), so the
alignment layer would count rows. Likewise `realign:nutsRegion` has no
`rdfs:domain` (it also sits on the département). Measured:
`realign:PropertyTransaction` = 2,590,826 = mutations; `transactionPrice`
2,582,444, `transactionDate` 2,590,826, both equal to SQL on `dvf_mutation`.

## Postal code and nature: mutation (MIN) and row

`dvf_mutation` takes `code_postal` and `nature_mutation` as the MIN over the
mutation's rows. That is lossless for the price (constant per mutation) but
not for these two columns, so both are mapped on `dvf:Disposition` as well
(`dvf:postalCode`, `locn:postCode`, `dvf:hasNature`, same code-list IRIs as on
the mutation). Measured:

- 13,279 of the 28,622 multi-commune mutations have rows with a further
  postal code (14,735 further values);
- 1,085 single-commune mutations have rows with a further postal code
  (1,102 values);
- 44 mutations have rows with two natures (e.g. Vente + VEFA, Echange +
  Vente).

The mutation keeps the MIN value; the full set of postal codes and natures of
a mutation is reached via `dvf:hasDisposition`. Communes are complete via the
parcels (`dvf:inCommune` on every `dvf:CadastralParcel`).

## NUTS anchor

FR-NUTS3 is the département (1:1), but there is no prefix rule between the
INSEE code (`01`, `2A`, `971`) and the NUTS code (`FRK21`, `FRM01`, `FRY10`):
the NUTS codes follow the regional structure, not the numbering. The join
therefore runs via the name and is stored as a static 101-row table.

GISCO writes "Côte-d'Or" with a typographic apostrophe (U+2019),
`geo.api.gouv.fr` with an ASCII apostrophe (U+0027). Normalising only `'`
would lose three départements (21, 22, 95). The normalisation treats both
characters alike; result 101/101.

NUTS3 and NUTS1 of a mutation come from one TriplesMap over a `UNION ALL`
(`MutationNutsMap`). With one map per level, Ontop 5.4's ungrouped `COUNT(*)`
over `realign:nutsRegion` returns one row per mutation (2,590,927) instead of
5,181,753 (2 × 2,590,826 + 101 départements).

## Verification

`verify_sparql.py` (`DVF_FULL=1`) runs 42 checks, all passing on the published
state: transaction counts per year, price aggregates against SQL (both
readings), mutation-vs-row ratio, the assumption "one price per mutation",
NUTS resolution (101 départements, 97 in the data), geometry well-formedness
(200 WKT checked, typed as `geo:wktLiteral`), code-list resolution (`Vente` →
`"Sale"@en`) and a spot check against the raw file (mutation `2023-1`:
€1,070,000, 3 dispositions).

`verify_federation.py` queries both endpoints with the alignment terms.

## Modelling notes on ontology terms

The ontology carries neutral `rdfs:comment` definitions only. The following notes document modelling rationale and data-quality caveats that must not be visible to a system under evaluation, so they are kept here. Subject IRIs are given in full.

- `https://w3id.org/benchmark/dvf#Disposition` (`dvf.ttl`): One row of the source file: a (disposition x parcel x local) combination. It carries dvf:landValue repeatedly; the same amount appears on all rows of the same mutation. Summing over dvf:Disposition/dvf:landValue overestimates the transaction volume by a factor of 7.47 (measured 2023). The class exists so that the row level is visible and queryable in the graph, not because it is an aggregation level for prices.
- `https://w3id.org/benchmark/dvf#NatureMutation` (`dvf.ttl`): Kind of transfer as recorded by DGFiP: Vente, Vente en l'etat futur d'achevement (VEFA), Vente terrain a batir, Echange, Adjudication, Expropriation. Not congruent with the UK category A/B; no mapping between the two code lists is defined.
- `https://w3id.org/benchmark/dvf#landValue` (`dvf.ttl`): The price in EUR as recorded by DGFiP. Definition (DVF FAQ, verbatim): "Il s'agit d'un prix 'net vendeur', c'est-a-dire ne comprenant ni frais d'agence immobiliere, ni frais de notaire." — "La TVA est incluse." Furnishings/movables are not included. The value appears once on dvf:Mutation but repeatedly on dvf:Disposition; only the mutation is a valid summation level.
- `https://w3id.org/benchmark/dvf#priceIsRepeatedAcrossRows` (`dvf.ttl`): true if the mutation consists of more than one raw row and its price is repeated there. A query about the transaction volume can use it to detect double counting.
- `https://w3id.org/benchmark/dvf#communeCount` (`dvf.ttl`): > 1 means that the mutation crosses a commune boundary; a mapping "mutation -> commune" is then not unique.
- `https://w3id.org/benchmark/dvf#vintage` (`dvf.ttl`): Vintage of the source file. DVF is a rolling 5-year window, so older vintages disappear from the download page. The vintage loaded here is recorded in DOWNLOAD.md with a snapshot date.
- `https://w3id.org/benchmark/dvf#landArea` (`dvf.ttl`): At the mutation level, summed only over distinct parcels; otherwise, as with the price, the row repetition is summed along with it.
- `https://w3id.org/benchmark/dvf#postalCode` (`dvf.ttl`): Unlike in uk_price_paid, the French postal code may be carried in full: the Licence Ouverte 2.0 has no address-data restriction, and DVF contains no personal names.
- `https://w3id.org/benchmark/real-estate-alignment#PropertyTransaction` (`re-alignment.ttl`): A transfer of real property recorded by a public register. The two sources do not count the same thing: dvf:Mutation is one notarial transaction and can bundle several parcels and locals (2.80 raw rows per mutation, measured 2023); ukpp:Transaction is one property. A question like "how many sales?" therefore has a different natural answer per jurisdiction. This is how the registers are kept, not a modelling error, and it is one of the ambiguities this pair of datasets contributes.
- `https://w3id.org/benchmark/real-estate-alignment#transactionPrice` (`re-alignment.ttl`): The price recorded by the register, in the register's own currency (FR: EUR, UK: GBP; no conversion is applied). The price concepts are not identical. FR valeur_fonciere is a "prix net vendeur": it excludes agency fees ("frais d'agence immobiliere") and notary costs ("frais de notaire"); furnishings are not included; VAT ("TVA") is included (DVF FAQ, app.dvf.etalab.gouv.fr/faq.html). UK price is "the amount stated on the transfer deed": it excludes Stamp Duty, legal and agency costs. Both are deed prices without incidental transaction costs; they differ in the VAT treatment (FR explicitly incl. TVA; UK new-build de facto incl. VAT, existing stock VAT-exempt) and the reference unit (FR possibly several properties per price, UK exactly one). A price aggregation across both sources therefore needs an explicit caveat.
- `https://w3id.org/benchmark/real-estate-alignment#involvesProperty` (`re-alignment.ttl`): Cardinality is unrestricted: in FR a mutation refers to n parcels/locals, in UK to exactly one property.
- `https://w3id.org/benchmark/real-estate-alignment#nutsRegion` (`re-alignment.ttl`): Points at a NUTS concept IRI of the EU Vocabularies (http://data.europa.eu/nuts/code/...), the same IRIs used by datasets/eu_vocabularies and datasets/eurostat. No rdfs:range: the target vocabulary brings its own instances, and a range declared here would add a type statement about them. Origin per source: FR: code_departement -> NUTS3 (1:1, FR-NUTS3 == departement), a static 101-row table from GISCO NUTS 2021, checked against GISCO (101/101 NUTS3 and 14/14 NUTS1 valid); both levels carry this property. UK: postcode_district -> LAD -> ITL1 -> NUTS1 via the ONS lookups; best fit, because postcode districts do not respect administrative boundaries (ukpp:ladShare makes the imprecision measurable). The common level is NUTS1, not NUTS3: the British ITL structure was re-cut after Brexit. Measured against GISCO NUTS 2021, only 122 of 182 ITL3 codes (67.0%) map onto an existing NUTS3 concept, while at ITL1/NUTS1 it is 12 of 12 (100%). A cross-country question therefore joins on NUTS1. The finer UK level is kept under a separate predicate (ukpp:nuts3BestEffort), so that it does not end up in a federated join by accident. UK NUTS codes are carried as owl:deprecated in the EU vocabulary (Brexit); the IRIs exist and carry labels, so the join works.
- `https://w3id.org/benchmark/real-estate-alignment#registerJurisdiction` (`re-alignment.ttl`): "FR" or "EW" (England and Wales). Makes the origin recognisable in a federated answer without IRI-prefix analysis; coverage and price concept differ per jurisdiction (FR without Bas-Rhin/Haut-Rhin/Moselle/Mayotte; UK without Scotland and Northern Ireland).

## Built units as instances

The source has no identifier for a built unit (house, flat, outbuilding,
premises) and repeats a unit on one row per land-use line of its parcel.
`dvf:localCount` of the mutation counts the units without that repetition
(`load_dvf.unit_stats`). So that a question about the units themselves ("how
many houses and flats with more than three rooms were sold in Bordeaux in
2023") need not count rows, which counts some dwellings twice,
`mapping/built_units.sql` states every unit once, with the rule of
`unit_stats`: per unit key (mutation, disposition number, parcel, type, built
area, rooms, volume, lots) the largest multiplicity across the land-use rows
(land-use code, special code, land area) counts.

- `dvf_built_unit` -> `dvf:BuiltUnit` (3,921,834; IRI `.../data/built-unit/{id_mutation}-{n}`)
  with `dvf:hasTypeLocal`, `dvf:roomCount`, `dvf:builtArea`, `dvf:builtUnitOf` (the
  mutation; inverse `dvf:hasBuiltUnit`) and `dvf:unitOnParcel`.
- `dvf_disposition_built_unit` -> `dvf:concernsBuiltUnit` on the 4,267,578 rows that
  carry a unit.
- Check: the units of a mutation equal its `n_locaux` in every mutation (0 differ).
- The units are not linked through `realign:involvesProperty`, which keeps meaning
  the parcels of a transaction.
- Bordeaux 2023, houses and flats with more than three rooms, every sale nature:
  1,449 rows, 1,439 units.

The two tables are derived; rerun `built_units.sql` after every reload of
`dvf_disposition`.
