# EPA AQS — US Air Quality System / AirData

Hourly air pollutant measurements of the US monitoring network: ozone (44201)
and nitrogen dioxide (42602), calendar year 2023, the USA as a whole.

Loaded share of the source: hourly 2023, 12,616,167 of 78,012,417 rows
(16.2 %); 2 of 18 hourly parameter groups (ozone 44201, NO₂ 42602); 1 of 47
years (1980–2026). The year is fixed so that the dataset stays stable over
time (the EPA regenerates the files twice a year); ozone and NO₂ are the two
lead pollutants that the EU counterpart also carries, and they bring the
ppm/ppb unit contrast with them (`data/DOWNLOAD.md`, "Why this excerpt"). Only
the hourly files are loaded, because only the raw hourly values are sensor
time series (SOSA observations with a time interval); the EPA's daily, annual,
8-hour and sample-level files are derived summaries and are not used. The
master data (sites, monitors, parameter codes) are loaded in full.

"The USA as a whole" is itself imprecise: there are 56 distinct `State Name`
values, among them 228 sites outside the federal states (Puerto Rico, Virgin
Islands, District Of Columbia as well as border monitoring stations in
`Country Of Mexico` and `Canada`). "How many US states have ozone monitoring
stations?" therefore needs a stipulation.

`epa_aqs` is the US counterpart of `eea_airquality` (EU); both belong to the
SOSA/SSN observation family of the benchmark (together with `dwd`). The same
state of affairs, a monitoring station measuring the concentration of an air
pollutant at a given hour, is modelled differently in the two jurisdictions,
and the differences are kept. The two share the vocabulary core (W3C
SOSA/SSN) and the pollutant bridge via `skos:closeMatch`.

## Contents

| Folder | Content |
|---|---|
| `data/` | `fetch_epa_aqs.py`, `build_parameter_codelist.py`, `DOWNLOAD.md` (URLs, SHA256, volumes) |
| `mapping/` | `schema.sql` (5 tables), `load_epa_aqs.py`, `verify_sparql.py` |
| [`endpoints/epa_aqs/`](../../endpoints/epa_aqs/) | `epa_aqs_merged.ttl`, a thin English TBox over SOSA/SSN (5 classes / 61 properties: 5 object, 56 datatype) merged with the vocabularies of `_shared/sosa/`; mapping `epa_aqs.r2rml.ttl` (13 TriplesMaps); Ontop properties (Ontop 5.4.0) |

`verify_sparql.py` defines 36 checks: 23 by default, plus 10 full scans over
the hourly rows (`VERIFY_FULL=1`) and 3 spot checks against the extracted
hourly CSV.

## Data volume

| Table | Rows | Role in the graph |
|---|---:|---|
| `aqs_site` | 20,994 | `sosa:Platform` |
| `aqs_monitor` | 370,090 | `sosa:Sensor` |
| `aqs_hourly` | 12,616,167 | `sosa:Observation` |
| `aqs_parameter` | 1,491 | `sosa:ObservableProperty` + `skos:Concept` |
| `aqs_param_eionet` | 24 | `skos:closeMatch` bridges EU↔US |

Hourly values: 9,025,194 ozone + 3,590,973 NO₂. The source extracts to
≈ 3.1 GB of CSV; the repository holds the scripts that fetch it.

The master data are a snapshot of 2026-06-26. The site and monitor files
(`aqs_sites.zip`, `aqs_monitors.zip`, retrieved 2026-08-08) were extracted by
the EPA on 2026-06-26: every site carries `extraction_date` 2026-06-26
(`aqs:extractionDate`), the latest `last_sample_date` of any monitor is
2026-06-24, and one site already carries a future `site_established_date`
(2026-12-01). Any "current", "active" or "in the last N months" reading of the
master data therefore refers to this snapshot, not to the query date; sites or
monitors set up after 2026-06-26 cannot appear.

`aqs:uncertainty` is mapped but carries no value: the `Uncertainty` column is
empty in the source for all ozone and NO₂ hourly rows.

The master data are historical, not only current, which gives several
readings (all measured):

| Question | Reading A | Reading B |
|---|---:|---:|
| "How many monitoring sites?" | 20,994 (all) | 4,744 (without `siteClosedDate`) |
| "How many monitors?" | 370,090 (all) | 55,286 (last sample ≥ 2023) |

16,250 sites carry a closure date; among the monitors, 283,675 last reported
before 2023 and 31,129 carry no `lastSampleDate` at all. The latter are,
depending on the reading, "active" or "unknown", a third case beside A and B
(55,286 + 283,675 + 31,129 = 370,090). The source keeps history and current
holdings in one table; all readings are defensible.

## Ontology reuse

Unlike for `epa_tri` (no official TRI ontology), there is an established W3C
standard for sensor observations, so the own TBox is thin.

SOSA, SSN, OWL-Time and the shared observation extension `obs-ext.ttl` are
in the shared module `_shared/sosa/` and are used by `eea_airquality`,
`epa_aqs` and `dwd`; they are not duplicated in this folder. The three W3C
files are byte-identical (SHA-256) to the W3C downloads. From the module,
`obsx:unitOfMeasureCode` is reused instead of an own term. Not used are
`obsx:SamplingPoint`, `obsx:validity`, `obsx:verification`,
`obsx:aggregationType` and `obsx:dataCapture`: AQS has no such constructs, so
they would be invented or constant.

| Concept | Vocabulary | Term |
|---|---|---|
| Monitoring site | SOSA | `sosa:Platform` |
| Measuring device | SOSA | `sosa:Sensor` |
| Pollutant/measured quantity | SOSA | `sosa:ObservableProperty` |
| Measurement row | SOSA | `sosa:Observation` |
| Ambient air | SOSA | `sosa:FeatureOfInterest` |
| Measurement method | SOSA | `sosa:Procedure` |
| Site↔device | SOSA | `sosa:hosts` / `sosa:isHostedBy` |
| Measured value | SOSA | `sosa:hasSimpleResult` |
| Device→measured quantity | SOSA | `sosa:observes`, `sosa:observedProperty` |
| Observation→device | SOSA | `sosa:madeBySensor` |
| Timestamp | SOSA | `sosa:resultTime` |
| Measurement hour | OWL-Time | `time:Interval`, `time:Instant`, `time:hasBeginning/hasEnd`, `time:inXSDDateTimeStamp` |
| Units | QUDT | `unit:PPM`, `unit:PPB` |
| Coordinates | W3C WGS84 | `geo:lat`, `geo:long` |
| Code list + EU bridge | SKOS | `skos:Concept`, `skos:notation`, `skos:closeMatch`, `skos:inScheme` |

Terms used in the mapping (counted by script):

| | Count |
|---|---:|
| reused external terms | 30 — 16 SOSA, 5 OWL-Time, 6 SKOS, 2 W3C WGS84, 1 RDFS |
| plus from the shared module `_shared/sosa/` | 1 (`obsx:unitOfMeasureCode`) |
| plus QUDT unit IRIs as object values | 2 (`unit:PPM`, `unit:PPB`) |
| own `aqs:` terms | 66 (5 classes, 5 object, 56 datatype properties) |

The structure (the class core, all edges between site, device, measured
quantity, observation, air and method, measured value, time, coordinates and
code list) is carried by the 30 external terms. Of the 66 own terms, 56 are
attribute properties for source fields that no standard vocabulary covers
(FIPS codes, POC, PQAO, NAAQS flag, qualifier codes, MDL,
meteorological-site attributes). Each own term carries a definition in the
ontology.

The five own classes are subclasses of the SOSA classes, and the mapping
asserts both classes (`rr:class aqs:Monitor` and `rr:class sosa:Sensor`), so
generic SOSA queries (`?s a sosa:Observation`) work without ontology
inference.

## Four differences from `eea_airquality`

All four are properties of the source:

1. No sensor identifier. The EU has a stable `SamplingPoint`; the USA has no
   monitor ID. A monitor is determined only by the tuple `State + County +
   Site Num + Parameter Code + POC`. The POC (Parameter Occurrence Code)
   distinguishes several devices that measure the same substance at the same
   site (173,838 of the 370,090 monitors carry POC > 1, almost half). Ignoring
   the POC merges physically distinct devices.
2. ppm/ppb instead of µg/m³. The EU reports mass concentration, the USA
   reports volume mixing ratios for gases: ozone in ppm, NO₂ in ppb (9,025,194
   × `unit:PPM`, 3,590,973 × `unit:PPB`). The values are not converted,
   because the conversion depends on temperature and pressure and would itself
   be a modelling assumption. "Where is NO₂ pollution higher, in DE or in
   California?" therefore cannot be answered by comparing the raw values.
3. One hour start in two time zones instead of an interval. The EU parquets
   carry `Start`/`End`. AQS carries one hour start, in local standard time and
   in GMT (`aqs:dateTimeLocal` / `aqs:dateTimeGmt`). The implicit hour
   interval is made explicit via OWL-Time.
4. One qualifier code instead of two code lists. The EU has Eionet
   vocabularies for validity and verification. AQS has `Method Type`
   (FRM/FEM/Non-FRM), a free-text `Qualifier` column and the detection limit
   `MDL`. The asymmetry is kept.

## The pollutant bridge EU↔US

`aqs:Parameter` instances carry `skos:closeMatch` to the Eionet concepts that
`eea_airquality` uses:

```
epa.gov/aqs/parameter/44201  --skos:closeMatch-->  dd.eionet.europa.eu/vocabulary/aq/pollutant/7   (Ozone)
epa.gov/aqs/parameter/42602  --skos:closeMatch-->  dd.eionet.europa.eu/vocabulary/aq/pollutant/8   (Nitrogen dioxide)
```

24 bridges in total (`data/parameter_eionet_crosswalk.csv`), produced by
`data/build_parameter_codelist.py`.

`eea_airquality` uses these IRIs directly as `sosa:ObservableProperty` (in its
R2RML: `rr:template "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/{pollutant_code}"`).
The `closeMatch` object on the US side is therefore the node that on the EU
side is the measured quantity, and a federated query "same pollutant, both
jurisdictions" needs no string matching.

- The EPA offers no RDF vocabulary for its parameter codes (checked
  2026-08-08: only CSV/HTML code tables, no content negotiation; the REST API
  delivers JSON without IRIs). The SKOS code list is therefore produced from
  the official `parameters.csv`.
- The Eionet code list carries no CAS numbers (checked 2026-08-08 against the
  CSV export), so a CAS join such as `epa_tri` ↔ `uslci` is not possible here.
  Both sides carry a chemical short notation (EPA `Parameter Abbreviation`,
  Eionet `skos:notation`), and the matching uses that.

The bridge uses `closeMatch`, not `exactMatch`: the EPA distinguishes
measurement conditions that Eionet does not (PM2.5 "Local Conditions" 88101
and "STP" 81104 both point to the same Eionet concept). `skos:closeMatch` is
also not transitive and is not turned into identity by OWL reasoners, so the
two code lists are not merged.

## Modelling decisions

### Composite keys stay composite

AQS has no single-column site or monitor ID. The IRIs reproduce the source
key; no surrogate is introduced:

```
Site     .../aqs/site/{state}-{county}-{site}
Monitor  .../aqs/monitor/{state}-{county}-{site}-{parameter}-{poc}
Obs      .../aqs/observation/{state}-{county}-{site}-{parameter}-{poc}-{YYYYMMDDHHMM}
```

All codes remain `TEXT`: they are zero-padded (`"01"`, `"003"`, `"0010"`) and
would lose their identity as integers.

### Time intervals: ~8,760 instead of 12.6 million

`sosa:phenomenonTime` is an object property and points to a `time:Interval`;
a literal would contradict the model. The intervals are materialised per
distinct GMT hour, not per observation: all monitors that measure the same
hour share the same interval. From 12,616,167 observations this yields 8,766
intervals. The local calendar year 2023 has 8,760 hours; shifted by the sites'
GMT offsets (local standard time, UTC−4 to UTC−10), it spans GMT 2023-01-01
04:00 … 2024-01-01 09:00, i.e. six more distinct GMT hours. This avoids around
12.6 million redundant nodes.

### One `FeatureOfInterest` per site

Reused vocabularies do not bring instances for the data. Without an own
materialisation, `sosa:hasFeatureOfInterest` and `sosa:usedProcedure` would
point to nothing. Both are therefore produced: the ambient air per site (not
per monitor, since several devices at one site sample the same air), and the
methods from the distinct method codes.

### Datum mixed, not reprojected

The source mixes WGS84 and NAD83 within a single file (in the ozone data:
6,520,208 WGS84 / 2,504,986 NAD83 = 72.2 % / 27.8 %). The coordinates are not
converted; the reference system is stated as `aqs:geodeticDatum` at every
site. Distances to `eia860` power plants or `mastr` installations have to take
this into account.

## Notes on Ontop

1. `rr:template` + `rr:datatype` without `rr:termType` aborts with
   `"The term termMapType is rr:IRI. Should be rr:Literal."` For
   `rr:template`, R2RML sets the default term type to IRI, so an `rr:datatype`
   alongside it is contradictory. Where a template produces a literal
   (composite labels), `rr:termType rr:Literal` is stated explicitly. With
   `rr:column` the default is literal, and `rr:datatype` suffices.
2. Complete IRIs from a column belong in `rr:column`, not in `rr:template`.
   R2RML percent-escapes every template placeholder and appends the result to
   the base IRI: `rr:template "{eionet_uri}"` turns
   `http://dd.eionet.europa.eu/vocabulary/aq/pollutant/7` into
   `http://example.com/base/http%3A%2F%2Fdd.eionet…%2F7` without a warning,
   and the EU↔US bridge would point nowhere (check 20: 0 instead of 24). The
   mapping uses `rr:column "eionet_uri" ; rr:termType rr:IRI` (with term type
   IRI, column values are taken unmodified). Templates with a literal prefix
   (`"http://qudt.org/vocab/unit/{unit_iri}"`) are unproblematic; only the
   trailing part is escaped.
3. `rdfs:domain` on shared properties distorts counts.
   `aqs:methodCode/methodName/methodType` are used on the observation and on
   the `sosa:Procedure`. With `rdfs:domain aqs:SampleMeasurement`, the
   reasoner would type all 21 methods as observations as well, and
   `COUNT(sosa:Observation)` would return 12,616,188 instead of 12,616,167.
   Shared properties therefore have no domain (as in `epa_tri`).
4. `time:inXSDDateTimeStamp` has `rdfs:range xsd:dateTimeStamp`, which
   requires a time zone. The PG column is a zone-less `TIMESTAMP`, so `"Z"` is
   appended in SQL. A bare `xsd:dateTime` would violate the range.
5. External vocabulary ranges (checked against the source TTLs): SOSA
   declares exactly one `rdfs:range` (`sosa:resultTime` → `xsd:dateTime`);
   `sosa:hasSimpleResult` has none, so typed literals are unproblematic there.
6. No `owl:imports`. Ontop does not fetch imports over the network and
   accepts only one ontology file per endpoint. `epa_aqs_merged.ttl` (2,467
   triples) is therefore a generated file: it joins the `epa_aqs` TBox with the
   four files from `_shared/sosa/` and contains no `owl:imports`. The OWL 2 QL
   warnings on start-up come from the original vocabularies (cardinalities,
   `allValuesFrom`) and are unproblematic.
7. Memory. If the endpoints of the whole family (`eea_airquality`, `epa_aqs`,
   `dwd`) and their verification runs share one machine with little RAM, the
   kernel may kill the verification run, which then ends without a traceback
   in the middle of a check. Run the verifications of these datasets one
   after another.

## Federation anchors

| Anchor | `epa_aqs` | Counterpart |
|---|---|---|
| Pollutant EU↔US | `skos:closeMatch` → Eionet `aq/pollutant` | `eea_airquality`, `eea_industrial` |
| State/county | `aqs:stateName`, `aqs:countyName`, `aqs:stateCode` (FIPS) | `eia860.plant`, `epa_tri` (`tri:state`) |
| Geographic proximity | `geo:lat` / `geo:long` (datum mixed) | `eia860` (`latitude`/`longitude`), `mastr`, `epa_tri` |
| CAS | `aqs:casNumber` (dashed) | `epa_tri` (`tri:casNumber`), `uslci` |
| SOSA core | `sosa:Observation`/`Sensor`/`Platform` | `eea_airquality` (same core, different data) |

Example of a federated question: "Is the measured NO₂ concentration higher in
the vicinity of coal-fired power plants?" It combines `epa_aqs` (measured
values, geography) with `eia860` (power plants, fuel, geography); the datum
mixture and the units have to be taken into account.

## Reproducing the set-up

```bash
# 1. Fetch the source files (checks SHA256, extracts)
python3 data/fetch_epa_aqs.py --dest ~/epa_aqs
python3 data/build_parameter_codelist.py

# 2. Load into PostgreSQL (cross-checks CSV against PG)
createdb epa_aqs
PGHOST=127.0.0.1 PGPORT=55432 python3 mapping/load_epa_aqs.py --src ~/epa_aqs

# 3. Ontop endpoint with the files of endpoints/epa_aqs/
#    (in epa_aqs.properties set the JDBC host of the database)
docker run -d --name epa_aqs-ontop \
  -p 127.0.0.1:18137:8080 -v "$PWD/../../endpoints/epa_aqs":/opt/ontop/input \
  -e ONTOP_PROPERTIES_FILE=/opt/ontop/input/epa_aqs.properties \
  -e ONTOP_MAPPING_FILE=/opt/ontop/input/epa_aqs.r2rml.ttl \
  -e ONTOP_ONTOLOGY_FILE=/opt/ontop/input/epa_aqs_merged.ttl \
  ontop/ontop:5.4.0

# 4. Verify
python3 mapping/verify_sparql.py
```

The verification run takes 30–45 minutes: the set checks are
`COUNT(DISTINCT)` over composite IRI strings on 12.6 million rows. A
`docker restart` of the endpoint during that time aborts the run. If the
verification of `eea_airquality` or `dwd` runs in parallel,
`pgrep -f verify_sparql.py` also matches its process; narrow the PID down via
`readlink /proc/<pid>/cwd`.

## Licence

Public domain (17 U.S.C. § 105, a US federal work). Wording, URLs and
vocabulary licences in [`ATTRIBUTION.md`](ATTRIBUTION.md).
