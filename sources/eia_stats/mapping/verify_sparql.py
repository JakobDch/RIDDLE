# -*- coding: utf-8 -*-
"""Verifies the eia_stats VKG via SPARQL against the SQL truth.

In addition to the pure structure checks, this script contains the
FEDERATION check against `eia860`: the facility-fuel route produces plant IRIs
with the same template as the register, and exactly this join is counted.

Usage:   python3 verify_sparql.py
Ports:   eia_stats Ontop 18135, eia860 Ontop 18128, Postgres 55432 (localhost)
         Override for another build: EIA_STATS_SPARQL, EIA_STATS_PGPORT
         (eia860 stays on 18128/55432).
"""
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("EIA_STATS_SPARQL", "http://127.0.0.1:18135/sparql")
EP_EIA860 = "http://127.0.0.1:18128/sparql"
PG = dict(host="127.0.0.1", port=int(os.environ.get("EIA_STATS_PGPORT", "55432")),
          dbname="eia_stats", user="riddle", password="riddle")
PG860 = dict(host="127.0.0.1", port=55432, dbname="eia860",
             user="riddle", password="riddle")

PFX = """
PREFIX qb:      <http://purl.org/linked-data/cube#>
PREFIX eiastat: <https://www.eia.gov/ontology/eia-stats#>
PREFIX eia:     <https://www.eia.gov/ontology/eia860#>
PREFIX skos:    <http://www.w3.org/2004/02/skos/core#>
PREFIX sdmx-dimension: <http://purl.org/linked-data/sdmx/2009/dimension#>
PREFIX sdmx-measure:   <http://purl.org/linked-data/sdmx/2009/measure#>
PREFIX sdmx-attribute: <http://purl.org/linked-data/sdmx/2009/attribute#>
PREFIX xsd:     <http://www.w3.org/2001/XMLSchema#>
"""


def sparql(q, ep=EP):
    r = requests.post(ep, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q, cfg=PG):
    c = psycopg2.connect(**cfg)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


def check(label, sq, qq, cfg=PG):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq, cfg)[0][0]
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:58s} SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 94)
print("eia_stats — CUBE VERIFICATION  (SPARQL over Ontop vs. SQL truth)")
print("=" * 94)
ok = True
n = 0

# 1-3. Observations per DataSet
# qb:Observation is the central class; every row of every route is exactly one.
CAP_ROWS = sql("SELECT COUNT(*) FROM eia_stats_capability")[0][0]

n += 1
ok &= check("Observations total (all four cubes)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a qb:Observation }",
            """SELECT (SELECT COUNT(*) FROM eia_stats_capability)
                    + (SELECT COUNT(*) FROM eia_stats_epod)
                    + (SELECT COUNT(*) FROM eia_stats_facility_fuel)
                    + (SELECT COUNT(*) FROM eia_stats_facility_fuel_monthly)""")

n += 1
ok &= check("  of which DataSet electric-power-operational-data",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetOperationalData }""",
            "SELECT COUNT(*) FROM eia_stats_epod")

n += 1
ok &= check("  of which DataSet facility-fuel",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetFacilityFuel }""",
            "SELECT COUNT(*) FROM eia_stats_facility_fuel")

n += 1
ok &= check("  of which DataSet facility-fuel monthly",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetFacilityFuelMonthly }""",
            "SELECT COUNT(*) FROM eia_stats_facility_fuel_monthly")

if CAP_ROWS:
    n += 1
    ok &= check("  of which DataSet capability",
                """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                     ?o qb:dataSet eiastat:datasetCapability }""",
                "SELECT COUNT(*) FROM eia_stats_capability")

# 4. Code lists
print("-" * 94)
# `?c2 a skos:Concept` alone also counts
#    (a) the 135 sdmx-concept: concepts that the reused SDMX ontology itself
#        declares (refArea, obsValue, unitMeasure, …), and
#    (b) the target IRIs of the crosswalk (.../code/eia860-energysource/BIT …),
#        which are skos:Concept as well but come from the crosswalk table.
# The count is therefore restricted to the own schemes via skos:inScheme.
n += 1
ok &= check("Code-list concepts (all own schemes)",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 a skos:Concept ; skos:inScheme ?s }""",
            "SELECT COUNT(*) FROM eia_stats_codelist")

n += 1
ok &= check("  Fuel codes EIA-923 (fueltype scheme)",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 skos:inScheme eiastat:fuelTypeScheme }""",
            "SELECT COUNT(*) FROM eia_stats_codelist WHERE scheme='fueltype'")

# Aggregate codes such as US, ALL, 99 are sums and are marked.
n += 1
ok &= check("  of which aggregate codes (double-count trap)",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 skos:inScheme eiastat:fuelTypeScheme ;
                     eiastat:isAggregate true }""",
            """SELECT COUNT(*) FROM eia_stats_codelist
               WHERE scheme='fueltype' AND is_aggregate""")

# 5. Dimensions of the EIA-923 route
print("-" * 94)
n += 1
ok &= check("Observations with area dimension (refArea)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetOperationalData ;
                    sdmx-dimension:refArea ?a }""",
            "SELECT COUNT(*) FROM eia_stats_epod")

# Texas, wind, generation — a concrete domain sample.
n += 1
ok &= check("Sample TX wind (WND) generation, all sectors/years",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetOperationalData ;
                    sdmx-dimension:refArea <https://www.eia.gov/code/state/TX> ;
                    eiastat:fuelType <https://www.eia.gov/code/fueltype/WND> ;
                    qb:measureType <https://www.eia.gov/code/measure/GEN> }""",
            """SELECT COUNT(*) FROM eia_stats_epod
               WHERE location='TX' AND fueltypeid='WND' AND measure='GEN'""")

# Capacity sample: Texas, wind, 2023, nameplate — a concrete value that can
# be looked up, rather than just a row count.
if CAP_ROWS:
    r = sparql("""SELECT ?v WHERE {
                    ?o qb:dataSet eiastat:datasetCapability ;
                       sdmx-dimension:refArea <https://www.eia.gov/code/state/TX> ;
                       eiastat:energySource <https://www.eia.gov/code/energysource/WND> ;
                       eiastat:producerType <https://www.eia.gov/code/producertype/TOT> ;
                       qb:measureType <https://www.eia.gov/code/measure/nameplate-capacity> ;
                       eiastat:refYear "2023"^^xsd:gYear ;
                       sdmx-measure:obsValue ?v }""")
    s = sql("""SELECT value FROM eia_stats_capability
               WHERE stateid='TX' AND energysourceid='WND'
                 AND producertypeid='TOT' AND measure='nameplate-capacity'
                 AND period=2023""")
    a = float(r[0]["v"]["value"]) if r else None
    b = float(s[0][0]) if s else None
    smp = a is not None and b is not None and abs(a - b) < 1e-6
    print(f"[{'OK ' if smp else 'MISMATCH'}] "
          f"{'Sample TX wind 2023 nameplate (MW)':58s} "
          f"SPARQL={a}  SQL={b}")
    ok &= smp
    n += 1

# 6. DPV exists only in the statistics
print("-" * 94)
# DPV = estimated small-scale photovoltaics. In the register eia860 (threshold
# 1 MW) this code does not occur; the statistics have it, which makes "how
# much solar does California have?" ambiguous.
n += 1
ok &= check("DPV observations (small-scale PV, ABSENT from register)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o eiastat:fuelType <https://www.eia.gov/code/fueltype/DPV> }""",
            "SELECT COUNT(*) FROM eia_stats_epod WHERE fueltypeid='DPV'")

dpv_860 = sql("""SELECT COUNT(*) FROM eia860_generator
                 WHERE 'DPV' IN (energy_source_1, energy_source_2,
                                 energy_source_3, energy_source_4,
                                 energy_source_5, energy_source_6)""", PG860)[0][0]
dpv_stat = sql("SELECT COUNT(*) FROM eia_stats_epod WHERE fueltypeid='DPV'")[0][0]
befund = (dpv_860 == 0 and dpv_stat > 0)
print(f"[{'OK ' if befund else 'MISMATCH'}] "
      f"{'  FINDING: DPV in statistics yes, in register no':58s} "
      f"Statistics={dpv_stat:8d}  eia860={dpv_860:8d}")
ok &= befund
n += 1

# The crosswalk states the same declaratively: DPV has no match edge.
n += 1
ok &= check("Crosswalk codes WITH counterpart in register",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 eiastat:eia860Code ?code }""",
            """SELECT COUNT(*) FROM eia_stats_fuel_crosswalk
               WHERE eia860_code IS NOT NULL""")

# SKOS inheritance: `skos:exactMatch rdfs:subPropertyOf skos:closeMatch`, and
# both are owl:SymmetricProperty (skos.ttl). `?c2 skos:closeMatch ?t`
# therefore returns all 27 match rows (13 close + 14 exact) plus their
# inverses, not only the 13 closeMatch rows. The query is restricted via
# eiastat:eia860Code, which fixes the direction (the subject must be a
# statistics code).
n += 1
ok &= check("  Codes with match edge into register (close+exact, directed)",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 skos:closeMatch ?t ; eiastat:eia860Code ?code }""",
            """SELECT COUNT(*) FROM eia_stats_fuel_crosswalk
               WHERE match_type IN ('closeMatch','exactMatch')
                 AND eia860_code IS NOT NULL""")

# Every crosswalk row carries an (English) scopeNote,
# including those without a register code (DPV, coal/petroleum groups); OBM/TSN
# are narrowMatch (the statistics group is broader than the register code).
n += 1
ok &= check("  Crosswalk codes with scopeNote (all rows)",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 skos:scopeNote ?n ; skos:inScheme ?s }""",
            "SELECT COUNT(*) FROM eia_stats_fuel_crosswalk")
n += 1
ok &= check("  Codes with narrowMatch edge into register",
            """SELECT (COUNT(DISTINCT ?c2) AS ?c) WHERE {
                 ?c2 skos:narrowMatch ?t ; eiastat:eia860Code ?code }""",
            """SELECT COUNT(*) FROM eia_stats_fuel_crosswalk
               WHERE match_type = 'narrowMatch'""")
n += 1
ok &= check("Measure codes as concepts with label (measureScheme)",
            """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
                 ?m skos:inScheme eiastat:measureScheme ; skos:prefLabel ?l }""",
            "SELECT COUNT(*) FROM eia_stats_codelist WHERE scheme='measure'")
n += 1
ok &= check("  every used measure IRI has a concept",
            """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
                 ?o qb:measureType ?m . ?m skos:prefLabel ?l }""",
            """SELECT COUNT(*) FROM (SELECT measure FROM eia_stats_capability
                 UNION SELECT measure FROM eia_stats_epod
                 UNION SELECT measure FROM eia_stats_facility_fuel
                 UNION SELECT measure FROM eia_stats_facility_fuel_monthly) x""")
n += 1
ok &= check("Prime mover codes with label",
            """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
                 ?m skos:inScheme eiastat:primeMoverScheme ; skos:prefLabel ?l }""",
            "SELECT COUNT(*) FROM eia_stats_codelist WHERE scheme='primemover'")

# 7. The federation join to eia860
print("-" * 94)
# The facility-fuel route produces plant IRIs with the template from
# eia860.r2rml.ttl. That both sides produce the same IRIs is counted here:
# number of distinct plant IRIs in the statistics that also exist in the
# register.
n += 1
ok &= check("Distinct plant IRIs in statistics (facility-fuel)",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetFacilityFuel ;
                    eiastat:plant ?p }""",
            "SELECT COUNT(DISTINCT plantcode) FROM eia_stats_facility_fuel")

# Cross-check against the eia860 endpoint: how many of these IRIs does the
# register know as eia:Plant? Must be identical, because the build filters
# against eia860.
stat_iris = {b["p"]["value"] for b in sparql(
    """SELECT DISTINCT ?p WHERE {
         ?o qb:dataSet eiastat:datasetFacilityFuel ; eiastat:plant ?p }""")}
reg_iris = {b["p"]["value"] for b in sparql(
    "SELECT DISTINCT ?p WHERE { ?p a eia:Plant }", EP_EIA860)}
joined = len(stat_iris & reg_iris)
ok_join = (joined == len(stat_iris) and joined > 0)
print(f"[{'OK ' if ok_join else 'MISMATCH'}] "
      f"{'  IRI join against eia860 endpoint (federation)':58s} "
      f"Matches={joined:8d}  Statistics={len(stat_iris):8d}")
ok &= ok_join
n += 1

# 8. Aggregate under RDF set semantics
print("-" * 94)
# With a plain SUM(?v), Ontop sums the distinct values. With
# COUNT(DISTINCT ?o) in the same projection block the sum is correct
# (see eia860/MODELING.md).
r = sparql("""SELECT (COUNT(DISTINCT ?o) AS ?n) (SUM(?v) AS ?c) WHERE {
                ?o qb:dataSet eiastat:datasetFacilityFuel ;
                   sdmx-measure:obsValue ?v ;
                   eiastat:refYear "2023"^^xsd:gYear }""")
s = sql("""SELECT SUM(value) FROM eia_stats_facility_fuel
           WHERE period=2023 AND value IS NOT NULL""")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) / max(abs(b), 1.0) < 1e-6
print(f"[{'OK ' if agg else 'MISMATCH'}] "
      f"{'Sum of plant generation 2023 (MWh, aggregate)':58s} "
      f"SPARQL={a:.1f}  SQL={b:.1f}")
ok &= agg
n += 1

# 8b. Monthly facility cube
# The months must not change any annual result: they carry eiastat:refMonth,
# never eiastat:refYear. Checked from both sides.
print("-" * 94)
n += 1
ok &= check("Monthly observations WITH refYear (must be 0)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetFacilityFuelMonthly ;
                    eiastat:refYear ?y }""",
            "SELECT 0")
n += 1
ok &= check("Observations with refYear = rows of annual cubes",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o eiastat:refYear ?y }""",
            """SELECT (SELECT COUNT(*) FROM eia_stats_capability)
                    + (SELECT COUNT(*) FROM eia_stats_epod)
                    + (SELECT COUNT(*) FROM eia_stats_facility_fuel)""")
n += 1
ok &= check("Observations with refMonth = monthly rows",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o eiastat:refMonth ?m }""",
            "SELECT COUNT(*) FROM eia_stats_facility_fuel_monthly")
n += 1
ok &= check("  Months 2001-01 .. 2025-12, no 2026 (distinct)",
            """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?o eiastat:refMonth ?m }""",
            """SELECT COUNT(DISTINCT period) FROM eia_stats_facility_fuel_monthly
               WHERE period BETWEEN '2001-01' AND '2025-12'""")
n += 1
ok &= check("Distinct plant IRIs in monthly cube",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetFacilityFuelMonthly ;
                    eiastat:plant ?p }""",
            "SELECT COUNT(DISTINCT plantcode) FROM eia_stats_facility_fuel_monthly")
mon_iris = {b["p"]["value"] for b in sparql(
    """SELECT DISTINCT ?p WHERE {
         ?o qb:dataSet eiastat:datasetFacilityFuelMonthly ; eiastat:plant ?p }""")}
joined_m = len(mon_iris & reg_iris)
ok_join_m = (joined_m == len(mon_iris) and joined_m > 0)
print(f"[{'OK ' if ok_join_m else 'MISMATCH'}] "
      f"{'  IRI join monthly cube against eia860 endpoint':58s} "
      f"Matches={joined_m:8d}  Statistics={len(mon_iris):8d}")
ok &= ok_join_m
n += 1

# Plant 3 (Barry), December 2025: value lookup with the typed month literal.
r = sparql("""SELECT ?v WHERE {
                ?o eiastat:plant <https://www.eia.gov/data/plant/3> ;
                   eiastat:refMonth "2025-12"^^xsd:gYearMonth ;
                   sdmx-measure:obsValue ?v }""")
s = sql("""SELECT value FROM eia_stats_facility_fuel_monthly
           WHERE plantcode=3 AND period='2025-12'""")
a = float(r[0]["v"]["value"]) if len(r) == 1 else None
b = float(s[0][0]) if len(s) == 1 else None
smp = a is not None and b is not None and abs(a - b) < 1e-6
print(f"[{'OK ' if smp else 'MISMATCH'}] "
      f"{'Sample plant 3 (Barry) 2025-12 (MWh)':58s} SPARQL={a}  SQL={b}")
ok &= smp
n += 1

# Sum over all months of 2023 (COUNT(DISTINCT ?o) in the same block, see 8).
r = sparql("""SELECT (COUNT(DISTINCT ?o) AS ?n) (SUM(?v) AS ?c) WHERE {
                ?o qb:dataSet eiastat:datasetFacilityFuelMonthly ;
                   eiastat:refMonth ?m ; sdmx-measure:obsValue ?v .
                FILTER(STRSTARTS(STR(?m), "2023-")) }""")
s = sql("""SELECT SUM(value) FROM eia_stats_facility_fuel_monthly
           WHERE period LIKE '2023-%' AND value IS NOT NULL""")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) / max(abs(b), 1.0) < 1e-6
print(f"[{'OK ' if agg else 'MISMATCH'}] "
      f"{'Sum of monthly generation 2023 (MWh, aggregate)':58s} "
      f"SPARQL={a:.1f}  SQL={b:.1f}")
ok &= agg
n += 1

# 9. Unit attribute
n += 1
ok &= check("Observations with unit (unitMeasure)",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetOperationalData ;
                    sdmx-attribute:unitMeasure ?u }""",
            "SELECT COUNT(*) FROM eia_stats_epod WHERE units IS NOT NULL")

# Several measures per cube -> qb:measureType is a real dimension.
n += 1
ok &= check("Distinct measures of the EIA-923 route (measureType)",
            """SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE {
                 ?o qb:dataSet eiastat:datasetOperationalData ;
                    qb:measureType ?m }""",
            "SELECT COUNT(DISTINCT measure) FROM eia_stats_epod")

# 10. Micro and macro figures
print("-" * 94)
# The same question, "installed capacity in Texas 2023", put to both datasets.
# On the left the register total (eia860, reference date, >=1 MW, operable
# only), on the right the official aggregate (eia_stats).
#
# For wind both sides agree to the decimal place (40,303.7 MW): for
# utility-scale wind the aggregate statistic is the sum of the register, as
# both come from Form EIA-860. The two differ where the statistics estimate
# quantities that the register does not collect, i.e. for solar. Checked:
#   (a) wind: agreement (the sum is reproducible), and
#   (b) solar: with DPV the statistics have a category that is missing from
#       the register (see check above), so "how much solar?" can have two
#       different correct answers.
if CAP_ROWS:
    reg = sql("""SELECT SUM(nameplate_capacity_mw) FROM eia860_generator
                 WHERE state='TX' AND lifecycle='OPERABLE'
                   AND 'WND' IN (energy_source_1, energy_source_2,
                                 energy_source_3, energy_source_4,
                                 energy_source_5, energy_source_6)""", PG860)[0][0]
    mac = sql("""SELECT value FROM eia_stats_capability
                 WHERE stateid='TX' AND energysourceid='WND'
                   AND producertypeid='TOT'
                   AND measure='nameplate-capacity' AND period=2023""")[0][0]
    reg, mac = float(reg), float(mac)
    diff = abs(reg - mac) / max(mac, 1.0)
    befund2 = diff < 1e-6           # Wind: register == statistics
    print(f"[{'OK ' if befund2 else 'MISMATCH'}] "
          f"{'FINDING A: TX wind 2023 register == statistics':58s} "
          f"eia860={reg:.1f} MW  eia_stats={mac:.1f} MW  ({diff*100:.4f} % dev.)")
    ok &= befund2
    n += 1

    # Solar: the statistics carry SOL (utility-scale, from EIA-860); the
    # small-scale PV is only in the EIA-923 route under DPV. The register
    # solar total therefore covers only part of what a questioner may mean
    # by "solar capacity".
    reg_s = sql("""SELECT SUM(nameplate_capacity_mw) FROM eia860_generator
                   WHERE state='TX' AND lifecycle='OPERABLE'
                     AND 'SUN' IN (energy_source_1, energy_source_2,
                                   energy_source_3, energy_source_4,
                                   energy_source_5, energy_source_6)""",
                 PG860)[0][0]
    mac_s = sql("""SELECT value FROM eia_stats_capability
                   WHERE stateid='TX' AND energysourceid='SOL'
                     AND producertypeid='TOT'
                     AND measure='nameplate-capacity' AND period=2023""")
    reg_s = float(reg_s or 0)
    mac_s = float(mac_s[0][0]) if mac_s else 0.0
    dpv_obs = sql("SELECT COUNT(*) FROM eia_stats_epod WHERE fueltypeid='DPV'")[0][0]
    befund3 = reg_s > 0 and mac_s > 0 and dpv_obs > 0
    print(f"[{'OK ' if befund3 else 'MISMATCH'}] "
          f"{'FINDING B: TX solar — register/statistics + DPV alongside':58s} "
          f"eia860={reg_s:.1f} MW  eia_stats(SOL)={mac_s:.1f} MW  "
          f"DPV-Obs={dpv_obs}")
    ok &= befund3
    n += 1

print("=" * 94)
print(f"RESULT: {n} checks — "
      + ("ALL PASSED" if ok else "FAILED — see MISMATCH above"))
sys.exit(0 if ok else 1)
