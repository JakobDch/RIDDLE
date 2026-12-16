# -*- coding: utf-8 -*-
"""Verifies the NSTA VKG via SPARQL against the SQL truth."""
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18162/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="nsta", user="riddle", password="riddle")

PFX = """
PREFIX nsta: <https://www.nstauthority.co.uk/ontology/ukcs#>
PREFIX npdv: <http://sws.ifi.uio.no/vocab/npd-v2#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=600)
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:7d}  SQL={n_sql:7d}")
    return ok


print("=" * 92)
print("NSTA — STRUCTURAL VERIFICATION  (SPARQL via Ontop  vs.  SQL truth)")
print("=" * 92)
ok = True

# Core entities
# Wellbores: both CRS instances count, so 26,748 = 2 x 13,374 is correct.
ok &= check("Wellbores (both CRS, intentionally doubled)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a nsta:Wellbore }",
            "SELECT COUNT(*) FROM nsta_wellbore")
ok &= check("  of which WGS84",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w a nsta:Wellbore ; nsta:coordinateReferenceSystem 'WGS84' }""",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE crs='WGS84'")
ok &= check("  of which ED50",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w a nsta:Wellbore ; nsta:coordinateReferenceSystem 'ED50' }""",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE crs='ED50'")
# Licence IRIs arise from four tables. The relinquishments refer to 2,797
# historical licences that are absent from the current holdings (349),
# so the SQL truth is the union, not just nsta_licence.
ok &= check("Licence IRIs in total (incl. historical ones from relinquishments)",
            "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a nsta:ProductionLicence }",
            """SELECT COUNT(*) FROM (
                 SELECT licref FROM nsta_licence          WHERE licref IS NOT NULL
                 UNION SELECT licref FROM nsta_licence_block  WHERE licref IS NOT NULL
                 UNION SELECT licref FROM nsta_relinquishment WHERE licref IS NOT NULL
                 UNION SELECT licref FROM nsta_licence_party
                 UNION SELECT licno FROM nsta_wellbore WHERE licno IS NOT NULL
                 UNION SELECT tdlicno FROM nsta_wellbore WHERE tdlicno IS NOT NULL
                 UNION SELECT orig_lic FROM nsta_field WHERE orig_lic IS NOT NULL
                 UNION SELECT orig_lic_2 FROM nsta_field WHERE orig_lic_2 IS NOT NULL
                 UNION SELECT orig_lic_3 FROM nsta_field WHERE orig_lic_3 IS NOT NULL
                 UNION SELECT orig_lic_4 FROM nsta_field WHERE orig_lic_4 IS NOT NULL
                 UNION SELECT orig_lic_5 FROM nsta_field WHERE orig_lic_5 IS NOT NULL) x""")
ok &= check("  of which in the current licence holdings",
            """SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE {
                 ?l a nsta:ProductionLicence ; nsta:licenceStatus ?s }""",
            "SELECT COUNT(DISTINCT licref) FROM nsta_licence WHERE licstatus IS NOT NULL")
ok &= check("Licence blocks",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a nsta:LicenceBlock }",
            "SELECT COUNT(*) FROM nsta_licence_block")
ok &= check("unlicensed blocks (anti-join basis)",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a nsta:UnlicensedBlock }",
            "SELECT COUNT(*) FROM nsta_unlicensed_block")
ok &= check("Relinquishments (npd has only a phase history for this)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a nsta:Relinquishment }",
            "SELECT COUNT(*) FROM nsta_relinquishment")
ok &= check("CO2 storage licences (not present in npd)",
            "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a nsta:CarbonStorageLicence }",
            "SELECT COUNT(*) FROM nsta_carbon_storage_licence")
ok &= check("Production records (monthly)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:FieldProductionRecord }",
            "SELECT COUNT(*) FROM nsta_field_production")
ok &= check("Pipelines (active + removed)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:Pipeline }",
            "SELECT COUNT(*) FROM nsta_pipeline")
ok &= check("  of which removed (decommissioning)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:Pipeline ; nsta:removed true }",
            "SELECT COUNT(*) FROM nsta_pipeline WHERE removed")
ok &= check("Subsea points",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:SubseaPoint }",
            "SELECT COUNT(*) FROM nsta_subsea_point")

# The repeating group
ok &= check("Interests from CURRLIC1..20 (UNION resolution)",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a nsta:EquityInterest }",
            """SELECT (SELECT COUNT(*) FROM nsta_field WHERE currlic   IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic2  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic3  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic4  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic5  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic6  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic7  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic8  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic9  IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic10 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic11 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic12 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic13 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic14 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic15 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic16 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic17 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic18 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic19 IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_field WHERE currlic20 IS NOT NULL)""")
ok &= check("Fields with >=6 interest holders",
            """SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE {
                 { SELECT ?f (COUNT(?e) AS ?n) WHERE {
                     ?f nsta:hasEquityInterest ?e } GROUP BY ?f }
                 FILTER(?n >= 6) }""",
            "SELECT COUNT(*) FROM nsta_field WHERE currlic6 IS NOT NULL")

# The four operator roles
ok &= check("Wellbores with spud-location operator",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w nsta:subareaOperator ?o }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE subareaop IS NOT NULL")
ok &= check("Wellbores with a different total-depth operator",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w nsta:subareaOperator ?a ; nsta:tdOperator ?b .
                 FILTER(?a != ?b) }""",
            """SELECT COUNT(*) FROM nsta_wellbore
               WHERE subareaop IS NOT NULL AND tdoperator IS NOT NULL
                 AND subareaop <> tdoperator""")
# Corporate group IRIs arise from several sources (wellbore 69, field 35,
# group lists of the licences), 97 in the union; the wellbore column alone undercounts.
# All linked group columns contribute (wellbore, field,
# licence party, production, licence, block, relinquishment, pipeline, subsea).
ok &= check("Corporate groups in total (join axis to npd/bsee)",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a nsta:OrganisationGroup }",
            """SELECT COUNT(*) FROM (
                 SELECT subopgrp AS g FROM nsta_wellbore
                 UNION SELECT curr_oper FROM nsta_field
                 UNION SELECT org_group FROM nsta_licence_group
                 UNION SELECT tdopgrp FROM nsta_wellbore UNION SELECT reswopgrp FROM nsta_wellbore
                 UNION SELECT resdopgrp FROM nsta_wellbore UNION SELECT orggrpnm FROM nsta_field_production
                 UNION SELECT admorggrp FROM nsta_licence UNION SELECT admorggrp FROM nsta_licence_block
                 UNION SELECT oporggrp FROM nsta_licence_block UNION SELECT admorggrp FROM nsta_relinquishment
                 UNION SELECT sareaorgrp FROM nsta_relinquishment UNION SELECT rep_group FROM nsta_pipeline
                 UNION SELECT rep_group FROM nsta_subsea_point
                 UNION SELECT rep_group FROM nsta_surface_installation) x
               WHERE g IS NOT NULL AND g NOT IN ('No Data Available', 'NO OPERATOR', 'unknown')""")
ok &= check("  every corporate group has a label",
            "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a nsta:OrganisationGroup ; rdfs:label ?l }",
            """SELECT COUNT(*) FROM (
                 SELECT subopgrp AS g FROM nsta_wellbore
                 UNION SELECT curr_oper FROM nsta_field
                 UNION SELECT org_group FROM nsta_licence_group
                 UNION SELECT tdopgrp FROM nsta_wellbore UNION SELECT reswopgrp FROM nsta_wellbore
                 UNION SELECT resdopgrp FROM nsta_wellbore UNION SELECT orggrpnm FROM nsta_field_production
                 UNION SELECT admorggrp FROM nsta_licence UNION SELECT admorggrp FROM nsta_licence_block
                 UNION SELECT oporggrp FROM nsta_licence_block UNION SELECT admorggrp FROM nsta_relinquishment
                 UNION SELECT sareaorgrp FROM nsta_relinquishment UNION SELECT rep_group FROM nsta_pipeline
                 UNION SELECT rep_group FROM nsta_subsea_point
                 UNION SELECT rep_group FROM nsta_surface_installation) x
               WHERE g IS NOT NULL AND g NOT IN ('No Data Available', 'NO OPERATOR', 'unknown')""")
ok &= check("  of which active as wellbore operator",
            """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                 ?w a nsta:Wellbore ; nsta:belongsToGroup ?g }""",
            """SELECT COUNT(DISTINCT subopgrp) FROM nsta_wellbore
               WHERE subopgrp IS NOT NULL AND subopgrp <> 'No Data Available'""")

# Double units
ok &= check("Wellbores with total depth in feet",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w nsta:totalDepthMDFeet ?d }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE tdmddepf IS NOT NULL")
ok &= check("Wellbores with total depth in metres (the same quantity!)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w nsta:totalDepthMDMetres ?d }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE tdmddepm IS NOT NULL")
ok &= check("Wellbores with BOTH units (ambiguity case)",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w nsta:totalDepthMDFeet ?f ; nsta:totalDepthMDMetres ?m }""",
            """SELECT COUNT(*) FROM nsta_wellbore
               WHERE tdmddepf IS NOT NULL AND tdmddepm IS NOT NULL""")

# Relationships
ok &= check("Licence parties",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:LicenceParty }",
            "SELECT COUNT(*) FROM nsta_licence_party")
ok &= check("Relinquishments with resolvable licence",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r nsta:relinquishedFrom ?l }",
            "SELECT COUNT(*) FROM nsta_relinquishment WHERE licref IS NOT NULL")
ok &= check("Blocks with licence link",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b nsta:blockForLicence ?l }",
            "SELECT COUNT(*) FROM nsta_licence_block WHERE licref IS NOT NULL")

# Aggregation across source boundaries
print("-" * 92)
r = sparql("""SELECT (SUM(?v) AS ?c) WHERE {
                ?p a nsta:FieldProductionRecord ; nsta:gasFlared ?v }""")
s = sql("SELECT SUM(gasflarvol) FROM nsta_field_production")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) < 1.0
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Sum of flared gas (aggregation)':56s} "
      f"SPARQL={a:.1f}  SQL={b:.1f}")
ok &= agg

print("=" * 92)
# Detail columns
print("-" * 92)
ok &= check("Wellbores per registration number (both CRS records)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?w a nsta:Wellbore ; nsta:wellRegistrationNumber ?r }",
            "SELECT COUNT(DISTINCT wellregno) FROM nsta_wellbore")
ok &= check("Wellbores with parent wellbore (same CRS)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w nsta:parentWellbore ?p }",
            """SELECT COUNT(*) FROM nsta_wellbore a JOIN nsta_wellbore b
               ON b.wellregno = a.parentwell AND b.crs = a.crs""")
ok &= check("Wellbores with origin licence",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a nsta:Wellbore ; nsta:originLicence ?l }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE licno IS NOT NULL")
ok &= check("Top-hole latitude (cast from text)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w nsta:topHoleLatitude ?y FILTER(?y > 55) }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE CAST(topholeydd AS DOUBLE PRECISION) > 55")
ok &= check("Fields with discovery month (gYearMonth)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a nsta:Field ; nsta:discoveryMonth ?m }",
            "SELECT COUNT(*) FROM nsta_field WHERE disc_date IS NOT NULL")
ok &= check("Fields with original licence (up to 5)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?f nsta:originalLicence ?l }",
            """SELECT COUNT(*) FROM (SELECT DISTINCT objectid, l FROM (
                 SELECT objectid, orig_lic l FROM nsta_field UNION ALL SELECT objectid, orig_lic_2 FROM nsta_field
                 UNION ALL SELECT objectid, orig_lic_3 FROM nsta_field UNION ALL SELECT objectid, orig_lic_4 FROM nsta_field
                 UNION ALL SELECT objectid, orig_lic_5 FROM nsta_field) u WHERE l IS NOT NULL) d""")
r = sparql("""SELECT (COUNT(DISTINCT ?p) AS ?n) (SUM(?v) AS ?c) WHERE {
                ?p a nsta:FieldProductionRecord ; nsta:productionYear 2020 ; nsta:dryGasProductionVolume ?v }""")
a = float(r[0]["c"]["value"])
b = float(sql("SELECT SUM(dgasproksm) FROM nsta_field_production WHERE periodyr = 2020")[0][0])
good = abs(a - b) < 1e-6 * max(1.0, abs(b))
print(f"[{'OK ' if good else 'MISMATCH'}] {'Dry gas 2020 (sum, thousand sm3)':56s} SPARQL={a:.1f}  SQL={b:.1f}")
ok &= good
ok &= check("Licences with expiry date",
            "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l nsta:licenceExpiryDate ?d }",
            "SELECT COUNT(DISTINCT licref) FROM nsta_licence WHERE licexpdt IS NOT NULL")
ok &= check("Relinquishments complete/partial (Full)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a nsta:Relinquishment ; nsta:relinquishmentExtent 'Full' }",
            "SELECT COUNT(*) FROM nsta_relinquishment WHERE rel_check = 'Full'")
ok &= check("Pipeline records that are actual pipelines",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:Pipeline ; nsta:infrastructureType 'PIPELINE' }",
            "SELECT COUNT(*) FROM nsta_pipeline WHERE inf_type = 'PIPELINE'")
ok &= check("CO2 licences: partners (UNION over 4 columns)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?l nsta:partnerName ?p }",
            """SELECT COUNT(*) FROM (SELECT DISTINCT objectid, p FROM (
                 SELECT objectid, part_org_1 p FROM nsta_carbon_storage_licence
                 UNION ALL SELECT objectid, part_org_2 FROM nsta_carbon_storage_licence
                 UNION ALL SELECT objectid, part_org_3 FROM nsta_carbon_storage_licence
                 UNION ALL SELECT objectid, part_org_4 FROM nsta_carbon_storage_licence) u WHERE p IS NOT NULL) d""")
ok &= check("Unlicensed blocks with block number",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a nsta:UnlicensedBlock ; nsta:blockNumber ?n }",
            "SELECT COUNT(*) FROM nsta_unlicensed_block WHERE blockno IS NOT NULL")

# Surface installations, licence parties, text lengths, field names
print("-" * 92)
# 1. Surface installations (current + removed layer)
ok &= check("Surface installations (current + removed)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a nsta:SurfaceInstallation }",
            "SELECT COUNT(*) FROM nsta_surface_installation")
ok &= check("  of which from the removed layer",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a nsta:SurfaceInstallation ; nsta:removed true }",
            "SELECT COUNT(*) FROM nsta_surface_installation WHERE removed")
ok &= check("  platforms",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a nsta:SurfaceInstallation ; nsta:infrastructureType 'PLATFORM' }",
            "SELECT COUNT(*) FROM nsta_surface_installation WHERE inf_type = 'PLATFORM'")
ok &= check("  with WGS84 latitude",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s a nsta:SurfaceInstallation ; nsta:latitude ?y }",
            "SELECT COUNT(*) FROM nsta_surface_installation WHERE latitude_wgs84 IS NOT NULL")
ok &= check("  with reporting group",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s a nsta:SurfaceInstallation ; nsta:reportingGroup ?g }",
            "SELECT COUNT(*) FROM nsta_surface_installation WHERE rep_group IS NOT NULL AND rep_group <> 'unknown'")
ok &= check("nsta:removed untyped (pipelines + surface installations)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s nsta:removed ?v }",
            "SELECT (SELECT COUNT(*) FROM nsta_pipeline) + (SELECT COUNT(*) FROM nsta_surface_installation)")
ok &= check("nsta:reportingGroup untyped (4 maps)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s nsta:reportingGroup ?g }",
            """SELECT (SELECT COUNT(*) FROM nsta_field_production WHERE orggrpnm IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_pipeline WHERE rep_group IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_subsea_point WHERE rep_group IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_surface_installation WHERE rep_group IS NOT NULL AND rep_group <> 'unknown')""")
ok &= check("npdv:currentStatus untyped (5 maps)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s npdv:currentStatus ?v }",
            """SELECT (SELECT COUNT(*) FROM nsta_field WHERE status IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_pipeline WHERE status IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_subsea_point WHERE status IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_surface_installation WHERE status IS NOT NULL)
                    + (SELECT COUNT(*) FROM (SELECT DISTINCT crs, objectid FROM nsta_wellbore
                                             WHERE wellbrstat IS NOT NULL) w)""")
# 2. Licence parties: no group, comma inside names kept
ok &= check("Licence parties with a corporate group (must be 0)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p a nsta:LicenceParty ; nsta:belongsToGroup ?g }",
            "SELECT 0")
ok &= check("Licence party 'ARCO BRITISH LIMITED, LLC (FC005677)'",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a nsta:LicenceParty ; rdfs:label 'ARCO BRITISH LIMITED, LLC (FC005677)' }",
            "SELECT COUNT(*) FROM nsta_licence_party WHERE org_name = 'ARCO BRITISH LIMITED, LLC (FC005677)'")
ok &= check("Licences with licensee group list",
            "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a nsta:ProductionLicence ; nsta:licenseeGroupNames ?g }",
            "SELECT COUNT(DISTINCT licref) FROM nsta_licence WHERE licorggrp IS NOT NULL")
ok &= check("nsta:licenseeGroupNames untyped (licence + relinquishment)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s nsta:licenseeGroupNames ?g }",
            """SELECT (SELECT COUNT(*) FROM nsta_licence WHERE licorggrp IS NOT NULL)
                    + (SELECT COUNT(*) FROM nsta_relinquishment WHERE licorggrp IS NOT NULL)""")
ok &= check("Licences with operator group list",
            "SELECT (COUNT(*) AS ?c) WHERE { ?l nsta:operatorGroupNames ?g }",
            "SELECT COUNT(*) FROM nsta_licence WHERE subopgrps IS NOT NULL")
ok &= check("nsta:belongsToGroup untyped (wellbore + field)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s nsta:belongsToGroup ?g }",
            """SELECT (SELECT COUNT(*) FROM nsta_wellbore WHERE subopgrp IS NOT NULL AND subopgrp <> 'No Data Available')
                    + (SELECT COUNT(*) FROM nsta_field WHERE curr_oper IS NOT NULL)""")
# 3. No text caps: longest licensee lists complete
ok &= check("Relinquishment licensee lists longer than 600 characters",
            "SELECT (COUNT(*) AS ?c) WHERE { ?r nsta:licenseeNames ?n FILTER(STRLEN(?n) > 600) }",
            "SELECT COUNT(*) FROM nsta_relinquishment WHERE length(licorg) > 600")
r = sql("SELECT (SELECT max(length(licorg)) FROM nsta_licence_block), "
        "(SELECT max(length(licorg)) FROM nsta_relinquishment)")[0]
good = r == (643, 638)
print(f"[{'OK ' if good else 'MISMATCH'}] {'Longest LICORG block/relinquishment (643/638)':56s} SQL={r}")
ok &= good
# 4. Field records vs field names
ok &= check("Fields (one node per field record)",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a nsta:Field }",
            "SELECT COUNT(*) FROM nsta_field")
ok &= check("Field names (field, wellbore, production, licence)",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a nsta:FieldName }",
            """SELECT COUNT(*) FROM (SELECT fieldname FROM nsta_field WHERE fieldname IS NOT NULL
                 UNION SELECT targetfld FROM nsta_wellbore WHERE targetfld IS NOT NULL
                 UNION SELECT fieldname FROM nsta_field_production WHERE fieldname IS NOT NULL
                 UNION SELECT fieldname FROM nsta_licence_field) n""")
ok &= check("  every field name has a label",
            "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a nsta:FieldName ; rdfs:label ?l }",
            """SELECT COUNT(*) FROM (SELECT fieldname FROM nsta_field WHERE fieldname IS NOT NULL
                 UNION SELECT targetfld FROM nsta_wellbore WHERE targetfld IS NOT NULL
                 UNION SELECT fieldname FROM nsta_field_production WHERE fieldname IS NOT NULL
                 UNION SELECT fieldname FROM nsta_licence_field) n""")
ok &= check("Field names that refer to a field record",
            "SELECT (COUNT(*) AS ?c) WHERE { ?n nsta:refersToField ?f }",
            "SELECT COUNT(*) FROM nsta_field WHERE fieldname IS NOT NULL")
ok &= check("Nodes that are both Field and FieldName (must be 0)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?n a nsta:Field , nsta:FieldName }",
            "SELECT 0")
ok &= check("Production records -> field record via name",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r nsta:producedByField ?n . ?n nsta:refersToField ?f . ?f a nsta:Field }",
            "SELECT COUNT(*) FROM nsta_field_production p WHERE p.fieldname IN (SELECT fieldname FROM nsta_field)")
ok &= check("rdfs:label untyped on field names",
            "SELECT (COUNT(*) AS ?c) WHERE { ?n a nsta:FieldName ; rdfs:label ?l }",
            """SELECT COUNT(*) FROM (SELECT fieldname FROM nsta_field WHERE fieldname IS NOT NULL
                 UNION SELECT targetfld FROM nsta_wellbore WHERE targetfld IS NOT NULL
                 UNION SELECT fieldname FROM nsta_field_production WHERE fieldname IS NOT NULL
                 UNION SELECT fieldname FROM nsta_licence_field) n""")
# Typed vs untyped counts and aggregates must agree (Ontop aggregation pitfall)
ok &= check("typed ProductionLicence + licenceReference (2 maps)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?l a nsta:ProductionLicence ; nsta:licenceReference ?r }",
            """SELECT COUNT(*) FROM (SELECT licref FROM nsta_licence UNION SELECT licref FROM nsta_relinquishment
                 WHERE licref IS NOT NULL UNION SELECT licref FROM nsta_licence_block WHERE licref IS NOT NULL
                 UNION SELECT licref FROM nsta_licence_party) x""")
ok &= check("untyped licenceReference (+ carbon storage licences)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?l nsta:licenceReference ?r }",
            """SELECT (SELECT COUNT(*) FROM (SELECT licref FROM nsta_licence UNION SELECT licref FROM nsta_relinquishment
                 WHERE licref IS NOT NULL UNION SELECT licref FROM nsta_licence_block WHERE licref IS NOT NULL
                 UNION SELECT licref FROM nsta_licence_party) x)
                 + (SELECT COUNT(*) FROM nsta_carbon_storage_licence WHERE licref IS NOT NULL)""")
for typed in (True, False):
    q = ("SELECT (COUNT(?v) AS ?n) (SUM(?v) AS ?c) WHERE { "
         + ("?p a nsta:FieldProductionRecord ; " if typed else "?p ")
         + "nsta:gasFlared ?v }")
    r = sparql(q)
    a, n_ = float(r[0]["c"]["value"]), int(r[0]["n"]["value"])
    b, m = sql("SELECT SUM(gasflarvol), COUNT(gasflarvol) FROM nsta_field_production")[0]
    good = abs(a - float(b)) < 1.0 and n_ == m
    print(f"[{'OK ' if good else 'MISMATCH'}] {('typed' if typed else 'untyped') + ' gasFlared COUNT/SUM':56s} "
          f"SPARQL={n_}/{a:.2f}  SQL={m}/{float(b):.2f}")
    ok &= good
ok &= check("typed Wellbore + belongsToGroup",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w a nsta:Wellbore ; nsta:belongsToGroup ?g }",
            "SELECT COUNT(*) FROM nsta_wellbore WHERE subopgrp IS NOT NULL AND subopgrp <> 'No Data Available'")
ok &= check("typed Field + belongsToGroup",
            "SELECT (COUNT(*) AS ?c) WHERE { ?f a nsta:Field ; nsta:belongsToGroup ?g }",
            "SELECT COUNT(*) FROM nsta_field WHERE curr_oper IS NOT NULL")

print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
