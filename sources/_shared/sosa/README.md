# `_shared/sosa/`: shared SOSA/SSN core of the observation datasets

This module provides the shared ontology for the sensor and time-series datasets of the
benchmark:

| Dataset | Domain | Jurisdiction |
|---|---|---|
| `eea_airquality` | air quality, hourly | EU (Directive 2008/50/EC) |
| `epa_aqs` | air quality, hourly/daily | US (Clean Air Act) |
| `dwd` | weather, hourly | DE (DWD CDC) |

As with `_shared/gtfs/`, ontology parts that more than one dataset needs live here, not in
one of the dataset folders.

## Contents

| File | Origin | Modification |
|---|---|---|
| `sosa.ttl` | <https://www.w3.org/ns/sosa/> (Accept: text/turtle), retrieved 2026-08-08 | none (byte-identical) |
| `ssn.ttl` | <https://www.w3.org/ns/ssn/> (Accept: text/turtle), retrieved 2026-08-08 | none |
| `time.ttl` | <http://www.w3.org/2006/time> (Accept: text/turtle), retrieved 2026-08-08 | none |
| `obs-ext.ttl` | own extension | 6 terms (see below) |

SHA-256 of the unmodified W3C files:

```
sosa.ttl c70b0d1c843c0047e4c98e0a89392e46a05752ff6365bda7f7f55303905a0392
ssn.ttl  184d86189191146e314cc52b1bceb96fca11e70aacbc160d71588102a5153eb9
time.ttl 251bd6970b0d7a5efa97ff681afe81a297df85deab3d860fa4f8eeba72d8f16c
```

Licence of the W3C files: SOSA/SSN and OWL-Time are W3C Recommendations; the RDF
serialisations are published under the
[W3C Software and Document License](https://www.w3.org/copyright/software-license-2023/)
(redistribution unmodified, or with a notice of modification, is expressly permitted). They
are shipped here unmodified.

## What the three datasets reuse

### 1. The SOSA core structure (from `sosa.ttl`)

```
sosa:Platform            station / site / weather station
sosa:Sensor              the measuring entity
sosa:ObservableProperty  the object of measurement (pollutant, weather element)
sosa:FeatureOfInterest   the thing under study (air at a location, atmosphere)
sosa:Observation         the measurement row

sosa:isHostedBy          Sensor  -> Platform
sosa:madeBySensor        Observation -> Sensor
sosa:observedProperty    Observation -> ObservableProperty
sosa:hasFeatureOfInterest Observation -> FeatureOfInterest
sosa:hasSimpleResult     Observation -> literal (the measured value)
sosa:resultTime          Observation -> xsd:dateTime
sosa:phenomenonTime      Observation -> time:TemporalEntity
sosa:usedProcedure       Observation -> sosa:Procedure
```

Two points follow from the text of `sosa.ttl`. `sosa:resultTime` is the only property in the
file with a hard `rdfs:range xsd:dateTime` (line 413), so R2RML must state
`rr:datatype xsd:dateTime` there; any other type raises an Ontop `MappingOntologyMismatch`.
All other properties use `schema:domainIncludes` / `schema:rangeIncludes`, which are not OWL
axioms. In particular, `sosa:hasSimpleResult` has no `rdfs:range`, so literals are permitted,
unlike in the sdmx-like vocabularies, where an `rdfs:range rdfs:Resource` blocks literals.

### 2. Time via OWL-Time

Measured values refer to an interval (the hour 10:00–11:00), not to a point in time. The
standard way to express this is:

```turtle
<observation/…> sosa:phenomenonTime <observation/…/time> .
<observation/…/time> a time:Interval ;
    time:hasBeginning [ a time:Instant ; time:inXSDDateTimeStamp "…"^^xsd:dateTimeStamp ] ;
    time:hasEnd       [ a time:Instant ; time:inXSDDateTimeStamp "…"^^xsd:dateTimeStamp ] .
```

In R2RML, beginning and end are minted as instance IRIs (`…/start`, `…/end`) rather than as
blank nodes, because Ontop cannot generate blank nodes from `rr:template`, and named instants
are easier to query.

`time:inXSDDateTimeStamp` requires `xsd:dateTimeStamp` (with timezone offset),
`time:inXSDDateTime` requires `xsd:dateTime`. A mapping that cannot carry the offset reliably
uses `inXSDDateTime`; otherwise the stated time is wrong.

### 3. Units via QUDT

`qudt:hasUnit` points to QUDT unit IRIs. The alignment is exact, because QUDT carries the UCUM
code that the EEA uses as its unit string:

| Source string | QUDT IRI | Evidence |
|---|---|---|
| `ug.m-3` | `unit:MicroGM-PER-M3` | `qudt:ucumCode "ug.m-3"^^qudt:UCUMcs` |
| `mg.m-3` | `unit:MilliGM-PER-M3` | UCUM code analogously |

For `dwd` (degrees Celsius, mm, m/s) and `epa_aqs` (ppb, ppm) the same procedure applies:
first check `qudt:ucumCode`, then map.

### 4. Coded values: Eionet SKOS code lists

For the air-quality datasets, official SKOS vocabularies exist; they are used as object IRIs
(all resolve with HTTP 200):

| Vocabulary | Concepts | Use |
|---|---:|---|
| `aq/pollutant` | 679 | `sosa:ObservableProperty` directly |
| `aq/observationvalidity` | 7 | `obsx:validity` |
| `aq/observationverification` | 3 | `obsx:verification` |
| `aq/aggregationprocess` | 94 | `obsx:aggregationType` |
| `aq/measurementequipment` | 381 | measuring device at the sampling point |
| `aq/timezone` | 14 | timezone of the station |

The pollutant does not get an IRI of its own: in `eea_airquality`, `sosa:ObservableProperty`
is identical to `dd.eionet.europa.eu/vocabulary/aq/pollutant/{N}`. `epa_aqs` cannot use the
same concepts, since the EPA maintains its own parameter codes. The same pollutant therefore
has two notions of identity across the federation, joinable only via CAS number or name.

### 5. The extension `obs-ext.ttl`

Everything else is standard. The extension adds:

| Term | Why no standard suffices |
|---|---|
| `obsx:SamplingPoint` | SOSA has platform and sensor, but not the regulatory level in between |
| `obsx:dataCapture` | data availability of an aggregate; no vocabulary carries it, every measurement regulation requires it |
| `obsx:validity` | attachment point for the Eionet validity IRI (SOSA has none) |
| `obsx:verification` | likewise for verification |
| `obsx:aggregationType` / `obsx:aggregationTypeCode` | likewise for the aggregation level (IRI and raw code) |
| `obsx:unitOfMeasureCode` | raw string of the unit alongside the QUDT IRI |

## Notes for mappings that use this module

1. `sosa.ttl` and `ssn.ttl` declare example and system individuals of their own.
   `SELECT (COUNT(*)) WHERE { ?s a sosa:Sensor }` counts them too; restrict to the dataset's
   IRI space with `FILTER(STRSTARTS(STR(?s), "https://…/data/"))`.
2. Properties that hang off several classes have no `rdfs:domain`; otherwise OWL inheritance
   types their subjects and distorts every count.
3. `rr:datatype` is required, otherwise Ontop raises `UnknownDatatypeException`. For
   `sosa:resultTime` it must be `xsd:dateTime` (hard range, see above).
4. RDF is set-valued: identical measured values of the same hour merge unless the query groups
   over a distinguishing variable (the observation IRI). A `SUM`/`AVG` over `?value` alone
   gives wrong results.
5. `AggType` mixes resolutions within one table (EEA, 2023: 9.24 million `hour`, 50,095 `day`,
   3,751 `var`). A sum without a filter on the aggregation level adds hourly to daily values.

## Use in the Ontop container

The three W3C files and `obs-ext.ttl` are merged per dataset into one ontology file
(`_shared/merge_ontology.py`, or `cat`, since all four are Turtle with disjoint namespaces).
Ontop 5.4.0 loads exactly one `ontology` file per endpoint.
