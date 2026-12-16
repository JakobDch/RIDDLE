# -*- coding: utf-8 -*-
"""Verifies the Madrid GTFS VKG via SPARQL against the SQL truth."""
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18151/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="gtfs", user="riddle", password="riddle")

PFX = """
PREFIX gtfs: <http://vocab.gtfs.org/terms#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dct:  <http://purl.org/dc/terms/>
PREFIX geo:  <http://www.w3.org/2003/01/geo/wgs84_pos#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=600)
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 94)
print("GTFS Madrid — structural verification (SPARQL over Ontop vs. SQL truth)")
print("=" * 94)
ok = True
C = lambda body: f"SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {{ {body} }}"
ok &= check("agencies", C("?x a gtfs:Agency"), "SELECT COUNT(*) FROM agency")
ok &= check("routes", C("?x a gtfs:Route"), "SELECT COUNT(*) FROM routes")
ok &= check("trips", C("?x a gtfs:Trip"), "SELECT COUNT(*) FROM trips")
ok &= check("stops (all location types)", C("?x a gtfs:Stop"), "SELECT COUNT(*) FROM stops")
ok &= check("stop times", C("?x a gtfs:StopTime"), "SELECT COUNT(*) FROM stop_times")
ok &= check("frequencies", C("?x a gtfs:Frequency"), "SELECT COUNT(*) FROM frequencies")
ok &= check("shape points", C("?x a gtfs:ShapePoint"), "SELECT COUNT(*) FROM shapes")
ok &= check("shapes", C("?x a gtfs:Shape"), "SELECT COUNT(DISTINCT shape_id) FROM shapes")
ok &= check("services (calendar + calendar_dates)", C("?x a gtfs:Service"),
            "SELECT COUNT(*) FROM (SELECT service_id FROM calendar UNION SELECT service_id FROM calendar_dates) s")
ok &= check("calendar rules", C("?x a gtfs:CalendarRule"), "SELECT COUNT(*) FROM calendar")
ok &= check("calendar date rules", C("?x a gtfs:CalendarDateRule"), "SELECT COUNT(*) FROM calendar_dates")
print("-" * 94)
ok &= check("stations (location type 1)",
            C("?x gtfs:locationType <http://transport.linkeddata.es/resource/LocationType/1>"),
            "SELECT COUNT(*) FROM stops WHERE location_type = 1")
ok &= check("stops with parent station", C("?x gtfs:parentStation ?p"),
            "SELECT COUNT(*) FROM stops WHERE parent_station IS NOT NULL")
ok &= check("stop times linked to trip and stop", C("?x gtfs:trip ?t ; gtfs:stop ?s"),
            "SELECT COUNT(*) FROM stop_times")
ok &= check("trips with shape", C("?x gtfs:shape ?s"), "SELECT COUNT(*) FROM trips WHERE shape_id IS NOT NULL")
# code values, booleans, time zones and service links
print("-" * 94)
ok &= check("agency/stop time zone (gtfs:timezone)", C("?x gtfs:timezone ?z"),
            "SELECT (SELECT COUNT(*) FROM agency WHERE agency_timezone IS NOT NULL)"
            " + (SELECT COUNT(*) FROM stops WHERE stop_timezone IS NOT NULL)")
ok &= check("service removed (ExceptionType_2)", C("?x gtfs:exceptionType gtfs:ExceptionType_2"),
            "SELECT COUNT(*) FROM calendar_dates WHERE exception_type = 0")
ok &= check("service added (dateAddition true)", C("?x gtfs:dateAddition true"),
            "SELECT COUNT(*) FROM calendar_dates WHERE exception_type = 1")
ok &= check("calendar rules running on Mondays (gtfs:monday true)", C("?x gtfs:monday true"),
            "SELECT COUNT(*) FROM calendar WHERE monday = 1")
ok &= check("calendar rules not running on Saturdays", C("?x gtfs:saturday false"),
            "SELECT COUNT(*) FROM calendar WHERE saturday = 0")
ok &= check("calendar date rules with dct:date (inferred)", C("?x dct:date ?d"),
            "SELECT COUNT(*) FROM calendar_dates")
ok &= check("rules linked to their service", C("?x gtfs:service ?s . ?s gtfs:serviceRule ?x"),
            "SELECT (SELECT COUNT(*) FROM calendar) + (SELECT COUNT(*) FROM calendar_dates)")
ok &= check("routes whose route type has a label", C("?x gtfs:routeType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM routes")
ok &= check("stops whose location type has a label", C("?x gtfs:locationType ?t . ?t rdfs:label ?l"),
            "SELECT COUNT(*) FROM stops WHERE location_type IS NOT NULL")
ok &= check("stops with wheelchair boarding possible",
            C("?x a gtfs:Stop ; gtfs:wheelchairAccessible ?w . ?w rdfs:label 'wheelchair accessible'@en"),
            "SELECT COUNT(*) FROM stops WHERE wheelchair_boarding = 1")
r = sparql("SELECT (SUM(?h) AS ?c) WHERE { ?f a gtfs:Frequency ; gtfs:headwaySeconds ?h }")
a, b = int(r[0]["c"]["value"]), sql("SELECT SUM(headway_secs) FROM frequencies")[0][0]
print(f"[{'OK ' if a == b else 'MISMATCH'}] {'sum of headway seconds (aggregation)':56s} SPARQL={a:8d}  SQL={b:8d}")
ok &= a == b

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "FAILURES — see MISMATCH above")
sys.exit(0 if ok else 1)
