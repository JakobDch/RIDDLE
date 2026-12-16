# -*- coding: utf-8 -*-
"""Verifies the HSL VKG via SPARQL against the SQL truth."""
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18124/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="gtfs_hsl",
          user="riddle", password="riddle")

PFX = """
PREFIX gtfs:  <http://vocab.gtfs.org/terms#>
PREFIX gtfsx: <http://vocab.gtfs.org/terms-ext#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX foaf:  <http://xmlns.com/foaf/0.1/>
PREFIX dct:   <http://purl.org/dc/terms/>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=1200)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:9d}  SQL={n_sql:9d}")
    return ok


print("=" * 94)
print("HSL Helsinki — STRUCTURAL VERIFICATION  (SPARQL via Ontop vs. SQL truth)")
print("=" * 94)
ok = True

ok &= check("Agencies",
            "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a gtfs:Agency }",
            "SELECT COUNT(*) FROM agency")
ok &= check("Routes",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gtfs:Route }",
            "SELECT COUNT(*) FROM routes")
ok &= check("Trips",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:Trip }",
            "SELECT COUNT(*) FROM trips")
ok &= check("Stops",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a gtfs:Stop }",
            "SELECT COUNT(*) FROM stops")
ok &= check("Stop times (volume part)",
            "SELECT (COUNT(DISTINCT ?st) AS ?c) WHERE { ?st a gtfs:StopTime }",
            "SELECT COUNT(*) FROM stop_times")
ok &= check("Calendar rules",
            "SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE { ?c2 a gtfs:CalendarRule }",
            "SELECT COUNT(*) FROM calendar")
ok &= check("Calendar exceptions",
            "SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE { ?c2 a gtfs:CalendarDateRule }",
            "SELECT COUNT(*) FROM calendar_dates")

# Fares (Fares v1)
print("-" * 94)
ok &= check("Fare classes (Fares v1)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a gtfs:FareClass }",
            "SELECT COUNT(*) FROM fare_attributes")
ok &= check("Fare rules",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a gtfs:FareRule }",
            "SELECT COUNT(*) FROM fare_rules")
ok &= check("Fares with price (gtfsx, the standard has none)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f gtfsx:farePrice ?p }",
            "SELECT COUNT(*) FROM fare_attributes WHERE price IS NOT NULL")

# Emissions: the link to the LCA cluster
print("-" * 94)
ok &= check("Emission profiles (HSL-specific file)",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gtfsx:EmissionProfile }",
            "SELECT COUNT(*) FROM emissions")
ok &= check("Routes with emission profile",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r gtfsx:hasEmissionProfile ?e }",
            "SELECT COUNT(DISTINCT route_id) FROM emissions")
# the system boundary case: electric modes are at 0
ok &= check("  of which with CO2 = 0 (electric, electricity mix missing)",
            """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
                 ?e a gtfsx:EmissionProfile ; gtfsx:avgCo2PerVehicleKm ?v .
                 FILTER(?v = 0) }""",
            "SELECT COUNT(*) FROM emissions WHERE avg_co2_per_vehicle_per_km = 0")
ok &= check("  of which with CO2 > 0 (combustion)",
            """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
                 ?e a gtfsx:EmissionProfile ; gtfsx:avgCo2PerVehicleKm ?v .
                 FILTER(?v > 0) }""",
            "SELECT COUNT(*) FROM emissions WHERE avg_co2_per_vehicle_per_km > 0")

# Translations: the bilingual axis
print("-" * 94)
ok &= check("Translations in total",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:Translation }",
            "SELECT COUNT(*) FROM translations")
ok &= check("Stops with name (Finnish, original version)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s a gtfs:Stop ; rdfs:label ?l . FILTER(lang(?l) = 'fi') }""",
            "SELECT COUNT(*) FROM stops WHERE stop_name IS NOT NULL")
ok &= check("Stops with TWO name versions (ambiguity case)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s a gtfs:Stop ; rdfs:label ?fi , ?sv .
                 FILTER(lang(?fi) = 'fi' && lang(?sv) = 'sv') }""",
            """SELECT COUNT(DISTINCT s.stop_id) FROM stops s
               JOIN translations t ON t.table_name='stops'
                 AND t.field_name='stop_name' AND t.field_value = s.stop_name""")
ok &= check("  of which with Swedish version",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s a gtfs:Stop ; rdfs:label ?l . FILTER(lang(?l) = 'sv') }""",
            """SELECT COUNT(DISTINCT s.stop_id) FROM stops s
               JOIN translations t ON t.table_name='stops'
                 AND t.field_name='stop_name' AND t.field_value = s.stop_name
               WHERE t.language='sv'""")

# Relationships
print("-" * 94)
ok &= check("Trips with route link",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:Trip ; gtfs:route ?r }",
            "SELECT COUNT(*) FROM trips WHERE route_id IS NOT NULL")
ok &= check("Stops with parent station",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s gtfs:parentStation ?p }",
            """SELECT COUNT(*) FROM stops
               WHERE parent_station IS NOT NULL AND parent_station <> ''""")
ok &= check("Trips with block (from trips2)",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t gtfs:block ?b }",
            "SELECT COUNT(DISTINCT trip_id) FROM trips2 WHERE block_id IS NOT NULL")

# Aggregation
print("-" * 94)
r = sparql("""SELECT (SUM(?v) AS ?c) WHERE {
                ?e a gtfsx:EmissionProfile ; gtfsx:avgCo2PerVehicleKm ?v }""")
s = sql("SELECT SUM(avg_co2_per_vehicle_per_km) FROM emissions")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) < 1e-6
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Sum CO2 per vehicle-km (aggregation)':56s} "
      f"SPARQL={a:.2f}  SQL={b:.2f}")
ok &= agg


# Identifiers, code values, shapes, areas and translations
print("-" * 94)
C = lambda body: f"SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {{ {body} }}"
ok &= check("calendar rules running on Tuesdays (boolean true)", C("?x gtfs:tuesday true"),
            "SELECT COUNT(*) FROM calendar WHERE tuesday = 1")
ok &= check("calendar rules not running on Sundays (boolean false)", C("?x gtfs:sunday false"),
            "SELECT COUNT(*) FROM calendar WHERE sunday = 0")
ok &= check("services linked to their rules", C("?s gtfs:serviceRule ?x"),
            "SELECT (SELECT COUNT(*) FROM calendar) + (SELECT COUNT(*) FROM calendar_dates)")
ok &= check("routes with a labelled route type", C("?x a gtfs:Route ; gtfs:routeType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM routes")
ok &= check("  of which bus routes (route type 7xx)",
            C("?x gtfs:routeType ?t . FILTER(STRSTARTS(STR(?t), STR(gtfs:RouteType_7)))"),
            "SELECT COUNT(*) FROM routes WHERE route_type BETWEEN 700 AND 799")
ok &= check("stations (location type 1)", C("?x gtfs:locationType gtfs:LocationType_1"),
            "SELECT COUNT(*) FROM stops WHERE location_type = 1")
ok &= check("stops: wheelchair boarding not possible", C("?x a gtfs:Stop ; gtfs:wheelchairAccessible gtfs:WheelchairBoardingStatus_2"),
            "SELECT COUNT(*) FROM stops WHERE wheelchair_boarding = 2")
ok &= check("stops with vehicle type as route type", C("?x gtfsx:vehicleRouteType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM stops WHERE vehicle_type IS NOT NULL")
ok &= check("trips allowing bicycles", C("?x gtfs:bikesAllowed gtfs:BikesAllowed_1"),
            "SELECT COUNT(*) FROM trips WHERE bikes_allowed = 1")
ok &= check("trips in direction 1", C("?x gtfs:direction 1"),
            "SELECT COUNT(*) FROM trips WHERE direction_id = 1")
ok &= check("shapes", C("?x a gtfs:Shape"), "SELECT COUNT(DISTINCT shape_id) FROM shapes")
ok &= check("shape points of shapes used by route 1001 trips",
            C("?t gtfs:route <https://transport.hsl.fi/route/1001> ; gtfs:shape ?s . ?s gtfs:shapePoint ?x"),
            "SELECT COUNT(*) FROM shapes WHERE shape_id IN (SELECT shape_id FROM trips WHERE route_id = '1001')")
ok &= check("stop times of route 1001 without drop off (first stops)",
            C("?t gtfs:route <https://transport.hsl.fi/route/1001> . ?x gtfs:trip ?t ; gtfs:dropOffType gtfs:DropOffType_1"),
            "SELECT COUNT(*) FROM stop_times WHERE trip_id IN (SELECT trip_id FROM trips WHERE route_id = '1001') AND drop_off_type = 1")
ok &= check("timepoints with exact times on route 1001",
            C("?t gtfs:route <https://transport.hsl.fi/route/1001> . ?x gtfs:trip ?t ; gtfs:timepoint gtfs:Timepoint_1"),
            "SELECT COUNT(*) FROM stop_times WHERE trip_id IN (SELECT trip_id FROM trips WHERE route_id = '1001') AND timepoint = 1")
ok &= check("areas", C("?x a gtfsx:Area ; foaf:name ?n"), "SELECT COUNT(*) FROM areas")
ok &= check("stops assigned to an area", C("?x gtfsx:inArea ?a"), "SELECT COUNT(DISTINCT stop_id) FROM stop_areas")
ok &= check("fare zones", C("?x a gtfs:Zone"), "SELECT COUNT(DISTINCT contains_id) FROM fare_rules")
ok &= check("fare rules for a route", C("?x gtfsx:fareRoute ?r"), "SELECT COUNT(*) FROM fare_rules WHERE route_id IS NOT NULL")
ok &= check("fares paid on board", C("?x gtfs:paymentMethod gtfs:PaymentMethod_0"),
            "SELECT COUNT(*) FROM fare_attributes WHERE payment_method = 0")
ok &= check("feed", C("?x a gtfs:Feed ; gtfs:startDate ?d ; gtfs:version ?v"), "SELECT COUNT(*) FROM feed_info")
ok &= check("transfers with type", C("?x gtfs:transferType ?t"), "SELECT COUNT(*) FROM transfers WHERE transfer_type IS NOT NULL")
ok &= check("translations of stop names", C("?x gtfsx:translatedField 'stop_name'"),
            "SELECT COUNT(*) FROM translations WHERE field_name = 'stop_name'")
ok &= check("headsign translations linked to stop times of route 1002",
            C("?t gtfs:route <https://transport.hsl.fi/route/1002> . ?st gtfs:trip ?t . ?x gtfsx:translationOf ?st"),
            """SELECT COUNT(*) FROM translations WHERE table_name = 'stop_times' AND record_id IN
               (SELECT trip_id FROM trips WHERE route_id = '1002')""")
r = sparql("SELECT (SUM(?v) AS ?c) WHERE { ?e a gtfsx:EmissionProfile ; gtfsx:avgPassengerCount ?v }")
a, b = float(r[0]["c"]["value"]), float(sql("SELECT SUM(avg_passenger_count) FROM emissions")[0][0])
print(f"[{'OK ' if abs(a - b) < 1e-6 else 'MISMATCH'}] {'sum of average passenger counts (fractional values)':56s} SPARQL={a:.1f}  SQL={b:.1f}")
ok &= abs(a - b) < 1e-6

# Route short name on the emission profile
print("-" * 94)
ok &= check("route short names on emission profiles (untyped COUNT(*))",
            "SELECT (COUNT(*) AS ?c) WHERE { ?e gtfsx:routeShortName ?n }",
            "SELECT COUNT(route_short_name) FROM emissions")
ok &= check("emission profiles with a route short name",
            C("?x a gtfsx:EmissionProfile ; gtfsx:routeShortName ?n"),
            "SELECT COUNT(*) FROM emissions WHERE route_short_name IS NOT NULL")
ok &= check("  of which route not in routes.txt (route IRI untyped)",
            C("?r gtfsx:hasEmissionProfile ?x . ?x gtfsx:routeShortName ?n . FILTER NOT EXISTS { ?r a gtfs:Route }"),
            "SELECT COUNT(*) FROM emissions e LEFT JOIN routes r USING (route_id) WHERE r.route_id IS NULL")
ok &= check("emission profiles of line '147' with CO2 = 1300 g",
            C("?x gtfsx:routeShortName '147' ; gtfsx:avgCo2PerVehicleKm ?v . FILTER(?v = 1300)"),
            "SELECT COUNT(*) FROM emissions WHERE route_short_name = '147' AND avg_co2_per_vehicle_per_km = 1300")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
