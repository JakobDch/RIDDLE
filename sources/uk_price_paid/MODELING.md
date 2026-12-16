# Modelling — UK Price Paid (England and Wales)

## Starting point

The source is a headerless CSV with 16 columns in fixed order (according
to the About page). One row is one property transaction; there are no
repeating groups and no multiple relationships. The modelling questions lie in
the licence and in the A/B category.

## Licence constraints on the columns

Seven of the 16 columns are not loaded at all, and one is truncated,
because the address fields originate from OS AddressBase Premium (incl. Royal
Mail PAF®) and are expressly excluded from the OGL v3. The complete column
table with a justification per column is in the
[README](README.md#licence-which-columns-are-loaded), the wording of
the clause in [ATTRIBUTION.md](ATTRIBUTION.md).

The loader enforces this (`DROP_IDX` in
`mapping/load_uk_price_paid.py`), not a convention or the mapping. The columns do not
exist in the database, so no R2RML mapping and no SPARQL query can expose them.
`verify_sparql.py` checks both as regular checks (check "no address column in
the database" and "postcode only as outward code").

Town/City, District and County are coarser than an address, but the downloads page
lists them together with PAON/SAON/Street/Locality as "Address Data" under the same
clause. They are therefore dropped as well, and the regional reference is
derived instead from ONS sources that carry no PAF reservation.

The postcode stays in reduced form, because without a geographic key there is no NUTS
join with `dvf`. The outward code (`PL6` instead
of `PL6 6JX`) is the coarsest form that still supports the join: around 1,180
postcodes per district, no address resolution. Measured: max. 4 characters, no
space, 2,313 distinct values.

The missing geometry follows from this. `dvf` carries point
geometry per parcel, `uk_price_paid` none at all; this is due to the licence,
not to the modelling, and is noted as such in the ontology header.

## Contrast with `dvf`

The two ontologies do not import each other. They meet only in the shared
`re-alignment.ttl`. Four contrasts, all measured:

| | `dvf` (FR) | `uk_price_paid` (EW) |
|---|---|---|
| Counting unit | transaction, avg. 2.80 rows | one property, 1 row |
| Price repetition | yes (factor 7.47) | no |
| Category | legal form (Vente/VEFA/…) | circumstances (A/B) |
| Object attributes | parcel, area, rooms, geometry | type, tenure, new build |

Tenure (freehold 1,366,298 / leasehold 424,100) is an English legal
concept without a French counterpart and is therefore not
part of the alignment.

## The "does that count as a sale?" case

`ukpp:PPDCategory` is modelled as its own code list, because the delimitation
is itself ambiguous:

- A, standard sale: single residential property, full market value,
  arm's length, buyer a private individual. Since 1995. 1,470,629
  transactions.
- B: repossessions, buy-to-lets identifiable via the mortgage, transfers
  to non-private individuals, property type "Other".
  Only from October 2013; 319,769 transactions (17.9 %).

A question about "all sales in 2023" therefore has two legitimate readings,
and a time-series comparison across 2013 is distorted by category B.
The `skos:definition` of both concepts records the register's wording.

## Geographic link: postcode district to NUTS

`postcode_district → LAD → ITL1/2/3 → NUTS1/NUTS3` via two ONS products (NSPL May 2026,
LAD→ITL Jan. 2025, both OGL v3).

The full NSPL is never downloaded: 2,726,477 postcodes would raise licence
questions and are not needed; `build_uk_geo_lookup.py` has the
ArcGIS service group by `pcds × LAD` within the service and aggregates that to
the district level.

Postcode districts respect no administrative boundaries. For each district
the LAD with the most postcodes is chosen (best fit, the same logic ONS
itself uses), and the share is stored in the graph as `ukpp:ladShare`. Where
`share < 1` the regional assignment is imprecise, and the query can see that.

Paging: the ArcGIS service returns at most 1,000 rows and then sets
`exceededTransferLimit`; without paging only the first district of each batch
would be returned. The script pages with `resultOffset` until a page is not
full.

ITL→NUTS prefix: ITL codes mirror NUTS with `TL` instead of `UK`
(`TLG31` → `UKG31`); exactly the 2-character prefix is replaced.
`validate_nuts()` checks the derived codes against the GISCO NUTS 2021 list.

The check shows that the prefix mirror is syntactically 1:1, but the
geography behind it is not. The ITL structure was redrawn after Brexit, and only
122 of 182 ITL3 codes (67.0 %) hit an existing NUTS3 concept (ITL2:
67.4 %). At ITL1/NUTS1 it is 12 of 12 (100 %).

`realign:nutsRegion` therefore carries the NUTS1 level for the UK, the robust shared
link with `dvf`. The NUTS3 counterpart is kept as `ukpp:nuts3BestEffort`, under its own
predicate, so that a federated query does not join at a level that is only
partially valid. At NUTS3, `realign:nutsRegion` would point to a concept
without a valid NUTS 2021 counterpart for a third of the regions.

`realign:nutsRegion` also sits on `ukpp:PostcodeDistrict`. The shared
`re-alignment.ttl` therefore declares no `rdfs:domain` for it: a domain
`realign:PropertyTransaction` would make Ontop type the 2,298 postcode
districts as transactions. `realign:PropertyTransaction` counts 1,790,398
instances (= `ukpp:Transaction`).

### ITL regions as nodes

The lookup table also carries the ONS names and codes of all three ITL levels
(`itl1_code/itl1_name`, `itl2_code/itl2_name`, `itl3_code/itl3_name`). Without
them, "London" or "the North West" could only be reached via the 318 LAD
names or via the deprecated UK NUTS labels in another endpoint. They are
mapped as region nodes
`ukpp:ITLRegion` (`…/data/itl/{code}`, `ukpp:itlCode`, `rdfs:label`,
`ukpp:itlLevel` 1–3) rather than as name literals on the LAD:

- a region is one thing with a code and a name, not a string repeated on
  every LAD;
- the hierarchy is strict (measured: each of the 318 LADs lies in exactly one
  ITL3, each ITL3 in one ITL2, each ITL2 in one ITL1; codes and names 1:1), so
  each LAD gets exactly one value per link predicate
  (`ukpp:inITL1Region` / `inITL2Region` / `inITL3Region`): three single-valued
  predicates instead of one multi-valued "in region" predicate;
- all region nodes come from one TriplesMap over `UNION ALL` of the three
  levels (ITL codes cannot collide across levels: `TLI`, `TLI3`, `TLI31`).

Counts = SQL: 10 / 39 / 153 regions, 318 links per level; untyped
`COUNT(*)` of `rdfs:label` (from three maps on disjoint subjects:
district, LAD, region) = 2,298 + 318 + 202 = 2,818.

The ITL level is the UK's own classification and is not part of
`realign:`; the cross-country link stays NUTS1 (`realign:nutsRegion`).
80 ITL3 regions (and ITL2 "North Yorkshire") share their name with a LAD, so
a lookup by label alone returns two nodes; the class distinguishes them.

4,975 transactions without a postcode receive no regional reference; the
verification reports them as a difference.

15 postcode districts of the source data do not exist in the NSPL
(`W1Y`, `WD1`, `S30`, `RG3`, `BS17`, `CF2`, `L41`, `L42`, `NP2`, `TD9`,
`TD12`, `YO2`, `KY6`, `GU53`, `CF2`), retired codes from older transactions.
They remain in the graph as IRIs (transactions refer to them), but carry no
attributes and no regional reference: 2,298 of 2,313 districts are resolved,
1,785,372 of 1,790,398 transactions (99.7 %) have a NUTS1 link.

### Type count of postcode districts

`?d a ukpp:PostcodeDistrict` returns 2,313, not 2,298 — although the
lookup table has only 2,298 rows, because `ukpp:inPostcodeDistrict` carries an
`rdfs:range` of `ukpp:PostcodeDistrict`, so Ontop infers the type for every
referenced district IRI, including the 15 retired ones. This is correct OWL
behaviour (as in `nsta`/`eia860`): a type count via SPARQL measures the inferred set, not the
row count of the source table. The verification therefore checks both
quantities separately (`a ukpp:PostcodeDistrict` against the referenced codes,
`+ ukpp:outwardCode` against the lookup table).

UK NUTS concepts are `owl:deprecated` in the EU vocabulary because of
Brexit (`UKC1` carries `skos:prefLabel "UKC1 Tees Valley and
Durham"` and `owl:deprecated true`). The IRIs exist and carry labels, so the
join works.

## R2RML: the same pitfalls as in `dvf`

`rr:datatype` everywhere · PG columns lowercase · no `rr:languageColumn` ·
NUTS IRIs only referenced, never typed · Y/N→boolean via two lean views
instead of one CASE column · indexes on all template and filter columns.

## Verification

`verify_sparql.py` runs 36 checks (37 with the raw-file sample). Covered: transaction counts per year,
price aggregates (sum/average) against SQL, the A/B split including a
completeness probe (17.9 % category B), tenure and new-build indicator,
code-list resolution (`F` → `Freehold`), the NUTS1 resolution including the
transactions without a region, NUTS3 as a best-effort counter-check, the
best-fit quality (54.4 % imprecise), two licence checks (no address column
in the DB, postcode only outward code), a spot check against the database and
one against the raw file (transaction `01eb45ef…`: GBP 1,281,150,
2023-06-16, `N7`, category A), and the ITL regions (counts per level, LAD links,
the untyped `rdfs:label` total, transactions in ITL1 "London").

`verify_federation.py` provides the alignment evidence: both jurisdictions answer
together via `realign:`, FR with 2,582,444 transactions in 111 regions,
EW with 1,785,372 in 10 NUTS1 regions.

## Modelling notes on ontology terms

The following notes document modelling rationale and data-quality caveats for individual terms. The ontology carries only neutral definitions, because these notes must not be visible to a system under evaluation. Subject IRIs are given in full.

- `https://w3id.org/benchmark/real-estate-alignment#PropertyTransaction` (`re-alignment.ttl`): A transfer of real property recorded by a public register.

Counting unit: the two sources do not count the same thing.
- dvf:Mutation is one notarial transaction and can bundle several parcels and premises (2.80 raw rows per mutation, measured 2023).
- ukpp:Transaction is one property.
A question like 'how many sales?' therefore has a different natural answer per jurisdiction. This follows from the registers, not from the modelling, and is one of the ambiguity cases of this dataset pair.
- `https://w3id.org/benchmark/real-estate-alignment#transactionPrice` (`re-alignment.ttl`): The price recorded by the register, in the register's own currency (FR: EUR, UK: GBP; no conversion is done).

The price concepts are not identical:
- FR valeur_fonciere is a 'prix net vendeur': excludes real estate agency fees ('frais d'agence immobiliere') and notary costs ('frais de notaire'); furniture/movables are not included; VAT (TVA) is included (DVF FAQ, app.dvf.etalab.gouv.fr/faq.html).
- UK price is 'the amount stated on the transfer deed': excludes Stamp Duty, legal and agency costs.
What both share is the deed price excluding transaction-side costs. What differs is VAT treatment (FR explicitly includes TVA; UK new-build de facto includes VAT, existing stock is VAT-exempt) and the unit of reference (FR possibly several objects per price, UK exactly one).
Aggregating price across both sources is therefore only meaningful with an explicit caveat.
- `https://w3id.org/benchmark/real-estate-alignment#involvesProperty` (`re-alignment.ttl`): Cardinality is unbounded: in FR a mutation references n parcels/premises, in UK exactly one property.
- `https://w3id.org/benchmark/real-estate-alignment#nutsRegion` (`re-alignment.ttl`): Points at a NUTS concept IRI of the EU Vocabularies (http://data.europa.eu/nuts/code/...), the same IRIs used by the eu_vocabularies and eurostat endpoints. No rdfs:range: the target vocabulary brings its own instances, and declaring a range here would only invent a type assertion.

Origin per source:
- FR: code_departement -> NUTS3 (1:1, FR-NUTS3 == departement), a static 101-row table from GISCO NUTS 2021. Checked against GISCO: 101/101 NUTS3 and 14/14 NUTS1 valid. Both levels carry this property.
- UK: postcode_district -> LAD -> ITL1 -> NUTS1 via the ONS lookups; best-fit, because postcode districts do not respect administrative boundaries (ukpp:ladShare makes the imprecision measurable).

The common level is NUTS1, not NUTS3.
The British ITL structure was redrawn after Brexit. Measured against GISCO NUTS 2021, only 122 of 182 ITL3 codes (67.0%) map onto an existing NUTS3 concept, whereas at ITL1/NUTS1 it is 12 of 12 (100%). A cross-country question therefore joins on NUTS1. The finer UK level sits under its own predicate (ukpp:nuts3BestEffort) so that it does not end up in a federated join.

UK NUTS codes are additionally marked owl:deprecated in the EU vocabulary (Brexit); the IRIs exist and carry labels, so the join works.
- `https://w3id.org/benchmark/real-estate-alignment#registerJurisdiction` (`re-alignment.ttl`): 'FR' or 'EW' (England and Wales). Makes the origin of a federated answer recognisable without IRI-prefix analysis and is a reminder that coverage and price concept differ by jurisdiction (FR excludes Bas-Rhin/Haut-Rhin/Moselle/Mayotte; UK excludes Scotland and Northern Ireland).
- `https://w3id.org/benchmark/uk-price-paid#Transaction` (`uk_price_paid.ttl`): A single property sale lodged with HM Land Registry, identified by the register's transaction GUID.

One row is one property. Unlike dvf:Mutation, a UK transaction never bundles several objects; the price appears exactly once. Coverage: England and Wales, not Scotland (Registers of Scotland) and not Northern Ireland.
- `https://w3id.org/benchmark/uk-price-paid#Property` (`uk_price_paid.ttl`): The property that was sold. This class has few attributes: street, house number, flat designation, town, district and county carry Royal Mail/OS third-party rights and are not redistributed. What remains is the type (house/flat/...), the tenure (freehold/leasehold), the new-build flag and the postcode district. A property is therefore not individually identifiable, by design.
- `https://w3id.org/benchmark/uk-price-paid#PostcodeDistrict` (`uk_price_paid.ttl`): The outward part of a UK postcode, e.g. 'PL6'. The coarsest geo unit that still carries the regional join (on average around 1,180 postcodes per district). The full postcode unit is not stored.

Postcode districts do not respect administrative boundaries. The mapping to LAD/ITL/NUTS is a best fit; ukpp:ladShare gives the share of the district's postcodes that lie within the chosen LAD. Where share < 1, the regional assignment is imprecise, and this is queryable.
- `https://w3id.org/benchmark/uk-price-paid#PropertyType` (`uk_price_paid.ttl`): D=Detached, S=Semi-detached, T=Terraced, F=Flat/maisonette, O=Other. 'Other' first appears from October 2013 and almost always falls into category B.
- `https://w3id.org/benchmark/uk-price-paid#PPDCategory` (`uk_price_paid.ttl`): The 'does this count as a sale?' case.

A = Standard Price Paid entry: single residential property, at full market value, in an arm's-length transaction, sold to a private individual. Since 1995.
B = Additional Price Paid entry: repossessions (power of sale), buy-to-lets identifiable via mortgage, transfers to non-private individuals, and properties of type 'Other'. Recorded only from October 2013.

A question about 'all sales' therefore has two legitimate readings (A only, or A and B), and a time series comparison spanning 2013 is distorted by B. Both follow from the register.
- `https://w3id.org/benchmark/uk-price-paid#pricePaid` (`uk_price_paid.ttl`): 'The amount stated on the transfer deed' - purchase price per the transfer deed, given in GBP as an integer, excluding stamp duty, legal and agency costs.

Not directly comparable to dvf:landValue: different currency area, different VAT treatment (UK new-build de facto includes VAT, existing stock is VAT-exempt; FR explicitly includes TVA) and different unit of reference (here exactly one property, in FR possibly several). No currency conversion takes place.
- `https://w3id.org/benchmark/uk-price-paid#dateOfTransfer` (`uk_price_paid.ttl`): Date of transfer per the deed, not of registration.
- `https://w3id.org/benchmark/uk-price-paid#isNewBuild` (`uk_price_paid.ttl`): Source: Old/New (Y/N). Y = new build/first occupation, N = existing stock. Relevant to the price comparison because UK new builds de facto include VAT, existing stock does not.
- `https://w3id.org/benchmark/uk-price-paid#recordStatus` (`uk_price_paid.ttl`): A=Addition, C=Change, D=Delete (relevant only in monthly files).
- `https://w3id.org/benchmark/uk-price-paid#outwardCode` (`uk_price_paid.ttl`): Only the outward code (e.g. 'PL6'). The full postcode is Royal Mail/OS licensed and is not stored.
- `https://w3id.org/benchmark/uk-price-paid#itl3Code` (`uk_price_paid.ttl`): UK-internal successor to the NUTS3 codes (TLK41 instead of UKK41). The prefix mapping TL->UK is syntactically 1:1, but the underlying geography was redrawn after Brexit - see ukpp:nuts3BestEffort.
- `https://w3id.org/benchmark/uk-price-paid#nuts3BestEffort` (`uk_price_paid.ttl`): The NUTS3 IRI mirrored from the ITL3 code.

Not realign:nutsRegion: measured against the GISCO list NUTS 2021, only 122 of 182 ITL3 codes (67.0%) map onto an existing NUTS3 concept; the rest (e.g. UKC31, UKH27) are leftovers of a territorial division that does not exist in NUTS 2021 in that form. The ITL geography was redrawn after Brexit.

At ITL1/NUTS1, by contrast, it is 12 of 12 (100%), so only the NUTS1 level carries realign:nutsRegion and is the reliable common link with dvf. This property keeps the finer level available without a federated query joining on a level that is only partially valid.

No rdfs:range: the target vocabulary brings its own instances.
- `https://w3id.org/benchmark/uk-price-paid#ladShare` (`uk_price_paid.ttl`): Quality measure of the best-fit mapping: 1.0 = the district lies entirely within one LAD; < 1.0 = it spreads across several, and the regional assignment is correspondingly imprecise.
