# Download of the full data set

Golden Copy API (no authentication): https://goldencopy.gleif.org/api/v2/golden-copies/publishes

## Loaded publish (2026-11-04)

The benchmark endpoint holds the full LEI Level 1 golden copy of this publish:

| | |
|---|---|
| Publish | 2026-11-04 08:00 UTC, LEI-CDF 3.1, CSV flavour |
| URL | https://goldencopy.gleif.org/storage/golden-copy-files/2026/11/04/1296875/20261104-0800-gleif-goldencopy-lei2-golden-copy.csv.zip |
| Zip | 507,772,408 bytes, sha256 `c15fabe744fd40f080d8a945d173a1261372080314a1c1aef0bce860195cc968` |
| CSV | `20261104-0800-gleif-goldencopy-lei2-golden-copy.csv`, 5,065,392,966 bytes, 338 columns |
| Records | 3,484,093 (API `record_count` = data rows of the file) |

XML (899 MB zip, the lossless reference) and JSON (936 MB zip) are published alongside.
Golden-copy URLs rotate (several publishes per day); GLEIF keeps older publishes under
their dated URL (the 2026-07-27 file below was still downloadable on 2026-11-04).

```bash
mkdir gleif_l1_golden_copy_20261104 && cd gleif_l1_golden_copy_20261104
curl -f -O https://goldencopy.gleif.org/storage/golden-copy-files/2026/11/04/1296875/20261104-0800-gleif-goldencopy-lei2-golden-copy.csv.zip
sha256sum 20261104-0800-gleif-goldencopy-lei2-golden-copy.csv.zip
python ../mapping/load_gleif_l1.py --zip 20261104-0800-gleif-goldencopy-lei2-golden-copy.csv.zip
```

## Test sample

`lei2-last-day.csv.zip` (not included in this repository) is the last-day delta of the 2026-07-27 08:00 UTC publish
(4,064 records changed on that day; same 338 columns). It is used for mapping tests only;
the loader takes it when `--zip` is omitted. The full golden copy of that publish
(https://goldencopy.gleif.org/storage/golden-copy-files/2026/07/27/1256375/20260727-0800-gleif-goldencopy-lei2-golden-copy.csv.zip,
473 MB zip) had 3,384,719 records.
