# `eea_airquality` — EEA Air Quality (E1a verified), DE 2022–2023

A SOSA/SSN time-series dataset: a sensor measures the same quantity
repeatedly at one place. It complements the registers (state) and
transactions (event) of other datasets.

| | |
|---|---|
| Source | European Environment Agency, Air Quality Download Service, data flow E1a (verified) |
| Licence | EEA Legal Notice (CC-BY-style) — see `ATTRIBUTION.md` |
| Excerpt | DE, NO2 + PM10 + O3, 2022-01-01 – 2023-12-31, hourly |
| Time zone | `Start`/`End` are UTC+01 clock times (fixed offset, no daylight saving; EEA UTD viewer, https://discomap.eea.europa.eu/Map/UTDViewer/UTDViewer: "All the hourly data is stored and displayed in UTC + 1."; every station reports `aq:timezone` `…/aq/timezone/UTC+01`), emitted as `xsd:dateTime` with offset, e.g. `"2022-01-01T00:00:00+01:00"`; see `MODELING.md` |
| Rows | 18,519,274 observations; 9 tables |
| PG database | `eea_airquality` (5,264 MB) |
| Ontop endpoint | `http://127.0.0.1:18136/sparql` (as expected by `mapping/verify_sparql.py`) |
| Verification | 38/38 default, 52/52 with `VERIFY_FULL=1` (`mapping/verify_sparql.py`) |

Germany only: one jurisdiction as the counterpart to `epa_aqs` (US); DE × 3
pollutants × 2 years fills the size target of 15–25 million rows. The
pollutant choice and the two-year window are explained in `data/DOWNLOAD.md`.

## Tables

| Table | Rows | SOSA counterpart |
|---|---:|---|
| `aq_station` | 936 | `sosa:Platform` |
| `aq_samplingpoint` | 6,072 | `obsx:SamplingPoint` ⊑ `sosa:Sensor` |
| `aq_samplingprocess` | 7,017 | `aq:SamplingProcess` (`sosa:Procedure`) |
| `aq_observation` | 18,519,274 | `sosa:Observation` |
| `aq_pollutant_vocab` | 678 | `skos:Concept` (Eionet) |
| `aq_validity_vocab` | 6 | `skos:Concept` (Eionet) |
| `aq_verification_vocab` | 3 | `skos:Concept` (Eionet) |
| `aq_timezone_vocab` | 13 | `skos:Concept` (Eionet) |
| `aq_aggregationprocess_vocab` | 93 | `skos:Concept` (Eionet) |

Distribution of the measured values:

| Pollutant | Rows | | Year | Rows |
|---|---:|---|---|---:|
| NO2 (Eionet 8) | 7,182,425 | | 2022 | 9,223,628 |
| PM10 (Eionet 5) | 6,440,009 | | 2023 | 9,295,646 |
| O3 (Eionet 7) | 4,896,840 | | | |

## Ontology reuse

| Origin | Terms | Status |
|---|---:|---|
| W3C SOSA/SSN (`_shared/sosa/sosa.ttl`, `ssn.ttl`) | 11 | reused unchanged |
| W3C OWL-Time (`_shared/sosa/time.ttl`) | 5 | reused unchanged |
| QUDT (`qudt:hasUnit`, `unit:MicroGM-PER-M3`) | 2 | referenced |
| W3C Basic Geo (`geo:lat`, `geo:long`) | 2 | referenced |
| Eionet SKOS (5 code lists, 793 concepts) | — | as object IRIs, typed `skos:Concept` with labels; no codes of our own |
| `obsx:` (`_shared/sosa/obs-ext.ttl`) | 6 | shared extension for eea/epa/dwd |
| `aq:` (this dataset) | 20 | only EEA-specific terms |

In total 20 standard terms and 793 third-party concepts against 26 own terms.

The five loaded code lists: pollutant 678, observation validity 6,
observation verification 3, timezone 13, aggregation process 93 concepts (all
loaded in full from the Eionet RDF files fetched by
`data/fetch_eea_airquality.py`). The sixth downloaded list, measurement
equipment (380 concepts), is not loaded: `MeasurementEquipment` is empty in all
DE metadata rows, so `aq:measurementEquipment` has no triples.

- The pollutant has no IRI of its own. `sosa:observedProperty` points directly
  to `dd.eionet.europa.eu/vocabulary/aq/pollutant/{N}`. Verifications 8/9 show
  that these IRIs resolve in the endpoint to "Nitrogen dioxide (air)" / `NO2`.
- Time via OWL-Time. A measured value holds for an hour, not for an instant:
  `sosa:phenomenonTime` → `time:Interval` with `time:hasBeginning`/`hasEnd` →
  `time:Instant` → `time:inXSDDateTime`. No start/end properties of our own.
- Units via QUDT. QUDT carries `qudt:ucumCode "ug.m-3"`, the unit string of
  the EEA, so `ug.m-3 → unit:MicroGM-PER-M3` is a checked crosswalk.
- Validity, verification and aggregation type have official Eionet
  vocabularies, so there are no code lists of our own.

### `geo:lat`/`geo:long` instead of GeoSPARQL

`Projection` is EPSG:4979 across all 7,077 DE rows, i.e. WGS84, the reference
system that W3C Basic Geo presupposes. There are only points, no areas.
GeoSPARQL `asWKT` would require assembling a `"POINT(lon lat)"` literal (with
the usual risk of swapping the axis order) without any gain. `eea_industrial`
and `mastr` also use `geo:lat`/`long`, so geo-proximity joins work without
conversion.

## Properties of the data

1. Station ≠ measuring point. For NO2 in Germany there are 815 stations but
   845 sampling points; one station can measure the same pollutant several
   times. "How many measuring points does Germany use to measure NO2?" has two
   correct answers.
2. Three aggregation levels in one table: `hour` 18,413,520, `day` 97,769,
   `var` 7,985. A sum without a filter on `aggtype` adds hourly values to daily
   values.
3. Validity is graded, not binary:

   | Validity | Meaning | Rows |
   |---:|---|---:|
   | `1` | Valid | 16,897,626 |
   | `2` | Valid, but below the detection limit | 1,152,171 |
   | `3` | Valid, below detection limit, replaced by 0.5×DL | 6 |
   | `-1` | Not valid | 458,392 |
   | `-99` | Not valid (maintenance/calibration) | 11,079 |

   Whether the 1.15 million values below the detection limit belong in an
   annual mean depends on the question; the dataset filters nothing out.
4. Station type: 485 `traffic`, 385 `background`, 66 `industrial`. "NO2
   pollution in Germany" denotes a different subset depending on whether
   traffic sites are included; their values are systematically higher.
5. Federation anchors:

   | Anchor | to |
   |---|---|
   | `aq:inCountry` → `.../authority/country/DEU` | `eu_vocabularies`, `ted`, `ocds`, `eea_industrial` |
   | `geo:lat`/`geo:long` | `mastr`, `eia860`, `eea_industrial` (geo proximity) |
   | Eionet pollutant IRI | `eea_industrial` uses a different vocabulary (`EPRTRPollutantCodeValue` vs. `aq/pollutant`): the same substance, two code lists |
   | SOSA core | `epa_aqs`, `dwd` (the same `_shared/sosa/` files) |

## Build

```bash
# 1. fetch raw data (1.9 GB)
mkdir -p ~/eea_aq && cd ~/eea_aq
python3 fetch_eea_airquality.py

# 2. schema + load (18.5 million rows, approx. 25 min)
psql -c "CREATE DATABASE eea_airquality;" postgres
psql -d eea_airquality < mapping/schema.sql
./venv/bin/python mapping/load_eea_airquality.py

# 3. ontology: SOSA+SSN+Time+obsx+aq merged into one file,
#    ../../endpoints/eea_airquality/eea_airquality_merged.ttl

# 4. endpoint (mapping, properties, ontology and lenses from ../../endpoints/eea_airquality/)
docker run -d --name eea_airquality-ontop \
  -p 127.0.0.1:18136:8080 -v "$PWD/../../endpoints/eea_airquality":/opt/ontop/input:ro \
  -e ONTOP_MAPPING_FILE=/opt/ontop/input/eea_airquality.r2rml.ttl \
  -e ONTOP_PROPERTIES_FILE=/opt/ontop/input/eea_airquality.properties \
  -e ONTOP_ONTOLOGY_FILE=/opt/ontop/input/eea_airquality_merged.ttl \
  -e ONTOP_LENSES_FILE=/opt/ontop/input/eea_airquality.lenses.json \
  -e "ONTOP_JAVA_ARGS=-Xmx320m -Duser.timezone=GMT+01:00" \
  -e "JAVA_TOOL_OPTIONS=-Xmx320m -Duser.timezone=GMT+01:00" \
  -e ONTOP_DEV_MODE=true --restart unless-stopped ontop/ontop:5.4.0
# The JVM time zone makes the observation instants read "+01:00"; the lens
# declares observation_id unique on the view aq_observation_ts (schema.sql).

# 5. verification (38/38; 52/52 with VERIFY_FULL=1, full scans of the observations)
PGHOST=127.0.0.1 PGPORT=55432 python mapping/verify_sparql.py
```

## Notes on Ontop and the vocabularies

1. `owl:imports` stops the container. An Ontop container without network
   access aborts at start-up with `UnknownHostException` + `AssertionError` on
   an `owl:imports <http://www.w3.org/ns/sosa/>`. `ssn.ttl` itself imports
   `sosa:`; the merged ontology therefore contains no `owl:imports`.
2. Ontop 5.4.0 aggregates here over the multiset, not over the set:
   `COUNT(?val)`, `COUNT(DISTINCT ?val)` and `SUM(?val)` agree with SQL, shown
   at a measuring point with 17,520 rows and only 13,246 distinct values
   (check 21).
3. SPARQL forbids `SELECT (AVG(?v) AS ?v)`: the projection alias may not be
   named like the aggregated variable (`projection alias 'v' was previously
   used`).
4. Reused vocabularies bring their own instances. `sosa.ttl`/`ssn.ttl` declare
   individuals; every count over a SOSA class restricts to our own IRI space
   via `FILTER STRSTARTS`.
5. `sosa:resultTime` is the only SOSA property with a fixed
   `rdfs:range xsd:dateTime`; a different `rr:datatype` there causes a
   `MappingOntologyMismatch`.
6. The Parquet files contain the whole history (109.7 million rows,
   2013–2024), not only the requested year. The time filter sits in the loader.
7. `aggregationprocess` has no `P1H`. Hourly values therefore get no IRI, only
   the raw code `obsx:aggregationTypeCode "hour"`. `day` gets the Eionet IRI
   `.../aggregationprocess/P1D`, which is typed `skos:Concept` and labelled
   like the rest of that code list.

## Source defects (documented, not repaired)

- 12 sampling points of the measured values have no metadata row (3,322 of
  18.5 million observations = 0.018 %): 9× `PM1_dataGroup2` (daily values),
  3× `NO2_dataGroup3`. The metadata CSV is a snapshot, while historical
  measurement series continue to be delivered. The foreign key
  `aq_observation → aq_samplingpoint` is therefore not set; the loader checks
  this and reports it. Check 18 accordingly counts 18,515,952 instead of
  18,519,274; the difference is these 3,322.
- `-9999` is the missing-value code of the metadata (`KerbDistance` among
  others) and becomes `NULL` at load time.
- 1,458 of the 6,072 sampling points with metadata have measured values, plus
  12 points with values but no metadata (see above): the metadata cover all
  100 DE pollutant codes, but only NO2/PM10/O3 are loaded.
