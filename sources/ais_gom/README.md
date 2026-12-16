# AIS Gulf of Mexico (`ais_gom`)

AIS vessel traffic in the Gulf of Mexico, January 2023, from the NOAA/BOEM data of
MarineCadastre: 19,057,583 position reports from 4,441 vessels.

Unlike the other sources of the benchmark, which are state or event registers (a platform
stands at a location in `bsee`, a power station has a capacity in `eia860`, a call for
tender was published in `ted`), this dataset describes moving objects whose location is
defined only as a function of time. It supports questions such as "where was X when Y",
"how long did X lie at Y" or "which vessels came close to Z".

`bsee` supplies 7,083 platform coordinates in the same sea area and the same reference
system (WGS84). The two datasets share no key; they are connected only via space and time.

## Artefacts

| Artefact | Content |
|---|---|
| `data/` | `fetch_filter_ais.py`, `DOWNLOAD.md`; the position reports (19 million rows) are not in the repository and are rebuilt with the fetch script |
| `endpoints/ais_gom/` | `ais.ttl` (trajectory TBox), `vessel_type.ttl` (SKOS, ITU-R M.1371), `ais_gom.r2rml.ttl` |
| `mapping/` | `schema.sql`, `flag_state.sql`, `load_ais_gom.py`, `verify_sparql.py` |

`verify_sparql.py` compares the SPARQL endpoint against SQL. Modelling decisions are
described in [MODELING.md](MODELING.md).

## Figures

| Table | Rows | Content |
|---|---|---|
| `ais_position` | 19,057,583 | position reports, 5-minute grid |
| `ais_trajectory` | 79,890 | daily trajectories (vessel × UTC calendar day) |
| `ais_vessel` | 4,441 | master data, derived from AIS static data |
| `ais_vessel_type` | 41 | ITU-R M.1371 code list (31 of them populated) |
| `ais_mid` | 292 | Maritime Identification Digits → flag state |

Database size 5,954 MB.

The extract is cut from 234.6 million raw rows (counted at fetch time; the publisher states
no count) in 31 nationwide daily files (9.7 GB ZIP), down to 19.1 million (factor 12.3).

## The extract

| Dimension | Value | Justification |
|---|---|---|
| Period | 2023-01-01 … 2023-01-31 (UTC) | one full month; the last year in the CSV daily-file format (GeoParquet from 2024) |
| Bounding box | 25.5–30.5 N / −97.5…−87.5 W | hull of the 7,083 `bsee` platform coordinates (26.04–30.20 N / −97.11…−87.76 W) plus a buffer |
| Vessel types | commercial (ITU 30–35, 50–53, 55, 60–89) | data protection, see below |
| Resolution | 5 minutes | volume; the source delivers data filtered to 1 minute |

The 5-minute thinning is documented in the ontology: between two messages there is an
unobserved gap. "Where was the vessel at 12:03?" cannot be answered from these data, only
from the reports around it. The time stamp kept is that of the first report in each
5-minute bucket (not snapped to the grid). Distances travelled derived from successive
points are lower bounds. Without thinning there would be about 64 million rows with the
same content.

## Data protection filter

The raw data contain class B transponders in recreational and small craft. For a privately
held boat, the combination of MMSI, self-chosen vessel name and a gapless movement trace can
be related to a person: the name is often that of the owner or the owner's family, and the
trace shows when they were where. This is not acceptable for a publicly released benchmark,
even though the source is CC0.

The filter is an allow-list: retained are 30–35, 50–53, 55 and 60–89 (cargo, tanker,
tug/supply, passenger, fishing, pilot, SAR, government vessels). Everything else is dropped:
for privacy 36 (Sailing), 37 (Pleasure craft) and 40–49 (high-speed craft), and as a side
effect of the allow-list also unknown (0), 1–29 (incl. 20–29 wing-in-ground), 38–39, 54,
56–59 and 90–99 ("other type"). Class B transponders are not filtered as such (479 of 4,441
vessels carry class B).

Share of the dropped types, measured on one raw day (`AIS_2023_01_15.zip`, 8,092,890
national reports, 2,635,724 inside the box): kept 2,108,492 reports / 2,591 vessels; 90–99
"other" 243,394 / 474 (of which type 90: 229,397 / 455); 38–39, 54, 56–59 and codes outside
the list 160,714 / 156; 36–37 81,651 / 312; unknown (0) 31,138 / 50; 1–29 9,968 / 15; 40–49
367 / 1. Within that day no kept vessel reported two different non-zero lengths (35 reported
different drafts). In the offshore context of the Gulf this is the relevant set in any case:
platform supply runs under 31/32/52.

In addition, an MMSI rule applies (nine digits, leading 2–7), which removes dummy
identifiers and shore stations.

## Reuse of vocabularies

Of the 4 core concepts, 3 are mapped onto standard vocabularies.

| Vocabulary | Use | Terms |
|---|---|---|
| SKOS | code list: `Concept`, `ConceptScheme`, `prefLabel`, `notation`, `broader`, `inScheme`, `scopeNote` | 7 |
| GeoSPARQL 1.1 | `geo:Feature`, `geo:Geometry`, `geo:Point`, `geo:hasGeometry`, `geo:asWKT`, `geo:wktLiteral` | 6 |
| OWL-Time | `time:Interval`, `time:Instant`, `time:hasBeginning`, `time:hasEnd`, `time:inXSDDateTime`, `time:hasTime` | 6 |
| SOSA | `sosa:Observation`, `sosa:hasFeatureOfInterest`, `sosa:resultTime` | 3 |
| QUDT | units (knots, degrees, metres) | 4 |
| Reused in total | | 26 (43 %) |
| own (`ais:`) | 5 classes + 30 properties for AIS specifics (MMSI, SOG/COG/heading, NavStatus, trajectory metrics) | 35 (57 %) |

`ais:PositionReport` is both a `sosa:Observation` and a `geo:Feature`, and both sides can be
queried: check 11 counts all 19,057,583 messages via SOSA predicates alone, without any
`ais:` predicate. The core concepts observation, geometry and time interval map onto SOSA,
GeoSPARQL and OWL-Time; only `ais:Vessel` is an own term, because "vessel" occurs in none of
the reused vocabularies.

### datAcron: licence checked, not imported

The maritime trajectory ontology datAcron has a permissive licence (CC BY 3.0, expressly
also for the RDF serialisation). It is not imported, for two technical reasons:

1. No retrievable artefact: the namespace IRI and all candidate files return 404; only the
   HTML specification exists.
2. DUL dependency: datAcron imports DOLCE Ultra-Lite, whose axiomatisation lies far outside
   OWL 2 QL (Ontop's profile).

datAcron serves as a conceptual template and is cited. Details in
[ATTRIBUTION.md](ATTRIBUTION.md) and [MODELING.md](MODELING.md).

## Geometry without PostGIS

The PostgreSQL backend has no PostGIS. Consequences:

- Location is stored as `lat`/`lon DOUBLE PRECISION` with a B-tree index on `(lat, lon)`
  instead of a geometry column with GIST.
- The proximity join uses bounding-box arithmetic plus a Haversine recomputation
  (`verify_sparql.py`, check 15) instead of `ST_DWithin`.
- `geo:asWKT` is materialised at load time (column `wkt`), not built in the mapping via
  CONCAT, because nested expressions over template IRIs are slow in Ontop. This keeps it a
  plain column projection.

`geo:asWKT` is typed `geo:wktLiteral` and, as GeoSPARQL requires, attached to a separate
`geo:Geometry` (not to the feature).

With Ontop 5.4.0, the geometry representation works: 2,000 sampled WKT strings are well
formed, and the `lon lat` ordering is correct (check 7 compares every WKT against the
individual columns). Geometry functions do not: `geof:distance` fails with
`SQLSerializationException: Only DBFunctionSymbols must be provided to a
SQLTermSerializer`. Ontop translates `geof:*` into SQL functions of the backend, and without
PostGIS there is nothing to map them onto. Check 13 reports this as a finding, not as an
error.

The proximity join is therefore written as arithmetic in the `FILTER` (comparisons on
`ais:latitude` / `ais:longitude`), which Ontop can serialise. With PostGIS in the backend the
data would support `geof:distance` without any change to the model.

## The geo join to `bsee`

Of the 7,083 `bsee` platforms with coordinates, the following had at least one vessel
position in January 2023 within a radius of:

| Radius | Platforms with traffic | Share |
|---|---|---|
| 0.5 km | 4,727 | 66.7 % |
| 1 km | 5,976 | 84.4 % |
| 2 km | 6,641 | 93.8 % |
| 5 km | 7,005 | 98.9 % |
| 10 km | 7,074 | 99.9 % |

(Haversine distance, computed against all 19.1 million positions.)

The join is purely geometric: there is no shared key, authority or identifier. "Which
vessels were near platform X" can be answered only via coordinates, and "near" has no fixed
radius. Each radius in the table is a defensible reading of the same question, and the
answer sets range from 66.7 % (0.5 km) to 99.9 % (10 km) of the platforms.

## Ambiguity in the data

- "Near" has no canonical radius: 66.7 % / 84.4 % / 98.9 % depending on the reading (see
  above).
- "The voyage" of a vessel: the daily cut of the trajectory is a convention. A voyage across
  midnight falls into two `ais:Trajectory`. With 4,441 vessels and 79,890 daily trajectories
  this affects most of the longer voyages.
- Vessel type is self-declared. The column `type_variants` counts how many different types a
  vessel reported during the month; no vessel reported more than one. The inconsistency lies
  between vessels: the same kind of supply vessel sails, depending on the operator, as 31
  ("Towing"), 52 ("Tug") or 33 ("Dredging/underwater ops"). A question about "the supply
  vessels" therefore does not map onto a single code.
- IMO number for only 2,516 of 4,441 vessels (56.7 %). The only stable vessel identifier is
  missing for 43 %, so questions about "the same vessel" across datasets cannot be answered
  reliably for this part.
- `draft` is not master data but depends on the loading state; an average over the column
  requires interpretation.
- Navigation status is poorly maintained; "moored" at 12 knots occurs.
- Special values: SOG 102.3 / COG 360 / heading 511 mean "not available". They become NULL
  at load time, because they would otherwise distort every average (checks 8 and 9 test
  this).
- Flag state is not in the source; it is derived from the MMSI (see
  [MODELING.md](MODELING.md), §10).

## Notes

- Licence CC0 1.0, together with the NCEI citation request and "Not for navigation"; see
  [ATTRIBUTION.md](ATTRIBUTION.md).
- The master data are not a register: all fields apart from the MMSI are self-declared. No
  free register of ship owners exists (the USCG NVDC has not published owner names since
  2018), so a `gleif` join on ship owners is not possible.
- The MMSI is not a stable vessel identifier (it is tied to the flag, not to the vessel). The
  IMO number would be stable, but only part of the fleet transmits it.
- Rebuild: [`data/DOWNLOAD.md`](data/DOWNLOAD.md).
