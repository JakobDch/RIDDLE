# DWD Climate Data Center — hourly weather observations

Hourly values of air temperature and relative humidity for all DWD climate
stations, 2020–2024: 21,676,681 measurement rows → 43,218,007 observations
(each row carries two measured quantities).

The window covers five full calendar years, all of them in the quality-checked
`historical` part at fetch time; the size is comparable to `eea_airquality`
and `epa_aqs`. The window holds ≈13 % of the station-hours of the whole
`air_temperature` record (1893–2025; upper bound computed from the station
list).

`dwd` is the third SOSA source. `eea_airquality` and `epa_aqs` cover air
quality in two jurisdictions; `dwd` adds a different measurement domain
(meteorology) and is the only dataset in the benchmark with device metadata
in the data, i.e. real `sosa:Sensor` instances.

## Files

| Artefact | Content |
|---|---|
| `data/` | Station lists (668 stations). Hourly values and the ZIP metadata are fetched from the DWD, see `data/DOWNLOAD.md` |
| `../../endpoints/dwd/` | Ontology (8 classes, 6 object properties, 12 datatype properties of our own; the structure is reused from `../_shared/sosa/`) and `dwd.r2rml.ttl` (24 TriplesMaps, 77 predicateObjectMaps) |
| `mapping/` | `schema.sql` (8 tables), `fetch_dwd.py`, `load_dwd.py`, `verify_sparql.py` |

Modelling decisions are in [MODELING.md](MODELING.md). `verify_sparql.py` has
27 SPARQL-vs-SQL checks; 19 run by default, the 8 full-scan checks only with
`VERIFY_FULL=1` (see MODELING.md §6). It expects the Ontop endpoint on port
18138.

## Tables

| Table | Rows | Content |
|---|---:|---|
| `dwd_observation` | 21,676,681 | Hourly values (TT_TU + RF_TU per row) |
| `dwd_station_geography` | 2,678 | Location history (stations are relocated) |
| `dwd_device` | 2,822 | Devices with installation/removal date |
| `dwd_station_operator` | 1,312 | Operator history |
| `dwd_station` | 668 | Stations |
| `dwd_federal_state` | 16 | Federal state → NUTS-1 |
| `dwd_quality_level` | 8 | QN code list |
| `dwd_parameter` | 2 | Measured quantities + vocabulary IRIs |

Device, location and operator history come from the `historical` ZIPs (same
publication as the observations; retrieved 2026-11-04); see MODELING.md §0 and
ATTRIBUTION.md "Release".

## Properties of the data

- Real `sosa:Sensor` instances. The ZIPs contain `Metadaten_Geraete_*` with
  device type, measurement method, sensor height and service period. Station
  44 measures humidity until 2019-08-20 with a `Feuchtesonde HMP45D`,
  afterwards with an `EE33`. In the other SOSA datasets of the benchmark the
  sensors carry no such data.
- `sosa:madeBySensor` comes from an interval join (which device was installed
  at the hour of measurement?), not from an ID column.
- Stations move: 2,678 location periods for 512 stations, so "the coordinates
  of the station" is underspecified without a reference date.
- `historical` is versioned and quality-checked, `recent` is not; values there
  may still change.
- The quality level QN_9 describes the checking procedure, not the value
  (DWD: data up to 1980 can reach QN=5 at best, later data QN=10). In the
  loaded window every row has QN_9 = 3 ("automatic control and correction")
  except one row with QN_9 = 1; no row reaches QN=10.
- Federation anchors: federal state → NUTS-1 IRIs
  (`data.europa.eu/nuts/code/DE1…DEG`) → `mastr` and `eurostat`; station
  coordinates → geographic proximity to `mastr`/`eia860`.

## Vocabulary reuse

| Origin | Terms | Share |
|---|---:|---|
| Reused (SOSA/SSN 7, OWL-Time 1, QUDT 6, WMO 2, SKOS 2, obs-ext 1, plus WGS84 `geo:lat/long/alt` in the R2RML) | 19 + 3 | ~46 % |
| Own `dwd:` terms (8 classes, 6 object properties, 12 datatype properties) | 26 | ~54 % |

The structure is reused in full (each of the 8 own classes is
`rdfs:subClassOf` a SOSA/SSN or SKOS term), as are the temporal modelling
(OWL-Time), the units (QUDT) and the measured quantities (WMO). The own terms
are almost all datatype properties for DWD columns that no standard covers
(`Geberhoehe`, `Abgabe`, `Messverfahren`, `Bundesland`, …).

The measured quantities have no IRIs of their own; the WMO WMDR concepts are
used instead:

| DWD | WMO concept | QUDT unit |
|---|---|---|
| `TT_TU` | [`ObservedVariableAtmosphere/224`](http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224) "Air temperature" | `unit:DEG_C` |
| `RF_TU` | [`ObservedVariableAtmosphere/12249`](http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/12249) "Relative humidity" | `unit:PERCENT_RH` |

Ontology and R2RML are in English; the SQL schema keeps the German DWD column
names (`STATIONS_ID`, `MESS_DATUM`, `QN_9`, `TT_TU`, `RF_TU`). Every term
carries the German designation as `rdfs:label`@de + `skos:notation`, as in
[`mastr`](../mastr/).

## Notes

- Licence CC BY 4.0 (DWD terms of use, status May 2024); for the source
  statement see [ATTRIBUTION.md](ATTRIBUTION.md).
- The source is Latin-1, the station list fixed-width.
- The missing value -999 becomes `NULL` and gives rise to no observation.
- `historical` and `recent` overlap; the primary key catches the duplicates.
  In the 2020–2024 window all rows come from `historical` (`recent` covers
  only the last ~500 days).
- Ontop treats `rr:template "{spalte}"` (placeholder only) as a relative IRI
  and prefixes `http://example.com/base/`; for columns that already contain
  complete IRIs, the mapping uses `rr:column` + `rr:termType rr:IRI`. See
  MODELING.md.
- Counts across all 43,218,007 observations take ~9 min: Ontop constructs the
  subject IRIs as strings and has to deduplicate over the UNION of the two
  observation TriplesMaps. Selective questions (one station, one year) are
  fast. Details in MODELING.md.
- SOSA/SSN/OWL-Time are kept in [`../_shared/sosa/`](../_shared/sosa/)
  (unmodified, SHA-256 recorded there).
