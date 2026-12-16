# GTFS Entur Norway

Nationwide Norwegian timetable feed. 46,030,620 rows in 10 tables (the
complete feed, including 35.9 M shape points), the largest GTFS feed in the
benchmark and a volume test for Ontop.

The feed covers many operators and a large volume: the same standard as Madrid
and HSL, but aggregated nationwide.

## Files

| Artefact | Content |
|---|---|
| `data/` | `fetch_entur.py`; the loaded feed is the full `rb_norway-aggregated-gtfs.zip` fetched on 2026-11-06 (546 MB). |
| ontology | official Linked GTFS + shared [`_shared/gtfs/gtfs-ext.ttl`](../_shared/gtfs/gtfs-ext.ttl) |
| `mapping/` | `load_entur.py`, `verify_sparql.py`; the R2RML mapping (every loaded column with a meaning, including the shapes) is `endpoints/gtfs_entur/gtfs_entur.r2rml.ttl` |

Modelling decisions are in [MODELING.md](MODELING.md); `verify_sparql.py
--with-shapes` runs 40 SPARQL checks (29 core + 11 shapes).

## Coverage

- Loaded share: the complete feed, all 10 files, each row for row
  (46,030,620 rows; every file count equals the line count in the zip).
- Snapshot: fetched 2026-11-06 (`Last-Modified: Fri, 06 Nov 2026
  11:43:06 GMT`, 546,191,015 bytes, MD5 `3588b3ca8b5b01b8c032d10553a92c53`,
  sha256 `ed05273c579e2d4f99d93231fde2e81baf160fb3b13c91bd54c160b44d9dd3ba`).
  `feed_info` carries no version and no validity dates (only publisher
  `Entur`, `https://www.entur.org`, language `no`), so the snapshot is
  identified by the fetch date.
- Calendar range (measured on the loaded data):
  `calendar` start/end dates 2019-04-13 – 2028-02-20 (1,320 of the 2,594
  rules are valid on the fetch date, 1,193 start later, 81 had ended);
  `calendar_dates` 2019-04-19 – 2029-11-05. Of the 261,429 added service
  days (`exception_type` 1), 91,872 fall between the fetch date and
  2027-01-31 and 47,908 after 2027-01; 103,662 lie in 2021-10 – 2023-09
  (103,202 of them belong to the operator Ulriken) and 17,987 between
  2023-10 and the fetch date. The 8,709 removed days (`exception_type` 2)
  span 2019-04-19 – 2027-10-31.
- Shapes: 26,807 shapes with 35,934,373 points
  (see MODELING.md); 368,287 of the
  382,197 trips link to a shape, all of them resolve.

## Why this feed

- 67 operators in one feed (Madrid: 1, HSL: 1), so "Who operates route X?"
  has more than one possible answer.
- Exceptions outnumber the rules 104:1 (270,138 `calendar_dates` against 2,594
  `calendar`); 6,233 of the 8,827 services exist only in `calendar_dates`.
  Madrid has 5 rules and 70 dates (1:14), but every Madrid service has a
  weekly rule that the dates only adjust. A query on `calendar` alone gives
  wrong answers for Norway.
- Transfers are given at trip level (`from_trip_id`/`to_trip_id`), not only
  between stops.

## Notes

- Licence: NLOD 2.0, the same as [`npd`](../npd/). See `ATTRIBUTION.md`.
- `shapes.txt` is 2.40 GB = 72 % of the uncompressed feed (35.9 M
  rows of pure geometry). It is loaded with `load_entur.py --with-shapes
  --zip <full zip>` (streamed); `fetch_entur.py` without `--keep-shapes`
  writes a slim zip without it. The shapes maps are part of the endpoint
  mapping.
- Four GTFS properties are ObjectProperties (`routeType`, `locationType`,
  `exceptionType`, `transferType`); Ontop rejects literal values for them, so
  they are code IRIs `gtfs:<List>_<code>` with an English `rdfs:label`.
- 6,233 services exist only in `calendar_dates`; 335,613 of the 382,197
  trips use them.
