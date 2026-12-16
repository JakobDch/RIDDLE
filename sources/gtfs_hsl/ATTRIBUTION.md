# GTFS HSL Helsinki — attribution & license

- Source: Helsingin seudun liikenne (HSL) / Helsinki Regional Transport Authority.
  Feed: `https://dev.hsl.fi/gtfs/hsl.zip` (regenerated daily).
- License: CC BY 4.0 — as reported (retrieved 2026-07-28) by the Helsinki Region Infoshare
  CKAN API (`hri.fi/data/api/3/action/package_search`), which reports
  `license_id = "CC-BY-4.0"` for the HSL datasets.
  https://creativecommons.org/licenses/by/4.0/
- Attribution: "© HSL 2026" (HSL asks for the licensee and the delivery date).
- Redistributable on Zenodo.

## Rebuild from the original source

```bash
python data/fetch_hsl.py       # -> data/hsl_gtfs.zip  (78 MB, 13.311.720 rows)
python mapping/load_hsl.py     # -> PostgreSQL 'gtfs_hsl'
```

Fetched 2026-07-28 (`feed_version 2026-07-28 04:51:59`, valid 2026-07-27..09-24).
The feed is a rolling two-month window, so a later fetch yields different row
counts — pin the version if you need reproducibility.

## What makes this feed special

Beyond the GTFS standard it ships **`emissions.txt`** (433 rows: CO₂ per
vehicle-km and average occupancy per route) and **`translations.txt`**
(870,165 rows, all Swedish; Finnish is the original text). Neither exists in the Madrid feed.

Two traps, both verified:

1. **`translations.txt` uses the value-based variant.** `record_id` is empty for
   every stop/route/trip row (0 of 4.040); the join runs over `field_value`
   against the original name. A mapping written against `record_id` silently
   produces nothing. Result with the correct join: 8.211 of 8.384 stops
   carry a Swedish name.
2. **The column `Type` in `emissions.txt` is capitalised.** PostgreSQL preserves
   the case, so `rr:column "Type"` fails — the mapping aliases it via
   `rr:sqlQuery`.

## Ontology

Reuses the official Linked-GTFS vocabulary (`vocab.gtfs.org/terms#`, already in
the benchmark with the Madrid feed `gtfs`, repaired for OWL2QL) plus the
shared extension `../_shared/gtfs/gtfs-ext.ttl` (CC BY 4.0, our own work).
