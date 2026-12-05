# Obtaining the USPTO raw data (PatentsView)

The raw ZIPs are not in the repository (1.02 GB for the three tables retrieved 2026-08-08, 2.26 GB for the two retrieved 2026-11-04). The
filtered CSVs (`*.csv.gz`, 18 MB together) are reproducible with this document
and the filter scripts in this folder.

## 1. Source

Product PVGPATDIS ("PatentsView Granted Patent Disambiguated Data") in the
USPTO Open Data Portal:

    https://data.uspto.gov/bulkdata  ->  search "PatentsView"
    ->  "PatentsView Granted Patent Disambiguated Data" (PVGPATDIS)

The download cannot be scripted: the product page is an
Angular SPA behind AWS WAF; the download links carry no real URL,
only `#` and a JavaScript handler. In addition, registration is
mandatory (since 2026-06-18, free USPTO.gov account).
The data are therefore obtained manually via the browser.

## 2. Required files

| File | ZIP | unpacked | Retrieved |
|---|---:|---:|---|
| `g_patent.tsv.zip` | 221 MB | 1.12 GB | 2026-08-08 |
| `g_assignee_disambiguated.tsv.zip` | 346 MB | — | 2026-08-08 |
| `g_cpc_current.tsv.zip` | 480 MB | 3.38 GB | 2026-08-08 |
| `g_us_patent_citation.tsv.zip` | 2.25 GB | 10.9 GB | 2026-11-04 (§4) |
| `g_location_disambiguated.tsv.zip` | 2.7 MB | 9.5 MB | 2026-11-04 (§5) |

In addition `PV_grant_data_dictionary.pdf` (right-hand sidebar "Documents and
Resources"), which documents the column meanings.

The SHA-256 sums of all ZIPs obtained are in `snapshot_info.txt`.

## 3. Filtering

Place the ZIPs in one directory (default `~/uspto/`, set with `USPTO_SRC`) and
filter them there:

```bash
python3 filter_cpc_slice.py        # USPTO_SRC=~/uspto, default
```

The script streams the ZIPs (nothing is stored unpacked) and writes
`patent.csv.gz`, `assignee.csv.gz`, `patent_cpc.csv.gz`,
`cpc_concept.csv.gz` + `snapshot_info.txt`. Runtime approx. 4 minutes,
memory requirement low (two streaming passes instead of full materialisation
of the 59.8 million CPC rows).

## 4. Citations and locations: download of 2026-11-04

No scripted route works (tested 2026-11-04: historical PatentsView S3
`https://s3.amazonaws.com/data.patentsview.org/download/<file>.tsv.zip` → 403;
`https://patentsview.org/download/…` → 301 to the ODP transition guide; ODP API
`https://api.uspto.gov/api/v1/datasets/products/files/PVGPATDIS/<file>` → 401
without an `X-API-KEY`; `data.uspto.gov` = SPA behind AWS WAF + login). The
two files are therefore downloaded manually (logged in at
<https://data.uspto.gov/bulkdata> → "PatentsView Granted Patent Disambiguated
Data", PVGPATDIS), retrieved 2026-11-04. Release date shown on the
product page: 2026-04-10, 6:03:25 PM Eastern.

| File | ZIP bytes | SHA-256 | member (unpacked, ZIP timestamp) |
|---|---:|---|---|
| `g_us_patent_citation.tsv.zip` | 2,253,788,290 | `2f47e929065ba42f6e28fd089e776c6bd8847162ef5e79afd2ae39af3222a2f5` | `g_us_patent_citation.tsv`, 10,864,139,124 B, 2026-02-12 05:24 |
| `g_location_disambiguated.tsv.zip` | 2,697,159 | `526023908343f28491ebe6ea9d0568dfae219418f9c128d8a0c4f49e0ce9d6d9` | `g_location_disambiguated.tsv`, 9,546,794 B, 2026-02-10 01:07 |

Both files are read only by streaming from the ZIP with `python -I` (nothing
unpacked to disk).

Release consistency with the three tables retrieved 2026-08-08. The release of
these three tables is inferred from the data:
(1) the last grant date in our `patent` extract is 2025-12-30 (a complete
grant year, the Q4-2025 data cut), (2) the data dictionary
`PV_grant_data_dictionary.pdf` fetched with them was generated 2026-03-12,
(3) the highest citing `patent_id` in the 2026-04-10 citation file is
12,514,138, against 12,512,785 as the highest slice patent (granted
2025-12-30), i.e. the citation file also ends with the 2025-12-30 issue,
(4) all 4,328 `location_id`s used by our `assignee` table resolve in the
2026-04-10 location file. The product page showed no newer release on
2026-11-04. The 2026-08-08 tables are therefore the same 2026-04-10
release (data through 2025-12-30).

### 4a. Citations: `data/filter_citations.py`

Keeps the rows whose citing patent is in the slice; the cited patent may
lie outside (citation target only). `record_name` (surname of the first-named
inventor of the cited patent, a natural person) is dropped. Result
`data/patent_citation.csv.gz`: see `snapshot_info.txt`. Loaded by
`mapping/load_uspto.py` (for an existing database: `--add-citations`).

```bash
python -I data/filter_citations.py <dir>/g_us_patent_citation.tsv.zip   # ~8 min
```

## 5. Assignee locations: `data/filter_locations.py`

`g_location_disambiguated` (columns `location_id, disambig_city,
disambig_state, disambig_country, latitude, longitude, county, state_fips,
county_fips`; 100,452 rows). Kept: the 4,212 locations used by organisation
assignee rows; the 116 locations used only by natural-person assignees are not
kept (personal data). All 4,328 used ids resolve. Result
`data/location.csv.gz`, loaded by `mapping/load_uspto.py`.

```bash
python -I data/filter_locations.py <dir>/g_location_disambiguated.tsv.zip
python mapping/load_uspto.py --add-locations        # existing DB
```
