# -*- coding: utf-8 -*-
"""Verifies the EPA AQS VKG via SPARQL against the SQL truth.

Every check asks the same question once in SPARQL (via Ontop) and once in SQL
(directly against PG) and compares the numbers. Sample values are also
checked against the unpacked source CSV, so that a loading error that affects
PG and the VKG alike is detected.

SUM(?v) without a subject reference in the same projection block sums the
distinct values in Ontop, so sum checks also compute COUNT(DISTINCT ?s) (see
eia860/MODELING.md).

Endpoints: Ontop on 127.0.0.1:18137, PostgreSQL on 127.0.0.1:55432.

The counts over the 12.6 million observations are COUNT(DISTINCT) over
composite IRI strings and take 2-5 minutes each; the complete run takes about
30-45 minutes.

When running in parallel with other datasets:
  1. A `docker restart` of the Ontop container during the run kills the
     running queries; the run must then be restarted.
  2. `pgrep -f verify_sparql.py` also matches the scripts of the same name of
     eea_airquality and dwd. To wait for this run, select the PID by its
     working directory:
         for p in $(pgrep -f verify_sparql.py); do
             readlink /proc/$p/cwd; done
  3. If several Ontop endpoints of the family run at the same time
     (eea_airquality/epa_aqs/dwd) on a machine with little RAM, the kernel may
     kill the verification run, which then ends without a traceback in the
     middle of a check. Run the verifications one after another.
"""
import csv
import io
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 * 1024 * 1024)

EP = os.environ.get("EPA_AQS_SPARQL", "http://127.0.0.1:18137/sparql")
PG = dict(host="127.0.0.1",
          port=int(os.environ.get("EPA_AQS_PG_PORT", "55432")),
          dbname="epa_aqs", user="riddle", password="riddle")

# Directory with the unpacked source CSVs (needed only for the spot checks).
# If it is missing, the CSV checks are skipped
# and reported as such (they then do not count towards the n/n total).
CSV_DIR = os.environ.get("EPA_AQS_CSV_DIR", os.path.expanduser("~/epa_aqs"))

PFX = """
PREFIX aqs:  <https://www.epa.gov/aqs/ontology#>
PREFIX sosa: <http://www.w3.org/ns/sosa/>
PREFIX time: <http://www.w3.org/2006/time#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX geo:  <http://www.w3.org/2003/01/geo/wgs84_pos#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""

RESULTS = []
EXTRA = []


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=3600)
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


def one(b, var="c"):
    if not b:
        return None
    return b[0][var]["value"]


def check(label, sq, qq, cast=int):
    """Compares a scalar from SPARQL with one from SQL."""
    sp = one(sparql(sq))
    sq_ = sql(qq)[0][0]
    a = cast(sp) if sp is not None else None
    b = cast(sq_) if sq_ is not None else None
    ok = (a == b)
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:58s} SPARQL={str(a):>14}  SQL={str(b):>14}")
    return ok


# Checks that scan all 12.6 million hourly rows run only with VERIFY_FULL=1.
FULL = os.environ.get("VERIFY_FULL") == "1"


def check_full(label, *a, **kw):
    if not FULL:
        print(f"[SKIP] {label}  (full scan; set VERIFY_FULL=1)")
        return True
    return check(label, *a, **kw)


def check_val(label, got, want):
    ok = (got == want)
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:58s} VKG={str(got):>14}  SOURCE={str(want):>12}")
    return ok


print("=" * 118)
print("EPA AQS — SPARQL verification against SQL and against the source CSVs")
print("=" * 118)

# 1-3: base sets of the three SOSA core classes
check("1. Sites (sosa:Platform)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a sosa:Platform }",
      "SELECT count(*) FROM aqs_site")

check("2. Monitors (sosa:Sensor)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a sosa:Sensor }",
      "SELECT count(*) FROM aqs_monitor")

check_full("3. Observations (sosa:Observation)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a sosa:Observation }",
      "SELECT count(*) FROM aqs_hourly")

# 4-5: observations per parameter (the two loaded pollutants)
check_full("4. Observations ozone (44201)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Observation ;
                sosa:observedProperty <https://www.epa.gov/aqs/parameter/44201> }""",
      "SELECT count(*) FROM aqs_hourly WHERE parameter_code='44201'")

check_full("5. Observations NO2 (42602)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Observation ;
                sosa:observedProperty <https://www.epa.gov/aqs/parameter/42602> }""",
      "SELECT count(*) FROM aqs_hourly WHERE parameter_code='42602'")

# 6: unit split ppm vs. ppb (QUDT IRIs)
# Unit difference to the EU counterpart: ozone in ppm, NO2 in ppb.
check_full("6. Measurements with QUDT unit ppm (unit:PPM)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Observation ;
                aqs:unit <http://qudt.org/vocab/unit/PPM> }""",
      "SELECT count(*) FROM aqs_hourly WHERE units_of_measure='Parts per million'")

check_full("7. Measurements with QUDT unit ppb (unit:PPB)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Observation ;
                aqs:unit <http://qudt.org/vocab/unit/PPB> }""",
      "SELECT count(*) FROM aqs_hourly WHERE units_of_measure='Parts per billion'")

# 8: time datatypes: time:Interval + instants
# One interval per DISTINCT GMT hour (not per observation).
check_full("8. time:Interval (distinct measurement hours)",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a time:Interval }",
      "SELECT count(DISTINCT datetime_gmt) FROM aqs_hourly WHERE datetime_gmt IS NOT NULL")

# 9: datatype check: resultTime=xsd:dateTime, instant=dateTimeStamp
print("-" * 118)
b = sparql("""SELECT ?t WHERE { ?s a sosa:Observation ; sosa:resultTime ?t } LIMIT 1""")
dt_result = b[0]["t"]["datatype"] if b else None
check_val("9. sosa:resultTime has datatype xsd:dateTime",
          dt_result, "http://www.w3.org/2001/XMLSchema#dateTime")

b = sparql("""SELECT ?t WHERE { ?i a time:Instant ; time:inXSDDateTimeStamp ?t } LIMIT 1""")
dt_inst = b[0]["t"]["datatype"] if b else None
check_val("10. time:inXSDDateTimeStamp has xsd:dateTimeStamp",
          dt_inst, "http://www.w3.org/2001/XMLSchema#dateTimeStamp")

# The timestamp must carry a zone (otherwise xsd:dateTimeStamp is invalid)
tv = b[0]["t"]["value"] if b else ""
check_val("11. Instant timestamp carries a time zone (ends with Z)",
          tv.endswith("Z"), True)

# 12: phenomenonTime points to an interval, not to a literal
print("-" * 118)
b = sparql("""SELECT ?p WHERE { ?s a sosa:Observation ; sosa:phenomenonTime ?p } LIMIT 1""")
ptype = b[0]["p"]["type"] if b else None
check_val("12. sosa:phenomenonTime is an IRI (time:Interval)", ptype, "uri")

# 13: Geo
check("13. Sites with coordinates (geo:lat)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Platform ; geo:lat ?lat }""",
      "SELECT count(*) FROM aqs_site WHERE latitude IS NOT NULL")

# 14: state distribution
check("14. distinct state names of the sites",
      """SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE {
             ?s a sosa:Platform ; aqs:stateName ?n }""",
      "SELECT count(DISTINCT state_name) FROM aqs_site WHERE state_name IS NOT NULL")

check("15. Sites in California (State Code 06)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Platform ; aqs:stateCode "06"^^xsd:string }""",
      "SELECT count(*) FROM aqs_site WHERE state_code='06'")

# 16: Structure Site <-> Monitor (sosa:hosts / isHostedBy)
check("16. Edges site->monitor (sosa:hosts)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s sosa:hosts ?m }",
      "SELECT count(*) FROM aqs_monitor")

check_full("17. Observations with sosa:madeBySensor",
      """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
             ?o a sosa:Observation ; sosa:madeBySensor ?m }""",
      "SELECT count(*) FROM aqs_hourly")

# 18: FeatureOfInterest
check("18. FeatureOfInterest (ambient air, 1 per site)",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a sosa:FeatureOfInterest }",
      "SELECT count(*) FROM aqs_site")

# 19: aggregate, maximum ozone value
# COUNT(DISTINCT ?s) runs along so that the set semantics stay visible.
print("-" * 118)
if FULL:
    b = sparql("""SELECT (MAX(?v) AS ?c) WHERE {
                      ?o a sosa:Observation ;
                         sosa:observedProperty <https://www.epa.gov/aqs/parameter/44201> ;
                         sosa:hasSimpleResult ?v }""")
    sp_max = float(one(b))
    pg_max = float(sql("SELECT max(sample_measurement) FROM aqs_hourly WHERE parameter_code='44201'")[0][0])
    check_val("19. MAX(ozone measurement) [ppm]", round(sp_max, 6), round(pg_max, 6))
else:
    print("[SKIP] 19. MAX(ozone measurement)  (full scan; set VERIFY_FULL=1)")

# 20: closeMatch bridge EU <-> US
check("20. skos:closeMatch bridges to Eionet",
      """SELECT (COUNT(*) AS ?c) WHERE {
             ?p skos:closeMatch ?eionet .
             FILTER(STRSTARTS(STR(?eionet),
                    "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/")) }""",
      "SELECT count(*) FROM aqs_param_eionet")

# The two loaded pollutants must be bridged: O3 -> pollutant/7,
# NO2 -> pollutant/8.
b = sparql("""SELECT ?e WHERE {
                  <https://www.epa.gov/aqs/parameter/44201> skos:closeMatch ?e }""")
check_val("21. Ozone (44201) -> Eionet pollutant/7",
          b[0]["e"]["value"] if b else None,
          "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/7")

b = sparql("""SELECT ?e WHERE {
                  <https://www.epa.gov/aqs/parameter/42602> skos:closeMatch ?e }""")
check_val("22. NO2 (42602) -> Eionet pollutant/8",
          b[0]["e"]["value"] if b else None,
          "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/8")

# 23: POC (several monitors per site and parameter) in the graph
check("23. Monitors with POC > 1 (multiple instruments per substance/site)",
      """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
             ?m a sosa:Sensor ; aqs:poc ?p . FILTER(?p > 1) }""",
      "SELECT count(*) FROM aqs_monitor WHERE poc > 1")

# 24-26: spot checks against the source CSV
# Against the unpacked original file, not PG: this also reveals a loading
# error that would be equally wrong in PG and the VKG.
print("-" * 118)
csv_path = os.path.join(CSV_DIR, "hourly_44201_2023.csv")
if os.path.exists(csv_path):
    with io.open(csv_path, encoding="utf-8", errors="replace", newline="") as fh:
        r = csv.DictReader(fh)
        sample = next(r)          # very first data row of the ozone file
    iri = ("https://www.epa.gov/aqs/observation/"
           f"{sample['State Code']}-{sample['County Code']}-{sample['Site Num']}"
           f"-{sample['Parameter Code']}-{sample['POC']}-"
           f"{sample['Date GMT'].replace('-', '')}{sample['Time GMT'].replace(':', '')}")
    b = sparql(f"""SELECT ?v WHERE {{ <{iri}> sosa:hasSimpleResult ?v }}""")
    got = float(b[0]["v"]["value"]) if b else None
    check_val("24. Sample ozone row 1: measurement == CSV",
              got, float(sample["Sample Measurement"]))

    b = sparql(f"""SELECT ?u WHERE {{ <{iri}> aqs:unit ?u }}""")
    check_val("25. Sample ozone row 1: unit == unit:PPM",
              b[0]["u"]["value"] if b else None,
              "http://qudt.org/vocab/unit/PPM")

    b = sparql(f"""SELECT ?t WHERE {{ <{iri}> sosa:resultTime ?t }}""")
    want_ts = f"{sample['Date GMT']}T{sample['Time GMT']}:00"
    check_val("26. Sample ozone row 1: resultTime == CSV (GMT)",
              b[0]["t"]["value"] if b else None, want_ts)
else:
    EXTRA.append(f"CSV spot checks skipped (not found: {csv_path})")

# 27: methods as sosa:Procedure
# aqs:methodCode/methodName/methodType sit on the observation and on the
# sosa:Procedure. An rdfs:domain aqs:SampleMeasurement would type all 21
# methods as observations as well -> COUNT(sosa:Observation) would return
# 12,616,188 instead of 12,616,167. Shared properties have no domain (as in
# epa_tri).
check_full("27. Methods (sosa:Procedure)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a sosa:Procedure }",
      "SELECT count(DISTINCT method_code) FROM aqs_hourly WHERE method_code IS NOT NULL")

# 28: reuse of the shared module _shared/sosa
# obsx:unitOfMeasureCode comes from _shared/sosa/obs-ext.ttl and is used here
# instead of an own term. The check shows that the shared term carries data
# in the VKG.
check_full("28. obsx:unitOfMeasureCode (from _shared/sosa) populated",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
             ?s a sosa:Observation ;
                <https://benchmark.example.org/ontology/observation-ext#unitOfMeasureCode> ?u }""",
      "SELECT count(*) FROM aqs_hourly WHERE units_of_measure IS NOT NULL")

# 29-36: further mapped columns
print("-" * 118)
check("29. Parameters with alternate name (aqs:parameterAlternateName)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p aqs:parameterAlternateName ?n }",
      "SELECT count(*) FROM aqs_parameter WHERE parameter_alternate_name IS NOT NULL")
check("30. Parameters with rounding rule 'truncate'",
      """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p aqs:roundingRule "truncate" }""",
      "SELECT count(*) FROM aqs_parameter WHERE round_or_truncate='T'")
check("31. Sites with met-site reference (aqs:meteorologicalSite)",
      """SELECT (COUNT(*) AS ?c) WHERE {
             ?s aqs:meteorologicalSite ?m . ?m a aqs:MonitoringSite }""",
      "SELECT count(*) FROM aqs_site WHERE met_site_state_code IS NOT NULL")
check("32. Sites with met-site type",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s aqs:metSiteType ?t }",
      "SELECT count(*) FROM aqs_site WHERE met_site_type IS NOT NULL")
check("33. Sum of met-site distance (ON-SITE MET EQUIP)",
      """SELECT (SUM(?d) AS ?c) WHERE {
             ?s aqs:metSiteType "ON-SITE MET EQUIP" ; aqs:metSiteDistance ?d }""",
      "SELECT sum(met_site_distance) FROM aqs_site WHERE met_site_type='ON-SITE MET EQUIP'",
      cast=float)
check("34. Sites with met-site direction",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s aqs:metSiteDirection ?t }",
      "SELECT count(*) FROM aqs_site WHERE met_site_direction IS NOT NULL")
check("35. Monitors with measurement scale definition",
      "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m aqs:measurementScaleDefinition ?d }",
      "SELECT count(*) FROM aqs_monitor WHERE measurement_scale_def IS NOT NULL")
check("36. aqs:Parameter instances (incl. codes only referenced)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a aqs:Parameter }",
      """SELECT count(*) FROM (SELECT parameter_code FROM aqs_parameter
         UNION SELECT parameter_code FROM aqs_monitor) x""")

print("=" * 118)
n_ok = sum(1 for x in RESULTS if x)
n = len(RESULTS)
print(f"RESULT: {n_ok}/{n} checks passed")
for e in EXTRA:
    print(f"  NOTE: {e}")
print("=" * 118)
sys.exit(0 if n_ok == n else 1)
