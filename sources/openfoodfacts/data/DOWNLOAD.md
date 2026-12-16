# Obtaining the raw data

The full dump is not stored in the repo (12.5 GB gz / ~90 GB extracted).
The procedure is the same as for `../../mastr/` and `../../gleif_l1/`.

## 1. Download the full dump

```bash
curl -L -o off.jsonl.gz \
  https://static.openfoodfacts.org/data/openfoodfacts-products.jsonl.gz
```

The revision used for the build:
`Content-Length: 12551401084`, `Last-Modified: Wed, 29 Jul 2026 06:15:43 GMT`.

The dump is regenerated daily; for exact reproduction compare the size and
date above. Deviations are normal (the database grows);
the verification figures in `../MODELING.md` hold for the revision named.

## 2. Filter down to the DPP subset

```bash
python ../mapping/filter_off.py     # expects off.jsonl.gz in the working directory
```

Inclusion criterion: barcode present and (Agribalyse match or
structured packaging information). The full dump contains millions of nearly
empty records; without this criterion the result would be a product directory, not a
product passport.

Result: `off_subset.jsonl` (495,002 lines for the 2026-07-29 revision; 18
barcodes occur twice and are collapsed by the loader, first occurrence kept,
so 494,984 products are loaded).

## 3. Load

```bash
python ../mapping/load_off.py
```

Expects a Postgres database `openfoodfacts` (see `../../../endpoints/openfoodfacts/off.properties`).

## 4. Nutrition facts and Eco-Score adjustments

Taken from the dump revision of 2026-11-04, only for the barcodes already loaded:

```bash
curl -L -o off_20261104.jsonl.gz   "https://openfoodfacts-ds.s3.eu-west-3.amazonaws.com/openfoodfacts-products.jsonl.gz?versionId=6strlld_YWpuHyO1OqjJPZ9McS5blJFP"
psql ... -Atc "SELECT code FROM off_product" > codes.txt
python -I ../mapping/extract_nutrition.py off_20261104.jsonl.gz codes.txt extract.jsonl stats.json
python ../mapping/load_nutrition.py extract.jsonl
```

Revision used: `Last-Modified: Wed, 04 Nov 2026 05:29:09 GMT`,
`Content-Length: 13372910521`, sha256
`3e60ffdf799da20f6b102f24d148b97d19e500991fb270df575faf7a7879b0e6`
(S3 version id above). The extractor streams the gzip; the unpacked dump is
never written to disk. Result: 494,763 of the 494,984 barcodes found.

## Licence

ODbL 1.0, share-alike. Before redistributing derived data,
read `../ATTRIBUTION.md`.
