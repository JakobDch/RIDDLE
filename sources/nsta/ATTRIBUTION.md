# NSTA — attribution & license

- Source: North Sea Transition Authority (NSTA), UK — *NSTA Open Data*.
- Data license: **UK Open Government Licence v3.0 (`uk-ogl`)** — free to use,
  share and adapt with attribution.
  https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/
  Checked on 2026-07-28 in the data.gov.uk CKAN catalogue: 460 of 500 NSTA
  datasets carry `license_id = uk-ogl`. The NSTA additionally publishes the
  *OGA Open User Licence* (worldwide, royalty-free, perpetual, non-exclusive):
  https://www.nstauthority.co.uk/media/9096/oga-open-user-licence_v3.pdf
- Attribution: "Contains information provided by the North Sea Transition
  Authority under the Open Government Licence v3.0."
- Redistributable on Zenodo.

## Access notes (checked 2026-07-28)

Three points to know when following the catalogue:

1. The host listed in CKAN is dead. Resources tagged `uk-ogl` point at
   `data.ogauthority.opendata.arcgis.com`, which returns 404. The live data
   is served from `services-eu1.arcgis.com/OZMfUznmLTnWccBc/...`.
2. The Hub CSV download is asynchronous. It answers HTTP 202 with
   `{"status":"ExportingData","progressInPercent":…}` and must be polled.
   `data/fetch_nsta.py` therefore uses the ArcGIS REST API with explicit paging.
3. Layer IDs are not always 0. Relinquishments live on layer 19, the
   infrastructure layers on 1. The fetcher discovers the ID instead of
   assuming it.

## Rebuild from the original source

```bash
python data/fetch_nsta.py        # -> data/nsta_layers.zip (15 layers, 203,657 rows)
python mapping/load_nsta.py      # -> PostgreSQL 'nsta'
```

Snapshot dates: 13 layers (203,339 rows) were retrieved on 2026-07-28. The two
surface-installation layers (`UKCS offshore infrastructure surface points WGS84`,
309 rows, and `UKCS_offshore_infrastructure_surface_points_removed_(WGS84)`,
9 rows) were retrieved on 2026-11-04 with
`python data/fetch_nsta.py --update-zip surface_point surface_point_removed`,
which writes them into the existing zip; their point geometry is requested in WGS84
(`outSR=4326`) and stored as `LONGITUDE_WGS84`/`LATITUDE_WGS84`. Each JSON
dump of these two layers carries its retrieval date (`fetched`). Row counts per layer are
printed by the fetcher and each one matched the count the layer itself reports.
`nsta_layers.zip` sha256 `a5709eb3…7ca03fcd` (2026-11-04).

## Ontology dependency

The NSTA ontology (merged into `endpoints/nsta/nsta_all.ttl`) extends npd-v2 (University of Oslo,
`http://sws.ifi.uio.no/vocab/npd-v2#`) so that the UK and Norwegian datasets
share a backbone. **npd-v2 itself carries no licence statement inside the OWL
file** (checked 2026-07-28); the repository `ontop/npd-benchmark` is Apache-2.0.
Same caution as with ORIONT: for publication, reference it via a download
script rather than redistributing it. The NSTA extension ontology (`nsta.ttl`) is
our own work and is CC BY 4.0.
