# NSTA — UK Continental Shelf (North Sea Transition Authority)

British offshore domain data: licences, blocks, fields, wells, production,
pipelines, subsea points, surface installations (platforms, FPSOs, terminals),
relinquishments and CO₂ storage licences; 206,801 rows in 14 tables.

The source is the modelling counterpart of [`npd`](../npd/): the same North Sea,
the same corporate groups and the same entities, modelled in opposite ways. The
operator overlap with `npd` is 36 % (measured); the join runs over
corporate brands, not over a key.

## Contents

| Artefact | Content |
|---|---|
| `data/` | `fetch_nsta.py` writes 15 layers to `nsta_layers.zip` (ArcGIS REST, fully paged, checked against `returnCountOnly`) |
| Ontology | `nsta.ttl` (merged into `../../endpoints/nsta/nsta_all.ttl`): npd-v2 reused, plus 16 own classes and 253 own properties |
| `mapping/` | `schema.sql` (14 tables), `load_nsta.py`, `verify_sparql.py`; the mapping `../../endpoints/nsta/nsta.r2rml.ttl` has 57 TriplesMaps and maps every loaded column with a meaning |

Modelling decisions and the verification result are in [MODELING.md](MODELING.md); all 68
SPARQL checks against the SQL results pass.

## Source coverage

NSTA Open Data has no single product: the ArcGIS service directory lists
310 feature services (179 subjects once the ED50/ETRS89/WGS84 copies of
the same layer are counted once). 15 of the 310 services are fetched, all fully paged and
checked against the layer's own count:

| Subject | Service(s) | Rows | Snapshot |
|---|---|--:|---|
| Wellbore top holes | WGS84 and ED50 (both CRS are kept on purpose) | 2 × 13,374 | 2026-07-28 |
| Fields, monthly production (PPRS points) | ED50 / WGS84 | 478 / 133,702 | 2026-07-28 |
| Licences, licence blocks, relinquished blocks, unlicensed blocks | ED50 / ED50 / WGS84 / WGS84 | 349 / 708 / 8,082 / 4,127 | 2026-07-28 |
| Carbon storage licences, provisional awards | WGS84 | 27 / 21 | 2026-07-28 |
| Pipelines (current, removed) | WGS84 | 9,025 / 68 | 2026-07-28 |
| Subsea points | WGS84 | 20,004 | 2026-07-28 |
| Surface installations (current, removed) | WGS84 | 309 / 9 | 2026-11-04 |

14 of them are loaded; the carbon-storage provisional awards (21 provisional
licence names) are fetched but not loaded. Geometry is not kept except as point
coordinates (wells, subsea points, surface installations); field, licence and
block polygons and pipeline lines are dropped.

Not fetched, by reason: (a) the same layer in another CRS (one CRS per subject,
except wells); (b) onshore and England layers (onshore licences, blocks, fields,
wells, coal-mine methane vents); (c) geoscience and survey layers (seismic
surveys and lines, data-initiative catalogues, aquifers and pressure cells,
geological areas, shale areas, CO₂ storage appraisal); (d) licensing-round
offers and gas-storage licensing; (e) further offshore detail layers that
overlap the loaded ones: pipeline points and freespans, subsea linear features,
removed subsea points, licence sub-areas and block history, field
determinations, PPRS polygons, daily production, well bottom holes and well
results, undeveloped discoveries, quadrants.

## Contrasts with `npd`

Four contrasts with `npd`, each measured in the data:

1. Participations are stored wide (`CURRLIC1..20`/`EQUITY1..20`, 11 fields with ≥6
   participants) instead of normalised and historicised.
2. Duplicate units: 26,406 wells carry the total depth in feet and
   metres, temperatures in °C and °F; `npd` is metric only.
3. Four operator roles instead of one: 578 wells have a different
   operator at total depth than at the spud point.
4. Relinquishments are a table of their own (8,082) instead of a phase history.

Two further subjects are absent from `npd` (2013 snapshot): CO₂ storage
and decommissioning.

## Notes

- The host `data.ogauthority.opendata.arcgis.com` recorded in data.gov.uk
  returns 404; the live host is `services-eu1.arcgis.com`. See `ATTRIBUTION.md`.
- Layer IDs are not always 0 (relinquishments = 19, infrastructure = 1).
- Licence: UK OGL v3.0, redistribution with attribution permitted.
- The operator overlap is reproducible:
  `python ../_shared/offshore/operator_overlap.py`
