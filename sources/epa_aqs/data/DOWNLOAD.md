# Obtaining the source files — `epa_aqs`

Retrieval date: 2026-08-08
Base URL: <https://aqs.epa.gov/aqsweb/airdata/>
Overview page: <https://aqs.epa.gov/aqsweb/airdata/download_files.html>

Reproduction:

```bash
python3 fetch_epa_aqs.py --dest ~/epa_aqs        # downloads, checks hashes, extracts
python3 build_parameter_codelist.py              # code list + EU↔US bridge
```

## Downloaded files

| File | ZIP (bytes) | SHA256 | extracted (bytes) | data rows |
|---|---:|---|---:|---:|
| `hourly_44201_2023.zip` (ozone, hourly) | 68,819,777 | `5172eb4c705fbfc8004ae08d0db1016f168b91ab32f419788a4156b9108361c9` | 2,058,261,765 | 9,025,194 |
| `hourly_42602_2023.zip` (NO₂, hourly) | 29,359,161 | `e78fa842157fca0b99bc7dcc505887c0d704014d81450c4c38f7db65f8881103` | 918,966,044 | 3,590,973 |
| `aqs_sites.zip` (site master data) | 1,018,314 | `56b322f6a3d5368d055bce53d0988275c0b27fbcced3d57a6ce8f2e2b539e15a` | 6,046,667 | 20,994 |
| `aqs_monitors.zip` (monitor master data) | 6,919,360 | `e8325216d4ec5df462a23c201e6ffa1176b2fce363c9f6b0e3f18ce6ad958525` | 160,669,269 | 370,090 |

ZIP total: 106,116,612 bytes (≈ 101 MiB); extracted: ≈ 3.1 GB.
Hourly values in total: 12,616,167 rows.

## Code lists

| File | URL | Bytes | Purpose |
|---|---|---:|---|
| `aqs_parameters.csv` | `https://aqs.epa.gov/aqsweb/documents/codetables/parameters.csv` | 127,827 | 1,491 parameter codes → SKOS code list |
| `eionet_aq_pollutant.csv` | `http://dd.eionet.europa.eu/vocabulary/aq/pollutant/csv` | 381,281 | 492 valid Eionet concepts → `skos:closeMatch` targets |

From both, `build_parameter_codelist.py` generates the file
`parameter_eionet_crosswalk.csv` (24 bridges EU↔US).

## In the repository

The repository contains `fetch_epa_aqs.py`, `build_parameter_codelist.py` and
this file. The source files (site and monitor master data, the two `hourly_*`
files, 3 GB extracted) are fetched via `fetch_epa_aqs.py`, the code lists via
`build_parameter_codelist.py`; size and SHA256 are recorded above.

## Reproducibility

The EPA regenerates the pre-generated files twice a year (June and December;
reporting agencies have up to six months). A later retrieval of the same URL
may therefore deliver different content, which is why the retrieval date and
the SHA256 are recorded here. `fetch_epa_aqs.py` aborts on a hash mismatch
instead of loading a different file version.

The year 2023 is fixed (not "most recent year"), so that the dataset remains
stable over time.

## Why this excerpt

- Ozone (44201) + NO₂ (42602), hourly, 2023: the two lead pollutants that the
  EU counterpart also carries, with different units (ozone in ppm, NO₂ in
  ppb).
- Hourly instead of daily: only the raw hourly values are sensor time series
  (SOSA observations with a time interval); the EPA's daily and annual files
  are aggregates.
- Complete master data (all 20,994 sites, all 370,090 monitors, not only
  those of the two pollutants): the graph therefore contains monitors without
  observations in the loaded excerpt, as the source does.
