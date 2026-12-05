# -*- coding: utf-8 -*-
"""Verifies the EEA Industrial VKG via SPARQL against the SQL ground truth.

Usage (Ontop on 18132, PostgreSQL on 55432):
    PGHOST=127.0.0.1 PGPORT=55432 python verify_sparql.py
"""
import collections
import os
import re
import sys
import psycopg2
import rdflib
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("EEA_ENDPOINT", "http://127.0.0.1:18132/sparql")
PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", "55432")),
          dbname="eea_industrial", user="riddle", password="riddle")

PFX = """
PREFIX eea:  <https://www.eea.europa.eu/ontology/industrial#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=1800)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute("SET statement_timeout = 0")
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:60s} "
          f"SPARQL={n_sp:9d}  SQL={n_sql:9d}")
    return ok


def check_num(label, sq, qq, tol=1e-6):
    """Compares a SUM. With a bare SUM(?v) Ontop sums the distinct values,
    so every aggregate query also has a COUNT(DISTINCT ?s) in the same
    projection block."""
    r = sparql(sq)
    a = float(r[0]["c"]["value"])
    b = float(sql(qq)[0][0])
    ok = abs(a - b) / max(abs(b), 1.0) < tol
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:60s} "
          f"SPARQL={a:15.2f}  SQL={b:15.2f}")
    return ok


print("=" * 100)
print("EEA INDUSTRIAL (E-PRTR + IED/LCP v16.0) — STRUCTURE VERIFICATION")
print("SPARQL via Ontop  vs.  SQL ground truth")
print("=" * 100)
ok = True

# 1-4: the four INSPIRE levels
print("--- The four INSPIRE levels (eia860 has only three) " + "-" * 49)
ok &= check("1. Sites (top level, no counterpart in eia860)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a eea:ProductionSite }",
            "SELECT COUNT(*) FROM eea_site")
ok &= check("2. Facilities (the E-PRTR reporting unit)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a eea:ProductionFacility }",
            "SELECT COUNT(*) FROM eea_facility")
# Installation IRIs come only from F6_1 (eea_installation). The authority table
# (3g) and the WI parts (F7_1) also name 2,205 + 121 (union 2,305) installation
# IDs without an F6_1 row; their link maps are restricted to
# installations in eea_installation, so no data-less installation is typed.
ok &= check("3. Installations (IED permit unit, F6_1 only)",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:ProductionInstallation }",
            """SELECT COUNT(DISTINCT installation_inspire_id) FROM eea_installation
               WHERE installation_inspire_id IS NOT NULL""")
ok &= check("4. Large combustion plants (LCP, fourth level)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eea:LargeCombustionPlant }",
            """SELECT COUNT(DISTINCT lcp_inspire_id) FROM eea_lcp_feature
               WHERE lcp_inspire_id IS NOT NULL""")

# 5-7: releases per medium
print("--- Releases: ONE event, TWO media " + "-" * 55)
ok &= check("5. Releases in total (air, water, land)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a eea:PollutantRelease }",
            "SELECT COUNT(*) FROM eea_pollutant_release")
# The medium is an Eionet IRI, not a string.
ok &= check("6.   of which to AIR (via the Eionet medium IRI)",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ;
                    eea:medium <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/MediumCodeValue/AIR> }""",
            "SELECT COUNT(*) FROM eea_pollutant_release WHERE target_release='AIR'")
ok &= check("7.   of which to WATER",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ;
                    eea:medium <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/MediumCodeValue/WATER> }""",
            "SELECT COUNT(*) FROM eea_pollutant_release WHERE target_release='WATER'")

# 8-9: pollutant as a reused Eionet IRI
print("--- Code list reuse: the pollutant is an IRI, not a string " + "-" * 34)
ok &= check("8. CO2 releases (Eionet concept CO2)",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r eea:pollutant <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/EPRTRPollutantCodeValue/CO2> }""",
            """SELECT COUNT(*) FROM (
                 SELECT release_id FROM eea_pollutant_release WHERE pollutant_code='CO2'
                 UNION ALL SELECT transfer_id FROM eea_pollutant_transfer WHERE pollutant_code='CO2'
                 UNION ALL SELECT national_release_id FROM eea_national_release WHERE pollutant_code='CO2'
                 UNION ALL SELECT national_transfer_id FROM eea_national_transfer WHERE pollutant_code='CO2'
               ) x""")
ok &= check("9. Distinct pollutants with releases (code list matches)",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ; eea:pollutant ?p }""",
            """SELECT COUNT(DISTINCT pollutant_code) FROM eea_pollutant_release
               WHERE pollutant_code IS NOT NULL""")

# 10: top pollutant aggregate
print("--- Aggregation over the time series " + "-" * 63)
ok &= check_num("10. CO2 to air 2023 in total (kg, over facilities)",
                """SELECT (COUNT(DISTINCT ?r) AS ?n) (SUM(?v) AS ?c) WHERE {
                     ?r a eea:PollutantRelease ;
                        eea:pollutant <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/EPRTRPollutantCodeValue/CO2> ;
                        eea:medium <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/MediumCodeValue/AIR> ;
                        eea:reportingYear 2023 ;
                        eea:quantityKg ?v }""",
                """SELECT SUM(releases) FROM eea_pollutant_release
                   WHERE pollutant_code='CO2' AND target_release='AIR'
                     AND reporting_year=2023 AND releases IS NOT NULL""")

# 11-12: waste transfer, third kind of quantity, in tonnes
print("--- Waste transfer: the third kind of quantity (tonnes instead of kg) " + "-" * 40)
ok &= check("11. Waste transfers in total",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a eea:WasteTransfer }",
            "SELECT COUNT(*) FROM eea_waste_transfer")
# Treatment type via the Eionet IRI D (Disposal) + hazardous waste
ok &= check("12.   of which disposal (Eionet 'D') of HAZARDOUS waste",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w a eea:WasteTransfer ;
                    eea:wasteTreatment <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/WasteTreatmentValue/D> ;
                    eea:wasteClassification 'HW' }""",
            """SELECT COUNT(*) FROM eea_waste_transfer
               WHERE waste_treatment_code='D' AND waste_classification='HW'""")

# 13: transboundary join facility -> country
# The country join runs over the same countries SKOS IRIs as
# eu_vocabularies/ted/ocds — checked here for Germany.
ok &= check("13. Waste transfers of German facilities (country SKOS join)",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w a eea:WasteTransfer ; eea:atFacility ?f .
                 ?f eea:inCountry
                    <http://publications.europa.eu/resource/authority/country/DEU> }""",
            """SELECT COUNT(*) FROM eea_waste_transfer w
               JOIN eea_facility f ON f.facility_inspire_id=w.facility_inspire_id
               WHERE f.country_code='DE'""")

# 14-15: LCP, the EAV table resolved into three classes
print("--- LCP: one EAV table, three semantic classes " + "-" * 47)
ok &= check("14. Energy input records (TJ) of large combustion plants",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a eea:EnergyInput }",
            """SELECT COUNT(*) FROM eea_lcp_feature
               WHERE unit='TJ' AND feature_value IS NOT NULL
                 AND feature_type <> 'CONFIDENTIAL'""")
ok &= check("15.   of which from coal (Eionet FuelInputValue IRI)",
            """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
                 ?e a eea:EnergyInput ;
                    eea:fuel <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/FuelInputValue/Coal> }""",
            """SELECT COUNT(*) FROM eea_lcp_feature
               WHERE unit='TJ' AND feature_type='Coal'
                 AND feature_value IS NOT NULL""")
ok &= check("16. LCP emissions to air (tonnes, own class)",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a eea:EmissionToAir }",
            """SELECT COUNT(*) FROM eea_lcp_feature
               WHERE unit='tonnes' AND feature_value IS NOT NULL
                 AND feature_type <> 'CONFIDENTIAL'""")

# 17-18: compliance (permits, inspections)
print("--- Compliance: permit, inspection, BAT " + "-" * 54)
ok &= check("17. Inspection records (IED Art. 23)",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:Inspection }",
            """SELECT COUNT(*) FROM eea_installation
               WHERE site_visit_number IS NOT NULL""")
ok &= check("18. Installations WITH a granted permit 2023",
            """SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {
                 ?i a eea:ProductionInstallation ; eea:hasPermitDetail ?p .
                 ?p eea:reportingYear 2023 ; eea:permitGranted 'Yes' }""",
            """SELECT COUNT(DISTINCT installation_inspire_id)
               FROM eea_installation
               WHERE reporting_year=2023 AND permit_granted='Yes'
                 AND installation_inspire_id IS NOT NULL""")

# 19: CAS crosswalk, the bridge to uslci/TRI
print("--- CAS bridge to uslci/traci/TRI " + "-" * 64)
# The CAS number is attached to the Eionet concept itself, so one triple
# leads from the pollutant of the release to the CAS number.
ok &= check("19. Pollutant concepts with CAS number (Annex II 166/2006)",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p eea:casNumber ?cas }""",
            """SELECT COUNT(*) FROM eea_pollutant_cas
               WHERE cas_number IS NOT NULL""")
ok &= check("20.   Spot check: benzene carries CAS 71-43-2",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?p eea:casNumber '71-43-2' }""",
            """SELECT COUNT(*) FROM eea_pollutant_cas
               WHERE cas_number='71-43-2'""")
# Federation path: release -> pollutant -> CAS
ok &= check("21. Releases that can be linked to uslci via CAS",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ; eea:pollutant ?p .
                 ?p eea:casNumber ?cas }""",
            """SELECT COUNT(*) FROM eea_pollutant_release r
               JOIN eea_pollutant_cas c
                 ON c.eprtr_pollutant_code = r.pollutant_code
               WHERE c.cas_number IS NOT NULL""")

# 22-23: NUTS (only in the Access DB)
print("--- NUTS: exists ONLY in the Access DB, not in the CSVs " + "-" * 39)
ok &= check("22. Facilities with NUTS region",
            """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
                 ?f a eea:ProductionFacility ; eea:nutsCode ?n }""",
            """SELECT COUNT(*) FROM eea_facility
               WHERE nuts_region_source_code IS NOT NULL""")
ok &= check("23. Distinct NUTS regions (join axis to mastr)",
            """SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE {
                 ?f a eea:ProductionFacility ; eea:nutsCode ?n }""",
            """SELECT COUNT(DISTINCT nuts_region_source_code)
               FROM eea_facility WHERE nuts_region_source_code IS NOT NULL""")

# 24: NACE as skos:notation
# In this VKG skos:notation carries two things: the NACE code of the
# facility and the pollutant code of the 91 Annex II concepts. A bare
# "?f skos:notation ?n" counts both (96,463 = 96,372 + 91); the class
# constraint a eea:ProductionFacility restricts it to the facilities.
ok &= check("24. Facilities with NACE code (as skos:notation)",
            """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
                 ?f a eea:ProductionFacility ; skos:notation ?n }""",
            """SELECT COUNT(DISTINCT facility_inspire_id)
               FROM eea_facility_function
               WHERE nace_main_economic_activity_code IS NOT NULL""")

# 25: hierarchy join across two levels
print("--- Hierarchy across several levels " + "-" * 63)
ok &= check("25. Installations of German facilities (installation->facility->country)",
            """SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {
                 ?i a eea:ProductionInstallation ; eea:atFacility ?f .
                 ?f eea:inCountry
                    <http://publications.europa.eu/resource/authority/country/DEU> }""",
            """SELECT COUNT(DISTINCT i.installation_inspire_id)
               FROM eea_installation i
               JOIN eea_facility f
                 ON f.facility_inspire_id = i.parent_facility_inspire_id
               WHERE f.country_code='DE'
                 AND i.installation_inspire_id IS NOT NULL""")

# 26: national aggregates, the same figure at another level
ok &= check("26. National aggregate records",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a eea:NationalRelease }",
            "SELECT COUNT(*) FROM eea_national_release")

# 27-36: dates, codes, permits, authorities
print("--- Dates, codes, permits, authorities " + "-" * 71)
ok &= check("27. Facilities commissioned before 1950 (4-digit years)",
            """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
                 ?f a eea:ProductionFacility ; eea:dateOfStartOfOperation ?d .
                 FILTER(?d < "1950" && ?d != "1900-01-01") }""",
            """SELECT COUNT(*) FROM eea_facility WHERE date_of_start_of_operation < '1950'
               AND date_of_start_of_operation <> '1900-01-01'""")
ok &= check("28. Facilities with national identifier (eea:thematicId)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a eea:ProductionFacility ; eea:thematicId ?t }",
            "SELECT COUNT(*) FROM eea_facility WHERE productionfacility_thematicid IS NOT NULL")
ok &= check("29. Facilities with river basin district name",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f eea:riverBasinDistrictName ?t }",
            "SELECT COUNT(*) FROM eea_facility WHERE rbd_source_name IS NOT NULL")
ok &= check("30. Facilities with confidential parent company",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f eea:parentCompanyConfidentialityReason ?t }",
            "SELECT COUNT(*) FROM eea_facility WHERE parentcompany_confidentialityreasoncode IS NOT NULL")
ok &= check("31. Transfers with sector code",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a eea:PollutantTransfer ; eea:sectorCode ?x }",
            "SELECT COUNT(*) FROM eea_pollutant_transfer WHERE eprtr_sector_code IS NOT NULL")
ok &= check("32. Waste transfers with confidentiality reason",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a eea:WasteTransfer ; eea:confidentialityReason ?x }",
            "SELECT COUNT(*) FROM eea_waste_transfer WHERE confidentiality_reason IS NOT NULL")
ok &= check("33. Permits with date of granting (no placeholders)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eea:PermitDetail ; eea:dateOfGranting ?d }",
            """SELECT COUNT(*) FROM eea_installation WHERE date_of_granting IS NOT NULL
               AND date_of_granting NOT IN ('1000-01-01', '1900-01-01', '1900-01-02')""")
ok &= check("34. Inspections with report URL",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:Inspection ; eea:siteVisitURL ?u }",
            "SELECT COUNT(*) FROM eea_installation WHERE site_visit_number IS NOT NULL AND site_visit_url IS NOT NULL")
ok &= check("35. BAT with stricter condition",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a eea:BATConclusion ; eea:batAELStricterCondition ?u }",
            """SELECT COUNT(*) FROM eea_installation WHERE bat_conclusion IS NOT NULL
               AND bat_conclusion <> '' AND bat_ael_stricter_condition IS NOT NULL""")
ok &= check("36. Authorities with postal code",
            "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a eea:CompetentAuthority ; eea:authorityPostalCode ?p }",
            "SELECT COUNT(*) FROM eea_competent_authority_inspection WHERE postal_code IS NOT NULL")
ok &= check("37. Installations with IED activity name",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:ProductionInstallation ; eea:iedActivityName ?n }",
            """SELECT COUNT(*) FROM (SELECT DISTINCT ON (installation_inspire_id) ied_main_activity_name
               FROM eea_installation WHERE installation_inspire_id IS NOT NULL
               ORDER BY installation_inspire_id, reporting_year DESC) x
               WHERE ied_main_activity_name IS NOT NULL""")

# 38-52: Access 2f/2f1/2a/3f, national totals
print("--- Access 2f/2f1/2a/3f, national totals " + "-" * 30)
ok &= check("38. Releases to LAND (Access 2f, Eionet medium LAND)",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ;
                    eea:medium <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/MediumCodeValue/LAND> }""",
            "SELECT COUNT(*) FROM eea_pollutant_release WHERE target_release='LAND'")
ok &= check("39. Releases with method code M/C/E",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a eea:PollutantRelease ; eea:methodCode ?m }",
            "SELECT COUNT(*) FROM eea_pollutant_release WHERE method_code IS NOT NULL")
ok &= check("40.   of which measured (M)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a eea:PollutantRelease ; eea:methodCode 'M' }",
            "SELECT COUNT(*) FROM eea_pollutant_release WHERE method_code='M'")
ok &= check("41. Method classifications (Access 2f1, with release)",
            "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?r eea:hasMethodClassification ?m }",
            """SELECT COUNT(*) FROM eea_release_method_classification m
               JOIN eea_pollutant_release r USING (pollutant_release_id)""")
ok &= check("42. Releases by CEN-ISO standard",
            """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eea:PollutantRelease ; eea:hasMethodClassification ?m .
                 ?m eea:methodClassificationCode 'CEN-ISO' }""",
            """SELECT COUNT(DISTINCT r.release_id) FROM eea_pollutant_release r
               JOIN eea_release_method_classification m USING (pollutant_release_id)
               WHERE m.method_classification_code='CEN-ISO'""")
ok &= check("43. Facility annual details (Access 2a)",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?f a eea:ProductionFacility ; eea:hasFacilityDetail ?d }",
            """SELECT COUNT(*) FROM eea_facility_detail
               WHERE facility_inspire_id IN (SELECT facility_inspire_id FROM eea_facility)""")
ok &= check("44. Facilities 2023 with status 'decommissioned'",
            """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
                 ?f eea:hasFacilityDetail ?d . ?d eea:reportingYear 2023 ; eea:facilityStatus 'decommissioned' }""",
            """SELECT COUNT(DISTINCT facility_inspire_id) FROM eea_facility_detail
               WHERE reporting_year=2023 AND status='decommissioned'
                 AND facility_inspire_id IN (SELECT facility_inspire_id FROM eea_facility)""")
ok &= check_num("45. Employees 2022 in total",
                """SELECT (COUNT(DISTINCT ?d) AS ?n) (SUM(?e) AS ?c) WHERE {
                     ?d a eea:FacilityDetail ; eea:reportingYear 2022 ; eea:numberOfEmployees ?e }""",
                """SELECT SUM(number_of_employees) FROM eea_facility_detail
                   WHERE reporting_year=2022
                     AND facility_inspire_id IN (SELECT facility_inspire_id FROM eea_facility)""")
ok &= check("46. Installations with EU ETS identifier",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:ProductionInstallation ; eea:etsIdentifier ?e }",
            """SELECT COUNT(DISTINCT installation_inspire_id) FROM eea_ets_identifier
               WHERE installation_inspire_id IN (SELECT installation_inspire_id FROM eea_installation)""")
ok &= check("47. Installations with eSPIRS identifier",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a eea:ProductionInstallation ; eea:espirsIdentifier ?e }",
            """SELECT COUNT(DISTINCT installation_inspire_id) FROM eea_espirs_identifier
               WHERE installation_inspire_id IN (SELECT installation_inspire_id FROM eea_installation)""")
ok &= check("48. National transfer totals (F3_1)",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a eea:NationalTransfer }",
            "SELECT COUNT(*) FROM eea_national_transfer")
ok &= check("49. National waste totals (F4_1)",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a eea:NationalWasteTransfer }",
            "SELECT COUNT(*) FROM eea_national_waste_transfer")
ok &= check("50. National LCP totals (F5_1)",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a eea:NationalLCPTotal }",
            "SELECT COUNT(*) FROM eea_national_lcp")
ok &= check_num("51. Waste Germany 2021, national total (t)",
                """SELECT (COUNT(DISTINCT ?n) AS ?k) (SUM(?q) AS ?c) WHERE {
                     ?n a eea:NationalWasteTransfer ; eea:countryName 'Germany' ;
                        eea:reportingYear 2021 ; eea:quantityTonnes ?q }""",
                """SELECT SUM(waste_transfers) FROM eea_national_waste_transfer
                   WHERE country_name='Germany' AND reporting_year=2021""")

# Ontop 5.4 aggregation over predicates mapped by several maps: typed vs untyped
# COUNT/SUM of the release quantity (eea:quantityKg is mapped by four maps on
# four different subject templates).
r_t = sparql("""SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?c) WHERE {
                  ?s a eea:PollutantRelease ; eea:quantityKg ?v }""")[0]
r_u = sparql("""SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?c) WHERE {
                  ?s eea:quantityKg ?v .
                  FILTER(STRSTARTS(STR(?s), "https://www.eea.europa.eu/data/release/")) }""")[0]
n_sql, s_sql = sql("SELECT COUNT(releases), SUM(releases) FROM eea_pollutant_release")[0]
good = (int(r_t["n"]["value"]) == int(r_u["n"]["value"]) == n_sql
        and abs(float(r_t["c"]["value"]) - float(s_sql)) < 1e-6 * float(s_sql)
        and abs(float(r_u["c"]["value"]) - float(s_sql)) < 1e-6 * float(s_sql))
ok &= good
print(f"[{'OK ' if good else 'MISMATCH'}] 52. Release quantity typed/untyped COUNT "
      f"{r_t['n']['value']}/{r_u['n']['value']}  SUM {float(r_t['c']['value']):.2f}/"
      f"{float(r_u['c']['value']):.2f}  SQL {n_sql} / {float(s_sql):.2f}")

# Generic: every class and every predicate of the mapping,
# SQL ground truth derived from the logical tables of the mapping.
#   class     : COUNT(DISTINCT ?s) { ?s a C }        vs. distinct subjects
#   predicate : COUNT(*) { ?s P ?o }   (untyped)      vs. distinct (s, o)
#   predicates mapped more than once additionally: rows of SELECT ?s ?o
#   (Ontop 5.4 ungrouped COUNT over predicates with several maps)
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
MAPPING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eea_industrial.r2rml.ttl")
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
    # csv module, not splitlines(): street names and building numbers contain
    # embedded line breaks inside quoted values
    import csv, io
    return max(sum(1 for _ in csv.reader(io.StringIO(r.content.decode("utf-8")))) - 1, 0)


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
        # large predicates: a DISTINCT subquery instead of downloading every row
        rows = (srows(f"SELECT ?s ?o WHERE {{ ?s <{p}> ?o }}") if exp <= 200000 else
                scount(f"SELECT (COUNT(*) AS ?c) WHERE {{ SELECT DISTINCT ?s ?o WHERE {{ ?s <{p}> ?o }} }}"))
        g2 = rows == exp
        m_all += 1; m_ok += g2; good &= g2
        line += f"  rows={rows:8d}"
    p_all += 1; p_ok += good; ok &= good
    print(line)
print(f"   predicates {p_ok}/{p_all}; of which mapped more than once {m_ok}/{m_all} (COUNT = rows = SQL)")

print("=" * 100)
print("RESULT:", "ALL CHECKS PASSED" if ok
      else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
