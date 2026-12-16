# Raw data: sources, date, volume

All figures were measured on the downloaded files on 2026-08-08, not taken
from the documentation.

## In the repository

| File | Content |
|---|---|
| `fetch_eea_airquality.py` | fetches Parquet + station metadata + 6 Eionet SKOS code lists |
| `DOWNLOAD.md` | this file |

The raw data (1,843 Parquet files, 1.9 GB, with the measured values, the
station metadata and the Eionet code lists) are not in the repository;
`fetch_eea_airquality.py` reproduces them.

## 1. Station metadata (EU-wide)

```
https://discomap.eea.europa.eu/map/fme/metadata/PanEuropean_metadata.csv
```

| | |
|---|---|
| Retrieved | 2026-08-08 |
| Size | 26,901,240 B |
| Format | TSV (despite the `.csv` extension, the separator is a tab) |
| Rows | 69,342 (header row excluded) |
| Countries | 42 |
| of which DE | 7,077 rows / 936 stations / 6,072 sampling points |

The loader keeps only the DE rows.

## 2. Measured values (Parquet, download API)

The API has no year filter. The request is by country, pollutant and data
flow; it delivers one file across all years per sampling point.

```bash
# a) summary (how many files?)
curl -X POST "https://eeadmz1-downloads-api-appservice.azurewebsites.net/DownloadSummary" \
  -H "Content-Type: application/json" \
  -d '{"countries":["DE"],"cities":[],
       "pollutants":["http://dd.eionet.europa.eu/vocabulary/aq/pollutant/8",
                     "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/5",
                     "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/7"],
       "dataset":2,"source":"API"}'
# -> {"numberFiles":1843,"size":1871}

# b) URL list
curl -X POST "https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile/urls" \
  -H "Content-Type: application/json" -d '<the same JSON>' -o urls_de.csv

# c) download (8 in parallel)
tail -n +2 urls_de.csv | tr -d '\r' | \
  xargs -P 8 -I{} bash -c 'f=$(basename "{}"); [ -s "parquet/$f" ] || \
    curl -sS -L --retry 3 -o "parquet/$f" "{}"'
```

| | |
|---|---|
| Retrieved | 2026-08-08 |
| Country | DE |
| Pollutants | NO2 (Eionet 8), PM10 (5), O3 (7) |
| Data flow | `dataset=2` = E1a "Verified" |
| Files | 1,843 (API figure and actually downloaded identical) |
| Volume | 1.9 GB |
| Rows in total | 109,737,032 (2013–2024) |
| of which 2022–2023 | 18,519,274 (the loaded excerpt) |

### Rows per year (all 1,843 files)

| Year | Rows | | Year | Rows |
|---|---:|---|---|---:|
| 2013 | 9,220,561 | | 2019 | 9,161,027 |
| 2014 | 9,044,533 | | 2020 | 9,165,283 |
| 2015 | 8,976,993 | | 2021 | 9,229,259 |
| 2016 | 8,976,819 | | 2022 | 9,223,628 |
| 2017 | 9,074,141 | | 2023 | 9,295,646 |
| 2018 | 9,117,832 | | 2024 | 9,251,310 |

Two years instead of one: the target size is 15–25 million rows, and 2023
alone yields 9,295,646 rows. Instead of adding further pollutants, the period
is 2022–2023 (18,519,274 rows). This also makes year-on-year questions ("has
NO2 pollution improved compared with the year before?") answerable.

### Distribution within the loaded excerpt (2023)

| Pollutant | Rows 2023 |
|---|---:|
| NO2 (8) | 3,595,351 |
| PM10 (5) | 3,229,975 |
| O3 (7) | 2,470,320 |

| Aggregation level | Rows 2023 |
|---|---:|
| `hour` | 9,241,800 |
| `day` | 50,095 |
| `var` | 3,751 |

The three aggregation levels are in one table. A sum without a filter on
`aggtype` adds hourly values to daily values.

## 3. Eionet SKOS code lists

```bash
for v in pollutant observationvalidity observationverification \
         aggregationprocess measurementequipment timezone; do
  curl -o "eionet/aq_$v.rdf" "https://dd.eionet.europa.eu/vocabulary/aq/$v/rdf"
done
```

All six returned HTTP 200 on 2026-08-08. For concept counts and use, see
`../ATTRIBUTION.md`.

## Reproduction from scratch

```bash
mkdir -p ~/eea_aq && cd ~/eea_aq
python3 -m venv venv && ./venv/bin/pip install pyarrow pandas psycopg2-binary requests

python3 fetch_eea_airquality.py            # 1.9 GB, approx. 20 min

psql -c "CREATE DATABASE eea_airquality;" postgres
psql -d eea_airquality < schema.sql
./venv/bin/python load_eea_airquality.py   # 18.5 million rows, approx. 25 min
```
