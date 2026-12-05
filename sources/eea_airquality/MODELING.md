# eea_airquality — modelling notes

## Coverage, deduplication, properties of the data

Coverage. Every loaded column is mapped except
`aq_observation.fkobservationlog` (UUID of the reporting batch, no meaning for
queries), `aq_samplingpoint.airpollutantcode` (full URI, mapped via the split
`pollutant_code`) and `aq_samplingprocess.process_id` (surrogate, used in the
IRI). All 25 metadata columns and all 12 Parquet columns are loaded;
`MeasurementEquipment` is empty in all 7,077 DE metadata rows, so
`aq:measurementEquipment` has no triples.

Deduplication in the loader. The metadata has one row per sampling
process; the loader deduplicates processes by (SamplingProces, SamplingPoint)
and sampling points by SamplingPoint.
- 60 process pairs occur twice: once with period, sample and inlet height,
  once as an empty stub. The dated row wins (keeping the first row in file
  order would keep the stub for 33 processes and lose their operating period);
  48 processes have no begin date.
- Sample, MeasurementType, EquivalenceDemonstrated, InletHeight,
  BuildingDistance and KerbDistance belong to the process row and differ between
  the processes of 96 sampling points. They are stored and mapped on
  `aq:SamplingProcess` (including `aq:sampleCode`); the sampling point
  carries the values of its most recent process.

Properties of the data:
- Three aggregation levels (hour/day/var) in one observation table.
- 3,322 observations reference a sampling point that has no metadata row: they
  have `sosa:madeBySensor` but no `sosa:hasFeatureOfInterest`, and the sensor
  IRI is untyped and not hosted by a station.
- Station counts and sampling-point counts differ: a station can host several
  sampling points for the same pollutant (DE/NO2: 815 stations, 845 points).
- `aq:measurementType`, `aq:inletHeight` etc. exist on both the sampling point
  (current process) and the process (history); counting processes per value
  counts a sampling point once per process.

Time zone. `Start`/`End` of hourly and `var` values are
UTC+01 clock times, a fixed offset without daylight saving. Daily values are
in the time zone the station reports; every DE station reports
`aq:timezone` `http://dd.eionet.europa.eu/vocabulary/aq/timezone/UTC+01`
(936 of 936 stations, including all stations with daily values). The 3,285
daily and 37 `var` observations whose sampling point has no metadata row are
treated the same way.
- Evidence: EEA Up-To-Date viewer,
  https://discomap.eea.europa.eu/Map/UTDViewer/UTDViewer: "All the hourly
  data is stored and displayed in UTC + 1." and "All daily averages
  calculated from hourly data are based and displayed in UTC +1." (checked
  2026-11-05). The stations' own reported time zone is the Eionet concept
  `…/aq/timezone/UTC+01` in the loaded metadata. The data agree: every
  hourly series has 24 values on the daylight-saving days (2022-03-27,
  2022-10-30), and the winter weekday NO2 morning peak at traffic sites
  falls on the 07:00–08:00 stamps.
- Emitted form: `time:inXSDDateTime` of the observation instants is
  `xsd:dateTime` with offset, e.g. `"2022-01-01T00:00:00+01:00"` (start of
  observation 1; end `"2022-01-01T01:00:00+01:00"`).
- Implementation: the table keeps the source clock time as `TIMESTAMP`. The
  view `aq_observation_ts` attaches the offset
  (`start_time AT TIME ZONE INTERVAL '+01:00'`, `TIMESTAMPTZ`); expression
  indexes on `aq_observation` cover these expressions, so filters on the
  instants stay index scans. The lens `"lenses"."aq_observation_ts"`
  (`mapping/eea_airquality.lenses.json`) declares `observation_id` unique,
  otherwise Ontop wraps the view in a `DISTINCT`. The endpoint JVM runs with
  `-Duser.timezone=GMT+01:00`; the JDBC session therefore renders the
  instants with `+01:00` (with a UTC session the same instants read
  `"2021-12-31T23:00:00+00:00"`).
- Filters: a literal with offset is compared as an instant.
  `"2022-01-01T00:00:00+01:00"` selects from the first hour of 2022 in
  local time; `"2022-01-01T00:00:00Z"` starts one hour later
  (01:00 local). A literal without offset is read in the session time zone,
  i.e. as UTC+01.
- `sosa:resultTime` and the process begin/end dates
  (`aq:operatingPeriod`) stay `TIMESTAMP` and are emitted without offset
  (`"2023-06-27T14:10:11"`). In comparisons with offset literals they are
  read in the session time zone (UTC+01) as well.

Process periods. 48 sampling processes have neither a begin
nor an end date (no process has an end date without a begin date). They get
no `time:Interval`, no begin instant and no `aq:operatingPeriod`
(`<#ProcessOperatingPeriodMap>` and `<#ProcessPeriodMap>` select only rows
with `observationdatebegin`). Otherwise an empty period without `time:hasEnd`
would read as "still running" in the pattern
`?p aq:operatingPeriod ?i . FILTER NOT EXISTS { ?i time:hasEnd ?e }`, and a
dropped period alone would leave a link to an undescribed interval. The 48
processes keep their type, label, sampling point and attributes. Measured:
`aq:operatingPeriod` 6,969, process `time:Interval` 6,969, `time:Instant`
37,048,012 = SQL. None of the 48 is an NO2 process (27 PM10, 21 other
pollutants).

Code lists. Besides pollutant, validity and verification,
the timezone (13 concepts) and aggregation-process (93) lists are loaded in
full into `aq_timezone_vocab` / `aq_aggregationprocess_vocab` and mapped as
`skos:Concept` with `skos:prefLabel` and `skos:notation`, so the objects of
`aq:timezone` (`…/timezone/UTC+01`) and `obsx:aggregationType`
(`…/aggregationprocess/P1D`) are typed and labelled. The timezone subject is
taken from the URI column, not a template: a template would percent-encode
the `+` and then not match `aq:timezone`. The measurement-equipment list is
not loaded (column empty in DE).

## Modelling notes on ontology terms

The ontology carries neutral `rdfs:comment` definitions only, without counts,
other endpoint names or modelling caveats. The following notes document
modelling rationale and data-quality caveats that must not be visible to a
system under evaluation, so they are kept here. Subject IRIs are given in full.

- `https://www.eea.europa.eu/ontology/airquality#SamplingProcess` (`eea_airquality_merged.ttl`): The measurement procedure applied at a sampling point during a stated period (SamplingProces, e.g. SPP.DE_DEHH059_PM10_Ni_active_LVSauto2.3_ICP_MS_Duration-5day...). A sampling point has several of these over time; they differ in equipment and validity period. A change of device becomes visible at this level.
- `https://www.eea.europa.eu/ontology/airquality#timezone` (`eea_airquality_merged.ttl`): Eionet aq/timezone concept (the CSV carries the full URI). The observation timestamps are UTC+01 without daylight saving (see Time zone), the station's legal reporting day is not.
- `https://www.eea.europa.eu/ontology/airquality#equivalenceDemonstrated` (`eea_airquality_merged.ttl`): Whether equivalence to the reference method was shown ("ref" = is the reference method, "yes", "no"). A quality criterion of the method, independent of the per-value Validity flag, so there are two different notions of "is this measurement any good?".
- `https://www.eea.europa.eu/ontology/airquality#kerbDistance` (`eea_airquality_merged.ttl`): -9999 in the source means "not applicable" (station is not a traffic site). Loaded as NULL, not as a number, so that averages over this column are not distorted.
- `https://www.eea.europa.eu/ontology/airquality#operatingPeriod` (`eea_airquality_merged.ttl`): Validity period of the process as an OWL-Time interval. An open end (still running) is expressed by omitting time:hasEnd, not by a sentinel date.
