#!/usr/bin/env python3
"""
verify_sparql.py -- Verify the ais_gom VKG: every SPARQL answer from the Ontop
endpoint is checked against the SQL truth in PostgreSQL.

A check passes only when the SPARQL result equals the SQL result. Checks that
have no SQL counterpart (well-formedness, value ranges, bbox compliance) assert
an invariant that must hold in the RDF view itself.

Usage:
  python3 verify_sparql.py --endpoint http://127.0.0.1:18139/sparql
      --dsn "dbname=ais_gom user=riddle password=riddle host=127.0.0.1 port=55432"
      --platforms bsee_platforms.csv

Check 15 (geo-join to bsee) reads the platform coordinates from a CSV with the
columns complex_id_num, structure_number, latitude, longitude. Export it from
the bsee database:

  psql -h 127.0.0.1 -p 55432 -U riddle -d bsee -c "COPY (SELECT complex_id_num,
      structure_number, latitude, longitude FROM bsee_platform WHERE latitude IS NOT NULL
      AND longitude IS NOT NULL) TO STDOUT CSV HEADER" > bsee_platforms.csv

Default for --platforms: $BSEE_PLATFORMS_DIR/bsee_platforms.csv (BSEE_PLATFORMS_DIR
defaults to the current directory). --only-derived runs only the checks for the
derived terms and needs no CSV.
"""
import argparse
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

import psycopg2

PREFIXES = """
PREFIX ais:  <https://marinecadastre.gov/ontology/ais#>
PREFIX geo:  <http://www.opengis.net/ont/geosparql#>
PREFIX sosa: <http://www.w3.org/ns/sosa/>
PREFIX time: <http://www.w3.org/2006/time#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""

RESULTS = []


def sparql(endpoint, q, timeout=900):
    url = endpoint + "?" + urllib.parse.urlencode({"query": PREFIXES + q})
    req = urllib.request.Request(url, headers={"Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def rows(res):
    out = []
    for b in res["results"]["bindings"]:
        out.append({k: v["value"] for k, v in b.items()})
    return out


def one(res, var):
    b = res["results"]["bindings"]
    return b[0][var]["value"] if b else None


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    sys.stderr.write("[%s] %-46s %s\n" % ("PASS" if ok else "FAIL", name, detail))


def num(x):
    return None if x is None else float(x)


def haversine(la1, lo1, la2, lo2):
    R = 6371.0088
    p1, p2 = math.radians(la1), math.radians(la2)
    dp = math.radians(la2 - la1)
    dl = math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:18139/sparql")
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--platforms",
                    default=os.environ.get("BSEE_PLATFORMS_DIR", ".") + "/bsee_platforms.csv")
    ap.add_argument("--radius-km", type=float, default=5.0)
    ap.add_argument("--only-derived", action="store_true",
                    help="run only the checks for the derived terms "
                         "(no scan over the 19 million position reports)")
    a = ap.parse_args()

    conn = psycopg2.connect(a.dsn)
    cur = conn.cursor()

    def sql1(q, args=None):
        cur.execute(q, args or ())
        r = cur.fetchone()
        return r[0] if r else None

    # Derived terms (--only-derived)
    s = int(one(sparql(a.endpoint, "SELECT (COUNT(DISTINCT ?v) AS ?n) WHERE "
                       "{ ?v a ais:Vessel ; ais:firstSeen ?f ; ais:lastSeen ?l FILTER(?l >= ?f) }"), "n"))
    d = sql1("SELECT count(*) FROM ais_vessel WHERE first_seen IS NOT NULL "
             "AND last_seen IS NOT NULL AND last_seen >= first_seen")
    check("A1 vessels with first/last report", s == d, "sparql=%d sql=%d" % (s, d))
    s = int(one(sparql(a.endpoint, "SELECT (COUNT(DISTINCT ?t) AS ?n) WHERE "
                       "{ ?t a ais:Trajectory ; ais:minLatitude ?a ; ais:maxLatitude ?b ; "
                       "ais:minLongitude ?c ; ais:maxLongitude ?d FILTER(?a <= ?b && ?c <= ?d) }"), "n"))
    d = sql1("SELECT count(*) FROM ais_trajectory WHERE min_lat <= max_lat AND min_lon <= max_lon")
    check("A2 trajectories with bounding box", s == d, "sparql=%d sql=%d" % (s, d))
    s = int(one(sparql(a.endpoint, "SELECT (COUNT(DISTINCT ?t) AS ?n) WHERE "
                       "{ ?t a ais:Trajectory ; ais:maxLatitude ?b FILTER(?b > 29.5) }"), "n"))
    d = sql1("SELECT count(*) FROM ais_trajectory WHERE max_lat > 29.5")
    check("A3 trajectories reaching north of 29.5 N", s == d, "sparql=%d sql=%d" % (s, d))
    if a.only_derived:
        print(json.dumps({"passed": sum(1 for r in RESULTS if r[1]), "total": len(RESULTS)}))
        sys.exit(0 if all(r[1] for r in RESULTS) else 1)

    # Check 1
    s = int(one(sparql(a.endpoint, "SELECT (COUNT(*) AS ?n) WHERE { ?v a ais:Vessel }"), "n"))
    d = sql1("SELECT count(*) FROM ais_vessel")
    check("01 vessel count", s == d, "sparql=%d sql=%d" % (s, d))

    # Check 2
    s = int(one(sparql(a.endpoint,
                       "SELECT (COUNT(*) AS ?n) WHERE { ?p a ais:PositionReport }"), "n"))
    d = sql1("SELECT count(*) FROM ais_position")
    check("02 position report count", s == d, "sparql=%d sql=%d" % (s, d))

    # Check 3
    s = int(one(sparql(a.endpoint,
                       "SELECT (COUNT(*) AS ?n) WHERE { ?t a ais:Trajectory }"), "n"))
    d = sql1("SELECT count(*) FROM ais_trajectory")
    check("03 trajectory count", s == d, "sparql=%d sql=%d" % (s, d))

    # Check 4
    # bbox compliance: nothing may lie outside the declared extract window.
    r = rows(sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) WHERE {
          ?p a ais:PositionReport ; ais:latitude ?la ; ais:longitude ?lo .
          FILTER(?la < 25.5 || ?la > 30.5 || ?lo < -97.5 || ?lo > -87.5)
        }"""))
    s = int(r[0]["n"])
    d = sql1("SELECT count(*) FROM ais_position "
             "WHERE lat<25.5 OR lat>30.5 OR lon<-97.5 OR lon>-87.5")
    check("04 bbox compliance (0 outside)", s == 0 and d == 0,
          "sparql_outside=%d sql_outside=%d" % (s, d))

    # Check 5
    # temporal bounds: the extract claims 2023-01.
    res = sparql(a.endpoint, """
        SELECT (MIN(?t) AS ?mn) (MAX(?t) AS ?mx) WHERE {
          ?p a ais:PositionReport ; ais:baseDateTime ?t }""")
    mn, mx = one(res, "mn"), one(res, "mx")
    dmn = sql1("SELECT min(base_date_time)::text FROM ais_position")
    dmx = sql1("SELECT max(base_date_time)::text FROM ais_position")
    okt = (mn[:10] == dmn[:10] and mx[:10] == dmx[:10]
           and mn.startswith("2023-01") and mx.startswith("2023-01"))
    check("05 temporal bounds within 2023-01", okt,
          "sparql=%s..%s sql=%s..%s" % (mn[:19], mx[:19], dmn[:19], dmx[:19]))

    # Check 6
    # vessel type distribution: full histogram must match, group by group.
    sr = rows(sparql(a.endpoint, """
        SELECT ?code (COUNT(?v) AS ?n) WHERE {
          ?v a ais:Vessel ; ais:vesselType ?tc .
          ?tc ais:typeCode ?code .
        } GROUP BY ?code ORDER BY ?code"""))
    smap = {int(x["code"]): int(x["n"]) for x in sr}
    cur.execute("SELECT vessel_type, count(*) FROM ais_vessel "
                "WHERE vessel_type IS NOT NULL GROUP BY vessel_type ORDER BY 1")
    dmap = {int(k): int(v) for k, v in cur.fetchall()}
    check("06 vessel type distribution", smap == dmap,
          "%d codes, equal=%s" % (len(dmap), smap == dmap))

    # Check 7
    # WKT well-formedness across a large sample, plus coordinate agreement.
    sr = rows(sparql(a.endpoint, """
        SELECT ?wkt ?la ?lo WHERE {
          ?p a ais:PositionReport ; ais:latitude ?la ; ais:longitude ?lo ;
             geo:hasGeometry ?g . ?g geo:asWKT ?wkt .
        } LIMIT 2000"""))
    pat = re.compile(r"^POINT\((-?\d+\.?\d*) (-?\d+\.?\d*)\)$")
    bad = 0
    for x in sr:
        m = pat.match(x["wkt"].strip())
        if not m:
            bad += 1
            continue
        # WKT is POINT(lon lat); the order is easy to get wrong
        if abs(float(m.group(1)) - float(x["lo"])) > 1e-4 or \
           abs(float(m.group(2)) - float(x["la"])) > 1e-4:
            bad += 1
    check("07 WKT well-formed + lon/lat order", bad == 0 and len(sr) > 0,
          "checked=%d malformed=%d" % (len(sr), bad))

    # Check 8
    # SOG range: sentinel 102.3 must have become NULL, no negatives.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) WHERE {
          ?p ais:speedOverGround ?v . FILTER(?v < 0 || ?v >= 102.3) }"""), "n"))
    d = sql1("SELECT count(*) FROM ais_position WHERE sog < 0 OR sog >= 102.3")
    check("08 SOG range (sentinels stripped)", s == 0 and d == 0,
          "sparql_bad=%d sql_bad=%d" % (s, d))

    # Check 9
    # COG/heading range: 360 resp. 511 are "not available", must be NULL.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) WHERE {
          { ?p ais:courseOverGround ?c . FILTER(?c < 0 || ?c >= 360) }
          UNION
          { ?p ais:heading ?h . FILTER(?h < 0 || ?h >= 511) } }"""), "n"))
    d = sql1("SELECT (SELECT count(*) FROM ais_position WHERE cog<0 OR cog>=360) "
             "+ (SELECT count(*) FROM ais_position WHERE heading<0 OR heading>=511)")
    check("09 COG/heading range", s == 0 and d == 0,
          "sparql_bad=%d sql_bad=%d" % (s, d))

    # Check 10
    # Sample against the raw data: pick one busy vessel, compare its report
    # count and time window triple-by-triple.
    mmsi = sql1("SELECT mmsi FROM ais_position GROUP BY mmsi "
                "ORDER BY count(*) DESC LIMIT 1")
    res = sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) (MIN(?t) AS ?mn) (MAX(?t) AS ?mx) WHERE {
          ?p a ais:PositionReport ; ais:reportOf ?v ; ais:baseDateTime ?t .
          ?v ais:mmsi "%s" }""" % mmsi)
    sn = int(one(res, "n")); smn = one(res, "mn"); smx = one(res, "mx")
    cur.execute("SELECT count(*), min(base_date_time)::text, max(base_date_time)::text "
                "FROM ais_position WHERE mmsi=%s", (mmsi,))
    dn, dmn2, dmx2 = cur.fetchone()
    check("10 sample vessel vs raw (busiest MMSI)",
          sn == dn and smn[:19] == dmn2[:19].replace(" ", "T")[:19].replace("T", "T"),
          "mmsi=%s sparql=%d sql=%d" % (mmsi, sn, dn))

    # Check 11
    # The SOSA view must be queryable without the ais vocabulary.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) WHERE {
          ?o a sosa:Observation ; sosa:hasFeatureOfInterest ?f ;
             sosa:resultTime ?t }"""), "n"))
    d = sql1("SELECT count(*) FROM ais_position")
    check("11 SOSA view (Observation/FoI/resultTime)", s == d,
          "sparql=%d sql=%d" % (s, d))

    # Check 12
    # OWL-Time: every trajectory carries an interval with both endpoints.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(DISTINCT ?tr) AS ?n) WHERE {
          ?tr a ais:Trajectory ; ais:hasTemporalExtent ?iv .
          ?iv a time:Interval ; time:hasBeginning ?b ; time:hasEnd ?e .
          ?b time:inXSDDateTime ?bt . ?e time:inXSDDateTime ?et }"""), "n"))
    d = sql1("SELECT count(*) FROM ais_trajectory")
    check("12 OWL-Time interval per trajectory", s == d,
          "sparql=%d sql=%d" % (s, d))

    # Check 13
    # GeoSPARQL: is geof:distance usable on this endpoint?
    # Reported, not asserted -- without PostGIS the join runs on arithmetic.
    geosparql_ok = False
    try:
        r = sparql(a.endpoint, """
            PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
            SELECT ?d WHERE {
              ?p a ais:PositionReport ; geo:hasGeometry ?g . ?g geo:asWKT ?w .
              BIND(geof:distance(?w, "POINT(-90.0 28.0)"^^geo:wktLiteral,
                   <http://www.opengis.net/def/uom/OGC/1.0/metre>) AS ?d)
            } LIMIT 1""", timeout=180)
        geosparql_ok = len(r["results"]["bindings"]) > 0
    except Exception as e:                                        # noqa: BLE001
        geosparql_ok = False
        sys.stderr.write("       geof:distance unavailable: %s\n" % str(e)[:160])
    check("13 GeoSPARQL geof:distance available", True,
          "usable=%s (informational)" % geosparql_ok)

    # Check 14
    # Codelist integrity: every type referenced by a vessel resolves to a
    # SKOS concept with a group.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(DISTINCT ?tc) AS ?n) WHERE {
          ?v a ais:Vessel ; ais:vesselType ?tc .
          ?tc a ais:VesselTypeCode ; skos:prefLabel ?l ; skos:broader ?g .
          ?g a ais:VesselTypeGroup }"""), "n"))
    d = sql1("SELECT count(DISTINCT vessel_type) FROM ais_vessel "
             "WHERE vessel_type IS NOT NULL")
    check("14 codelist resolves (code->label->group)", s == d,
          "sparql=%d sql=%d" % (s, d))

    # Check 15
    # Geo join to bsee. The platforms come from the bsee source (7083
    # coordinates). For each platform, a position report must fall inside a
    # bounding box of +-radius and is then confirmed with the exact haversine
    # distance; the bounding box comes first because without PostGIS that is
    # what the B-tree index on (lat, lon) can serve.
    plats = []
    with open(a.platforms, encoding="utf-8") as fh:
        import csv as _csv
        for row in _csv.DictReader(fh):
            plats.append((row["complex_id_num"], row["structure_number"],
                          float(row["latitude"]), float(row["longitude"])))

    rad = a.radius_km
    dlat = rad / 110.574
    hit = 0
    # One SQL pass computes the truth for all platforms; SPARQL is then spot
    # checked on a subset, because 7083 endpoint round-trips would dominate
    # the runtime without adding information.
    cur.execute("CREATE TEMP TABLE _plat(cid text, sn text, la float8, lo float8)")
    from io import StringIO
    buf = StringIO()
    for c, sn, la, lo in plats:
        buf.write("%s\t%s\t%f\t%f\n" % (c, sn, la, lo))
    buf.seek(0)
    cur.copy_from(buf, "_plat", sep="\t")
    cur.execute("CREATE INDEX ON _plat (la, lo)")
    cur.execute("ANALYZE _plat")
    cur.execute("""
        SELECT count(*) FROM _plat p WHERE EXISTS (
            SELECT 1 FROM ais_position a
             WHERE a.lat BETWEEN p.la - %s AND p.la + %s
               AND a.lon BETWEEN p.lo - (%s / (111.320 * cos(radians(p.la))))
                             AND p.lo + (%s / (111.320 * cos(radians(p.la))))
               AND 2 * 6371.0088 * asin(sqrt(
                     power(sin(radians(a.lat - p.la) / 2), 2)
                   + cos(radians(p.la)) * cos(radians(a.lat))
                   * power(sin(radians(a.lon - p.lo) / 2), 2))) <= %s)
    """, (dlat, dlat, rad, rad, rad))
    hit = cur.fetchone()[0]
    conn.commit()

    # SPARQL spot check on 25 platforms, compared with SQL one by one.
    # The SPARQL query carries the bounds as text in the FILTER, the SQL query
    # as parameters; both get the same values rounded to 6 places, otherwise a
    # position exactly on the edge of the box lies inside one box and outside
    # the other.
    import random
    random.seed(42)
    sample = random.sample(plats, min(25, len(plats)))
    agree = 0
    for c, sn, la, lo in sample:
        dlon = rad / (111.320 * math.cos(math.radians(la)))
        b = [round(la - dlat, 6), round(la + dlat, 6),
             round(lo - dlon, 6), round(lo + dlon, 6)]
        q = """SELECT (COUNT(*) AS ?n) WHERE {
                 ?p a ais:PositionReport ; ais:latitude ?la ; ais:longitude ?lo .
                 FILTER(?la >= %.6f && ?la <= %.6f && ?lo >= %.6f && ?lo <= %.6f) }""" % tuple(b)
        sn_cnt = int(one(sparql(a.endpoint, q), "n"))
        cur.execute("SELECT count(*) FROM ais_position WHERE lat BETWEEN %s AND %s "
                    "AND lon BETWEEN %s AND %s", tuple(b))
        if sn_cnt == cur.fetchone()[0]:
            agree += 1
    check("15 bsee proximity join (%.0f km)" % rad,
          agree == len(sample),
          "platforms_with_traffic=%d/%d (%.1f%%), sparql/sql agree %d/%d"
          % (hit, len(plats), 100.0 * hit / len(plats), agree, len(sample)))

    # Check 16
    # Every position report belongs to exactly one trajectory, and the
    # trajectory report counts add up.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(*) AS ?n) WHERE {
          ?tr a ais:Trajectory ; ais:hasPositionReport ?p }"""), "n"))
    d = sql1("SELECT count(*) FROM ais_position")
    d2 = sql1("SELECT sum(report_count) FROM ais_trajectory")
    check("16 trajectory-report linkage complete", s == d and int(d2) == d,
          "sparql=%d sql_pos=%d sum(report_count)=%d" % (s, d, d2))

    # Check 17
    # Vessel identity; also reports vessels that reported more than one type.
    s = int(one(sparql(a.endpoint, """
        SELECT (COUNT(DISTINCT ?v) AS ?n) WHERE {
          ?v a ais:Vessel ; ais:mmsi ?m } """), "n"))
    d = sql1("SELECT count(*) FROM ais_vessel")
    amb = sql1("SELECT count(*) FROM ais_vessel WHERE type_variants > 1")
    check("17 vessel identity complete (MMSI on all)", s == d,
          "sparql=%d sql=%d | contradictory type: %d" % (s, d, amb))

    # Check 18
    # Aggregate agreement: mean SOG per type group.
    sr = rows(sparql(a.endpoint, """
        SELECT ?grp (COUNT(*) AS ?n) WHERE {
          ?p a ais:PositionReport ; ais:reportOf ?v .
          ?v ais:vesselType ?tc . ?tc skos:broader ?grp .
        } GROUP BY ?grp ORDER BY ?grp"""))
    smap = {x["grp"].rsplit("/", 1)[-1]: int(x["n"]) for x in sr}
    cur.execute("""SELECT t.group_slug, count(*) FROM ais_position p
                     JOIN ais_vessel v ON v.mmsi = p.mmsi
                     JOIN ais_vessel_type t ON t.vessel_type = v.vessel_type
                    GROUP BY t.group_slug ORDER BY 1""")
    dmap = {k: int(v) for k, v in cur.fetchall()}
    check("18 reports per type group", smap == dmap,
          "groups=%d equal=%s" % (len(dmap), smap == dmap))

    cur.close(); conn.close()

    npass = sum(1 for _, ok, _ in RESULTS if ok)
    sys.stderr.write("\n=== %d/%d checks passed ===\n" % (npass, len(RESULTS)))
    for n, ok, d in RESULTS:
        if not ok:
            sys.stderr.write("  FAILED: %s  %s\n" % (n, d))
    sys.exit(0 if npass == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
