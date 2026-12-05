# -*- coding: utf-8 -*-
"""Verifies the Entur VKG via SPARQL against the SQL truth."""
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18125/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="gtfs_entur",
          user="riddle", password="riddle")
# Optional: --endpoint URL / --pg-port N for another build,
# --with-shapes adds the checks of the shapes maps.
if "--endpoint" in sys.argv:
    EP = sys.argv[sys.argv.index("--endpoint") + 1]
if "--pg-port" in sys.argv:
    PG["port"] = int(sys.argv[sys.argv.index("--pg-port") + 1])
WITH_SHAPES = "--with-shapes" in sys.argv

PFX = """
PREFIX gtfs:  <http://vocab.gtfs.org/terms#>
PREFIX gtfsx: <http://vocab.gtfs.org/terms-ext#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX foaf:  <http://xmlns.com/foaf/0.1/>
PREFIX dct:   <http://purl.org/dc/terms/>
PREFIX geo:   <http://www.w3.org/2003/01/geo/wgs84_pos#>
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
print("Entur Norway — STRUCTURAL VERIFICATION  (SPARQL via Ontop vs. SQL truth)")
print("=" * 94)
ok = True

# 67 agencies instead of one
ok &= check("Agencies (Madrid and HSL have 1 each!)",
            "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a gtfs:Agency }",
            "SELECT COUNT(*) FROM agency")
ok &= check("Routes",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gtfs:Route }",
            "SELECT COUNT(*) FROM routes")
ok &= check("Routes with agency link",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gtfs:Route ; gtfs:agency ?a }",
            "SELECT COUNT(*) FROM routes WHERE agency_id IS NOT NULL")
ok &= check("Agencies that actually run routes",
            """SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                 ?r a gtfs:Route ; gtfs:agency ?a }""",
            "SELECT COUNT(DISTINCT agency_id) FROM routes WHERE agency_id IS NOT NULL")

ok &= check("Trips",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:Trip }",
            "SELECT COUNT(*) FROM trips")
ok &= check("Stops (nationwide)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a gtfs:Stop }",
            "SELECT COUNT(*) FROM stops")
ok &= check("Stop times (volume part)",
            "SELECT (COUNT(DISTINCT ?st) AS ?c) WHERE { ?st a gtfs:StopTime }",
            "SELECT COUNT(*) FROM stop_times")

# Calendar: at Entur the exceptions outnumber the rules
print("-" * 94)
ok &= check("Calendar rules",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a gtfs:CalendarRule }",
            "SELECT COUNT(*) FROM calendar")
ok &= check("Calendar exceptions (104x more than rules!)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a gtfs:CalendarDateRule }",
            "SELECT COUNT(*) FROM calendar_dates")

# Transfers: here trip-specific, not only between stops
print("-" * 94)
ok &= check("Transfer rules",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:TransferRule }",
            "SELECT COUNT(*) FROM transfers")
ok &= check("  of which TRIP-specific (finer than HSL/Madrid)",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t gtfsx:originTrip ?x }",
            """SELECT COUNT(*) FROM transfers
               WHERE from_trip_id IS NOT NULL AND from_trip_id <> ''""")

# Relationships
print("-" * 94)
ok &= check("Trips with route link",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a gtfs:Trip ; gtfs:route ?r }",
            "SELECT COUNT(*) FROM trips WHERE route_id IS NOT NULL")
ok &= check("Stops with parent station",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s gtfs:parentStation ?p }",
            """SELECT COUNT(*) FROM stops
               WHERE parent_station IS NOT NULL AND parent_station <> ''""")
ok &= check("Quays (empty location_type = actual stop)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s a gtfs:Stop . FILTER NOT EXISTS { ?s gtfs:locationType ?l } }""",
            "SELECT COUNT(*) FROM stops WHERE location_type IS NULL")

# Aggregation over the volume
print("-" * 94)
r = sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                ?st a gtfs:StopTime ; gtfs:stop ?s }""")
s = sql("SELECT COUNT(*) FROM stop_times WHERE stop_id IS NOT NULL")[0][0]
a = int(r[0]["c"]["value"])
agg = a == s
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Stop times with stop link (9.2 M join)':56s} "
      f"SPARQL={a:9d}  SQL={s:9d}")
ok &= agg


# Identifiers, code values, booleans and service links
print("-" * 94)
C = lambda body: f"SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {{ {body} }}"
RUT = "<https://transport.entur.no/route/RUT%3ALine%3A1>"
ok &= check("services (calendar or calendar_dates only)", C("?x a gtfs:Service"),
            "SELECT COUNT(*) FROM (SELECT service_id FROM calendar UNION SELECT service_id FROM calendar_dates) s")
ok &= check("trips whose service is typed", C("?x a gtfs:Trip ; gtfs:service ?s . ?s a gtfs:Service"),
            "SELECT COUNT(*) FROM trips")
ok &= check("calendar rules running on Saturdays (boolean true)", C("?x gtfs:saturday true"),
            "SELECT COUNT(*) FROM calendar WHERE saturday = 1")
ok &= check("calendar rules not running on Mondays (boolean false)", C("?x gtfs:monday false"),
            "SELECT COUNT(*) FROM calendar WHERE monday = 0")
ok &= check("routes with a labelled route type", C("?x a gtfs:Route ; gtfs:routeType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM routes")
ok &= check("routes with description", C("?x a gtfs:Route ; dct:description ?d"),
            "SELECT COUNT(*) FROM routes WHERE route_desc IS NOT NULL")
ok &= check("agencies with web page", C("?x a gtfs:Agency ; foaf:page ?p"),
            "SELECT COUNT(*) FROM agency WHERE agency_url IS NOT NULL")
ok &= check("feed", C("?x a gtfs:Feed ; gtfs:publisher ?p"), "SELECT COUNT(*) FROM feed_info")
ok &= check("stops: wheelchair boarding possible", C("?x gtfs:wheelchairAccessible gtfs:WheelchairBoardingStatus_1"),
            "SELECT COUNT(*) FROM stops WHERE wheelchair_boarding = 1")
ok &= check("stops with labelled vehicle type", C("?x gtfsx:vehicleRouteType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM stops WHERE vehicle_type IS NOT NULL")
ok &= check("transfers with destination trip", C("?x gtfsx:destinationTrip ?t"),
            "SELECT COUNT(*) FROM transfers WHERE to_trip_id IS NOT NULL")
ok &= check("stop times of Oslo line 1 with headsign",
            C(f"?t gtfs:route {RUT} . ?x gtfs:trip ?t ; gtfs:headsign ?h"),
            "SELECT COUNT(*) FROM stop_times WHERE trip_id IN (SELECT trip_id FROM trips WHERE route_id = 'RUT:Line:1') AND stop_headsign IS NOT NULL")
ok &= check("stop times of Oslo line 1 without pickup",
            C(f"?t gtfs:route {RUT} . ?x gtfs:trip ?t ; gtfs:pickupType gtfs:PickupType_1"),
            "SELECT COUNT(*) FROM stop_times WHERE trip_id IN (SELECT trip_id FROM trips WHERE route_id = 'RUT:Line:1') AND pickup_type = 1")
r = sparql(f"SELECT (SUM(?d) AS ?c) WHERE {{ ?t gtfs:route {RUT} . ?x gtfs:trip ?t ; gtfs:distanceTraveled ?d }}")
a = float(r[0]["c"]["value"])
b = float(sql("SELECT SUM(shape_dist_traveled) FROM stop_times WHERE trip_id IN (SELECT trip_id FROM trips WHERE route_id = 'RUT:Line:1')")[0][0])
print(f"[{'OK ' if abs(a - b) < 1e-3 else 'MISMATCH'}] {'sum of distance travelled, Oslo line 1':56s} SPARQL={a:.1f}  SQL={b:.1f}")
ok &= abs(a - b) < 1e-3

if WITH_SHAPES:
    # Shapes (only when the shapes table is loaded and mapped)
    print("-" * 94)
    ok &= check("shapes", C("?x a gtfs:Shape"), "SELECT COUNT(DISTINCT shape_id) FROM shapes")
    # ShapePoint is typed by one map only: untyped COUNT(*) = rows, and it avoids
    # a COUNT(DISTINCT) over 35 M IRI strings (minutes; above a 5-minute statement timeout).
    ok &= check("shape points (COUNT(*), one typing map)",
                "SELECT (COUNT(*) AS ?c) WHERE { ?x a gtfs:ShapePoint }", "SELECT COUNT(*) FROM shapes")
    ok &= check("trips with a shape link", C("?x a gtfs:Trip ; gtfs:shape ?s"),
                "SELECT COUNT(*) FROM trips WHERE shape_id IS NOT NULL")
    ok &= check("trips whose shape resolves", C("?x gtfs:shape ?s . ?s a gtfs:Shape"),
                "SELECT COUNT(*) FROM trips t WHERE EXISTS (SELECT 1 FROM shapes s WHERE s.shape_id = t.shape_id)")
    ok &= check("shape points of shapes used by Oslo line 1",
                C(f"?t gtfs:route {RUT} ; gtfs:shape ?s . ?s gtfs:shapePoint ?x"),
                "SELECT COUNT(*) FROM shapes WHERE shape_id IN (SELECT shape_id FROM trips WHERE route_id = 'RUT:Line:1')")
    ok &= check("untyped gtfs:shapePoint triples = rows",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s gtfs:shapePoint ?x }", "SELECT COUNT(*) FROM shapes")
    ok &= check("untyped gtfs:pointSequence triples = rows",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s gtfs:pointSequence ?x }", "SELECT COUNT(*) FROM shapes")
    ok &= check("untyped geo:lat triples (stops + shape points)",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s geo:lat ?x }",
                "SELECT (SELECT COUNT(stop_lat) FROM stops) + (SELECT COUNT(shape_pt_lat) FROM shapes)")
    ok &= check("untyped geo:long triples (stops + shape points)",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s geo:long ?x }",
                "SELECT (SELECT COUNT(stop_lon) FROM stops) + (SELECT COUNT(shape_pt_lon) FROM shapes)")
    ok &= check("untyped gtfs:distanceTraveled (stop times + shape points)",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s gtfs:distanceTraveled ?x }",
                "SELECT (SELECT COUNT(shape_dist_traveled) FROM stop_times) + (SELECT COUNT(shape_dist_traveled) FROM shapes)")
    ok &= check("untyped gtfs:shape triples = trips with shape_id",
                "SELECT (COUNT(*) AS ?c) WHERE { ?s gtfs:shape ?x }", "SELECT COUNT(shape_id) FROM trips")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
