# -*- coding: utf-8 -*-
"""Verifies the EIA-860 VKG via SPARQL against the SQL truth."""
import collections, os, re, sys
import rdflib
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18128/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="eia860",
          user="riddle", password="riddle")

PFX = """
PREFIX eia:  <https://www.eia.gov/ontology/eia860#>
PREFIX oeo:  <https://openenergyplatform.org/ontology/oeo/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:58s} SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 94)
print("EIA-860 — STRUCTURE VERIFICATION  (SPARQL over Ontop vs. SQL truth)")
print("=" * 94)
ok = True

# The three levels (mastr has one)
ok &= check("Utilities (no counterpart in mastr)",
            "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a eia:Utility }",
            "SELECT COUNT(*) FROM eia860_utility")
ok &= check("Plants (intermediate level, unknown to mastr)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eia:Plant }",
            "SELECT COUNT(*) FROM eia860_plant")
ok &= check("Generators (all lifecycles)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:Generator }",
            "SELECT COUNT(*) FROM eia860_generator")

# Lifecycle: the source separates by sheets, not by column
print("-" * 94)
for life, label in (("OPERABLE", "operable"),
                    ("PROPOSED", "proposed"),
                    ("RETIRED", "retired")):
    ok &= check(f"  of which {label}",
                f"""SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {{
                      ?g a eia:Generator ; eia:lifecycle '{life}' }}""",
                f"SELECT COUNT(*) FROM eia860_generator WHERE lifecycle='{life}'")

# Ownership shares (mastr has none)
print("-" * 94)
ok &= check("Ownership interests (4th variant in the benchmark)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a eia:OwnershipInterest }",
            "SELECT COUNT(*) FROM eia860_owner")
ok &= check("Generators WITH ownership data",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g eia:hasOwnershipInterest ?o }""",
            """SELECT COUNT(*) FROM (SELECT DISTINCT plant_code, generator_id
               FROM eia860_owner) x""")
# Anti-join: the large majority has no ownership data
ok &= check("Generators WITHOUT ownership data (anti-join)",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g a eia:Generator ; eia:lifecycle 'OPERABLE' .
                 FILTER NOT EXISTS { ?g eia:hasOwnershipInterest ?o } }""",
            """SELECT COUNT(*) FROM eia860_generator g
               WHERE g.lifecycle='OPERABLE' AND NOT EXISTS (
                 SELECT 1 FROM eia860_owner o
                 WHERE o.plant_code=g.plant_code
                   AND o.generator_id=g.generator_id)""")

# Three capacity figures for the same unit
print("-" * 94)
ok &= check("Generators with nameplate capacity",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:nameplateCapacityMW ?v }",
            "SELECT COUNT(*) FROM eia860_generator WHERE nameplate_capacity_mw IS NOT NULL")
ok &= check("Generators with ALL THREE capacities (ambiguity case)",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g eia:nameplateCapacityMW ?a ;
                    eia:summerCapacityMW ?b ;
                    eia:winterCapacityMW ?d }""",
            """SELECT COUNT(*) FROM eia860_generator
               WHERE nameplate_capacity_mw IS NOT NULL
                 AND summer_capacity_mw IS NOT NULL
                 AND winter_capacity_mw IS NOT NULL""")
ok &= check("  of which summer < nameplate (temperature derating)",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g eia:nameplateCapacityMW ?a ; eia:summerCapacityMW ?b .
                 FILTER(?b < ?a) }""",
            """SELECT COUNT(*) FROM eia860_generator
               WHERE nameplate_capacity_mw IS NOT NULL
                 AND summer_capacity_mw IS NOT NULL
                 AND summer_capacity_mw < nameplate_capacity_mw""")

# Technology: OEO alignment as in mastr
print("-" * 94)
# Wind/solar are typed via the technology (the wind and solar workbooks
# have no "Proposed" sheet); storage via the storage workbook (all three
# lifecycle sheets).
WIND = "technology IN ('Onshore Wind Turbine','Offshore Wind Turbine')"
SOLAR = ("technology IN ('Solar Photovoltaic','Solar Thermal with Energy Storage',"
         "'Solar Thermal without Energy Storage')")
ok &= check("Wind generators (OEO-aligned as in mastr)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:WindGenerator }",
            f"SELECT COUNT(*) FROM eia860_generator WHERE {WIND}")
ok &= check("  of which operable (= wind sheet 'Operable')",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g a eia:WindGenerator ; eia:lifecycle 'OPERABLE' }""",
            "SELECT COUNT(*) FROM eia860_wind WHERE lifecycle='OPERABLE'")
ok &= check("Solar generators (OEO-aligned as in mastr)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:SolarGenerator }",
            f"SELECT COUNT(*) FROM eia860_generator WHERE {SOLAR}")
ok &= check("Storage (all lifecycles)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:StorageGenerator }",
            "SELECT COUNT(*) FROM eia860_storage")
# OEO inheritance: the subclasses also count as Generator
ok &= check("Wind findable via the OEO superclass",
            f"""SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {{
                  ?g a <https://openenergyplatform.org/ontology/oeo/OEO_00000308> }}""",
            f"SELECT COUNT(*) FROM eia860_generator WHERE {WIND}")
ok &= check("Wind generators with turbine manufacturer",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:WindGenerator ; eia:turbineManufacturer ?m }",
            "SELECT COUNT(*) FROM eia860_wind WHERE predominant_turbine_manufacturer IS NOT NULL")
ok &= check("Storage with energy capacity (MWh)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:StorageGenerator ; eia:nameplateEnergyCapacityMWh ?m }",
            "SELECT COUNT(*) FROM eia860_storage WHERE nameplate_energy_capacity_mwh IS NOT NULL")

# Repeating group energy source 1..6
print("-" * 94)
# RDF is a set: if a generator names the same energy source in two slots
# (33 cases, e.g. NG in slot 1 and 2), only one triple results, so the SQL
# side counts DISTINCT (otherwise 39,575 vs 39,541).
ok &= check("Energy source entries (UNION over 6 columns, distinct)",
            """SELECT (COUNT(?s) AS ?c) WHERE {
                 ?g eia:energySource ?s }""",
            """SELECT COUNT(*) FROM (
                 SELECT DISTINCT plant_code, generator_id, lifecycle, src FROM (
                   SELECT plant_code,generator_id,lifecycle,energy_source_1 src FROM eia860_generator WHERE energy_source_1 IS NOT NULL
                   UNION ALL SELECT plant_code,generator_id,lifecycle,energy_source_2 FROM eia860_generator WHERE energy_source_2 IS NOT NULL
                   UNION ALL SELECT plant_code,generator_id,lifecycle,energy_source_3 FROM eia860_generator WHERE energy_source_3 IS NOT NULL
                   UNION ALL SELECT plant_code,generator_id,lifecycle,energy_source_4 FROM eia860_generator WHERE energy_source_4 IS NOT NULL
                   UNION ALL SELECT plant_code,generator_id,lifecycle,energy_source_5 FROM eia860_generator WHERE energy_source_5 IS NOT NULL
                   UNION ALL SELECT plant_code,generator_id,lifecycle,energy_source_6 FROM eia860_generator WHERE energy_source_6 IS NOT NULL
                 ) u) d""")
ok &= check("  Generators with duplicate energy source (source quirk)",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:energySource ?s }""",
            "SELECT COUNT(*) FROM eia860_generator")

# Relations and environmental equipment
print("-" * 94)
ok &= check("Plants with utility link",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eia:Plant ; eia:operatedByUtility ?u }",
            "SELECT COUNT(*) FROM eia860_plant WHERE utility_id IS NOT NULL")
ok &= check("Generators with plant link",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:Generator ; eia:atPlant ?p }",
            "SELECT COUNT(*) FROM eia860_generator")
ok &= check("Environmental equipment/boilers (no counterpart in mastr)",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a eia:EnvironmentalEquipment }",
            "SELECT COUNT(*) FROM eia860_enviro_equip")

# Dates, addresses, codes and readable names
print("-" * 94)
ok &= check("Ownership interests: generator link points to typed generators",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?g a eia:Generator ; eia:hasOwnershipInterest ?o }""",
            "SELECT COUNT(*) FROM eia860_owner")
ok &= check("  of which on non-operable generators",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?g eia:hasOwnershipInterest ?o ; eia:lifecycle ?l . FILTER(?l != 'OPERABLE') }""",
            """SELECT COUNT(*) FROM eia860_owner o JOIN eia860_generator g
               USING (plant_code, generator_id) WHERE g.lifecycle <> 'OPERABLE'""")
ok &= check("Owners (distinct owner IDs)",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?o eia:ownerId ?i }",
            "SELECT COUNT(DISTINCT ownership_id) FROM eia860_owner")
ok &= check("Ownership interests with operating utility",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a eia:OwnershipInterest ; eia:operatedByUtility ?u }",
            "SELECT COUNT(*) FROM eia860_owner WHERE utility_id IS NOT NULL")
ok &= check("Retired with retirement year",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:lifecycle 'RETIRED' ; eia:retirementYear ?y }",
            "SELECT COUNT(*) FROM eia860_generator WHERE lifecycle='RETIRED' AND retirement_year IS NOT NULL")
ok &= check("Retirements in 2023",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?g eia:retirementYear 2023 }""",
            "SELECT COUNT(*) FROM eia860_generator WHERE retirement_year = 2023")
ok &= check("Proposed with planned operating year",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:lifecycle 'PROPOSED' ; eia:plannedOperatingYear ?y }",
            "SELECT COUNT(*) FROM eia860_generator WHERE lifecycle='PROPOSED' AND current_year IS NOT NULL")
ok &= check("Status in plain text (cancelled projects in sheet 'Retired')",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:lifecycle 'RETIRED' ; eia:statusName 'Cancelled' }",
            "SELECT COUNT(*) FROM eia860_generator WHERE lifecycle='RETIRED' AND status='CN'")
ok &= check("Prime mover in plain text",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g eia:primeMoverName ?n }",
            "SELECT COUNT(*) FROM eia860_generator WHERE prime_mover IS NOT NULL")
ok &= check("Energy source in plain text (distinct, like codes)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?g eia:energySourceName ?n }",
            """SELECT COUNT(*) FROM (SELECT DISTINCT g.plant_code, g.generator_id, g.lifecycle, c.code
               FROM eia860_generator g JOIN eia860_energy_source c ON c.code IN
               (g.energy_source_1, g.energy_source_2, g.energy_source_3,
                g.energy_source_4, g.energy_source_5, g.energy_source_6)) x""")
ok &= check("Utilities with entity type in plain text",
            "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u eia:entityTypeName 'Municipal' }",
            "SELECT COUNT(*) FROM eia860_utility WHERE entity_type='M'")
ok &= check("Plants with grid voltage",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eia:Plant ; eia:gridVoltageKV ?v }",
            "SELECT COUNT(*) FROM eia860_plant WHERE grid_voltage_kv IS NOT NULL")
ok &= check("Boilers with operating utility",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a eia:EnvironmentalEquipment ; eia:operatedByUtility ?u }",
            "SELECT COUNT(*) FROM eia860_enviro_equip WHERE utility_id IS NOT NULL")

# Aggregation
print("-" * 94)
# Ontop: a plain SUM(?v) without a subject reference in the same SELECT
# sums the distinct values (409,429 instead of 1,280,543). With
# COUNT(DISTINCT ?g) in the same projection block the sum is correct.
r = sparql("""SELECT (COUNT(DISTINCT ?g) AS ?n) (SUM(?v) AS ?c) WHERE {
                ?g a eia:Generator ; eia:lifecycle 'OPERABLE' ;
                   eia:nameplateCapacityMW ?v }""")
s = sql("""SELECT SUM(nameplate_capacity_mw) FROM eia860_generator
           WHERE lifecycle='OPERABLE' AND nameplate_capacity_mw IS NOT NULL""")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) / max(abs(b), 1.0) < 1e-9
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Installed capacity total (MW, operable)':58s} "
      f"SPARQL={a:.1f}  SQL={b:.1f}")
ok &= agg


# Schedule 6 and further sheets of the release
print("-" * 94)
ok &= check("Boiler -> generator (lifecycle from the generator table)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b eia:feedsGenerator ?g . ?g a eia:Generator }",
            """SELECT COUNT(*) FROM eia860_boiler_generator a JOIN eia860_generator g
               USING (plant_code, generator_id)""")
ok &= check("  Boilers with at least one generator",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a eia:EnvironmentalEquipment ; eia:feedsGenerator ?g }",
            """SELECT COUNT(DISTINCT (e.plant_code, e.boiler_id)) FROM eia860_enviro_equip e
               JOIN eia860_boiler_generator a USING (plant_code, boiler_id)
               JOIN eia860_generator g ON g.plant_code = a.plant_code AND g.generator_id = a.generator_id""")
ok &= check("Coal generators with SO2 control at the boiler",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?b eia:feedsGenerator ?g ; eia:hasSO2Control ?x .
                 ?g eia:technology 'Conventional Steam Coal' ; eia:lifecycle 'OPERABLE' }""",
            """SELECT COUNT(DISTINCT (g.plant_code, g.generator_id)) FROM eia860_generator g
               JOIN eia860_boiler_generator a USING (plant_code, generator_id)
               JOIN eia860_boiler_so2 s ON s.plant_code = a.plant_code AND s.boiler_id = a.boiler_id
               WHERE g.technology = 'Conventional Steam Coal' AND g.lifecycle = 'OPERABLE'""")
ok &= check("Storage -> directly supported generator",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eia:directlySupportsGenerator ?g . ?g a eia:Generator }",
            """SELECT COUNT(*) FROM (
                 SELECT DISTINCT s.plant_code, s.generator_id, g.plant_code, g.generator_id FROM (
                   SELECT plant_code, generator_id, direct_support_plant_id_1 sp, direct_support_gen_id_1 sg FROM eia860_storage
                   UNION ALL SELECT plant_code, generator_id, direct_support_plant_id_2, direct_support_gen_id_2 FROM eia860_storage
                   UNION ALL SELECT plant_code, generator_id, direct_support_plant_id_3, direct_support_gen_id_3 FROM eia860_storage) s
                 JOIN eia860_generator g ON g.plant_code = s.sp AND g.generator_id = s.sg) x""")
ok &= check("Plants unchanged despite new atPlant sources",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eia:Plant }",
            "SELECT COUNT(*) FROM eia860_plant")
ok &= check("Generators unchanged by the generator links",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a eia:Generator }",
            "SELECT COUNT(*) FROM eia860_generator")

# Ontop aggregation: typed = untyped = SQL for every property on the
# generator IRI
print("-" * 94)
print("TYPED vs. UNTYPED (generator IRI)")
GEN_T = "https://www.eia.gov/data/generator/{plant_code}/{generator_id}/{lifecycle}"
_mg = rdflib.Graph().parse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "eia860.r2rml.ttl"))
_RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
_XSD = "http://www.w3.org/2001/XMLSchema#"
gen_preds = {}
for tm in set(_mg.subjects(_RR.subjectMap, None)):
    if str(_mg.value(_mg.value(tm, _RR.subjectMap), _RR.template)) != GEN_T:
        continue
    for pom in _mg.objects(tm, _RR.predicateObjectMap):
        om = _mg.value(pom, _RR.objectMap)
        dt = _mg.value(om, _RR.datatype)
        gen_preds[str(_mg.value(pom, _RR.predicate))] = str(dt) if dt else None
t_ok = t_all = 0
for p, dt in sorted(gen_preds.items()):
    num = dt in (_XSD + "double", _XSD + "integer")
    agg = "(COUNT(?v) AS ?n)" + (" (SUM(?v) AS ?s)" if num else "")
    res = []
    # untyped, but restricted to generator IRIs (state, county, status,
    # atPlant, ... also sit on plants, boilers and ownership interests)
    for pat in ("?g a eia:Generator ; <%s> ?v" % p,
                "?g <%s> ?v FILTER(STRSTARTS(STR(?g), 'https://www.eia.gov/data/generator/'))" % p):
        r = sparql(f"SELECT {agg} WHERE {{ {pat} }}")[0]
        res.append((int(r["n"]["value"]), round(float(r["s"]["value"]), 3) if num and "s" in r else None))
    good = res[0] == res[1]
    t_all += 1; t_ok += good; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {p.split('#')[-1]:40s} typed={res[0]}  untyped={res[1]}")
print(f"   typed = untyped: {t_ok}/{t_all}")
# Reference values
for label, q, exp in (
        ("summerCapacityMW (Generator)", "SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?s) WHERE { ?g a eia:Generator ; eia:summerCapacityMW ?v }", (33265, 1673853.2)),
        ("numberOfTurbines (WindGenerator)", "SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?s) WHERE { ?g a eia:WindGenerator ; eia:numberOfTurbines ?v }", (1627, 78287.0)),
        ("numberOfTurbines (untyped)", "SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?s) WHERE { ?g eia:numberOfTurbines ?v }", (1627, 78287.0)),
        ("nameplateEnergyCapacityMWh (StorageGenerator)", "SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?s) WHERE { ?g a eia:StorageGenerator ; eia:nameplateEnergyCapacityMWh ?v }", (1062, 163293.8)),
        ("nameplateEnergyCapacityMWh (untyped)", "SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?s) WHERE { ?g eia:nameplateEnergyCapacityMWh ?v }", (1062, 163293.8))):
    r = sparql(q)[0]
    got = (int(r["n"]["value"]), round(float(r["s"]["value"]), 1))
    good = got == exp
    ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:58s} SPARQL={got}  expected={exp}")

# Generic: every class and every predicate of the mapping,
# SQL truth derived from the logical tables of the mapping.
#   class     : COUNT(DISTINCT ?s) { ?s a C }        vs. distinct subjects
#   predicate : COUNT(*) { ?s P ?o }   (untyped)      vs. distinct (s, o)
#   predicates mapped more than once additionally: rows of SELECT ?s ?o
#   (Ontop aggregation behaviour, see MODELING.md)
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
MAPPING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eia860.r2rml.ttl")
mg = rdflib.Graph().parse(MAPPING)


def tpl_sql(tpl):
    """IRI template -> SQL expression (injective enough for counting) + columns."""
    cols = re.findall(r"\{([^}]*)\}", tpl)
    parts = re.split(r"\{[^}]*\}", tpl)
    expr = " || ".join(f"'{parts[k]}' || ({c})::text" for k, c in enumerate(cols))
    return f"({expr} || '{parts[-1]}')", cols


def logical(tm):
    lt = mg.value(tm, RR.logicalTable)
    tn, q = mg.value(lt, RR.tableName), mg.value(lt, RR.sqlQuery)
    return f"SELECT * FROM {tn}" if tn else str(q)


cls_parts, pred_parts = collections.defaultdict(list), collections.defaultdict(list)
for tm in set(mg.subjects(RR.subjectMap, None)):
    sm = mg.value(tm, RR.subjectMap)
    s_expr, s_cols = tpl_sql(str(mg.value(sm, RR.template)))
    src = logical(tm)
    nn = " AND ".join(f"{c} IS NOT NULL" for c in s_cols)
    for c in mg.objects(sm, RR["class"]):
        cls_parts[str(c)].append(f"SELECT {s_expr} AS s FROM ({src}) t WHERE {nn}")
    for pom in mg.objects(tm, RR.predicateObjectMap):
        p = str(mg.value(pom, RR.predicate))
        om = mg.value(pom, RR.objectMap)
        col, tp, const = mg.value(om, RR.column), mg.value(om, RR.template), mg.value(om, RR.constant)
        if col is not None:
            o_expr, o_nn = f"({col})::text", f"{col} IS NOT NULL"
        elif tp is not None:
            o_expr, oc = tpl_sql(str(tp))
            o_nn = " AND ".join(f"{c} IS NOT NULL" for c in oc)
        else:
            o_expr, o_nn = f"'{const}'", "TRUE"
        pred_parts[p].append(
            f"SELECT {s_expr} AS s, {o_expr} AS o FROM ({src}) t WHERE {nn} AND {o_nn}")


def scount(q):
    r = sparql(q)
    return int(r[0]["c"]["value"])


def srows(q):
    r = requests.post(EP, data={"query": q}, headers={"Accept": "text/csv"}, timeout=1800)
    r.raise_for_status()
    return max(len(r.content.decode("utf-8").splitlines()) - 1, 0)


def short(iri):
    return iri.split("#")[-1] if "#" in iri else iri


print("-" * 94)
print("GENERIC: classes")
n_ok = n_all = 0
for c in sorted(cls_parts):
    exp = sql("SELECT COUNT(DISTINCT s) FROM (" + " UNION ALL ".join(cls_parts[c]) + ") u")[0][0]
    got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{ ?s a <{c}> }}")
    good = got == exp
    n_all += 1; n_ok += good; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {short(c):58s} SPARQL={got:8d}  SQL={exp:8d}")
print(f"   classes {n_ok}/{n_all}")

print("-" * 94)
print("GENERIC: predicates (untyped COUNT(*) against distinct (s, o) in SQL)")
p_ok = p_all = m_ok = m_all = 0
for p in sorted(pred_parts):
    exp = sql("SELECT COUNT(*) FROM (SELECT DISTINCT s, o FROM ("
              + " UNION ALL ".join(pred_parts[p]) + ") u) x")[0][0]
    got = scount(f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{p}> ?o }}")
    good = got == exp
    line = f"[{'OK ' if good else 'MISMATCH'}] {short(p):40s} maps={len(pred_parts[p])}  COUNT={got:8d}  SQL={exp:8d}"
    if len(pred_parts[p]) > 1:
        rows = srows(f"SELECT ?s ?o WHERE {{ ?s <{p}> ?o }}")
        g2 = rows == exp
        m_all += 1; m_ok += g2; good &= g2
        line += f"  rows={rows:8d}"
    p_all += 1; p_ok += good; ok &= good
    print(line)
print(f"   predicates {p_ok}/{p_all}; of which mapped more than once {m_ok}/{m_all} (COUNT = rows = SQL)")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "FAILED — see MISMATCH above")
sys.exit(0 if ok else 1)
