# `ais_gom` — Modelling decisions

All figures are measured on the published data.

## 1. A position report is a `sosa:Observation`

An AIS message has the SOSA structure: a sensor (the transponder) delivers measured values
about an object (the vessel) at a point in time. An own term for this would duplicate an
established W3C/OGC standard.

`ais:PositionReport` is therefore both

- a `sosa:Observation`, with `sosa:hasFeatureOfInterest` → vessel and `sosa:resultTime` →
  timestamp, and
- a `geo:Feature`, carrying a `geo:Geometry` via `geo:hasGeometry`.

Both sides can be queried: check 11 counts all 19,057,583 reports via SOSA predicates alone,
without any `ais:` predicate, so a user who knows only SOSA can reach the data.

There is no `sosa:Sensor` individual per transponder. The source delivers no device ID (the
MMSI identifies the radio station, not the device), so every sensor individual would be
invented.

`ais:Vessel` is not typed as a `sosa:FeatureOfInterest`. SOSA treats FeatureOfInterest as a
role in an observation, not as a class whose instances are declared in advance; the role
arises through `sosa:hasFeatureOfInterest`.

## 2. The WKT literal hangs off the geometry, not off the feature

GeoSPARQL requires the intermediate level `geo:Feature --geo:hasGeometry--> geo:Geometry
--geo:asWKT--> literal`; `geo:asWKT` directly on the feature would violate the standard.
There is therefore a separate TriplesMap `<#PositionGeometryMap>` with its own IRI series
(`.../resource/geometry/{report_id}`) over the same table.

`geo:wktLiteral` must be given as `rr:datatype`; without it Ontop throws
`UnknownDatatypeException`.

Check 7 compares 2,000 WKT strings against the individual columns `lat`/`lon`. This tests
the ordering: WKT is `POINT(lon lat)`, and a transposition would move all positions without
any count check noticing it.

## 3. WKT is materialised at load time

Nested expressions over template IRIs are slow in Ontop (minutes per aggregate on large
tables). A `CONCAT('POINT(', lon, ' ', lat, ')')` in the R2RML mapping would produce that
pattern over 19.1 million rows.

Instead, `load_ais_gom.py` fills a column `wkt TEXT`, and `geo:asWKT` is a plain column
projection in the mapping. The cost is load time and disk space.

## 4. `report_id` is synthetic

The source has no message key. After the 5-minute resampling, `(mmsi, base_date_time)`
would be unique, but would give a two-column `rr:template` with a timestamp in the IRI. Ontop
builds such composite template IRIs at runtime and does not use the index.

A `BIGINT` primary key is much cheaper. The IRI is not human-readable, which is acceptable
because nobody refers to a position report by name.

## 5. Trajectories: the daily cut is a convention

An `ais:Trajectory` is one vessel on one UTC calendar day (79,890 of them). This is a
modelling decision, not a property of the world: a voyage beginning at 23:50 falls into two
trajectories, so a question about "the voyage" of a vessel is underspecified.

### No `ais:Stop` and `ais:Move`

datAcron distinguishes `Move` and `Stop` events. This segmentation is an analysis result,
not a source datum: it depends on a speed threshold and a duration threshold that somebody
has to set. A class `ais:Stop` would assert such a choice as a fact.

Instead, `ais:stationaryShare` carries the share of messages below 0.5 kn as a metric. The
threshold is stated here; a different definition can be recomputed from the position
reports, which are complete.

## 6. datAcron: licence and technical reasons

The licence text (retrieved on 2026-08-07) reads:

> "You are granted a license to use, reproduce and create derivative works of
> this document under Creative Commons Attribution 3.0 Unported License. This
> copyright applies to datAcron Ontology specification and RDF."

The reasons against importing it are technical:

1. No retrievable artefact. The namespace IRI `http://www.datacron-project.eu/datAcron`
   returns 404, as do all candidate files under the publication directory; only the HTML
   specification exists. An `owl:imports` target that cannot be dereferenced makes Ontop fail
   at startup.
2. DUL dependency. datAcron imports `DUL.owl` (DOLCE Ultra-Lite), OGC Simple Features and
   SSN. DOLCE lies far outside OWL 2 QL, Ontop's profile. The import would bring in axioms
   that endanger the rewriting guarantees without adding anything that SOSA and GeoSPARQL do
   not already provide.

datAcron is therefore cited as a conceptual template: the chain Trajectory → TrajectoryPart
→ Event is rebuilt in a reduced form without a foreign import.

## 7. Reuse in figures

Counted over `endpoints/ais_gom/ais.ttl` + `endpoints/ais_gom/vessel_type.ttl` +
`endpoints/ais_gom/ais_gom.r2rml.ttl`, comment lines excluded:

| Vocabulary | Terms | Which |
|---|---|---|
| SKOS | 7 | `Concept`, `ConceptScheme`, `prefLabel`, `notation`, `broader`, `inScheme`, `scopeNote` |
| GeoSPARQL 1.1 | 6 | `Feature`, `Geometry`, `Point`, `hasGeometry`, `asWKT`, `wktLiteral` |
| OWL-Time | 6 | `Interval`, `Instant`, `hasTime`, `hasBeginning`, `hasEnd`, `inXSDDateTime` |
| SOSA | 3 | `Observation`, `hasFeatureOfInterest`, `resultTime` |
| QUDT | 4 | `qudt:unit` + `unit:KN`, `unit:DEG`, `unit:M` |
| Reused in total | 26 | 43 % |
| own (`ais:`) | 35 | 57 % (5 classes + 30 properties) |

The 35 own terms are all AIS specifics for which no standard vocabulary exists:
MMSI/IMO/call sign as identifier types, SOG/COG/heading/NavStatus as measured quantities, and
the trajectory metrics.

Of the 4 core concepts, 3 are mapped onto standards (observation → SOSA, geometry →
GeoSPARQL, time interval → OWL-Time); only `ais:Vessel` is an own class, because a "vessel"
class exists in none of the reused vocabularies.

## 8. The proximity join without PostGIS

The PostgreSQL backend has no PostGIS. The geometry representation works fully (see
check 7). Geometry functions do not: `geof:distance` → `SQLSerializationException: Only
DBFunctionSymbols must be provided to a SQLTermSerializer`, because Ontop maps `geof:*` onto
backend SQL functions and without PostGIS there is no target.

The join therefore runs in two stages:

1. Bounding box as arithmetic in the `FILTER` (`?la >= … && ?lo <= …`). Arithmetic can be
   serialised, and the B-tree index on `(lat, lon)` serves it. `dlat = r/110.574`,
   `dlon = r/(111.320·cos φ)`.
2. Haversine as an exact recomputation in SQL.

The result is the same as with `ST_DWithin`. With PostGIS installed, the data would support
`geof:distance` without any change to the model.

### Rounding in the check

Check 15 passes the bounding-box bounds to both sides with the same rounding
(`round(x, 6)`): the SPARQL query carries them as text in the `FILTER`, the SQL query as a
parameter. With different rounding, a position lying exactly on the edge of the box would
fall inside on one side and outside on the other.

## 9. Data protection filter

Class B transponders are mostly fitted in recreational craft. For a private boat, MMSI,
self-chosen vessel name and a gapless movement trace can be related to a person. CC0 permits
redistribution legally, but that does not settle the data protection question.

Retained (allow-list): 30–35, 50–53, 55, 60–89 (commercial). Excluded: everything else, for
privacy 36 (Sailing), 37 (Pleasure craft), 40–49 (HSC); as a side effect of the allow-list
also 0 (unknown), 1–29, 38–39, 54, 56–59, 90–99 ("other type"). Vessel dimensions (length,
width, draft) are the last non-zero value reported in January, not a majority vote (the other
static attributes are). In addition, an MMSI rule (nine digits, leading 2–7) removes dummy
identifiers and shore stations.

In the offshore context this is the relevant set in any case: platform supply runs under
31/32/52.

## 10. Flag state

The source carries no flag. It is in the MMSI: the first three digits of a ship station's
MMSI are its Maritime Identification Digits (MID), which the ITU allocates to a country or
area. `mapping/flag_state.sql` creates `ais_mid` (292 MIDs: area, flag state) and the view
`ais_vessel_flag`; the mapping states `ais:flagState` on the vessel.

- Source of the table: ITU, Table of Maritime Identification Digits, in the transcription of
  the English Wikipedia (retrieved 2026-11-13); names as there.
- Flag state = the area the MID is allocated to, except where the table names a part of a
  state: Alaska -> United States, Azores and Madeira -> Portugal. Dependent territories with
  a register of their own keep their name.
- 4,439 of the 4,441 vessels have a flag state (MID 300 and 365 are allocated to no one);
  2,845 fly the US flag. The United States have six MIDs (303, 338, 366–369), so a question
  about the US flag cannot be answered with a single prefix.
- `flag_state.sql` adds tables and a view only; it is rerun after a reload of the other
  tables.

## 11. Possible extensions

- PostGIS would make `geof:distance`/`geof:sfWithin` usable and the bounding-box arithmetic
  unnecessary.
- Kystverket (NLOD 2.0) would be a second instance of the same schema with an `npd`
  connection in the North Sea; its data are available only on order.

## 12. Notes on the ontology terms

The ontology carries neutral definitions. The modelling rationale and the data-quality
caveats per term are kept here, outside the served vocabulary, so that they are not visible
to a system under evaluation. Subject IRIs are given in full.

- `https://marinecadastre.gov/ontology/ais#Vessel` (`ais.ttl`): vessel, identified by its
  MMSI. The MMSI is not a stable vessel identifier: it is tied to the radio installation and
  the flag, is reassigned on reflagging and occasionally reused. The stable identifier would
  be the IMO number, but only part of the fleet transmits it (in this extract, a minority).
  The master data are derived from the AIS static messages, not from a register; name, mass
  and type are self-reported by the vessel and can be missing or wrong.
- `https://marinecadastre.gov/ontology/ais#mmsi` (`ais.ttl`): Maritime Mobile Service
  Identity, nine digits. The first three digits are the MID (country code of the flag state).
- `https://marinecadastre.gov/ontology/ais#imoNumber` (`ais.ttl`): globally unique vessel
  number, stable over the lifetime. In AIS often empty or sent as 'IMO0000000'.
- `https://marinecadastre.gov/ontology/ais#vesselName` (`ais.ttl`): self-reported in the AIS
  static message.
- `https://marinecadastre.gov/ontology/ais#vesselType` (`ais.ttl`): references the ITU-R
  M.1371 code list. The code is self-assigned and maintained inconsistently in the dataset;
  the same kind of vessel appears under different codes depending on the operator (e.g.
  supply vessels as 'Towing', 'Tug' or 'Other').
- `https://marinecadastre.gov/ontology/ais#draft` (`ais.ttl`): draft. Reported statically,
  but in reality it changes with the loading condition, so the reported value is a snapshot,
  not a master-data value. An aggregate over this column requires interpretation.
- `https://marinecadastre.gov/ontology/ais#transceiverClass` (`ais.ttl`): A or B. Class B
  devices are mostly fitted in small and recreational vessels, which are largely excluded
  here by the type filter (data protection, see README).
- `https://marinecadastre.gov/ontology/ais#observationCount` (`ais.ttl`): number of position
  reports of this vessel in the extract. A measure of presence, not of activity: a vessel
  lying idle keeps transmitting.
- `https://marinecadastre.gov/ontology/ais#PositionReport` (`ais.ttl`): a single AIS
  position report: vessel X was at time T at location (lon, lat) with speed SOG and course
  COG. Modelled as sosa:Observation, because the report has the SOSA structure (a sensor
  measures a property of an object at a time), and as geo:Feature, so that the geometry
  attaches via geo:hasGeometry as GeoSPARQL requires and the proximity join to bsee platforms
  remains expressible in plain SPARQL. Resolution: the dataset is thinned to a 5-minute grid
  (see README), so there is an unobserved gap between two reports; 'the vessel was at the
  platform at 12:03' cannot be answered, only 'at 12:00 or 12:05'. Distances from successive
  points are lower bounds.
- `https://marinecadastre.gov/ontology/ais#baseDateTime` (`ais.ttl`): BaseDateTime of the
  source, UTC.
- `https://marinecadastre.gov/ontology/ais#speedOverGround` (`ais.ttl`): in knots. The
  special value 102.3 means 'not available' in AIS and is not a speed; it must be filtered out
  of averages.
- `https://marinecadastre.gov/ontology/ais#courseOverGround` (`ais.ttl`): degrees, 0-359.9.
  The special value 360 means 'not available'. COG is the track over ground, heading the
  orientation of the hull; under current and wind the two diverge.
- `https://marinecadastre.gov/ontology/ais#heading` (`ais.ttl`): 0-359; 511 means 'not
  available'.
- `https://marinecadastre.gov/ontology/ais#navigationalStatus` (`ais.ttl`): ITU code: 0 under
  way using engine, 1 at anchor, 2 not under command, 5 moored, 7 engaged in fishing, 15
  undefined. Self-assigned and unreliably maintained; a vessel with status 'moored' at 12
  knots occurs in the dataset.
- `https://marinecadastre.gov/ontology/ais#Trajectory` (`ais.ttl`): the position reports of
  one vessel on one calendar day (UTC), ordered in time. The daily cut is a modelling
  decision, not a property of the world: a voyage that begins at 23:50 is split across two
  trajectories, so a question about 'the voyage' of a vessel is underspecified with respect
  to this dataset.
- `https://marinecadastre.gov/ontology/ais#hasTemporalExtent` (`ais.ttl`): OWL-Time interval
  from the first to the last report.
- `https://marinecadastre.gov/ontology/ais#avgSpeed` (`ais.ttl`): average over the reports,
  not over time; the two differ when the intervals between reports are unequal. Special
  values (102.3) are excluded.
- `https://marinecadastre.gov/ontology/ais#stationaryShare` (`ais.ttl`): share of reports
  with SOG < 0.5 kn. This approximates datAcron's 'Stop' event from the data; the threshold
  is a chosen value, which is why it is kept as a metric rather than asserted as a class
  ais:Stop.
- `https://marinecadastre.gov/ontology/ais#VesselTypeGroup` (`ais.ttl`): coarse class
  (Cargo, Tanker, Passenger, Tug & Towing, Fishing, Other). The tens digit of the code
  carries the group for 6x-8x, but not below, so the grouping cannot be derived from the code
  throughout and is maintained explicitly.

## 13. Coverage of the source

- Source → database: the loader keeps every attribute of the MarineCadastre daily files
  (positions, static vessel data); the extract itself is a filter (Gulf of Mexico box,
  5-minute grid, January 2023).
- Derived terms: `ais:firstSeen` / `ais:lastSeen` on the vessel and the bounding box of the
  daily trajectory (`ais:minLatitude`, `ais:maxLatitude`, `ais:minLongitude`,
  `ais:maxLongitude`).
- Unmapped: `ais_position.vessel_type` (the type is on the vessel; every vessel has a single
  type in the extract), `ais_vessel.type_variants` (load diagnostic, 1 throughout) and the
  helper table `plat_ref` (copy of the bsee platform coordinates, served by the `bsee`
  endpoint).
- Data caveats: sentinel values 102.3 (SOG), 360 (COG) and 511 (heading) mean "not
  available"; a vessel lying idle keeps reporting, so report counts measure presence, not
  activity.
- `verify_sparql.py --only-derived` runs only the checks for the derived terms; the full
  script scans all 19 million position reports.
