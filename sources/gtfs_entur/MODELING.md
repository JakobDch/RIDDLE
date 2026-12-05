# `gtfs_entur` — modelling

The feed covers many operators and a large volume: the same standard as Madrid
and HSL, but aggregated nationwide, which makes it a structurally different task.

## Data

Entur feed of 2026-11-06 (fetch date; `feed_info` has no version), all ten
files loaded row for row.

| Table | Rows | |
|---|---|---|
| `shapes` | 35,934,373 | trip geometry (26,807 shapes) |
| `stop_times` | 9,220,245 | volume part |
| `trips` | 382,197 | |
| `calendar_dates` | 270,138 | 104× more than `calendar` |
| `stops` | 141,679 | nationwide |
| `transfers` | 75,277 | all trip-level |
| `routes` | 4,049 | |
| `calendar` | 2,594 | |
| `agency` | 67 | Madrid and HSL have 1 each |
| `feed_info` | 1 | |
| Total | 46,030,620 | |

## Ontology

As with `gtfs_hsl`: the official Linked GTFS reused unchanged, plus the
shared `_shared/gtfs/gtfs-ext.ttl`. From that file Entur needs only
`vehicleType` and `originTrip`; `EmissionProfile` is used by HSL only.

## The three core contrasts

### 1. 67 operators in one feed

Madrid: 1 agency. HSL: 1 agency. Entur: 67, across 4,049 routes.

"Who operates route X?" has several possible answers in Norway and one elsewhere.
This is structurally the same effect as the four operator roles in `nsta` compared
with `npd`, except that here the ambiguity arises from the scope of the feed, not
from the schema.

### 2. Exceptions outnumber the rules

| Feed | `calendar` | `calendar_dates` | Ratio |
|---|---|---|---|
| Madrid | 5 | 70 | 1:14 (all 5 services have a weekly rule; the dates only adjust it) |
| HSL | 8,393 | 148 | 57:1 (the rule dominates) |
| Entur | 2,594 | 270,138 | 1:104 (the exception dominates) |

"Does route X run on day Y?" cannot be answered for Norway without the
exception table: 6,233 of its 8,827 services exist only in `calendar_dates`.
In Madrid the dates also outnumber the rules, but every one of the 5 services
has a weekly rule in `calendar` that the 70 dates only adjust. A query on
`calendar` alone therefore gives wrong answers for Norway.

### 3. Transfers at trip level

The official vocabulary knows only `originStop`/`destinationStop`, that is,
transfers between stops. Entur additionally carries `from_trip_id`/`to_trip_id`
and ties the transfer to concrete trips. The shared extension defines
`gtfsx:originTrip` for this.

## Observations

- `shapes.txt` is 2.40 GB, 72 % of the uncompressed feed, and contains
  only polyline support points. It is loaded (streamed) and mapped
  through the shapes add-on (see below); the shapes table alone is 5.3 GB in
  PostgreSQL. The fetcher writes a slim zip without it by default (for a
  lighter build); `--keep-shapes` keeps the full zip.
- `gtfs:routeType` is an ObjectProperty with `range skos:Concept`;
  the numeric value appears as an IRI, not as a literal, because Ontop rejects
  a literal with `MappingOntologyMismatchException`. The same applies to
  `gtfs:locationType`, `gtfs:exceptionType` and `gtfs:transferType`.
- `frequencies` is missing (as in all feeds except Madrid).
- `location_type` is mostly empty: 90,502 of the 141,679 stops are
  quays without a type; the 51,177 stations carry type 1. Relevant for
  counting questions.

## Mapping

- Mapped: agency id and web page; feed info (`gtfs:Feed`); route id,
  description, URL and text colour; trip id; stop description, wheelchair
  boarding and vehicle type as route type (`gtfsx:vehicleRouteType`);
  stop-time headsign, pickup/drop-off type and distance travelled (metres);
  all seven weekday flags; `gtfs:serviceRule` from a service to its rules;
  the origin and destination trip of a transfer (`gtfsx:originTrip`,
  `gtfsx:destinationTrip`).
- Services from both tables. `gtfs:Service` is typed from `calendar`
  and `calendar_dates`: 6,233 services exist only in `calendar_dates`, and
  335,613 of the 382,197 trips refer to such a service (8,827 services in
  total).
- Code values (route type, location type, wheelchair, pickup/drop-off,
  exception and transfer type) carry their GTFS meaning as `rdfs:label` and
  the code as `skos:notation`. Route types are the extended (HVT) codes, e.g.
  `gtfs:RouteType_1014` "passenger high-speed ferry service"; the label table
  covers every route type and stop vehicle type in the feed (29 route type
  codes, including 1001 "international car ferry service").
- Booleans (weekday flags) are `true`/`false`, matching the
  `xsd:boolean` range of the vocabulary.
- Not mapped:
  `trips.wheelchair_accessible` and `stops.stop_timezone` (empty in the
  source), `seq` row counters.
- Data caveats: `pickup_type`/`drop_off_type` are set only where they
  differ from the default (empty = regularly scheduled); `transfer_type` is
  empty for 2,244 transfers (GTFS: recommended transfer point); 51,177 of the
  141,679 stops are stations (location type 1), the rest are quays without a
  location type.
- All ten files load row for row (row counts equal the line counts of the
  zip).

## Shapes add-on

- Mapping: the shapes maps in `endpoints/gtfs_entur/gtfs_entur.r2rml.ttl`
  map exactly as
  `gtfs_hsl`: `gtfs:Shape` (`…/shape/{shape_id}`) with `gtfs:shapePoint` to
  `gtfs:ShapePoint` (`…/shapepoint/{shape_id}/{shape_pt_sequence}`), which
  carries `geo:lat`, `geo:long`, `gtfs:pointSequence` and
  `gtfs:distanceTraveled` (metres); the trip link `gtfs:shape` comes from
  `trips.shape_id` in a separate map on the trip IRI. The shapes need no
  ontology terms beyond the vocabulary.
- Loading: `load_entur.py --with-shapes --zip <full zip>` loads the other
  nine files through the shared loader and streams `shapes.txt` with the
  shared loader's types and conversion (the shared loader itself holds a
  file in memory and needs > 13 GB for shapes). PostgreSQL enforces the key
  (`shape_id`, `shape_pt_sequence`); index on `trips.shape_id`.
- Data: 35,934,373 shape points (= lines of
  `shapes.txt`, no duplicate), 26,807 shapes; 368,287 of the 382,197 trips
  carry a `shape_id` and all of them resolve (26,533 shapes used, 274
  unused). `shapes` table 5.3 GB in PostgreSQL (3.2 GB heap + 2.1 GB key
  index), database 7.7 GB in total.
- Doubly mapped predicates: untyped counts include both sources:
  `geo:lat`/`geo:long` 36,076,052 = stops + shape points,
  `gtfs:distanceTraveled` 44,933,161 = stop times + shape points.
- Cost: `COUNT(DISTINCT)` over all shape-point IRIs takes many minutes,
  hence the verify script counts shape points with `COUNT(*)` over the one
  typing map. Measured latency: polyline of one Oslo line 1
  trip (1,580 points) 0.7–1.2 s; shape lengths of the 15 shapes of Oslo
  line 1 (MAX of `distanceTraveled` per shape) 6.3 s.

## Checking

40 checks (`mapping/verify_sparql.py --with-shapes`, endpoint `:18125`,
29 core + 11 shapes checks, 3.5 min), including the operator
fan-out, the calendar ratio, a join over 9.2 million stop times, the shape
points and the doubly mapped coordinate and distance predicates.
