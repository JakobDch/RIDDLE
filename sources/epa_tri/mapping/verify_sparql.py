# -*- coding: utf-8 -*-
"""Verifies the EPA TRI VKG via SPARQL against the SQL truth.

Each check compares SPARQL (via Ontop) against the same question in SQL.
In addition, the script reports two federation figures that connect the
dataset with the rest of the benchmark:
  * CAS format comparison TRI <-> uslci.lci_flow.cas
  * camd-eia-crosswalk -> eia860.eia860_plant.plant_code
Both run against the respective other database and are therefore marked
as additional findings (not part of the n/n structure total if the other
DB is missing).

SUM(?v) without a subject reference in the same projection block sums the
distinct values in Ontop. All sum checks therefore carry COUNT(DISTINCT ?s)
in the same SELECT; otherwise the numbers differ although the mapping is
correct.
"""
import json
import os
import sys
import zipfile

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# .../sources/epa_tri  -> neighbouring datasets sit next to it
BASE_DS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EP = "http://127.0.0.1:18133/sparql"
PG = dict(host="127.0.0.1", port=int(__import__("os").environ.get("EPA_TRI_PG_PORT","55432")), dbname="epa_tri",
          user="riddle", password="riddle")
PG_EIA = dict(PG, dbname="eia860")
PG_USLCI = dict(PG, dbname="uslci")

PFX = """
PREFIX tri:  <https://www.epa.gov/tri/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=1800)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q, dsn=None):
    c = psycopg2.connect(**(dsn or PG))
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


RESULTS = []


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:60s} SPARQL={n_sp:>10}  SQL={n_sql:>10}")
    return ok


def check_num(label, sq, qq, var="c", dsn=None, tol=1e-6):
    """Sum comparison with relative tolerance (floating point)."""
    # The SUM over the unpivoted releases with COUNT(DISTINCT ?r) exceeds a
    # 5-minute database statement timeout (Ontop builds the release IRI by
    # string concatenation before joining); run only with VERIFY_FULL=1.
    if os.environ.get("VERIFY_FULL") != "1":
        print(f"[SKIP] {label}  (long aggregate; set VERIFY_FULL=1)")
        return True
    sp = sparql(sq)
    a = float(sp[0][var]["value"])
    b = float(sql(qq, dsn)[0][0])
    ok = abs(a - b) / max(abs(b), 1.0) < tol
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:60s} SPARQL={a:>14.2f}  SQL={b:>14.2f}")
    return ok


print("=" * 100)
print("EPA TRI — STRUCTURE VERIFICATION  (SPARQL over Ontop vs. SQL truth)")
print("=" * 100)

# 1-3. The three base entities
check("1. Facilities (TRIFD, master data derived)",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a tri:Facility }",
      "SELECT COUNT(*) FROM tri_facility")
check("2. Chemicals (CAS-centred, vs. E-PRTR code list)",
      "SELECT (COUNT(DISTINCT ?c0) AS ?c) WHERE { ?c0 a tri:Chemical }",
      "SELECT COUNT(*) FROM tri_chemical")
check("3. Reporting forms total (3 years)",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a tri:ReportingForm }",
      "SELECT COUNT(*) FROM tri_form")

# 4. Facility count per year (differs from the master-data table)
print("-" * 100)
for y in (2021, 2022, 2023):
    check(f"4.{y-2020} Facilities with a report in {y}",
          f"""SELECT (COUNT(DISTINCT ?fac) AS ?c) WHERE {{
                ?form a tri:ReportingForm ; tri:reportingYear {y} ;
                      tri:submittedBy ?fac }}""",
          f"SELECT COUNT(DISTINCT trifd) FROM tri_form WHERE year={y}")

# 5. Unpivot section 5: release individuals per medium
print("-" * 100)
check("5. On-site releases total (unpivot, amount <> 0)",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a tri:ChemicalRelease }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_1_fugitive_air),(s5_2_stack_air),(s5_3_water),
           (s5_4_1_underground_cl_i),(s5_4_2_underground_c_ii_v),
           (s5_5_1a_rcra_c_landfill),(s5_5_1b_other_landfills),
           (s5_5_2_land_treatment),(s5_5_3a_rcra_surface_im),
           (s5_5_3b_other_surface_i),(s5_5_4_other_disposal)
         ) v(a) WHERE v.a IS NOT NULL AND v.a <> 0""")
check("5.1 of which air (AirRelease, subclass)",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a tri:AirRelease }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_1_fugitive_air),(s5_2_stack_air)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")
check("5.2 of which water",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a tri:WaterRelease }",
      "SELECT COUNT(*) FROM tri_form WHERE s5_3_water IS NOT NULL AND s5_3_water <> 0")
check("5.3 of which land",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a tri:LandRelease }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_5_1a_rcra_c_landfill),(s5_5_1b_other_landfills),
           (s5_5_2_land_treatment),(s5_5_3a_rcra_surface_im),
           (s5_5_3b_other_surface_i),(s5_5_4_other_disposal)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")
check("5.4 of which underground injection",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a tri:UndergroundInjection }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_4_1_underground_cl_i),(s5_4_2_underground_c_ii_v)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")

# 6. Release sum per medium (set semantics)
print("-" * 100)
# COUNT(DISTINCT ?r) has to be in the same SELECT, otherwise Ontop sums the
# distinct amounts instead of the rows.
check_num("6. Sum of air releases 2023 (pounds, not converted)",
          """SELECT (COUNT(DISTINCT ?r) AS ?n) (SUM(?v) AS ?c) WHERE {
               ?r a tri:AirRelease ; tri:amount ?v ; tri:reportedOn ?f .
               ?f tri:reportingYear 2023 ;
                  tri:unitOfMeasure 'Pounds' }""",
          """SELECT SUM(v.a) FROM tri_form
             CROSS JOIN LATERAL (VALUES (s5_1_fugitive_air),(s5_2_stack_air)) v(a)
             WHERE year=2023 AND unit_of_measure='Pounds'
               AND v.a IS NOT NULL AND v.a <> 0""")
check_num("6.1 Sum of water releases all years (pounds)",
          """SELECT (COUNT(DISTINCT ?r) AS ?n) (SUM(?v) AS ?c) WHERE {
               ?r a tri:WaterRelease ; tri:amount ?v ; tri:reportedOn ?f .
               ?f tri:unitOfMeasure 'Pounds' }""",
          """SELECT SUM(s5_3_water) FROM tri_form
             WHERE unit_of_measure='Pounds'
               AND s5_3_water IS NOT NULL AND s5_3_water <> 0""")

# 7. Units: pounds and grams, explicit (no kg)
print("-" * 100)
check("7. Forms in GRAMS (dioxins) — own QUDT unit",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a tri:ReportingForm ;
              tri:unit <http://qudt.org/vocab/unit/GM> }""",
      "SELECT COUNT(*) FROM tri_form WHERE unit_of_measure='Grams'")
check("7.1 Forms in POUNDS",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a tri:ReportingForm ;
              tri:unit <http://qudt.org/vocab/unit/LB> }""",
      "SELECT COUNT(*) FROM tri_form WHERE unit_of_measure <> 'Grams'")

# 8. Off-site transfers (35 M-code columns unpivoted)
print("-" * 100)
check("8. Off-site transfers total (unpivot 35 columns)",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a tri:OffsiteTransfer }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s6_1_potw_trns_rlse),(s6_1_potw_trns_trt),(s6_2_m10),(s6_2_m41),
           (s6_2_m62),(s6_2_m40_metal),(s6_2_m61_metal),(s6_2_m71),(s6_2_m81),
           (s6_2_m82),(s6_2_m72),(s6_2_m63),(s6_2_m66),(s6_2_m67),(s6_2_m64),
           (s6_2_m65),(s6_2_m73),(s6_2_m79),(s6_2_m90),(s6_2_m94),(s6_2_m99),
           (s6_2_m20),(s6_2_m24),(s6_2_m26),(s6_2_m28),(s6_2_m93),(s6_2_m56),
           (s6_2_m92),(s6_2_m40_non_metal),(s6_2_m50),(s6_2_m54),
           (s6_2_m61_non_metal),(s6_2_m69),(s6_2_m95),(s6_2_unclassified)
         ) v(a) WHERE v.a IS NOT NULL AND v.a <> 0""")
check("8.1 of which recycling category",
      """SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE {
           ?t a tri:OffsiteTransfer ; tri:transferCategory 'RECYCLING' }""",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s6_2_m20),(s6_2_m24),(s6_2_m26),(s6_2_m28),(s6_2_m93)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")
check("8.2 of which POTW (sewage treatment plant)",
      """SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE {
           ?t a tri:OffsiteTransfer ; tri:transferCategory 'POTW' }""",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s6_1_potw_trns_rlse),(s6_1_potw_trns_trt)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")

# 9. Section 8 waste management
print("-" * 100)
check("9. Waste management quantities (section 8, unpivot)",
      "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a tri:WasteManagementQuantity }",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s8_1a_on_site_contained),(s8_1b_on_site_other),
           (s8_1c_off_site_contain),(s8_1d_off_site_other_r),
           (s8_2_energy_recover_on),(s8_3_energy_recover_of),
           (s8_4_recycling_on_site),(s8_5_recycling_off_sit),
           (s8_6_treatment_on_site),(s8_7_treatment_off_site),
           (s8_8_one_time_release)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")
check("9.1 of which on-site (locus)",
      """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
           ?w a tri:WasteManagementQuantity ; tri:locus 'ONSITE' }""",
      """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s8_1a_on_site_contained),(s8_1b_on_site_other),
           (s8_2_energy_recover_on),(s8_4_recycling_on_site),
           (s8_6_treatment_on_site)) v(a)
         WHERE v.a IS NOT NULL AND v.a <> 0""")

# 10. Top chemicals via the join form->chemical
print("-" * 100)
top_sp = sparql("""SELECT ?nm (COUNT(DISTINCT ?f) AS ?c) WHERE {
                     ?f a tri:ReportingForm ; tri:reportsChemical ?ch .
                     ?ch tri:chemicalName ?nm }
                   GROUP BY ?nm ORDER BY DESC(?c) LIMIT 5""")
top_sql = sql("""SELECT c.chemical, COUNT(*) FROM tri_form f
                 JOIN tri_chemical c USING (tri_chemical_compound_id)
                 GROUP BY c.chemical ORDER BY 2 DESC, 1 LIMIT 5""")
a = [(b["nm"]["value"], int(b["c"]["value"])) for b in top_sp]
b_ = [(r[0], r[1]) for r in top_sql]
ok = a == b_
RESULTS.append(ok)
print(f"[{'OK ' if ok else 'MISMATCH'}] {'10. Top 5 chemicals by number of forms':60s}")
for nm, n in a:
    print(f"        {nm[:52]:54s} {n:>8,}")
if not ok:
    print("      SQL:", b_)

# 11. CAS format: the join key to uslci
print("-" * 100)
check("11. Chemicals WITH normalised CAS number",
      """SELECT (COUNT(DISTINCT ?ch) AS ?c) WHERE {
           ?ch a tri:Chemical ; tri:casNormalized ?cn }""",
      "SELECT COUNT(*) FROM tri_chemical WHERE cas_normalized IS NOT NULL")
check("11.1 Chemicals WITHOUT CAS (categories with N code)",
      """SELECT (COUNT(DISTINCT ?ch) AS ?c) WHERE {
           ?ch a tri:Chemical . FILTER NOT EXISTS { ?ch tri:casNormalized ?cn } }""",
      "SELECT COUNT(*) FROM tri_chemical WHERE cas_normalized IS NULL")
# CAS format sample: dashed in the original, normalised to digits only
smp = sparql("""SELECT ?raw ?norm WHERE {
                  ?ch a tri:Chemical ; tri:casNumber ?raw ; tri:casNormalized ?norm ;
                      tri:chemicalName 'Lead' }""")
ok = bool(smp) and "-" in smp[0]["raw"]["value"] and smp[0]["norm"]["value"].isdigit()
RESULTS.append(ok)
if smp:
    print(f"[{'OK ' if ok else 'MISMATCH'}] {'11.2 CAS format sample (lead)':60s} "
          f"raw='{smp[0]['raw']['value']}' norm='{smp[0]['norm']['value']}'")
else:
    print("[MISMATCH] 11.2 CAS format sample (lead) — no hits")

# 12. Crosswalk to eia860
print("-" * 100)
check("12. PowerPlantLink entries (CAMD<->EIA, plant level)",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a tri:PowerPlantLink }",
      """SELECT COUNT(*) FROM (SELECT DISTINCT camd_plant_id, eia_plant_id
         FROM camd_eia_crosswalk WHERE eia_plant_id IS NOT NULL) x""")
check("12.1 Links WITH matched TRI facility (via FRS ID)",
      """SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE {
           ?l a tri:PowerPlantLink ; tri:linksTriFacility ?fac }""",
      """SELECT COUNT(*) FROM (SELECT DISTINCT x.camd_plant_id, x.eia_plant_id
         FROM camd_eia_crosswalk x
         JOIN camd_frs_ids f ON f.camd_plant_id=x.camd_plant_id
         JOIN tri_facility t ON t.frs_id=f.frs_id
         WHERE x.eia_plant_id IS NOT NULL) y""")

# 13. DUNS / parent company
print("-" * 100)
check("13. Facilities with DUNS number of the parent company",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a tri:Facility ; tri:parentCompanyDuns ?d }""",
      "SELECT COUNT(*) FROM tri_facility WHERE parent_co_db_num IS NOT NULL")
check("13.1 Federally owned facilities (federal facility)",
      """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
           ?f a tri:Facility ; tri:federalFacility 'YES' }""",
      "SELECT COUNT(*) FROM tri_facility WHERE federal_facility='YES'")

# 14-20: facility attributes and unit-level crosswalk
check("14. Facilities with BIA code",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a tri:Facility ; tri:biaCode ?b }",
      "SELECT COUNT(*) FROM tri_facility WHERE bia IS NOT NULL")
check("15. Facilities with further NAICS code (pairs)",
      "SELECT (COUNT(*) AS ?c) WHERE { SELECT DISTINCT ?f ?n WHERE { ?f a tri:Facility ; tri:secondaryNaics ?n } }",
      """SELECT COUNT(*) FROM (SELECT DISTINCT trifd, n FROM tri_facility
         CROSS JOIN LATERAL (VALUES (naics_2), (naics_3), (naics_4), (naics_5), (naics_6)) v(n)
         WHERE n IS NOT NULL) x""")
check("16. Facilities with standardised foreign parent company",
      "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a tri:Facility ; tri:standardForeignParentCompanyName ?n }",
      "SELECT COUNT(*) FROM tri_facility WHERE standard_foreign_parent_co_name IS NOT NULL")
check("17. Crosswalk rows (tri:UnitMatch)",
      "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a tri:UnitMatch }",
      "SELECT COUNT(*) FROM camd_eia_crosswalk")
check("18. UnitMatch with PowerPlantLink",
      "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u tri:inPowerPlantLink ?l . ?l a tri:PowerPlantLink }",
      "SELECT COUNT(*) FROM camd_eia_crosswalk WHERE eia_plant_id IS NOT NULL")
check("19. Retired CAMD units with retirement year",
      "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u tri:camdStatus 'RET' ; tri:camdRetireYear ?y }",
      "SELECT COUNT(*) FROM camd_eia_crosswalk WHERE camd_status='RET' AND camd_retire_year > 0")
check("20. UnitMatch with changed plant ID (boolean)",
      "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u tri:plantIdChanged true }",
      "SELECT COUNT(*) FROM camd_eia_crosswalk WHERE plant_id_change_flag = '1'")

# 21-23: per-form NAICS, multi-map predicates, open predicates
print("-" * 100)
check("21. Forms with primary NAICS (tri:formPrimaryNaics)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?f tri:formPrimaryNaics ?n }",
      "SELECT COUNT(*) FROM tri_form WHERE primary_naics IS NOT NULL")
check("21.1 Facilities with changing primary NAICS between years",
      """SELECT (COUNT(*) AS ?c) WHERE { SELECT ?fac WHERE {
           ?f tri:submittedBy ?fac ; tri:formPrimaryNaics ?n }
         GROUP BY ?fac HAVING (COUNT(DISTINCT ?n) > 1) }""",
      """SELECT COUNT(*) FROM (SELECT trifd FROM tri_form GROUP BY trifd
         HAVING COUNT(DISTINCT primary_naics) > 1) x""")

# Predicates mapped in more than one TriplesMap: untyped COUNT(*) = SQL rows
# (Ontop can miscount predicates mapped in several TriplesMaps).
PPL = """(SELECT DISTINCT x.camd_plant_id, x.eia_plant_id, f.frs_id,
           x.camd_facility_name, x.eia_plant_name, x.camd_state
         FROM camd_eia_crosswalk x
         LEFT JOIN camd_frs_ids f ON f.camd_plant_id = x.camd_plant_id
         WHERE x.eia_plant_id IS NOT NULL) p"""
QTY = """(SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_1_fugitive_air),(s5_2_stack_air),(s5_3_water),
           (s5_4_1_underground_cl_i),(s5_4_2_underground_c_ii_v),
           (s5_5_1a_rcra_c_landfill),(s5_5_1b_other_landfills),
           (s5_5_2_land_treatment),(s5_5_3a_rcra_surface_im),
           (s5_5_3b_other_surface_i),(s5_5_4_other_disposal),
           (s6_1_potw_trns_rlse),(s6_1_potw_trns_trt),(s6_2_m10),(s6_2_m41),
           (s6_2_m62),(s6_2_m40_metal),(s6_2_m61_metal),(s6_2_m71),(s6_2_m81),
           (s6_2_m82),(s6_2_m72),(s6_2_m63),(s6_2_m66),(s6_2_m67),(s6_2_m64),
           (s6_2_m65),(s6_2_m73),(s6_2_m79),(s6_2_m90),(s6_2_m94),(s6_2_m99),
           (s6_2_m20),(s6_2_m24),(s6_2_m26),(s6_2_m28),(s6_2_m93),(s6_2_m56),
           (s6_2_m92),(s6_2_m40_non_metal),(s6_2_m50),(s6_2_m54),
           (s6_2_m61_non_metal),(s6_2_m69),(s6_2_m95),(s6_2_unclassified),
           (s8_1a_on_site_contained),(s8_1b_on_site_other),
           (s8_1c_off_site_contain),(s8_1d_off_site_other_r),
           (s8_2_energy_recover_on),(s8_3_energy_recover_of),
           (s8_4_recycling_on_site),(s8_5_recycling_off_sit),
           (s8_6_treatment_on_site),(s8_7_treatment_off_site),
           (s8_8_one_time_release)) v(a) WHERE v.a IS NOT NULL AND v.a <> 0)"""
MULTI = [
    ("unit", f"SELECT (SELECT COUNT(*) FROM tri_form) + {QTY}"),
    ("reportedOn", f"SELECT {QTY}"),
    ("sectionCode", f"SELECT {QTY}"),
    ("amount", f"SELECT {QTY}"),
    ("mediumCode", """SELECT COUNT(*) FROM tri_form CROSS JOIN LATERAL (VALUES
           (s5_1_fugitive_air),(s5_2_stack_air),(s5_3_water),
           (s5_4_1_underground_cl_i),(s5_4_2_underground_c_ii_v),
           (s5_5_1a_rcra_c_landfill),(s5_5_1b_other_landfills),
           (s5_5_2_land_treatment),(s5_5_3a_rcra_surface_im),
           (s5_5_3b_other_surface_i),(s5_5_4_other_disposal)
         ) v(a) WHERE v.a IS NOT NULL AND v.a <> 0"""),
    ("frsId", f"""SELECT (SELECT COUNT(*) FROM tri_facility WHERE frs_id IS NOT NULL)
                 + (SELECT COUNT(*) FROM {PPL} WHERE p.frs_id IS NOT NULL)"""),
    ("state", f"""SELECT (SELECT COUNT(*) FROM tri_facility WHERE st IS NOT NULL)
                 + (SELECT COUNT(*) FROM {PPL} WHERE p.camd_state IS NOT NULL)"""),
]
for i, (pred, q) in enumerate(MULTI, 1):
    check(f"22.{i} untyped COUNT(*) tri:{pred} (several TriplesMaps)",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s tri:{pred} ?o }}", q)

# Open-predicate queries: Ontop unions all TriplesMaps; integer IRI-template
# columns make PostgreSQL abort ("UNION types text and integer cannot be
# matched") and leave the pooled connection in an aborted transaction
# (hence the varchar key columns, MODELING.md section 10). Each
# open query is followed by a plain query that must still succeed.
print("-" * 100)
for i, q in enumerate([
        "SELECT ?s ?p ?o WHERE { ?s ?p ?o } LIMIT 1",
        "SELECT ?s ?p ?o WHERE { ?s ?p ?o FILTER(isIRI(?o)) } LIMIT 1",
        "SELECT ?s ?p ?o WHERE { VALUES ?p { tri:linksEiaPlant tri:unit } ?s ?p ?o } LIMIT 1",
        "SELECT ?s ?p WHERE { ?s ?p <https://www.eia.gov/data/plant/1001> }"], 1):
    try:
        n_open = len(sparql(q))
        n_next = len(sparql("SELECT ?f WHERE { ?f tri:reportingYear 2023 } LIMIT 1"))
        ok = n_open >= 1 and n_next == 1
        msg = f"rows={n_open}, follow-up rows={n_next}"
    except Exception as e:                               # noqa: BLE001
        ok, msg = False, str(e)[:120]
    RESULTS.append(ok)
    print(f"[{'OK ' if ok else 'MISMATCH'}] {'23.' + str(i) + ' open-predicate query':60s} {msg}")

n_ok, n_all = sum(RESULTS), len(RESULTS)
print("=" * 100)
print(f"STRUCTURE VERIFICATION: {n_ok}/{n_all} passed")

# Federation figures (other databases; not counted as checks)
print()
print("=" * 100)
print("EMPIRICAL FEDERATION FIGURES (cross-dataset, finding only)")
print("=" * 100)

# The CAS comparison runs directly against the uslci source file (JSON-LD
# export), the authoritative artefact, not against a uslci database.
USLCI_ZIP = os.path.join(os.path.dirname(BASE_DS), "uslci", "data",
                         "uslci_jsonld.zip")
try:
    tri_cas = {r[0] for r in sql(
        "SELECT cas_normalized FROM tri_chemical WHERE cas_normalized IS NOT NULL")}
    tri_raw = {r[0] for r in sql(
        "SELECT cas_num FROM tri_chemical WHERE cas_num IS NOT NULL")}
    z = zipfile.ZipFile(USLCI_ZIP)
    raw = []
    for n in z.namelist():
        if n.startswith("flows/") and n.endswith(".json"):
            c = json.loads(z.read(n)).get("cas")
            if c and c.strip() and c.strip().lower() != "n.a.":
                raw.append(c.strip())
    dashed = [c for c in raw if "-" in c]
    norm = {c.replace("-", "").lstrip("0") for c in raw}
    print(f"uslci flows with CAS (excl. 'n.a.') : {len(raw):>8,} "
          f"(distinct {len(set(raw)):,})")
    print(f"  of which with hyphen              : {len(dashed):>8,} "
          f"({100*len(dashed)/max(len(raw),1):.1f} %)")
    print(f"  of which WITHOUT hyphen           : {len(raw)-len(dashed):>8,}")
    print(f"TRI chemicals with norm. CAS        : {len(tri_cas):>8,}")
    print(f"INTERSECTION (both normalised)      : {len(tri_cas & norm):>8,}")
    print(f"Naive raw join without normalisation: {len(tri_raw & set(raw)):>8,}")
    print("  -> FINDING: the dash-less uslci values are only 4 items "
          "('7732203/7732190/7732205' = water, 'NaN'); none of them is a\n"
          "     TRI chemical. The raw join therefore arrives at the same number "
          "BY CHANCE here. The normalisation is still needed — it is\n"
          "     what guarantees the equality instead of leaving it to the chance of "
          "the current state of the data.")
except Exception as e:                                   # noqa: BLE001
    print("uslci source not readable:", e)

try:
    xw = sql("""SELECT DISTINCT eia_plant_id FROM camd_eia_crosswalk
                WHERE eia_plant_id IS NOT NULL""")
    eia_ids = {r[0] for r in sql("SELECT plant_code FROM eia860_plant", PG_EIA)}
    xw_ids = {r[0] for r in xw}
    print()
    print(f"Crosswalk distinct EIA_PLANT_IDs    : {len(xw_ids):>8,}")
    print(f"of which in eia860.eia860_plant     : {len(xw_ids & eia_ids):>8,} "
          f"({100*len(xw_ids & eia_ids)/max(len(xw_ids),1):.1f} %)")
    matched = sql("""SELECT COUNT(DISTINCT t.trifd), COUNT(DISTINCT x.eia_plant_id)
                     FROM camd_eia_crosswalk x
                     JOIN camd_frs_ids f ON f.camd_plant_id=x.camd_plant_id
                     JOIN tri_facility t ON t.frs_id=f.frs_id
                     WHERE x.eia_plant_id IS NOT NULL""")[0]
    print(f"TRI facilities via FRS->ORIS->EIA    : {matched[0]:>8,} "
          f"(on {matched[1]:,} EIA plants)")
    # of which present in eia860
    ids = sql("""SELECT DISTINCT x.eia_plant_id
                 FROM camd_eia_crosswalk x
                 JOIN camd_frs_ids f ON f.camd_plant_id=x.camd_plant_id
                 JOIN tri_facility t ON t.frs_id=f.frs_id
                 WHERE x.eia_plant_id IS NOT NULL""")
    hit = len({r[0] for r in ids} & eia_ids)
    print(f"  of which EIA plants also in eia860: {hit:>8,}")
except Exception as e:                                   # noqa: BLE001
    print("eia860 DB not reachable:", e)

print("=" * 100)
sys.exit(0 if n_ok == n_all else 1)
