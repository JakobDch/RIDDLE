# Downloading the raw data

The raw data (~4.8 GB) are not in the repository. BMF and index were
retrieved 2026-08-08, the twelve XML batches 2026-11-04 (all byte sizes equal the
IRS `Content-Length`; the 2024 files carry `Last-Modified` 2025-03-06).

## 1. Form 990 filings (MeF XML), the twelve XML batches of 2024

```bash
for b in 01A 02A 03A 04A 05A 06A 07A 08A 09A 10A 11A 12A; do
  curl -L -O https://apps.irs.gov/pub/epostcard/990/xml/2024/2024_TEOS_XML_$b.zip
done
```

The IRS publishes 2024 in twelve processing batches `2024_TEOS_XML_01A` …
`12A` (no `…B` batches). A batch is not the filings of one calendar month: its
returns cover tax periods ending 2019–2024. `index_2024.csv` names the batch of
each entry in `XML_BATCH_ID` (spelled `…04a`, `…05a`, `…06a` there; the zip
files are upper-case).

| Batch | Bytes | XML = index rows = loaded | 990 | 990-EZ | 990-PF | 990-T | tax period ends |
|---|---:|---:|---:|---:|---:|---:|---|
| 01A | 104,816,571 | 17,246 | 9,682 | 5,391 | 2,147 | 26 | 2020–2024 |
| 02A | 243,689,721 | 40,284 | 21,007 | 13,808 | 5,469 | 0 | 2021–2024 |
| 03A | 209,335,079 | 38,418 | 17,304 | 14,064 | 5,570 | 1,480 | 2021–2024 |
| 04A | 350,268,985 | 59,487 | 23,140 | 20,178 | 14,237 | 1,932 | 2021–2024 |
| 05A | 977,460,330 | 156,237 | 71,624 | 45,397 | 33,929 | 5,287 | 2021–2024 |
| 06A | 163,872,638 | 29,408 | 14,176 | 9,494 | 5,059 | 679 | 2021–2024 |
| 07A | 288,252,859 | 50,144 | 25,557 | 15,380 | 7,865 | 1,342 | 2019–2024 |
| 08A | 260,603,085 | 41,687 | 23,042 | 11,379 | 5,655 | 1,611 | 2021–2024 |
| 09A | 247,036,759 | 44,108 | 22,256 | 13,983 | 6,836 | 1,033 | 2021–2024 |
| 10A | 251,614,735 | 43,392 | 22,334 | 13,472 | 6,450 | 1,136 | 2021–2024 |
| 11A | 1,165,636,963 | 186,632 | 101,295 | 46,557 | 30,634 | 8,146 | 2021–2024 |
| 12A | 128,322,545 | 21,676 | 11,683 | 6,252 | 3,131 | 610 | 2021–2024 |
| total | 4,390,910,270 | 728,719 | 363,100 | 215,355 | 126,982 | 23,282 | |

No return was rejected (0 parse errors, 0 below schema version 2013v3.0, 0
without filer EIN); no filing outside the index, no index entry without filing.
Other years: `.../990/xml/{YEAR}/` (2019–2026), not loaded.

## 2. Annual index 2024 (filing catalogue)

```bash
curl -L -O https://apps.irs.gov/pub/epostcard/990/xml/2024/index_2024.csv
```

- 91,056,866 bytes (91 MB), 728,719 rows (identical when retrieved again on 2026-11-04)
- Columns: `RETURN_ID, FILING_TYPE, EIN, TAX_PERIOD, SUB_DATE, TAXPAYER_NAME,
  RETURN_TYPE, DLN, OBJECT_ID, XML_BATCH_ID`
- Breakdown for 2024: 990 = 363,100 | 990-EZ = 215,355 | 990-PF = 126,982 |
  990-T = 23,282

## 3. EO Business Master File (4 regional files)

```bash
for f in eo1 eo2 eo3 eo4; do curl -L -O https://www.irs.gov/pub/irs-soi/$f.csv; done
```

| File | Bytes | Rows | Region |
|---|---:|---:|---|
| `eo1.csv` | 49,109,162 | 280,922 | Northeast |
| `eo2.csv` | 127,228,719 | 728,286 | Midwest |
| `eo3.csv` | 166,908,113 | 969,318 | South/West |
| `eo4.csv` | 883,788 | 5,037 | International |
| total | 344 MB | 1,983,563 | |

- Overview page: https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf
- Header: `EIN,NAME,ICO,STREET,CITY,STATE,ZIP,GROUP,SUBSECTION,AFFILIATION,
  CLASSIFICATION,RULING,DEDUCTIBILITY,FOUNDATION,ACTIVITY,ORGANIZATION,STATUS,
  TAX_PERIOD,ASSET_CD,INCOME_CD,FILING_REQ_CD,PF_FILING_REQ_CD,ACCT_PD,
  ASSET_AMT,INCOME_AMT,REVENUE_AMT,NTEE_CD,SORT_NAME`

## Loading

```bash
# create the database
psql -d postgres -c "CREATE DATABASE irs990;"
# schema + BMF + index + all twelve XML batches (the loader runs schema.sql itself)
python3 ../mapping/load_irs990.py --data . --workers 4
# or incrementally, one batch at a time, deleting each zip after its commit
python3 ../mapping/load_irs990.py --data . --steps filings --batches 05A --delete-zip
```

The connection defaults to `127.0.0.1:55432`; `IRS990_PG_HOST` /
`IRS990_PG_PORT` override it. Each batch is committed once (all or nothing);
re-running a batch inserts nothing twice (`ON CONFLICT DO NOTHING`). Parsing
all twelve batches took ~25 minutes with 10 worker processes.

Aborted downloads are not detected automatically: after
loading, check the per-batch lines of the loader (XML files = index rows =
loaded) and the totals above. The loader also reports the EIN join (target:
695,012 of 728,719 filings).
