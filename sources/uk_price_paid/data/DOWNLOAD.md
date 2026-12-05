# Download — UK Price Paid Data

The raw files are not part of the repository. They contain the address
columns (PAON, SAON, Street, Locality, Town/City, District, County), which
carry Royal Mail / Ordnance Survey third-party rights and may not be
redistributed; see [ATTRIBUTION.md](../ATTRIBUTION.md).

The repository holds only:

- `fetch_uk_price_paid.py`: fetches the years (option `--strip` writes an
  address-free variant directly)
- `build_uk_geo_lookup.py`: builds the postcode district → NUTS lookup

Its output `uk_geo_lookup.csv` (district level, no postcode units) is loaded
into the table `ukpp_postcode_district`.

## Files used

| File | Size | Rows |
|---|---|---|
| `pp-2023.csv` | 150,265,739 B | 860,931 |
| `pp-2024.csv` | 162,072,764 B | 929,467 |

Snapshot date: 2026-08-08. Together 1,790,398 transactions.

Unlike DVF, Price Paid is not a rolling window: the annual files remain
available (1995–today). They are, however, updated monthly (late
notifications, corrections, deletions), so that a later retrieval of the same
year may differ slightly.

Publisher files with Last-Modified 2026-10-28 (sizes from HTTP HEAD):
`pp-2023.csv` 150,416,177 B (+0.10 %), `pp-2024.csv` 162,559,048 B
(+0.30 %), roughly +860 and +2,790 transactions at 174.5 B per row
(estimate, not a count). Registration lag makes 2024 the less complete year.
The loaded data are the 2026-08-08 snapshot above.

## Retrieval

```bash
python3 fetch_uk_price_paid.py --years 2023 2024 --out ~/ukpp --strip
```

Directly:

```
http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2023.csv
http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2024.csv
```

The files have no header. Column order according to the About page:
Transaction ID, Price, Date of Transfer, Postcode, Property Type, Old/New,
Duration, PAON, SAON, Street, Locality, Town/City, District, County,
PPD Category Type, Record Status.

## Building the geo bridge

```bash
# GISCO NUTS 2021 reference for the counter-check
curl -sSL -o nuts2021.csv \
  https://gisco-services.ec.europa.eu/distribution/v2/nuts/csv/NUTS_AT_2021.csv

python3 build_uk_geo_lookup.py ~/ukpp/pp-2023.csv ~/ukpp/pp-2024.csv \
        --nuts nuts2021.csv --out uk_geo_lookup.csv
```

The script has the ONS query service aggregate the data: the full NSPL
(2,726,477 postcodes) is never downloaded, only the distribution per
postcode district. Runtime approx. 30 minutes (2,313 districts, paged in
batches of 25).

## Loading

```bash
python3 ../mapping/load_uk_price_paid.py ~/ukpp/pp-2023.csv ~/ukpp/pp-2024.csv
```

The loader removes the address columns and truncates the postcode to the
outward code before anything is written to the database.

Expected result: 1,790,398 rows in `ukpp_transaction`, 2,313 in
`ukpp_postcode_district`.
