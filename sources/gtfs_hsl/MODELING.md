# `gtfs_hsl` — Modelling

The feed is the GTFS counterpart to Madrid with more content columns, and it
links mobility with LCA.

## Data

| Table | Rows | |
|---|---|---|
| `stop_times` | 11,068,722 | bulk of the volume |
| `translations` | 870,165 | Swedish only (`sv`) |
| `shapes` | 539,390 | geometry |
| `trips` / `trips2` | 401,293 each | the same trip, carried twice |
| `calendar` | 8,393 | |
| `stops` | 8,384 | |
| `stop_areas` | 8,263 | |
| `areas` | 4,722 | |
| `routes` | 467 | |
| `emissions` | 433 | CO₂/vehicle-km (not GTFS standard) |
| `fare_rules` / `fare_attributes` | 31 / 10 | Fares v1 |
| `calendar_dates` / `transfers` / `agency` / `feed_info` | 148 / 4 / 1 / 1 | |
| Total | 13,311,720 | |

## Ontology: official Linked GTFS reused

`vocab.gtfs.org/terms#` (Colpaert/Byrd) covers nearly all fields with 47
classes / 85 properties, including `FareClass`, `FareRule`, `Zone`,
`Translation`, `Transfer`, `Pathway`, `Level`. It is the same vocabulary as
for the Madrid feed [`gtfs`](../gtfs/) (adapted for OWL 2 QL) and is used
unchanged.

Additions are made only in `../_shared/gtfs/gtfs-ext.ttl`, shared because the
terms apply to all GTFS feeds: `EmissionProfile` + 5 properties,
`farePrice`/`fareCurrency` (absent from the standard), `vehicleType`,
`maxDelay`, `originTrip`.

## `emissions.txt`

433 rows with `avg_co2_per_vehicle_per_km` and `avg_passenger_count` per line.
Standard GTFS has neither emission data nor vehicle consumption figures; with
HSL a join between mobility and CO₂ data (e.g. towards `ghg_factors`) is
possible from the data.

The values are themselves ambiguous: 190 of the 433 lines stand at
`CO₂ = 0` (tram, metro, train; the electricity mix is not included), 243 at
> 0. This is not a data error but a system-boundary choice
(tank-to-wheel instead of well-to-wheel), the same underspecification as in
the LCA datasets. "What is the CO₂ balance of line X?" therefore has two
readings.

In addition, the source gives CO₂ per vehicle-km, whereas a question may ask
for CO₂ per passenger-km. The conversion via `avg_passenger_count` has to be
computed; the source does not provide it.

## Multilingualism

8,211 of 8,384 stops carry a Finnish and a Swedish name. Both are equally
official (Finland is bilingual). "What is stop X called?" is therefore
ambiguous depending on the language, the only case of this kind in the
benchmark.

In the graph both appear as `rdfs:label` with a language tag
(`"Rautatientori"@fi` / `"Järnvägstorget"@sv`). The feed's `translations.txt`
contains Swedish only; the Finnish label is the original `stop_name`. The
mapping also has English label maps, which produce nothing for this feed.

## Observations

- `translations.txt` uses the value-based variant. `record_id` is empty for
  stops/routes/trips (0 of 4,040 rows); the reference runs via `field_value`
  against the original text. The standard permits both. A mapping via
  `record_id` returns zero hits without an error, and a check that compares 0
  with 0 passes; a count of stops with a translated name is therefore checked
  to be non-zero.
- `rr:languageColumn` is not an R2RML term (only RML). Ontop ignores it
  without a warning and produces the labels without a language tag. The
  mapping therefore uses one TriplesMap per language with a constant
  `rr:language`.
- The column `Type` is capitalised. PostgreSQL preserves the spelling
  only in quotation marks; `rr:column "Type"` fails with
  *"The placeholder(s) Type … do(es) not occur in source query"*. The mapping
  uses `rr:sqlQuery` with an alias.
- Property types: `gtfs:block` and `gtfs:zone` are DatatypeProperties
  (mapped as literals), `gtfs:exceptionType` is an ObjectProperty (mapped as
  an IRI); Ontop rejects a mapping whose term type contradicts the ontology.
- `trips2` introduces the same 401,293 trips a second time, only with
  `block_id`. The tables are not merged, since the double listing is a
  property of the source. The trip remains one node; `trips2` only supplies
  the vehicle block (55,954 trips with a block).
- `frequencies` is missing, as in all feeds except Madrid. `gtfs` and
  `gtfs_hsl` therefore contrast headway specifications with individual trips.

## Mapping

Every loaded column with a meaning is mapped (section 9 of
`gtfs_hsl.r2rml.ttl` holds the following):

- Mapped: agency URL/language/phone/fare URL; feed info (`gtfs:Feed`);
  route type, URL and description; trip direction, shape, wheelchair and
  bicycle accessibility; stop description, URL, location type, wheelchair
  boarding, digital display id, vehicle type as route type
  (`gtfsx:vehicleRouteType`); stop-time pickup/drop-off type, distance
  travelled and timepoint; shapes (`gtfs:Shape`, 1,436, with 539,390
  `gtfs:ShapePoint`); all seven weekday flags; `gtfs:serviceRule` from a
  service to its rules; fare payment method, transfers and the route of a
  fare rule (`gtfsx:fareRoute`); fare zones (`gtfs:Zone`); areas
  (`gtfsx:Area`, 4,722) and the stop–area assignment (`gtfsx:inArea`);
  transfer type; for translations the translated table, field, original
  value and record (`gtfsx:translated*`, and `gtfsx:translationOf` to the
  stop time for the 862,244 record-based headsign translations).
- Code values are IRIs `gtfs:<List>_<code>` (as in `gtfs_entur`) with the
  GTFS meaning as `rdfs:label` and the code as `skos:notation`.
- Booleans (weekday flags) are `true`/`false`, matching the
  `xsd:boolean` range of the vocabulary.
- `avg_passenger_count` is DOUBLE PRECISION (e.g. 1.5 for the 68 M-bus
  profiles), and `gtfsx:avgPassengerCount` has range `xsd:double`.
- Not mapped: `trips2` except `block_id` (identical to `trips`
  in every other column, checked row by row), `emissions.agency_id` (the
  single agency), `translations.record_sub_id` for value-based rows (empty),
  `seq` row counters.
- `emissions.route_short_name` is a copy of the route's short name for 405
  profiles; 28 profiles refer to routes absent from `routes.txt`; their only
  readable name is `gtfsx:routeShortName` on the profile
  (`emission/{route_id}`). Their route IRIs carry `gtfsx:hasEmissionProfile`
  but are not typed `gtfs:Route` (no trips in the snapshot).
  Example: route_id 2147, short name "147", C-bus, 1,300 g CO₂/vehicle-km.
- Data caveats: `trips2` repeats every trip; stop times have
  `drop_off_type` 1 at the first and `pickup_type` 1 at the last stop of
  each of the 401,293 trips; 214 stops have the zone `Ei HSL` (outside the
  HSL fare zones); `gtfs:Stop` includes 122 stations (location type 1).

## Check

46 checks (`mapping/verify_sparql.py`, endpoint `:18124`), including the
bilingual stops, the CO₂ zero cases, an aggregation over the emission
values, and the code values, shapes, areas and translations listed above.

## Municipality of a stop

The feed has no field for the municipality of a stop. HSL states it with the
letters in front of the digits of the stop code (`H0016`, `E1234`, `Ka0101`).
`mapping/stop_municipality.sql` puts this convention into the data: it creates
`stop_code_municipality` (18 prefixes) and the view `stop_municipality`; the
mapping states `gtfsx:municipality` (Finnish name) on the 8,262 stop points. The
122 stations have no stop code and no municipality.

The municipality of each prefix is derived from the data: every stop point was
placed in the municipality whose area contains its coordinates (Statistics
Finland, municipal boundaries 1:1,000,000, retrieved 2026-11-13), and per prefix
the municipality holding its stops is named (94.5 % to 100 % of the stops of a
prefix; `La` 2 of 4). The value is HSL's assignment by the code, not the spatial
result: Helsinki 2,623, Espoo 1,807, Kauniainen 73 stop points.
The script leaves the feed tables unchanged; run it again after a reload.
