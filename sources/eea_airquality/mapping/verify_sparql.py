# -*- coding: utf-8 -*-
"""Verifies the EEA Air Quality VKG via SPARQL against the SQL ground truth.

Usage (Ontop on 18136, PostgreSQL on 55432):
    PGHOST=127.0.0.1 PGPORT=55432 python verify_sparql.py

Two rules apply to all checks:
   1. Reused vocabularies bring their own instances: sosa.ttl/ssn.ttl and
      time.ttl declare example individuals, so every count over a SOSA class
      is restricted to the own IRI space via FILTER STRSTARTS.
   2. RDF is set-valued: a SUM/AVG over ?value alone may merge identical
      measurements of the same hour, so aggregates run over the observation
      IRI (COUNT(DISTINCT ?o) in the same block). Check 21 measures how Ontop
      actually aggregates.
"""
import os
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("AQ_ENDPOINT", "http://127.0.0.1:18136/sparql")
PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", "55432")),
          dbname="eea_airquality", user="riddle", password="riddle")

BASE = "https://www.eea.europa.eu/data/airquality/"

PFX = """
PREFIX aq:   <https://www.eea.europa.eu/ontology/airquality#>
PREFIX obsx: <https://benchmark.example.org/ontology/observation-ext#>
PREFIX sosa: <http://www.w3.org/ns/sosa/>
PREFIX time: <http://www.w3.org/2006/time#>
PREFIX geo:  <http://www.w3.org/2003/01/geo/wgs84_pos#>
PREFIX qudt: <http://qudt.org/schema/qudt/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
PREFIX dd:   <http://dd.eionet.europa.eu/vocabulary/aq/>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=3600)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute("SET statement_timeout = '3600s'")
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:62s} "
          f"SPARQL={n_sp:>12}  SQL={n_sql:>12}")
    return ok


def check_val(label, sq, qq, key="v"):
    """Compares a single value (string comparison, normalised)."""
    sp = sparql(sq)
    a = sp[0][key]["value"] if sp else None
    b = sql(qq)[0][0] if sql(qq) else None
    if a is not None and b is not None:
        try:
            ok = abs(float(a) - float(b)) < 1e-6
        except (TypeError, ValueError):
            ok = str(a).strip() == str(b).strip()
    else:
        ok = a == b
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:62s} "
          f"SPARQL={str(a)[:28]:>28}  SQL={str(b)[:28]:>28}")
    return ok


def check_set(label, sq, qq, key):
    """Compares a SET of (key, count) pairs."""
    sp = {r[key]["value"].rsplit("/", 1)[-1]: int(r["c"]["value"])
          for r in sparql(sq)}
    sq_rows = {str(k): int(v) for k, v in sql(qq)}
    ok = sp == sq_rows
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:62s} "
          f"SPARQL={str(sorted(sp.items()))[:26]:>26}  "
          f"SQL={str(sorted(sq_rows.items()))[:26]:>26}")
    if not ok:
        print(f"        SPARQL: {sorted(sp.items())}")
        print(f"        SQL   : {sorted(sq_rows.items())}")
    return ok


print("=" * 118)
print("EEA AIR QUALITY (E1a verified, DE 2022-2023) — SOSA/SSN STRUCTURE VERIFICATION")
print("SPARQL via Ontop  vs.  SQL ground truth")
print("=" * 118)
ok = True
results = []


def run(fn, *a, **kw):
    global ok
    r = fn(*a, **kw)
    ok &= r
    results.append(r)
    return r


# Checks that scan all 18.5 million observation rows run only with
# VERIFY_FULL=1.
FULL = os.environ.get("VERIFY_FULL") == "1"


def run_full(fn, *a, **kw):
    if not FULL:
        print(f"[SKIP] {a[0]}  (full scan; set VERIFY_FULL=1)")
        return True
    return run(fn, *a, **kw)


# 1-3: the three SOSA levels (filter on the own IRI space, see header)
print("--- The three SOSA levels: Platform / Sensor / Procedure " + "-" * 55)

run(check, "1. Stations (sosa:Platform)",
    f"""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{
          ?s a aq:AirQualityStation .
          FILTER(STRSTARTS(STR(?s), "{BASE}station/")) }}""",
    "SELECT COUNT(*) FROM aq_station")

run(check, "2. Sampling Points (obsx:SamplingPoint = sosa:Sensor)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a obsx:SamplingPoint .
          FILTER(STRSTARTS(STR(?p), "{BASE}samplingpoint/")) }}""",
    "SELECT COUNT(*) FROM aq_samplingpoint")

run(check, "3. Sampling Processes (sosa:Procedure)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a aq:SamplingProcess .
          FILTER(STRSTARTS(STR(?p), "{BASE}process/")) }}""",
    "SELECT COUNT(*) FROM aq_samplingprocess")

# 4: the sensor-platform link
run(check, "4. sosa:isHostedBy (measuring point -> station)",
    f"""SELECT (COUNT(*) AS ?c) WHERE {{
          ?p sosa:isHostedBy ?s .
          FILTER(STRSTARTS(STR(?p), "{BASE}samplingpoint/")) }}""",
    "SELECT COUNT(*) FROM aq_samplingpoint WHERE airqualitystation IS NOT NULL")

# 5-7: observations, in total and per pollutant
print("--- Observations (the core: 18.5 million) " + "-" * 71)

run_full(check, "5. Observations in total (sosa:Observation)",
    f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o a sosa:Observation .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/")) }}""",
    "SELECT COUNT(*) FROM aq_observation")

run_full(check, "6. Observations with a value (NULL = outage, no triple)",
    f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o sosa:hasSimpleResult ?v .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/")) }}""",
    "SELECT COUNT(*) FROM aq_observation WHERE value IS NOT NULL")

# Per pollutant via the Eionet IRI; this also shows that
# sosa:observedProperty points to dd.eionet and not to an own IRI.
run_full(check_set, "7. Observations per pollutant (Eionet IRI as group)",
    f"""SELECT ?p (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o sosa:observedProperty ?p .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/"))
        }} GROUP BY ?p""",
    "SELECT pollutant::text, COUNT(*) FROM aq_observation GROUP BY pollutant",
    key="p")

# 8: Eionet IRI resolution
print("--- Eionet code lists: the IRIs must RESOLVE " + "-" * 62)

run(check_val, "8. dd:pollutant/8 resolves to 'Nitrogen dioxide (air)'",
    """SELECT ?v WHERE {
          <http://dd.eionet.europa.eu/vocabulary/aq/pollutant/8>
              skos:prefLabel ?v }""",
    "SELECT preflabel FROM aq_pollutant_vocab WHERE pollutant_code=8")

run(check_val, "9. dd:pollutant/8 carries skos:notation 'NO2'",
    """SELECT ?v WHERE {
          <http://dd.eionet.europa.eu/vocabulary/aq/pollutant/8>
              skos:notation ?v }""",
    "SELECT notation FROM aq_pollutant_vocab WHERE pollutant_code=8")

# 10: validity distribution; also shows that obsx:validity carries object
# IRIs, not strings.
run_full(check_set, "10. Validity distribution (obsx:validity -> Eionet IRI)",
    f"""SELECT ?v (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o obsx:validity ?v .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/"))
        }} GROUP BY ?v""",
    "SELECT validity::text, COUNT(*) FROM aq_observation GROUP BY validity",
    key="v")

# 11: aggregation levels (hour/day/var in one table)
run_full(check_set, "11. Aggregation levels (hour/day/var in ONE table)",
    f"""SELECT ?a (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o obsx:aggregationTypeCode ?a .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/"))
        }} GROUP BY ?a""",
    "SELECT aggtype, COUNT(*) FROM aq_observation GROUP BY aggtype",
    key="a")

# 12-13: time intervals (OWL-Time)
print("--- OWL-Time: intervals instead of custom time properties " + "-" * 56)

run_full(check, "12. Time intervals (time:Interval per observation)",
    f"""SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {{
          ?o sosa:phenomenonTime ?i . ?i a time:Interval .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/")) }}""",
    "SELECT COUNT(*) FROM aq_observation")

# Datatype check: time:inXSDDateTime must yield xsd:dateTime.
run_full(check, "13. Interval begin is xsd:dateTime (datatype check)",
    f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o sosa:phenomenonTime ?i .
          ?i time:hasBeginning ?b . ?b time:inXSDDateTime ?t .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/"))
          FILTER(DATATYPE(?t) = xsd:dateTime) }}""",
    "SELECT COUNT(*) FROM aq_observation WHERE start_time IS NOT NULL")

# 14: spot check of one hourly value against the source
print("--- Spot checks against the source " + "-" * 78)

SAMPLE_SQL = """
    SELECT o.observation_id, o.value
    FROM aq_observation o
    WHERE o.aggtype='hour' AND o.value IS NOT NULL
      AND o.start_time = TIMESTAMP '2023-06-15 12:00:00'
    ORDER BY o.samplingpoint LIMIT 1
"""
_row = sql(SAMPLE_SQL)
if _row:
    _oid, _val = _row[0]
    run(check_val,
        f"14. Hourly value 2023-06-15 12:00 (obs {_oid}) vs. source",
        f"""SELECT ?v WHERE {{
              <{BASE}observation/{_oid}> sosa:hasSimpleResult ?v }}""",
        f"SELECT value FROM aq_observation WHERE observation_id={_oid}")
else:
    print("[SKIP] 14. no hourly value found at the sample time")
    results.append(False)
    ok = False

# 15: daily mean of one measuring point. The aggregate runs over the
# observation IRI (?o), not over ?v alone (rule 2 in the header). The
# measuring point is chosen so that its 24 hourly values are pairwise
# different (COUNT(*) = COUNT(DISTINCT value) = 24); set and multiset means
# are then identical, and the check depends only on the mapping.
SP_SQL = """
    SELECT samplingpoint FROM aq_observation
    WHERE aggtype='hour' AND value IS NOT NULL
      AND start_time >= TIMESTAMP '2023-06-15 00:00:00'
      AND start_time <  TIMESTAMP '2023-06-16 00:00:00'
    GROUP BY samplingpoint
    HAVING COUNT(*) = 24 AND COUNT(DISTINCT value) = 24
    ORDER BY samplingpoint LIMIT 1
"""
_sp = sql(SP_SQL)
if _sp:
    spid = _sp[0][0]
    # The alias may not have the same name as the aggregated variable
    # ("projection alias 'v' was previously used"), hence ?val -> ?v.
    run(check_val,
        f"15. Daily mean 2023-06-15 of one measuring point (24 values)",
        f"""SELECT (AVG(?val) AS ?v) WHERE {{
              ?o sosa:madeBySensor <{BASE}samplingpoint/{spid}> ;
                 sosa:hasSimpleResult ?val ;
                 obsx:aggregationTypeCode "hour" ;
                 sosa:phenomenonTime ?i .
              ?i time:hasBeginning ?b . ?b time:inXSDDateTime ?t .
              FILTER(?t >= "2023-06-15T00:00:00"^^xsd:dateTime &&
                     ?t <  "2023-06-16T00:00:00"^^xsd:dateTime) }}""",
        f"""SELECT AVG(value) FROM aq_observation
            WHERE samplingpoint='{spid}' AND aggtype='hour'
              AND value IS NOT NULL
              AND start_time >= TIMESTAMP '2023-06-15 00:00:00'
              AND start_time <  TIMESTAMP '2023-06-16 00:00:00'""")
else:
    print("[SKIP] 15. no measuring point with 24 full hours found")
    results.append(False)
    ok = False

# 16: geo spot check
run(check, "16. Stations with WGS84 coordinates (geo:lat + geo:long)",
    f"""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{
          ?s geo:lat ?la ; geo:long ?lo .
          FILTER(STRSTARTS(STR(?s), "{BASE}station/")) }}""",
    """SELECT COUNT(*) FROM aq_station
       WHERE latitude IS NOT NULL AND longitude IS NOT NULL""")

_geo = sql("""SELECT airqualitystation, latitude FROM aq_station
              WHERE latitude IS NOT NULL ORDER BY airqualitystation LIMIT 1""")
run(check_val, f"17. Geo spot check: latitude of {_geo[0][0]}",
    f"""SELECT ?v WHERE {{ <{BASE}station/{_geo[0][0]}> geo:lat ?v }}""",
    f"""SELECT latitude FROM aq_station
        WHERE airqualitystation='{_geo[0][0]}'""")

# 18: feature of interest + unit
print("--- The complete SOSA path " + "-" * 79)

run_full(check, "18. sosa:hasFeatureOfInterest (air at the station)",
    f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o sosa:hasFeatureOfInterest ?f . ?f a aq:AmbientAir .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/")) }}""",
    """SELECT COUNT(*) FROM aq_observation o
       JOIN aq_samplingpoint s ON s.samplingpoint=o.samplingpoint""")

run_full(check, "19. qudt:hasUnit -> unit:MicroGM-PER-M3 (ucumCode evidence)",
    f"""SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {{
          ?o qudt:hasUnit <http://qudt.org/vocab/unit/MicroGM-PER-M3> .
          FILTER(STRSTARTS(STR(?o), "{BASE}observation/")) }}""",
    "SELECT COUNT(*) FROM aq_observation WHERE unit='ug.m-3'")

# 20: country IRI (federation anchor)
run(check, "20. Country IRI identical to eu_vocabularies/ted/eea_industrial",
    f"""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{
          ?s aq:inCountry
             <http://publications.europa.eu/resource/authority/country/DEU> .
          FILTER(STRSTARTS(STR(?s), "{BASE}station/")) }}""",
    "SELECT COUNT(*) FROM aq_station WHERE countrycode='DE'")

# 21: multiset semantics of aggregates. For Ontop 5.4.0 with this mapping,
# COUNT(?val) and SUM(?val) run over the multiset of solutions, like SQL.
# Measured on a measuring point with duplicate values (17,520 rows, 13,246
# distinct values):
#
#        SPARQL COUNT(?val) = 17520   SQL COUNT(value)          = 17520
#        SPARQL COUNT(DISTINCT ?val) = 13246   SQL COUNT(DISTINCT value) = 13246
#        SPARQL SUM(?val) = 56670.124478       SQL SUM(value)   = 56670.124478
#
# The check compares all three quantities against SQL, so it detects if
# another Ontop version or mapping changes this behaviour.
print("--- Aggregate semantics: multiset vs. set, measured " + "-" * 57)
_sp2 = None if not FULL else sql("""SELECT samplingpoint FROM aq_observation
              WHERE aggtype='hour' AND value IS NOT NULL
              GROUP BY samplingpoint
              HAVING COUNT(*) > COUNT(DISTINCT value)
              ORDER BY samplingpoint LIMIT 1""")
if _sp2:
    sp2 = _sp2[0][0]
    r = sparql(f"""SELECT (COUNT(?val) AS ?n) (COUNT(DISTINCT ?val) AS ?nd)
                          (SUM(?val) AS ?s) WHERE {{
                     ?o sosa:madeBySensor <{BASE}samplingpoint/{sp2}> ;
                        sosa:hasSimpleResult ?val ;
                        obsx:aggregationTypeCode "hour" . }}""")
    n_sp = int(r[0]["n"]["value"])
    nd_sp = int(r[0]["nd"]["value"])
    s_sp = float(r[0]["s"]["value"])
    n_q, nd_q, s_q = sql(f"""SELECT COUNT(value), COUNT(DISTINCT value),
                                    SUM(value) FROM aq_observation
                             WHERE samplingpoint='{sp2}' AND aggtype='hour'
                               AND value IS NOT NULL""")[0]
    good = (n_sp == n_q and nd_sp == nd_q
            and abs(s_sp - float(s_q)) / max(abs(float(s_q)), 1.0) < 1e-9)
    print(f"[{'OK ' if good else 'MISMATCH'}] "
          f"{'21. COUNT/COUNT-DISTINCT/SUM match SQL':62s} "
          f"SPARQL={n_sp}/{nd_sp}  SQL={n_q}/{nd_q}")
    print(f"        -> {n_q} rows, only {nd_q} DISTINCT values. Ontop 5.4.0"
          f" aggregates over the MULTISET here (like SQL), not over the"
          f" set.")
    print(f"        -> SUM SPARQL={s_sp:.6f}  SQL={float(s_q):.6f}")
    ok &= good
    results.append(good)
else:
    print("[SKIP] 21. no measuring point with duplicate values found")

# 22-27: process-level attributes
print("--- Process attributes and periods " + "-" * 62)
run(check, "22. Processes with begin (time:hasBeginning)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a aq:SamplingProcess ; aq:operatingPeriod ?i .
          ?i time:hasBeginning ?b . ?b time:inXSDDateTime ?t }}""",
    "SELECT COUNT(*) FROM aq_samplingprocess WHERE observationdatebegin IS NOT NULL")
run(check, "23. Processes with inlet height (aq:inletHeight)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a aq:SamplingProcess ; aq:inletHeight ?h }}""",
    "SELECT COUNT(*) FROM aq_samplingprocess WHERE inletheight IS NOT NULL")
run(check, "24. Processes with sample (aq:sampleCode)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a aq:SamplingProcess ; aq:sampleCode ?x }}""",
    "SELECT COUNT(*) FROM aq_samplingprocess WHERE sample IS NOT NULL")
run(check, "25. Sampling Points with sample (aq:sampleCode)",
    f"""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a obsx:SamplingPoint ; aq:sampleCode ?x }}""",
    "SELECT COUNT(*) FROM aq_samplingpoint WHERE sample IS NOT NULL")
run(check_set, "26. Processes per measurement type (aq:measurementType)",
    f"""SELECT ?m (COUNT(DISTINCT ?p) AS ?c) WHERE {{
          ?p a aq:SamplingProcess ; aq:measurementType ?m }} GROUP BY ?m""",
    """SELECT measurementtype, COUNT(*) FROM aq_samplingprocess
       WHERE measurementtype IS NOT NULL GROUP BY 1""", key="m")
run(check, "27. Measuring points with changing measurement type across processes",
    f"""SELECT (COUNT(DISTINCT ?sp) AS ?c) WHERE {{
          ?p1 aq:appliesToSamplingPoint ?sp ; aq:measurementType ?m1 .
          ?p2 aq:appliesToSamplingPoint ?sp ; aq:measurementType ?m2 .
          FILTER(?m1 != ?m2) }}""",
    """SELECT COUNT(*) FROM (SELECT samplingpoint FROM aq_samplingprocess
       GROUP BY 1 HAVING COUNT(DISTINCT measurementtype) > 1) x""")

# 28-33: code lists and process periods
print("--- Code lists timezone/aggregation, process periods " + "-" * 45)
DD = "http://dd.eionet.europa.eu/vocabulary/aq/"
run(check, "28. Timezone concepts (skos:Concept)",
    f"""SELECT (COUNT(DISTINCT ?c0) AS ?c) WHERE {{
          ?c0 a skos:Concept . FILTER(STRSTARTS(STR(?c0), "{DD}timezone/")) }}""",
    "SELECT COUNT(*) FROM aq_timezone_vocab")
run(check, "29. Aggregation-process concepts (skos:Concept)",
    f"""SELECT (COUNT(DISTINCT ?c0) AS ?c) WHERE {{
          ?c0 a skos:Concept .
          FILTER(STRSTARTS(STR(?c0), "{DD}aggregationprocess/")) }}""",
    "SELECT COUNT(*) FROM aq_aggregationprocess_vocab")
run(check, "30. Stations whose aq:timezone has a label",
    f"""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{
          ?s aq:timezone ?tz . ?tz a skos:Concept ; skos:prefLabel ?l .
          FILTER(STRSTARTS(STR(?s), "{BASE}station/")) }}""",
    """SELECT COUNT(*) FROM aq_station s
       JOIN aq_timezone_vocab v ON v.uri = s.timezone""")
run(check_val, "31. aggregationprocess/P1D label",
    f"""SELECT ?v WHERE {{ <{DD}aggregationprocess/P1D> skos:prefLabel ?v }}""",
    """SELECT preflabel FROM aq_aggregationprocess_vocab
       WHERE aggregation_code = 'P1D'""")
run(check, "32. Process periods (time:Interval, only processes with begin)",
    f"""SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {{
          ?i a time:Interval . FILTER(STRSTARTS(STR(?i), "{BASE}process/")) }}""",
    """SELECT COUNT(*) FROM aq_samplingprocess
       WHERE observationdatebegin IS NOT NULL""")
run(check, "33. Process instants (time:Instant, begin + end)",
    f"""SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {{
          ?i a time:Instant . FILTER(STRSTARTS(STR(?i), "{BASE}process/")) }}""",
    """SELECT COUNT(observationdatebegin) + COUNT(observationdateend)
       FROM aq_samplingprocess""")

# 34-: predicates mapped by more than one TriplesMap
# Untyped COUNT(*) per predicate (no DISTINCT, no class pattern) against the
# summed SQL rows of every TriplesMap that produces it. Catches both lost
# and duplicated triples. Predicates that touch the 18.5 M observations run
# only with VERIFY_FULL=1.
print("--- Predicates from several TriplesMaps: COUNT(*) vs rows " + "-" * 53)
_SP = "aq_samplingpoint"
_PR = "aq_samplingprocess"
MULTI = [
    ("rdfs:label", False,
     f"""SELECT (SELECT COUNT(airqualitystation) FROM aq_station) * 2
              + (SELECT COUNT(samplingpoint) FROM {_SP})
              + (SELECT COUNT(samplingproces) FROM {_PR})"""),
    ("skos:prefLabel", False,
     """SELECT (SELECT COUNT(preflabel) FROM aq_pollutant_vocab)
              + (SELECT COUNT(preflabel) FROM aq_validity_vocab)
              + (SELECT COUNT(preflabel) FROM aq_verification_vocab)
              + (SELECT COUNT(preflabel) FROM aq_timezone_vocab)
              + (SELECT COUNT(preflabel) FROM aq_aggregationprocess_vocab)"""),
    ("skos:notation", False,
     """SELECT (SELECT COUNT(notation) FROM aq_pollutant_vocab)
              + (SELECT COUNT(notation) FROM aq_timezone_vocab)
              + (SELECT COUNT(notation) FROM aq_aggregationprocess_vocab)"""),
]
for _p, _c in (("aq:sampleCode", "sample"),
               ("aq:measurementType", "measurementtype"),
               ("aq:equivalenceDemonstrated", "equivalencedemonstrated"),
               ("aq:inletHeight", "inletheight"),
               ("aq:buildingDistance", "buildingdistance"),
               ("aq:kerbDistance", "kerbdistance")):
    MULTI.append((_p, False, f"""SELECT (SELECT COUNT({_c}) FROM {_SP})
                                      + (SELECT COUNT({_c}) FROM {_PR})"""))
MULTI += [
    ("time:hasBeginning", True,
     f"""SELECT (SELECT COUNT(*) FROM aq_observation)
              + (SELECT COUNT(observationdatebegin) FROM {_PR})"""),
    ("time:hasEnd", True,
     f"""SELECT (SELECT COUNT(*) FROM aq_observation)
              + (SELECT COUNT(observationdateend) FROM {_PR})"""),
    ("time:inXSDDateTime", True,
     f"""SELECT (SELECT COUNT(start_time) + COUNT(end_time) FROM aq_observation)
              + (SELECT COUNT(observationdatebegin)
                      + COUNT(observationdateend) FROM {_PR})"""),
]
for _i, (_p, _full, _q) in enumerate(MULTI):
    _lab = f"{34 + _i}. {_p} COUNT(*) = rows of all its maps"
    _sq = f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {_p} ?o }}"
    (run_full if _full else run)(check, _lab, _sq, _q)

_n = 34 + len(MULTI)
# COUNT(*) instead of COUNT(DISTINCT STR-filtered): the latter exceeds the
# PostgreSQL statement timeout on 37 M IRIs. The instant IRIs of the four
# maps are disjoint by template (/start, /end, /begin, process /end).
run_full(check, f"{_n}. time:Instant (all four instant maps)",
    """SELECT (COUNT(*) AS ?c) WHERE { ?i a time:Instant }""",
    f"""SELECT (SELECT COUNT(*) * 2 FROM aq_observation)
             + (SELECT COUNT(observationdatebegin)
                     + COUNT(observationdateend) FROM {_PR})""")
run(check, f"{_n + 1}. skos:Concept (all five code lists)",
    """SELECT (COUNT(DISTINCT ?c0) AS ?c) WHERE { ?c0 a skos:Concept .
          FILTER(STRSTARTS(STR(?c0), "http://dd.eionet.europa.eu/")) }""",
    """SELECT (SELECT COUNT(*) FROM aq_pollutant_vocab)
            + (SELECT COUNT(*) FROM aq_validity_vocab)
            + (SELECT COUNT(*) FROM aq_verification_vocab)
            + (SELECT COUNT(*) FROM aq_timezone_vocab)
            + (SELECT COUNT(*) FROM aq_aggregationprocess_vocab)""")
run(check, f"{_n + 2}. aq:operatingPeriod COUNT(*) (date-less processes have none)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?p aq:operatingPeriod ?i }",
    f"SELECT COUNT(*) FROM {_PR} WHERE observationdatebegin IS NOT NULL")

# Offset of the observation times
# Start/End are UTC+01 clock times; the endpoint emits them with "+01:00"
# (view aq_observation_ts + JVM time zone GMT+01:00, see MODELING.md).
print("--- Observation times in UTC+01 " + "-" * 82)
_oid1 = sql("SELECT MIN(observation_id) FROM aq_observation")[0][0]
for _k, _col in (("start", "start_time"), ("end", "end_time")):
    run(check_val, f"{_n + 3 + (_k == 'end')}. Lexical {_k} of obs {_oid1} carries +01:00",
        f"""SELECT (STR(?t) AS ?v) WHERE {{
              <{BASE}observation/{_oid1}/{_k}> time:inXSDDateTime ?t }}""",
        f"""SELECT to_char({_col}, 'YYYY-MM-DD"T"HH24:MI:SS') || '+01:00'
            FROM aq_observation WHERE observation_id = {_oid1}""")
# A filter with explicit +01:00 bounds selects the stored clock-time day;
# the same day written in UTC ("Z") is shifted by one hour.
run(check, f"{_n + 5}. Day 2023-06-15 (+01:00 bounds) = clock-time day in SQL",
    f"""SELECT (COUNT(?o) AS ?c) WHERE {{
          ?o sosa:phenomenonTime/time:hasBeginning/time:inXSDDateTime ?t .
          FILTER(?t >= "2023-06-15T00:00:00+01:00"^^xsd:dateTime &&
                 ?t <  "2023-06-16T00:00:00+01:00"^^xsd:dateTime) }}""",
    """SELECT COUNT(*) FROM aq_observation
       WHERE start_time >= TIMESTAMP '2023-06-15 00:00:00'
         AND start_time <  TIMESTAMP '2023-06-16 00:00:00'""")
run(check, f"{_n + 6}. Day 2023-06-15 in UTC (Z bounds) = clock time shifted by +1 h",
    f"""SELECT (COUNT(?o) AS ?c) WHERE {{
          ?o sosa:phenomenonTime/time:hasBeginning/time:inXSDDateTime ?t .
          FILTER(?t >= "2023-06-15T00:00:00Z"^^xsd:dateTime &&
                 ?t <  "2023-06-16T00:00:00Z"^^xsd:dateTime) }}""",
    """SELECT COUNT(*) FROM aq_observation
       WHERE start_time >= TIMESTAMP '2023-06-15 01:00:00'
         AND start_time <  TIMESTAMP '2023-06-16 01:00:00'""")

print("=" * 118)
n_ok = sum(1 for r in results if r)
print(f"RESULT: {n_ok}/{len(results)} checks passed"
      f"{'  — ALL GREEN' if ok else '  — ERRORS, see above'}")
print("=" * 118)
sys.exit(0 if ok else 1)
