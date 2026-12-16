# GTFS Entur Norway — attribution & license

- Source: Entur AS (state-owned national journey planner, Norway).
  Feed: `https://storage.googleapis.com/marduk-production/outbound/gtfs/rb_norway-aggregated-gtfs.zip`
  (regenerated daily).
- License: NLOD 2.0 (Norwegian Licence for Open Government Data) —
  stated on https://developer.entur.org/stops-and-timetable-data/ (page retrieved 2026-07-28).
  **Same licence as the `npd` dataset in this benchmark.**
  https://data.norge.no/nlod/en/2.0
- Attribution: "Contains data from Entur AS under NLOD 2.0."
- Redistributable on Zenodo.

## Rebuild from the original source

```bash
python data/fetch_entur.py                 # slim (default)
python data/fetch_entur.py --keep-shapes   # full feed incl. geometry (546 MB)
python mapping/load_entur.py --with-shapes --zip data/entur_gtfs_full.zip
                                           # -> PostgreSQL 'gtfs_entur', all 10 files
                                           #    (the deployed endpoint)
python mapping/load_entur.py               # slim zip, without shapes
```

Fetched 2026-11-06 (`Last-Modified: Fri, 06 Nov 2026 11:43:06 GMT`,
546,191,015 bytes, MD5 `3588b3ca8b5b01b8c032d10553a92c53`, sha256
`ed05273c579e2d4f99d93231fde2e81baf160fb3b13c91bd54c160b44d9dd3ba`).
Entur regenerates the feed daily; earlier snapshots cannot be fetched again.

## Size

The upstream feed is 546 MB zipped / 3.36 GB uncompressed / 46.0 M rows.
**`shapes.txt` alone is 2.40 GB — 72 % of the whole feed** and nothing but
polyline vertices (35,934,373 points of 26,807 shapes). It is loaded in full
(streamed by `load_entur.py --with-shapes`): **46,030,620 rows across 10
tables**, 7.7 GB in PostgreSQL — the largest GTFS feed in the benchmark and a
genuine Ontop volume test. `fetch_entur.py` without `--keep-shapes` writes a
slim zip without `shapes.txt` for a lighter build.

## What makes this feed special

67 agencies in a single feed. Madrid has 1, HSL has 1. "Who operates line
X?" is a real question in Norway and trivial elsewhere — structurally the same
effect as the four operator roles in `nsta` versus `npd`.

Two further contrasts:
- Calendar exceptions dominate the rules 104:1 (270,138 `calendar_dates`
  against 2,594 `calendar`); 6,233 of the 8,827 services exist only in
  `calendar_dates`. Madrid has 5 `calendar` and 70 `calendar_dates` rows
  (1:14), but every Madrid service has a weekly rule that the dates only
  adjust. "Does line X run on day Y?" is effectively unanswerable in Norway
  without the exception table.
- Transfers are trip-level (`from_trip_id`/`to_trip_id`), not just
  stop-level — a finer resolution of the same fact.

## Ontology

Reuses the official Linked-GTFS vocabulary plus the shared extension
`../_shared/gtfs/gtfs-ext.ttl`.
