# Modelling `dwd` — decisions and verification

## 0. Source coverage, metadata snapshots, properties of the data

Source -> database. All columns of `produkt_tu_stunde_*` (STATIONS_ID,
MESS_DATUM, QN_9, TT_TU, RF_TU), of `Metadaten_Geographie_*` and of the
operator block of `Metadaten_Stationsname_Betreibername_*` are loaded. Not
loaded: the station-name block of `Metadaten_Stationsname_Betreibername_*`
(names are also in the geography history) and the per-device coordinates and
station altitude of `Metadaten_Geraete_*` (copies of the geography history).
Also not loaded: `Metadaten_Fehldaten_*` / `Metadaten_Fehlwerte_*`
(missing-value periods per quantity with the number of missing hours) and
`Metadaten_Parameter_*` (per period: quantity, description, unit and a
free-text note on the data source, e.g. "generated from SYNOP reports").
Missing values already appear as absent observations (in the window 60,311
temperature and 75,044 humidity values are -999 and yield no observation, see
§4.5); quantity, description and unit are held in `dwd_parameter`.

One metadata snapshot per station. Each ZIP carries the complete metadata
history of its station as of its creation date, so the historical and the
recent ZIP of a station are two snapshots that differ (end dates of active
devices, periods split or merged, coordinates in the fourth decimal). Unioning
them would duplicate location and operator periods (70 (station, start) pairs
in `dwd_station_geography`, 2 in `dwd_station_operator`, 52 stations with two
open location periods). The loader therefore takes one snapshot per station:
the historical ZIP wherever a station has one, both in a full load
(`load_dwd.py <root>`) and with `--metadata-only` (`--prefer-recent` lets the
recent ZIP win instead). The metadata thus come from the same publication as
the observations (`historical/`, file date 2026-06-10, generated 2026-04-22)
and can be fetched again, whereas `recent/` is replaced daily. Two stations
without a historical ZIP (19912, 20098, no observations in the window) take
the recent snapshot retrieved 2026-11-04. `--metadata-only` keeps the
surrogate ids of rows whose natural key survives, so device/location/operator
IRIs stay stable across a metadata reload.

Result: 2,822 devices, 2,678 location periods, 1,312 operator periods; no
(station, start) pair occurs twice and no station has more than one open
location period. The schema's device key (station, quantity, device type,
start) drops one parallel source row: station 4931 (Stuttgart-Echterdingen)
lists two `PT 100 (Luft)` temperature sensors at 2 m and 13 m for
2023-07-03..09-19; only the 2 m sensor is loaded.

Database -> mapping. Location periods have a begin and an end, operator
periods are `dwd:OperatorPeriod` with `dwd:operationalPeriod` (begin/end), and
all date instants (station, device, location, operator periods) carry
`time:inXSDDate`. Hourly observation instants carry no literal (joining them
back to 21.7 million rows via a computed IRI forces full scans); the hour is
`sosa:resultTime`.

Properties of the data:
- The DWD never leaves an end date empty for devices and stations: an active
  device ends on the creation date of its metadata file (2026-04-19 for the
  historical snapshot, 982 devices; 2026-11-03 for the two recent-only
  stations), an active station on the date of the station list (2026-08-06).
  Such an end date means "active at file creation", not removal. Location and
  operator periods do stay open (499 each without end date).
- Parallel devices: at 9 stations two humidity devices overlap within
  2020-2024, so those observations have two `sosa:madeBySensor` values.
- One source row carries temperature and humidity; it becomes two observations.
- `dwd:datasetPart` "recent" values are not final.

The `rdfs:comment`s of the ontology carry no counts and no benchmark
references (see the last section).

`mapping/verify_sparql.py` has 27 checks; 19 run by default, the 8 full-scan
checks (2–5, 9, 16, 19, 20) only with `VERIFY_FULL=1`.

## 1. Source

Per station, the DWD supplies a ZIP with one measurement file
(`produkt_tu_stunde_*.txt`, columns `STATIONS_ID;MESS_DATUM;QN_9;TT_TU;RF_TU`)
and five kinds of metadata (devices per element, geography history,
operator/name history, parameter description, missing values). The device and
location metadata are what distinguishes this dataset from the other SOSA
sources.

Excerpt: `hourly/air_temperature`, all stations, 2020-01-01 to 2024-12-31,
`historical` + `recent` → 21,676,681 rows. Since each row carries two measured
quantities, this yields 43,218,007 observations.

The window covers five full calendar years, all of them in the
quality-checked `historical` part at fetch time; the size is comparable to
`eea_airquality` and `epa_aqs`. The window holds ≈13 % of the station-hours of
the whole `air_temperature` record (1893–2025; 167.7 M station-hours as an
upper bound computed from the station-list periods).

## 2. The structure comes from `_shared/sosa/`

Nothing that SOSA/SSN, OWL-Time or QUDT provide is modelled again:

| Term in the source | Modelled as | Origin |
|---|---|---|
| Station | `dwd:WeatherStation ⊑ sosa:Platform` | W3C SOSA |
| Device (`Metadaten_Geraete_*`) | `dwd:MeasuringDevice ⊑ sosa:Sensor, ssn:System` | W3C SOSA/SSN |
| Measured value | `dwd:WeatherObservation ⊑ sosa:Observation` | W3C SOSA |
| Air at the station location | `dwd:AtmosphericFeature ⊑ sosa:FeatureOfInterest` | W3C SOSA |
| Measurement hour, service periods | `time:Interval` + `time:hasBeginning/hasEnd` | W3C OWL-Time |
| `TT_TU` / `RF_TU` | WMO WMDR concepts (224 / 12249) | codes.wmo.int |
| `°C` / `%` | `unit:DEG_C` / `unit:PERCENT_RH` | QUDT |
| Federal state | `dwd:FederalState ⊑ skos:Concept` + NUTS-1 IRI | data.europa.eu |

### 2.1 External vocabulary for the measured quantities

No own SKOS code list is needed. Checked on 2026-08-08 against the live
services:

- WMO Codes Registry (`codes.wmo.int`) supplies the WMDR code list
  `ObservedVariableAtmosphere` as SKOS (`skos:Concept` with `rdfs:label` and
  `skos:notation`, HTTP 200 with `Accept: text/turtle`). Both required
  concepts exist: 224 "Air temperature (at specified distance from reference
  surface)" and 12249 "Relative humidity (with respect to water)". Licence
  Open Government Licence v3.0 (checked on the registry front end):
  attribution suffices, redistribution is permitted.
- QUDT: `quantitykind:Temperature` (`applicableUnit unit:DEG_C`) and
  `quantitykind:RelativeHumidity` (`applicableUnit unit:PERCENT_RH`). For
  RelativeHumidity, QUDT lists `PERCENT_RH` as the sole applicable unit.
- NASA/GCMD (`sciencekeywords`) is a keyword vocabulary for dataset
  cataloguing, not a code list of measured quantities, and does not fit
  `sosa:ObservableProperty`. Not used.

The measured quantities therefore have no IRIs of their own. Their identity is
the WMO concept; the ontology annotates it (label@de, `skos:notation` with the
DWD column name, QUDT unit), so the DWD term `TT_TU` stays findable without a
competing identifier.

## 3. Sensor instances

`Metadaten_Geraete_Lufttemperatur_*.txt` and `..._Rel_Feuchte_*.txt` supply,
per station and measured quantity, device type, measurement method, sensor
height and service period. Example station 44 (Grossenkneten), unmodified from
the source:

```
44;…;20070401;20190820;Feuchtesonde HMP45D;Feuchtemessung, elektr.
44;…;20190821;20260806;EE33;Feuchtemessung, elektr.
```

These give 2,822 `sosa:Sensor` instances (966 temperature and 1,856 humidity
devices), each with a type and a service period. The installation/removal
period is a `time:Interval`; a missing `bis_datum` produces no `time:hasEnd`
rather than a `9999-12-31`.

489 of the 668 stations have several successive devices for the same measured
quantity; a change of device is the normal case.

For devices still in service, the DWD does not leave `Bis_Datum` empty but
enters the generation date of the metadata file there (station 44:
`20260419`; the file footer reads "generiert: 22.04.2026"). A removal date is
therefore no evidence of a removal; counting "removed devices" by the presence
of an end date counts all of them. The verification therefore checks the
change of device (>1 device per station and measured quantity) instead of
"has an end date".

### 3.1 `sosa:madeBySensor` is an interval join

A measured value belongs to the device that was installed at the hour of
measurement. There is no device ID in the measurement file; the assignment is
made through time:

```sql
JOIN dwd_device d
  ON d.stations_id = o.stations_id AND d.parameter = 'TT_TU'
 AND o.mess_datum >= d.von_datum
 AND (d.bis_datum IS NULL OR o.mess_datum < d.bis_datum + INTERVAL '1 day')
```

`+ INTERVAL '1 day'` is required because `bis_datum` is a calendar date and
includes the whole day.

The join is an inner join. Of 21,616,370 temperature values, 21,611,027 find a
device and 5,343 do not (8 stations). Of 21,601,637 humidity values, 76,176 at
21 stations find no device: station 403 has no humidity device for the whole
window (43,840 values), followed by 3442 (11,616), 445 (7,720) and 5822
(7,189); at station 3811 both quantities have no device from 2024-05-29 on. In
total 81,519 observations (0.19 %) have no `sosa:madeBySensor`. These values
lie outside every documented device period of their station, so the source's
device history has gaps; the values receive no `sosa:madeBySensor` rather than
a wrong device.

The opposite also occurs: at 9 stations two humidity devices have overlapping
periods (e.g. Celle 850 and Hohenpeißenberg 2290: a humidity probe and a
thermohygrograph, both valid 2020–2024), so 135,704 humidity values have two
`sosa:madeBySensor` values. Together: 43,218,007 − 81,519 + 135,704 =
43,272,192 `sosa:madeBySensor` triples. "All measured values" and "all
measured values with a known device" are therefore different sets.

## 4. Ambiguities in the data

1. "The coordinates of the station": 2,678 location periods for the 512
   stations with metadata (of 668). Underspecified without a reference date
   (station 44 was relocated four times).
2. "How many sensors?": 668 stations, but 2,822 devices, because devices are
   replaced. Station ≠ sensor.
3. `historical` vs. `recent`: `historical` is versioned and conclusively
   checked, `recent` may still change. "The measured values" covers both.
4. QN_9 is not a value flag but describes the checking procedure. The DWD
   description states that data up to 1980 can reach QN=5 at best and later
   data QN=10. In the loaded window, 21,676,680 rows have QN_9 = 3 ("automatic
   control and correction") and one row has QN_9 = 1; no row reaches QN=10, so
   the difference between epochs does not occur in this excerpt.
5. Missing values: `-999` produces no observation. Measured in the excerpt:
   60,311 missing temperature and 75,044 missing humidity values. "All hourly
   values for 2023" is therefore not `365*24`, and the two measured quantities
   are missing at different hours; a row can carry a temperature and no
   humidity.

## 5. Mapping and source notes

1. Ontop turns `rr:template "{spalte}"` into a relative IRI. If a template
   consists only of a placeholder, Ontop percent-encodes the value and
   prefixes the base IRI (`http://example.com/base/http%3A%2F%2Fcodes.wmo.int%2F…`),
   without a warning. Columns that contain complete absolute IRIs are
   therefore mapped with `rr:column "spalte" ; rr:termType rr:IRI`.
2. `sosa:phenomenonTime` is an object property (`range time:TemporalEntity`);
   a literal would be a type error, so a `time:Interval` node is minted.
3. `sosa:resultTime` is the only SOSA property with a fixed
   `rdfs:range xsd:dateTime`, so `rr:datatype xsd:dateTime` is mandatory in
   the R2RML.
4. Every `.txt` of the source, including those inside the ZIP, is Latin-1.
5. The station list is fixed-width; `split()` breaks `Bad Salzuflen`, so it is
   cut by column position.
6. `historical`/`recent` duplicates are caught by the primary key
   `(stations_id, mess_datum)` + `ON CONFLICT DO NOTHING`, with `historical`
   loaded first. For 2020–2024, `recent` covers only the last ~500 days (from
   2025-02) and contributes nothing to the window; all 21,676,681 rows come
   from `historical`.
7. Reused vocabularies bring their own instances: `sosa.ttl`/`ssn.ttl` declare
   example individuals, so every count is restricted to our own IRI space with
   `FILTER(STRSTARTS(STR(?s), "https://opendata.dwd.de/data/"))`.
8. `owl:imports` has to be removed before starting Ontop; this is done with
   `_shared/merge_ontology.py` (2 imports removed, 0 remaining).
9. Counts over all observations take minutes. `COUNT(*)` over 43,218,007
   observations runs for ~9 min. The cost is not the table scan (seconds in
   SQL) but that Ontop constructs the subject IRIs as strings and, because of
   RDF set semantics, deduplicates over the UNION of the two observation
   TriplesMaps: a sort over 43 million long strings, which with
   `work_mem=256MB` spills to disk (~24 GB temp). A higher `work_mem` reduces
   this but does not remove it. The full verification run therefore takes
   ~30 min; selective questions (one station, one year) are fast, because the
   filter is pushed into the SQL query.

## 6. Verification

`mapping/verify_sparql.py` has 27 checks, each comparing a SPARQL answer with
SQL. 19 run by default; the 8 checks marked "full scan" read all observations
(~30 min) and run only with `VERIFY_FULL=1`:

| # | Check |
|---|---|
| 1 | Stations (668) |
| 2 | Observations in total (TT + RF) — full scan |
| 3 | Air temperature observations (WMO 224) — full scan |
| 4 | Relative humidity observations (WMO 12249) — full scan |
| 5 | -999 produces no observation (counter-check: 0 hits ≤ -999) — full scan |
| 6 | Devices with an installation time (`time:hasBeginning`) |
| 7 | Stations with a change of device (489 of 668) |
| 8 | QN code list complete |
| 9 | QN_9 distribution: most frequent level — full scan |
| 10 | Stations with a NUTS1 IRI |
| 11 | NUTS1 IRI is exactly `data.europa.eu/nuts/code/DE9` |
| 12 | all 16 federal states resolved |
| 13 | German `@de` labels |
| 14 | Sample value against the raw file |
| 15 | `sosa:resultTime` carries `xsd:dateTime` |
| 16 | `phenomenonTime` is a `time:Interval`, not a literal — full scan |
| 17 | QUDT unit `unit:DEG_C` on the measured value |
| 18 | Annual mean for 2023 at one station (aggregate) |
| 19 | `historical` subset — full scan |
| 20 | Observation → device (interval join) — full scan |
| 21 | Location periods |
| 22 | Location periods with an end (`time:hasEnd`) |
| 23 | Operator periods with a beginning |
| 24 | Operator periods with an end |
| 25 | Operator DWD at station 44 since 1993-07-01 (`time:inXSDDate`) |
| 26 | Devices ending on the metadata file date (most frequent end date) |
| 27 | Devices of station 44 installed before 2010 |

Check 12b additionally resolves the 16 NUTS1 IRIs live in `eu_vocabularies`.
All default checks pass on the published state.

## Modelling notes on ontology terms

The ontology carries neutral `rdfs:comment` definitions only. The following notes document modelling rationale and data-quality caveats that must not be visible to a system under evaluation, so they are kept here. Subject IRIs are given in full.

- `https://opendata.dwd.de/ontology/cdc#WeatherStation` (`dwd_all.ttl`): A DWD climate station hosting the measuring devices. The station is not the sensor: the measured value is attributed to the device (sosa:Sensor) that was installed at the time. The station outlives its devices.
- `https://opendata.dwd.de/ontology/cdc#WeatherObservation` (`dwd_all.ttl`): One measured value of one observable property for one station and one hour (UTC). The source row carries both TT_TU and RF_TU; it is split into two observations, because one sosa:Observation has exactly one sosa:observedProperty.
- `https://opendata.dwd.de/ontology/cdc#StationLocation` (`dwd_all.ttl`): A period during which a station had a given position and altitude. Stations are relocated, so "the coordinates of the station" is underspecified without a reference date (station 44 moved four times since 1945).
- `https://opendata.dwd.de/ontology/cdc#QualityLevel` (`dwd_all.ttl`): The quality-control procedure applied to a data report (DWD code list QN). QN is not a value flag but describes the checking procedure. Data up to 1980 can at best reach QN=5, later data QN=10, so "quality-checked values" means something different per era.
- `https://opendata.dwd.de/ontology/cdc#operationalPeriod` (`dwd_all.ttl`): The time:Interval during which a device was installed or a station/location/operator record was valid. The range is time:Interval (via OWL-Time) and is not restated here.
- `https://opendata.dwd.de/ontology/cdc#datasetPart` (`dwd_all.ttl`): Which part of the CDC archive the row came from. 'historical' is version-controlled and fully quality-checked (values are stable), 'recent' is not yet fully checked and its values may still change. Asking for "the measurements" spans both.
