# Attribution — UK Price Paid Data (HM Land Registry)

## Source

- Dataset: Price Paid Data, HM Land Registry (England and Wales)
- Description: https://www.gov.uk/guidance/about-the-price-paid-data
- Downloads: https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads
- Files: `http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-{year}.csv`
- Years loaded: 2023 and 2024 (1,790,398 transactions)
- Snapshot date: 2026-08-08 (the publisher re-issues the yearly files monthly; the size difference to later publisher files is given in the README, section "Snapshot and publisher updates")

## Licence: OGL v3.0 — with a reservation for address data

### Required attribution (downloads page, verbatim)

> "Contains HM Land Registry data © Crown copyright and database right 2021.
> This data is licensed under the Open Government Licence v3.0."

The Open Government Licence v3.0
(https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)
permits:

> "You are free to: copy, publish, distribute and transmit the Information;
> adapt the Information; exploit the Information commercially and
> non-commercially"

### The address-data reservation (Royal Mail / Ordnance Survey)

The OGL expressly covers no third-party rights that the information
provider is not itself authorised to license ("third party rights the
Information Provider is not authorised to license"). That is exactly what
applies here: the address details originate from **Ordnance Survey AddressBase
Premium, which incorporates the PAF® database of Royal Mail**.

The downloads page frames the permission narrowly (verbatim, as of
2026-08-08):

> "Royal Mail and Ordnance Survey permit your use of Address Data in the Price
> Paid Data: for personal and/or non-commercial use; to display for the purpose
> of providing residential property price information services."

And for any use beyond that:

> "If you want to use the Address Data in any other way, you must contact Royal
> Mail. Email address.management@royalmail.com."

The downloads page lists eight columns as "Address Data":
Postcode, PAON, SAON, Street, Locality, Town/City, District, County.

### Consequence for this benchmark

A published research benchmark is a redistribution, not merely a display.
The permission "for personal and/or non-commercial use" supports our own use,
but the redistribution of the address fields to third parties is **not cleanly
covered** by it. They are therefore not loaded at all — see
the column table in the [README](README.md#licence-gate-which-columns-are-loaded).

| Column | Handling |
|---|---|
| PAON, SAON, Street, Locality | not loaded |
| Town/City, District, County | not loaded (fall under the same clause) |
| Postcode | outward code only (`PL6` instead of `PL6 6JX`) |

The regional reference is derived instead via the outward code from **OGL
sources without a PAF reservation** (ONS lookups, see below). Enforcement lies
in the loader (`mapping/load_uk_price_paid.py`, `DROP_IDX`) and thus cannot be
circumvented accidentally: the columns do not exist in the database, so the
R2RML mapping cannot expose them either.

### Why the postcode stays

Without a geo anchor, the NUTS join — the purpose of this dataset pair —
cannot be established. The outward code is the coarsest form that still
supports the join: on average it comprises around 1,180 postcodes and
identifies no address. The full postcode unit goes neither into the
database nor into the repository nor into the RDF graph.

## Data protection

The About page states:

> "Price Paid Data is not personal information about individuals but property
> related information"

Buyer and seller names are not included. After the address fields have been
dropped, an individual property is not individually identifiable in this
dataset.

## Derived auxiliary table: postcode district → LAD → ITL → NUTS

The postcode-district lookup (`uk_geo_lookup.csv`, built by
`data/build_uk_geo_lookup.py` and loaded into the table
`ukpp_postcode_district`) is our own work on the basis of two ONS products:

- National Statistics Postcode Lookup (NSPL), May 2026 — ONS Open Geography
  Portal, aggregated by the ONS query service to postcode-district level (the full NSPL
  with 2,726,477 postcodes is not downloaded and not
  redistributed).
- LAD (Dec. 2024) → LAU1 → ITL3 → ITL2 → ITL1 (Jan. 2025) lookup — ONS.

Licence of both products: OGL v3.0
(https://www.ons.gov.uk/methodology/geography/licences). The attributions
required there read verbatim:

> "Contains OS data © Crown copyright and database right [year]"
> "Contains Royal Mail data © Royal Mail copyright and database right [year]"
> "Source: Office for National Statistics licensed under the Open Government
> Licence v.3.0"

The ONS lookup itself contains Royal Mail data. Here too, therefore, only
the aggregated district level is held in the repository — no postcode
units.

Northern Ireland (BT postcodes) requires a separate LPS licence for
commercial use. That is moot here: Price Paid Data covers only England and
Wales, and BT postcodes do not occur in the dataset.

## NUTS reference

The ONS's ITL codes are a 1:1 mirror of the NUTS codes (`TL` prefix instead of
`UK`): `TLK41` ↔ `UKK41`. The derived NUTS3 codes are counter-checked against
the GISCO NUTS 2021 list (`validate_nuts()` in `data/build_uk_geo_lookup.py`).

UK NUTS concepts are marked `owl:deprecated` in the EU vocabulary
because of Brexit (`UKC1` → `skos:prefLabel "UKC1 Tees Valley and
Durham"`, `owl:deprecated true`). The IRIs exist and carry labels, so the join
works — the deprecation is known and documented.

## Ontology

`endpoints/uk_price_paid/uk_price_paid.ttl` and
`endpoints/uk_price_paid/re-alignment.ttl` are our own work (CC BY 4.0). Reused third-party vocabularies
(SKOS, W3C Core Location `locn:`, Dublin Core Terms, NUTS IRIs) are only
referenced, not shipped.
