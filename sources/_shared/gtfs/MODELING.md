# _shared/gtfs — modelling notes

## Modelling rationale and data caveats

The ontology itself carries neutral definitions only. The notes below record modelling
rationale and data-quality caveats that are kept out of the served ontology so that they are
not visible to a system under evaluation. Subject IRIs are given in full.

- `http://vocab.gtfs.org/terms-ext#EmissionProfile` (`gtfs-ext.ttl`): Emission
  characteristics of a line. Comes from HSL's own file `emissions.txt` (not part of the GTFS
  standard). For electric modes of transport (tram, metro, train),
  `avg_co2_per_vehicle_per_km` is 0: the electricity mix is not included. This is not a data
  error but a system-boundary choice of the publisher (tank-to-wheel instead of
  well-to-wheel). A question about "the CO2 footprint of a line" therefore has two legitimate
  readings.
- `http://vocab.gtfs.org/terms-ext#avgCo2PerVehicleKm` (`gtfs-ext.ttl`): 0 under electric
  operation; electricity mix not included.
- `http://vocab.gtfs.org/terms-ext#avgPassengerCount` (`gtfs-ext.ttl`): Average
  occupancy. Only together with `avgCo2PerVehicleKm` can CO2 per passenger-km be derived; the
  source does not provide that figure, it must be calculated. Range `xsd:double` (HSL
  publishes fractional values such as 1.5 for the M-bus lines).
- `http://vocab.gtfs.org/terms-ext#vehicleType` (`gtfs-ext.ttl`): Vehicle type at the
  stop (HSL and Entur record this on stops). The standard defines `route_type` only at the
  line level. A stop can therefore carry a type that differs from that of the lines serving
  it, a genuine source-side inconsistency.

## Extension terms (section 5 of `gtfs-ext.ttl`)

- `gtfsx:vehicleRouteType`: vehicle type of a stop as a route-type concept.
- `gtfsx:digistopId`.
- `gtfsx:Area` and `gtfsx:inArea`: GTFS `areas.txt` / `stop_areas.txt`.
- `gtfsx:fareRoute`: `gtfs:route` has domain `gtfs:Trip` and cannot be used on a fare rule.
- Translation properties `gtfsx:translatedTable`, `gtfsx:translatedField`,
  `gtfsx:translatedValue`, `gtfsx:translatedRecordId`, `gtfsx:translatedRecordSubId`,
  `gtfsx:translationOf`.
- `gtfsx:routeShortName` (section 1): the line short name from HSL's `emissions.txt`, set on
  the emission profile. It has no domain, so it types nothing; for 28 HSL profiles whose route
  is absent from `routes.txt` it is the only readable line name.

## Other notes

- The GTFS ontology (`endpoints/gtfs/gtfs.ttl`) declares `gtfs:dateAddition` and
  `gtfs:exactTimes`, which the Madrid mapping uses.
- A coded value is stated as an IRI that the mapping builds from the code, in the namespace of
  the GTFS vocabulary: `gtfs:RouteType_<code>`, `gtfs:ExceptionType_<code>`,
  `gtfs:PickupType_<code>`, `gtfs:DropOffType_<code>`, `gtfs:LocationType_<code>`,
  `gtfs:TransferType_<code>` and `gtfs:WheelchairBoardingStatus_<code>` in HSL and Entur, in
  HSL also `gtfs:BikesAllowed_<code>`, `gtfs:PaymentMethod_<code>`, `gtfs:Timepoint_<code>` and
  `gtfs:TransfersAllowed_<code>`; Madrid has `gtfs:ExceptionType_<code>` only. These IRIs are
  not terms of the GTFS vocabulary. The vocabulary defines named individuals such as `gtfs:Bus`
  and `gtfs:Subway` for the basic route types only, and most routes carry an extended route
  type (e.g. 701): 35 of the 467 routes of HSL have a basic one.
- Code values in all three feeds carry their GTFS meaning as `rdfs:label` (`@en`) and the code
  as `skos:notation`, produced by label maps over a constant `VALUES` table in each mapping
  (no data scan).
