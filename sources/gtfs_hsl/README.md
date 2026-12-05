# GTFS HSL Helsinki

Finnish local transport feed of Helsingin seudun liikenne. 13,311,720 rows in
17 tables, the GTFS feed with the most content columns in the benchmark.

It is the counterpart to [`gtfs`](../gtfs/) (Madrid) and links mobility with
LCA. Apart from geometry Madrid has only ~4,800 rows (58,540 of 63,300 are
geometry); HSL adds emissions, multilingualism and fares.

## Files

| Artefact | Content |
|---|---|
| `data/` | `fetch_hsl.py` (fetches `hsl_gtfs.zip`, 78 MB) |
| ontology | official Linked GTFS reused + shared [`_shared/gtfs/gtfs-ext.ttl`](../_shared/gtfs/gtfs-ext.ttl) |
| `mapping/` | `load_hsl.py`, `stop_municipality.sql`, `verify_sparql.py`; the R2RML mapping (every loaded column with a meaning) is `endpoints/gtfs_hsl/gtfs_hsl.r2rml.ttl` |

Modelling decisions are in [MODELING.md](MODELING.md); `verify_sparql.py` runs
46 SPARQL checks against the SQL truth.

## Why this feed

- `emissions.txt` (433 rows, CO₂ per vehicle-km + average occupancy) is not
  GTFS standard. It makes a mobility–CO₂ join possible from the data. The
  values are themselves ambiguous: 190 lines stand at 0 (electric, electricity
  mix not included), 243 at > 0.
- Bilingualism: 8,211 of 8,384 stops carry a Finnish and a Swedish name, both
  official. This is the only case of this kind in the benchmark.
- Fares v1 as a contrast to Fares v2 feeds.
- `trips2` introduces the same 401,293 trips a second time.

## Notes

- Licence: CC BY 4.0, attribution "© HSL 2026". See `ATTRIBUTION.md`.
- `translations.txt` uses the value-based variant (`record_id` empty); a
  mapping via `record_id` returns zero hits without an error.
- The column `Type` is capitalised and case-sensitive in Postgres.
- The feed is a rolling two-month window, so results depend on the snapshot.
