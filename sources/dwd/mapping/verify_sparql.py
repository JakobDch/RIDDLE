# -*- coding: utf-8 -*-
"""Verifies the DWD VKG via SPARQL against the SQL truth.

Usage:  python3 verify_sparql.py            (Ontop on :18138)

Reused vocabularies bring their own instances: sosa.ttl/ssn.ttl declare
example individuals, so every count of sosa:Sensor/Platform/Observation is
restricted to the own IRI space with
FILTER(STRSTARTS(STR(?x), "https://opendata.dwd.de/data/")).
"""
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18138/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="dwd",
          user="riddle", password="riddle")

PFX = """
PREFIX dwd:   <https://opendata.dwd.de/ontology/cdc#>
PREFIX sosa:  <http://www.w3.org/ns/sosa/>
PREFIX ssn:   <http://www.w3.org/ns/ssn/>
PREFIX time:  <http://www.w3.org/2006/time#>
PREFIX qudt:  <http://qudt.org/schema/qudt/>
PREFIX geo:   <http://www.w3.org/2003/01/geo/wgs84_pos#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos:  <http://www.w3.org/2004/02/skos/core#>
PREFIX xsd:   <http://www.w3.org/2001/XMLSchema#>
"""

OWN = 'FILTER(STRSTARTS(STR(?s), "https://opendata.dwd.de/data/"))'


def sparql(q, timeout=1800):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=timeout)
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


results = []


def check(label, sq, qq):
    """Count comparison SPARQL vs. SQL."""
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    results.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:>9}  SQL={n_sql:>9}")
    return ok


# Checks that scan all 21.7 million observation rows run only with
# VERIFY_FULL=1.
FULL = os.environ.get("VERIFY_FULL") == "1"


def check_full(label, *a, **kw):
    if not FULL:
        print(f"[SKIP] {label}  (full scan; set VERIFY_FULL=1)")
        return True
    return check(label, *a, **kw)


def check_val(label, sq, expected, key="v"):
    """Value comparison against an expected value (string comparison)."""
    sp = sparql(sq)
    got = sp[0][key]["value"] if sp else None
    ok = str(got) == str(expected)
    results.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={str(got):>9}  "
          f"EXPECTED={str(expected):>9}")
    return ok


print("=" * 100)
print("DWD CDC — STRUCTURAL VERIFICATION  (SPARQL via Ontop vs. SQL truth)")
print("=" * 100)

# 1-3: base sets
check("1. Stations (sosa:Platform, own IRI space)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:WeatherStation . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station")

check_full("2. Observations total (TT_TU + RF_TU)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a dwd:WeatherObservation . " + OWN + " }",
      "SELECT (SELECT COUNT(*) FROM dwd_observation WHERE tt_tu IS NOT NULL)"
      "     + (SELECT COUNT(*) FROM dwd_observation WHERE rf_tu IS NOT NULL)")

check_full("3. Observations air temperature (WMO 224)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s sosa:observedProperty "
      "<http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224> . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_observation WHERE tt_tu IS NOT NULL")

check_full("4. Observations relative humidity (WMO 12249)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s sosa:observedProperty "
      "<http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/12249> . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_observation WHERE rf_tu IS NOT NULL")

# 5: NULL handling of the -999 missing values
# The source delivers -999 as missing value; it became NULL during loading and
# must produce no observation. Cross-check: no result value <= -999.
check_full("5. Missing values -999 produce NO observation",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s sosa:hasSimpleResult ?v . "
      "FILTER(?v <= -999) " + OWN + " }",
      "SELECT 0")

# 6: sensor instances with periods
check("6. Devices (sosa:Sensor) with installation time",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:MeasuringDevice ; "
      "dwd:operationalPeriod ?p . ?p time:hasBeginning ?b . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_device WHERE von_datum IS NOT NULL")

# For devices still active the DWD does not leave Bis_Datum empty but enters
# the generation date of the metadata file (e.g. 20260419), so an end date is
# no evidence of a removal. The check therefore counts stations with several
# devices for the same observed property, i.e. a change of device.
check("7. Stations with device change (>1 device per observed property)",
      "SELECT (COUNT(DISTINCT ?st) AS ?c) WHERE { "
      "?s a dwd:MeasuringDevice ; sosa:isHostedBy ?st ; sosa:observes ?prop . "
      "?s2 a dwd:MeasuringDevice ; sosa:isHostedBy ?st ; sosa:observes ?prop . "
      "FILTER(STR(?s) < STR(?s2)) "
      'FILTER(STRSTARTS(STR(?st), "https://opendata.dwd.de/data/")) }',
      """SELECT COUNT(DISTINCT stations_id) FROM (
             SELECT stations_id FROM dwd_device
             GROUP BY stations_id, parameter HAVING COUNT(*) > 1
         ) t""")

# 8: quality level QN_9
check("8. QN_9 levels (code list)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:QualityLevel . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_quality_level")

# Distribution: most frequent QN level among the temperature values.
row = sql("""SELECT qn_9, COUNT(*) FROM dwd_observation
             WHERE tt_tu IS NOT NULL AND qn_9 IS NOT NULL
             GROUP BY qn_9 ORDER BY COUNT(*) DESC LIMIT 1""")[0] if FULL else (3, 0)
check_full(f"9. QN_9 distribution: most frequent level (QN={row[0]})",
      "SELECT (COUNT(*) AS ?c) WHERE { "
      "?s sosa:observedProperty <http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224> ; "
      f"dwd:qualityLevelCode {row[0]} . " + OWN + " }",
      f"""SELECT COUNT(*) FROM dwd_observation
          WHERE tt_tu IS NOT NULL AND qn_9 = {row[0]}""")

# 10-12: NUTS1 anchor (IRI form here; live resolution in check 12b)
check("10. Stations with NUTS1 IRI (data.europa.eu)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:WeatherStation ; "
      "dwd:inFederalState ?bl . ?bl dwd:nuts1Region ?nuts . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station WHERE bundesland IS NOT NULL")

# The NUTS1 IRI must follow the EU pattern exactly (federation anchor).
check_val("11. NUTS1 IRI of Niedersachsen is the EU IRI",
          """SELECT ?v WHERE {
                ?bl a dwd:FederalState ; dwd:nuts1Code "DE9" ; dwd:nuts1Region ?v .
             } LIMIT 1""",
          "http://data.europa.eu/nuts/code/DE9")

check("12. All 16 federal states resolved",
      "SELECT (COUNT(DISTINCT ?nuts) AS ?c) WHERE { ?bl a dwd:FederalState ; "
      "dwd:nuts1Region ?nuts }",
      "SELECT COUNT(DISTINCT nuts1_code) FROM dwd_federal_state")

# 12b: the 16 NUTS1 IRIs resolve live in the eu_vocabularies store
#      (Ontop variant :18181, scheme http://data.europa.eu/nuts).
_iris = [b["nuts"]["value"] for b in sparql(
    "SELECT DISTINCT ?nuts WHERE { ?bl a dwd:FederalState ; dwd:nuts1Region ?nuts }")]
_r = requests.post(
    "http://127.0.0.1:18181/sparql",
    data={"query": "PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
                   "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { VALUES ?a { "
                   + " ".join(f"<{i}>" for i in _iris)
                   + " } ?a skos:inScheme <http://data.europa.eu/nuts> }"},
    headers={"Accept": "application/sparql-results+json"}, timeout=300)
_r.raise_for_status()
_hit = int(_r.json()["results"]["bindings"][0]["c"]["value"])
_ok = _hit == len(_iris) == 16
results.append(_ok)
print(f"[{'OK ' if _ok else 'MISMATCH'}] {'12b. NUTS1 IRIs resolved live in eu_vocabularies':56s} "
      f"EUVOC={_hit:>9}  IRIs={len(_iris):>9}")

# 13: German labels (language policy)
check("13. Stations with German @de label",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:WeatherStation ; rdfs:label ?l . "
      "FILTER(LANG(?l) = 'de') " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station WHERE stationsname IS NOT NULL")

# 14: sample against the raw file
# Station 44, first hourly value of the extract, taken from SQL (loaded 1:1
# from produkt_tu_stunde_*.txt).
samp = sql("""SELECT stations_id, to_char(mess_datum,'YYYYMMDDHH24'), tt_tu
              FROM dwd_observation
              WHERE tt_tu IS NOT NULL AND stations_id = 44
              ORDER BY mess_datum LIMIT 1""")[0]
check_val(f"14. Sample value station {samp[0]} @ {samp[1]}",
          f"""SELECT ?v WHERE {{
                <https://opendata.dwd.de/data/observation/{samp[0]}/{samp[1]}/TT>
                    sosa:hasSimpleResult ?v .
             }}""",
          samp[2])

# 15: time datatypes
# sosa:resultTime has a fixed rdfs:range xsd:dateTime.
check_val("15. sosa:resultTime carries xsd:dateTime",
          f"""SELECT (DATATYPE(?t) AS ?v) WHERE {{
                <https://opendata.dwd.de/data/observation/{samp[0]}/{samp[1]}/TT>
                    sosa:resultTime ?t .
             }}""",
          "http://www.w3.org/2001/XMLSchema#dateTime")

# phenomenonTime is an ObjectProperty -> interval node, not a literal.
check_full("16. phenomenonTime is a time:Interval (not a literal)",
      "SELECT (COUNT(*) AS ?c) WHERE { "
      f"<https://opendata.dwd.de/data/observation/{samp[0]}/{samp[1]}/TT> "
      "sosa:phenomenonTime ?i . ?i a time:Interval ; time:hasBeginning ?b ; time:hasEnd ?e . }",
      "SELECT 1")

# 17: units via QUDT
check_val("17. Temperature carries QUDT unit DEG_C",
          f"""SELECT ?v WHERE {{
                <https://opendata.dwd.de/data/observation/{samp[0]}/{samp[1]}/TT>
                    qudt:hasUnit ?v .
             }}""",
          "http://qudt.org/vocab/unit/DEG_C")

# 18: aggregate -- annual mean of a station
# Set semantics: group via the observation IRI, otherwise identical measured
# values of the same station merge.
agg = sql("""SELECT ROUND(AVG(tt_tu), 2) FROM dwd_observation
             WHERE stations_id = 44 AND tt_tu IS NOT NULL
               AND mess_datum >= '2023-01-01' AND mess_datum < '2024-01-01'""")[0][0]
sp = sparql("""SELECT (ROUND(AVG(?v) * 100) / 100 AS ?v2) WHERE {
                 ?s a dwd:WeatherObservation ;
                    dwd:stationId 44 ;
                    sosa:observedProperty <http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224> ;
                    sosa:hasSimpleResult ?v ;
                    sosa:resultTime ?t .
                 FILTER(?t >= "2023-01-01T00:00:00"^^xsd:dateTime
                     && ?t <  "2024-01-01T00:00:00"^^xsd:dateTime)
               }""")
got = sp[0]["v2"]["value"] if sp and "v2" in sp[0] else None
ok = got is not None and abs(float(got) - float(agg)) < 0.02
results.append(ok)
print(f"[{'OK ' if ok else 'MISMATCH'}] {'18. Annual mean 2023 station 44 (aggregate)':56s} "
      f"SPARQL={got}  SQL={agg}")

# 19: historical/recent split, no duplicates
check_full("19. Observations from 'historical' (quality-controlled)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a dwd:WeatherObservation ; "
      "dwd:datasetPart 'historical' ; sosa:observedProperty "
      "<http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224> . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_observation "
      "WHERE tt_tu IS NOT NULL AND quelle = 'historical'")

# 20: observation -> device (temporal join)
check_full("20. Observations with assigned device (interval join)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s sosa:observedProperty "
      "<http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224> ; "
      "sosa:madeBySensor ?d . " + OWN + " }",
      """SELECT COUNT(DISTINCT (o.stations_id, o.mess_datum))
         FROM dwd_observation o
         JOIN dwd_device d
           ON d.stations_id = o.stations_id AND d.parameter = 'TT_TU'
          AND o.mess_datum >= d.von_datum
          AND (d.bis_datum IS NULL OR o.mess_datum < d.bis_datum + INTERVAL '1 day')
         WHERE o.tt_tu IS NOT NULL""")

# 21: location history
check("21. Location periods (stations get relocated)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:StationLocation . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station_geography")

# 22-28: location/operator periods and device dates
check("22. Location periods with end (time:hasEnd)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:StationLocation ; "
      "dwd:operationalPeriod ?p . ?p time:hasEnd ?e . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station_geography WHERE bis_datum IS NOT NULL")
check("23. Operator periods with beginning",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:OperatorPeriod ; "
      "dwd:operationalPeriod ?p . ?p time:hasBeginning ?b . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station_operator WHERE von_datum IS NOT NULL")
check("24. Operator periods with end",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:OperatorPeriod ; "
      "dwd:operationalPeriod ?p . ?p time:hasEnd ?e . " + OWN + " }",
      "SELECT COUNT(*) FROM dwd_station_operator WHERE von_datum IS NOT NULL "
      "AND bis_datum IS NOT NULL")
check("25. Operator DWD at station 44 since 1993-07-01 (time:inXSDDate)",
      """SELECT (COUNT(*) AS ?c) WHERE {
           <https://opendata.dwd.de/data/station/44> dwd:hasOperatorPeriod ?o .
           ?o dwd:operatorName "DWD" ; dwd:operationalPeriod ?p .
           ?p time:hasBeginning ?b . ?b time:inXSDDate ?d .
           FILTER(?d = "1993-07-01"^^xsd:date) }""",
      """SELECT COUNT(*) FROM dwd_station_operator WHERE stations_id = 44
         AND betreibername = 'DWD' AND von_datum = DATE '1993-07-01'""")
# Active devices carry the creation date of the metadata file as end date;
# the latest end date of the historical metadata is that file date
# (2026-04-19).
# Two stations without a historical ZIP carry the recent file date
# (2026-11-03), so the date is taken from the most frequent end date.
fdate = str(sql("SELECT bis_datum FROM dwd_device GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1")[0][0])
check(f"26. Devices with end date {fdate} (date of the metadata file)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:MeasuringDevice ;
           dwd:operationalPeriod ?p . ?p time:hasEnd ?e . ?e time:inXSDDate ?d .
           FILTER(?d = "%s"^^xsd:date) }""" % fdate,
      f"SELECT COUNT(*) FROM dwd_device WHERE bis_datum = DATE '{fdate}'")
check("27. Devices per station 44 (installed before 2010)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a dwd:MeasuringDevice ;
           sosa:isHostedBy <https://opendata.dwd.de/data/station/44> ;
           dwd:operationalPeriod ?p . ?p time:hasBeginning ?b . ?b time:inXSDDate ?d .
           FILTER(?d < "2010-01-01"^^xsd:date) }""",
      "SELECT COUNT(*) FROM dwd_device WHERE stations_id = 44 AND von_datum < DATE '2010-01-01'")

print("=" * 100)
n_ok = sum(results)
print(f"RESULT: {n_ok}/{len(results)} checks passed")
print("=" * 100)
sys.exit(0 if n_ok == len(results) else 1)
