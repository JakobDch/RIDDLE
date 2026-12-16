# Rebuilding the AIS position data

The position reports are not in this repository. One month of Gulf-of-Mexico
AIS traffic is ~19 million rows; the raw national day-files it is cut from are
~300 MB each (9.7 GB for January 2023). The repository contains what is needed
to reproduce the extract:

| File | Content |
|---|---|
| `fetch_filter_ais.py` | download + bbox/type filter + 5-minute resampling |
| `../mapping/load_ais_gom.py` | loader (schema, codelist, vessel master, positions, trajectories) |
| `../../../endpoints/ais_gom/vessel_type.ttl` | the ITU-R M.1371 codelist |

## Step 1: fetch and filter

Run this on a machine with disk space and bandwidth. Each day is
downloaded, filtered, and the raw ZIP is deleted immediately; peak disk use
stays near 350 MB.

```bash
mkdir -p ~/ais && cd ~/ais
python3 fetch_filter_ais.py --year 2023 --month 1 --days 1-31
```

Produces per day:

- `AIS_2023_01_DD.pos.csv.gz` — filtered position reports (~13 MB)
- `AIS_2023_01_DD.vessel.csv.gz` — that day's static vessel attributes

Total output ≈ 800 MB gzipped for the month. Runtime ≈ 30 s per day
(~17 minutes for January) on a 12-core machine with a fast link.

### What the filter does

1. Bounding box 25.5–30.5 N, −97.5…−87.5 W: the hull of the 7 083 bsee
   platform coordinates plus a buffer. Cuts ~8.2 M national rows/day to ~2.6 M.
2. Commercial vessel types only (ITU-R M.1371): 30–35, 50–53, 55, 60–89.
   Pleasure craft (37), sailing (36) and high-speed craft (40–49) are dropped;
   see the privacy rationale in `../README.md`. Cuts ~2.6 M to ~2.1 M.
3. MMSI check: must be 9 digits starting 2–7 (a real ship station);
   drops dummy and shore-station identifiers.
4. 5-minute resampling: the source is already thinned to 1 minute; the first
   report per (MMSI, 5-minute bucket) is kept. Cuts ~2.1 M to ~0.62 M per day.

## Step 2: load into PostgreSQL

```bash
createdb -h 127.0.0.1 -p 55432 -U riddle ais_gom
python3 ../mapping/load_ais_gom.py \
    --dsn "dbname=ais_gom user=riddle password=riddle host=127.0.0.1 port=55432" \
    --indir ~/ais
```

The loader creates the schema, the ITU codelist, the vessel master table
(majority vote per attribute across the month), the position table via `COPY`,
and the per-vessel-per-day trajectory aggregates. Afterwards run
`../mapping/flag_state.sql` for the flag-state table.

## Step 3: serve and verify

```bash
docker run -d --name ais_gom-ontop -p 127.0.0.1:18139:8080 \
  -v <dir with the files of endpoints/ais_gom>:/opt/ontop/input ontop/ontop:5.4.0

python3 ../mapping/verify_sparql.py \
  --endpoint http://127.0.0.1:18139/sparql \
  --dsn "dbname=ais_gom user=riddle password=riddle host=127.0.0.1 port=55432" \
  --platforms bsee_platforms.csv
```

Check 15 needs the bsee platform coordinates as a CSV; the docstring of
`verify_sparql.py` gives the export command. `--only-derived` skips the full
scan and needs no CSV.

## Source stability

The MarineCadastre day-files for closed years are static: `AIS_2023_01_15.zip`
carries `last-modified: 2023-05-30` (size 316.7 MB, as retrieved on 2026-08-07).
From 2024 the data are published as GeoParquet on Azure Blob storage; the CSV day-file
layout used here applies to 2015–2023.
