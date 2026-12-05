# GTFS Madrid — Madrid metro timetable

Public transit timetable in GTFS format (General Transit Feed
Specification): routes, trips, stops, departure times, service days and track
geometry of the Madrid underground. From GTFS-Madrid-Bench.
63,241 rows across 10 tables. Feed version 2017-06-29, service period
2017-06-29 – 2018-06-29: all timetable answers refer to that period.

The dataset covers the transport domain. With [`gtfs_entur`](../gtfs_entur/)
(Norway) and [`gtfs_hsl`](../gtfs_hsl/) (Helsinki) it is one of three GTFS feeds
in the data space: same structure, different cities, which can make questions
about "the" transit network ambiguous.

## What the data covers

| Class | Meaning |
|---|---|
| `Agency` | the transit operator |
| `Route` | a line |
| `Trip` | one particular run along a route |
| `Stop` | a stop |
| `StopTime` | arrival/departure of a trip at a stop |
| `Service`, `CalendarRule`, `CalendarDateRule` | which days service runs |
| `Frequency` | headway intervals |
| `Shape`, `ShapePoint` | geographic track geometry |
| `Feed` | the dataset itself |

Largest tables: `shapes` (58,540; geometry points are 93% of all rows),
`stop_times` (2,364), `stops` (1,262), `frequencies` (855), `trips` (130),
`calendar_dates` (70).

The vocabulary is the official GTFS vocabulary
(`http://vocab.gtfs.org/terms#`), adapted for OWL2QL per the attribution.

## Mapping notes

`endpoints/gtfs/gtfs.r2rml.ttl` is the GTFS-Madrid-Bench mapping; every column
of the ten tables is mapped. The loaded database matches the MySQL dump of
gtfs-bench row for row.

- Code values: route type, location type, pickup/drop-off
  type and wheelchair accessibility are IRIs
  (`http://transport.linkeddata.es/resource/RouteType/1` …); each carries its
  GTFS meaning as `rdfs:label` and the code as `skos:notation`. The same
  wheelchair IRIs serve stops (boarding) and trips (accessible vehicle).
- Calendar exceptions carry `gtfs:exceptionType` (`gtfs:ExceptionType_1`
  added, `gtfs:ExceptionType_2` removed; the source stores 1/0) in addition
  to the boolean `gtfs:dateAddition`, and `gtfs:date` (a subproperty of
  `dct:date`). Calendar rules and date rules point to their service with
  `gtfs:service`.
- Booleans are canonical (`true`/`false`): weekday flags,
  `gtfs:dateAddition`, `gtfs:exactTimes`, so a SPARQL query for `true`
  matches them.
- Time zone uses the vocabulary term `gtfs:timezone`.
- Data caveats: `gtfs:Stop` covers all location types: 239 stations, 734
  entrances, 289 platforms/stops; counting "stops" without a location type
  mixes them. Service is frequency-based: the 130 trips are templates, the
  actual departures follow from the 855 `gtfs:Frequency` windows
  (`gtfs:headwaySeconds`). `exact_times` is empty in the source.
- The SKOS code-list file of the original benchmark is not loaded into the
  endpoint; it does not parse (prefix `dc:` undeclared).
- Verification: `mapping/verify_sparql.py`, 26 checks (SPARQL against
  SQL, endpoint `:18151`).

## Sources of this description

1. [`ATTRIBUTION.md`](./ATTRIBUTION.md) in this directory: source
   ([oeg-upm/gtfs-bench](https://github.com/oeg-upm/gtfs-bench), Madrid metro
   GTFS), licences, the vocabulary `vocab.gtfs.org/terms#` and the
   MySQL → PostgreSQL conversion.
2. The ontology and mapping: the class names above.
3. `SELECT count(*)` against the loaded database: every row count is
   measured.
4. [GTFS-Madrid-Bench](https://github.com/oeg-upm/gtfs-bench) and the
   accompanying paper *"GTFS-Madrid-Bench: A benchmark for virtual knowledge
   graph access in the transport domain"* (Journal of Web Semantics): the
   data derive from the GTFS feed of the Madrid underground network and the
   benchmark targets virtual knowledge graph access.

Not included: the benchmark's scaling factors and alternative formats
(CSV/JSON/XML/MongoDB); only the relational variant is present here, at the
size measured above.

## Licence

Two layers, see [`ATTRIBUTION.md`](./ATTRIBUTION.md): the benchmark repository,
conversion and mapping are Apache License 2.0; the timetable data are © CRTM and
follow CRTM's open-data licence (attribution "Powered by CRTM", share-alike for the
raw data, update metadata kept).
