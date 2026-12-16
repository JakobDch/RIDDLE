# Download — DVF (Demandes de valeurs foncières géolocalisées)

The full data are not part of this repository or of the Zenodo records
(2 years ≈ 194 MB gz, 7.3 million rows). `fetch_dvf.py` fetches the years from
the primary source, and `../mapping/load_dvf.py` rebuilds the database from
them. The loader also reads `departement_nuts3.csv`, the static
département→NUTS3 bridge (101 rows, see `../ATTRIBUTION.md`).

## State used

| File | Size (gz) | Rows | SHA-256 (abbreviated) |
|---|---|---|---|
| `full_2023.csv.gz` | 101,479,952 B | 3,817,426 | see `checksums.txt` |
| `full_2024.csv.gz` | 92,633,147 B | 3,499,931 | see `checksums.txt` |

Snapshot date: 2026-08-08. Dataset page "Dernière mise à jour": 7 August 2026.

These are the two most recent complete calendar years at the snapshot date.

## Other years of the window, not loaded

The other three years of the publisher's window (2021, 2022, 2025) were
retrieved on 2026-11-04 with the same URL pattern. They are not loaded into the
database; their sizes and checksums are recorded so that the choice of the two
loaded years stays reproducible after 2021 and 2022 leave the rolling window.

| File | Size (gz) | Rows | Publisher Last-Modified | SHA-256 |
|---|---|---|---|---|
| `full_2021.csv.gz` | 122,292,058 B | 4,674,542 | 2026-05-18 | see `checksums.txt` |
| `full_2022.csv.gz` | 122,755,368 B | 4,676,187 | 2026-05-18 | see `checksums.txt` |
| `full_2025.csv.gz` | 98,313,852 B | 3,714,829 | 2026-05-18 | see `checksums.txt` |

Sizes equal the publisher listing of 2026-11-04; `gzip -t` passes for all three.

```bash
python3 fetch_dvf.py --years 2021 2022 2025 --out dvf_other_years
```

`fetch_dvf.py` overwrites `checksums.txt` in its `--out` folder, so fetch
these years into a separate folder.

## Rolling window

DVF keeps only a 5-year window online and is republished twice a year (April
and October). Two consequences:

1. Older years disappear from the download page. A later reproduction may not
   obtain 2023/2024 under the same URL.
2. An existing year can still change between two publications (late
   notifications). The row counts above are therefore tied to the snapshot
   date; `checksums.txt` makes deviations visible.

## Retrieval

```bash
python3 fetch_dvf.py --years 2023 2024 --out dvf
```

Directly (stable URLs):

```
https://files.data.gouv.fr/geo-dvf/latest/csv/2023/full.csv.gz
https://files.data.gouv.fr/geo-dvf/latest/csv/2024/full.csv.gz
```

Per département (for smaller extracts):

```
https://files.data.gouv.fr/geo-dvf/latest/csv/{year}/departements/{dep}.csv.gz
```

## Loading

```bash
python3 ../mapping/load_dvf.py dvf/full_2023.csv.gz dvf/full_2024.csv.gz
psql -v ON_ERROR_STOP=1 -d dvf -f ../mapping/built_units.sql
```

Expected result: 7,317,357 rows in `dvf_disposition`, 2,590,826 in
`dvf_mutation`, 101 in `dvf_departement`.
