# -*- coding: utf-8 -*-
"""Verifies the BSEE VKG via SPARQL against the SQL truth."""
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18163/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="bsee", user="riddle", password="riddle")

PFX = """
PREFIX bsee: <https://www.data.bsee.gov/ontology/ocs#>
PREFIX npdv: <http://sws.ifi.uio.no/vocab/npd-v2#>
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
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 94)
print("BSEE — STRUCTURAL VERIFICATION  (SPARQL via Ontop  vs.  SQL truth)")
print("=" * 94)
ok = True

ok &= check("Companies",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:Company }",
            "SELECT COUNT(*) FROM bsee_company")
ok &= check("  of which active",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:Company ; bsee:isActive true }",
            "SELECT COUNT(*) FROM bsee_company WHERE is_active")
ok &= check("  of which with DUNS number (bridge candidate)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:Company ; bsee:dunsNumber ?d }",
            "SELECT COUNT(*) FROM bsee_company WHERE duns_number IS NOT NULL")
ok &= check("Company name states (name history)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a bsee:CompanyNameRecord ; bsee:nameRecordOf ?x }",
            "SELECT COUNT(*) FROM bsee_company_name")
ok &= check("  company name = current name state",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:Company ; rdfs:label ?l . ?r bsee:nameRecordOf ?x ; bsee:recordedName ?l . FILTER NOT EXISTS { ?r bsee:nameValidUntil ?u } }",
            "SELECT COUNT(DISTINCT c.mms_company_num) FROM bsee_company c JOIN bsee_company_name n ON n.mms_company_num=c.mms_company_num AND n.bus_asc_name=c.bus_asc_name AND n.end_date IS NULL")
ok &= check("Boreholes (API number as key)",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a bsee:Borehole }",
            "SELECT COUNT(*) FROM bsee_borehole")
ok &= check("  of which development boreholes",
            """SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE {
                 ?b a bsee:Borehole ; bsee:wellTypeCode 'D' }""",
            "SELECT COUNT(*) FROM bsee_borehole WHERE well_type_code='D'")
ok &= check("  of which plugged & abandoned",
            """SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE {
                 ?b a bsee:Borehole ; bsee:boreholeStatus 'PA' }""",
            "SELECT COUNT(*) FROM bsee_borehole WHERE borehole_stat_cd='PA'")

# Lease IRIs arise from all tables referring to a lease: the <#LeaseMap>
# types three tables explicitly, further lease nodes arise as the object
# of bsee:onLease / surfaceLease / originLease / destinationLease (rdfs:range).
# Leases referenced only this way have no master data.
ok &= check("Leases (all referencing sources)",
            "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a bsee:Lease }",
            """SELECT COUNT(*) FROM (
                 SELECT lease_number FROM bsee_lease_area_block
                 UNION SELECT lease_number FROM bsee_production
                 UNION SELECT lease_number FROM bsee_lease_owner
                 UNION SELECT botm_lease_number FROM bsee_borehole
                 UNION SELECT surf_lease_number FROM bsee_borehole
                 UNION SELECT lease_number FROM bsee_incident
                 UNION SELECT lease_number FROM bsee_assignment
                 UNION SELECT lease_number FROM bsee_platform
                 UNION SELECT lease_number FROM bsee_prod_by_platform
                 UNION SELECT orig_lse_num FROM bsee_pipeline_segment
                 UNION SELECT dest_lse_num FROM bsee_pipeline_segment
                 UNION SELECT botm_lease_num FROM bsee_decom_cost_well
                 UNION SELECT surf_lease_num FROM bsee_decom_cost_well
                 UNION SELECT auth_number FROM bsee_decom_cost_platform
                       WHERE auth_type_code = 'LSE'
                 UNION SELECT lease_number FROM bsee_decom_cost_estimate
                 UNION SELECT lease_number FROM bsee_completion
                 UNION SELECT botm_lease_num FROM bsee_apd
                 UNION SELECT surf_lease_num FROM bsee_apd
                 UNION SELECT botm_lease_number FROM bsee_apd_submission
                 UNION SELECT surf_lease_number FROM bsee_apd_submission
                 UNION SELECT auth_number FROM bsee_decom_cost_pipeline
                       WHERE auth_type_code = 'LSE'
                 UNION SELECT auth_number FROM bsee_decom_cost_total
                       WHERE auth_type_code = 'LSE') x
               WHERE lease_number IS NOT NULL""")
ok &= check("  of which with block master data",
            """SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE {
                 ?b a bsee:LeaseBlock ; bsee:onLease ?l }""",
            "SELECT COUNT(DISTINCT lease_number) FROM bsee_lease_area_block")
ok &= check("Lease blocks",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a bsee:LeaseBlock }",
            "SELECT COUNT(*) FROM bsee_lease_area_block")
ok &= check("Lease ownerships (3rd modelling variant)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a bsee:LeaseOwnership }",
            "SELECT COUNT(*) FROM bsee_lease_owner")
ok &= check("Assignments",
            "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a bsee:Assignment }",
            "SELECT COUNT(*) FROM bsee_assignment")
ok &= check("Production records (LEASE level!)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:LeaseProductionRecord }",
            "SELECT COUNT(*) FROM bsee_production")
ok &= check("Production records (PLATFORM level, rates)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:PlatformProductionRecord }",
            "SELECT COUNT(*) FROM bsee_prod_by_platform")
ok &= check("Platforms",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:Platform }",
            "SELECT COUNT(*) FROM bsee_platform")
ok &= check("  of which removed (removal_date set)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:Platform ; bsee:removalDate ?d }",
            "SELECT COUNT(*) FROM bsee_platform WHERE removal_date IS NOT NULL")
ok &= check("Pipeline segments",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:PipelineSegment }",
            "SELECT COUNT(*) FROM bsee_pipeline_segment")
ok &= check("Incidents (no counterpart in npd/nsta)",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a bsee:Incident }",
            "SELECT COUNT(*) FROM bsee_incident")

# Decommissioning costs
print("-" * 94)
ok &= check("Decommissioning costs, well",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a bsee:WellDecommissioningCost }",
            "SELECT COUNT(*) FROM bsee_decom_cost_well")
ok &= check("Decommissioning costs, platform",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a bsee:PlatformDecommissioningCost }",
            "SELECT COUNT(*) FROM bsee_decom_cost_platform")
# superclass: inheritance via rdfs:subClassOf (well + platform + estimate)
ok &= check("Decommissioning estimates in total (OWL inheritance!)",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a bsee:DecommissioningCostEstimate }",
            """SELECT (SELECT COUNT(*) FROM bsee_decom_cost_well)
                    + (SELECT COUNT(*) FROM bsee_decom_cost_platform)
                    + (SELECT COUNT(*) FROM bsee_decom_cost_estimate)
                    + (SELECT COUNT(*) FROM bsee_decom_cost_pipeline)""")
ok &= check("Wells with ALL three percentiles (underspecification)",
            """SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {
                 ?d a bsee:WellDecommissioningCost ;
                    bsee:decommissioningCostP50 ?a ;
                    bsee:decommissioningCostP70 ?b ;
                    bsee:decommissioningCostP90 ?e }""",
            """SELECT COUNT(*) FROM bsee_decom_cost_well
               WHERE well_inst_dcom_p50 IS NOT NULL
                 AND well_inst_dcom_p70 IS NOT NULL
                 AND well_inst_dcom_p90 IS NOT NULL""")
# summaries per authorization: lease, right-of-way, right-of-use
ok &= check("Decommissioning summaries (all authorizations)",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a bsee:DecommissioningSummary }",
            "SELECT COUNT(*) FROM bsee_decom_cost_estimate")
ok &= check("  of which leases (with onLease)",
            """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
                 ?e a bsee:LeaseDecommissioningSummary ; bsee:onLease ?l }""",
            "SELECT COUNT(*) FROM bsee_decom_cost_estimate WHERE lease_number IS NOT NULL")
ok &= check("  of which right-of-way",
            """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
                 ?e a bsee:DecommissioningSummary ; bsee:authorizationType "right-of-way" }""",
            "SELECT COUNT(*) FROM bsee_decom_cost_estimate WHERE row_number_ IS NOT NULL")
# platforms: removal + clearance separately, never via the well percentiles
ok &= check("Platform decommissioning costs with platform link",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?d a bsee:PlatformDecommissioningCost ; bsee:decommissioningCostOf ?p }""",
            """SELECT COUNT(DISTINCT (complex_id_num, structure_number))
               FROM bsee_decom_cost_platform WHERE kind = 'INST'""")
ok &= check("Platforms without well percentile (P90)",
            """SELECT (COUNT(*) AS ?c) WHERE {
                 ?d a bsee:PlatformDecommissioningCost ; bsee:decommissioningCostP90 ?v }""",
            "SELECT 0")
ok &= check("Sum platform removal P90 per platform (no double counting)",
            """SELECT (SUM(?v) AS ?c) WHERE { SELECT DISTINCT ?p ?v WHERE {
                 ?d a bsee:PlatformDecommissioningCost ; bsee:estimateBasis "installed" ;
                    bsee:decommissioningCostOf ?p ; bsee:removalCostP90 ?v } }""",
            """SELECT SUM(v)::bigint FROM (SELECT DISTINCT complex_id_num, structure_number,
                      plt_removal_dcom_p90 AS v FROM bsee_decom_cost_platform
                      WHERE kind = 'INST') x""")

# Pipeline and platform attributes
print("-" * 94)
ok &= check("Pipeline segments with readable status (published codes)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s bsee:pipelineStatus ?v }",
            """SELECT COUNT(*) FROM bsee_pipeline_segment WHERE status_code IN
               ('ACT','ABN','A/C','O/C','RELQ','REM','PROP','R/C','PREM','PABN',
                'R/A','COMB','R/R','OUT','CNCL')""")
ok &= check("Sum of segment length (ft)",
            "SELECT (SUM(?v) AS ?c) WHERE { ?s a bsee:PipelineSegment ; bsee:segmentLength ?v }",
            "SELECT SUM(seg_length)::bigint FROM bsee_pipeline_segment")
ok &= check("Pipelines abandoned (abandonmentDate)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s bsee:abandonmentDate ?d }",
            "SELECT COUNT(*) FROM bsee_pipeline_segment WHERE aban_date IS NOT NULL")
ok &= check("Platforms with site clearance (siteClearanceDate)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a bsee:Platform ; bsee:siteClearanceDate ?d }",
            "SELECT COUNT(*) FROM bsee_platform WHERE ste_clrnce_date IS NOT NULL")

# Relationships
print("-" * 94)
ok &= check("Boreholes with lease link",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a bsee:Borehole ; bsee:onLease ?l }",
            "SELECT COUNT(*) FROM bsee_borehole WHERE botm_lease_number IS NOT NULL")
ok &= check("Ownerships with resolvable company",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o bsee:ownershipHolder ?h }",
            "SELECT COUNT(*) FROM bsee_lease_owner")
ok &= check("Incidents with lease link",
            "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a bsee:Incident ; bsee:onLease ?l }",
            "SELECT COUNT(*) FROM bsee_incident WHERE lease_number IS NOT NULL")

# Completions, drilling permits, INCs, pipeline costs
print("-" * 94)
ok &= check("Completions",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:Completion }",
            "SELECT COUNT(*) FROM bsee_completion")
ok &= check("  of which with borehole link (forBorehole)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:Completion ; bsee:forBorehole ?b }",
            """SELECT COUNT(*) FROM bsee_completion c
               WHERE EXISTS (SELECT 1 FROM bsee_borehole b WHERE b.api_well_number = c.api_well_number)""")
ok &= check("  of which status POW",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:Completion ; bsee:completionStatus 'POW' }",
            "SELECT COUNT(*) FROM bsee_completion WHERE comp_status_cd = 'POW'")
ok &= check("  of which with lease link",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:Completion ; bsee:onLease ?l }",
            "SELECT COUNT(*) FROM bsee_completion WHERE lease_number IS NOT NULL")
ok &= check("Boreholes with field code (API list)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b a bsee:Borehole ; bsee:fieldNameCode ?f }",
            "SELECT COUNT(*) FROM bsee_borehole WHERE botm_fld_name_cd IS NOT NULL")
ok &= check("Drilling permits (APD)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:DrillingPermit }",
            "SELECT COUNT(*) FROM bsee_apd")
ok &= check("  of which with borehole link",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermit ; bsee:forBorehole ?b }",
            """SELECT COUNT(*) FROM bsee_apd a
               WHERE EXISTS (SELECT 1 FROM bsee_borehole b WHERE b.api_well_number = a.api_well_number)""")
ok &= check("  of which with company in register (operatedBy)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermit ; bsee:operatedBy ?o }",
            """SELECT COUNT(*) FROM bsee_apd a
               WHERE EXISTS (SELECT 1 FROM bsee_company c WHERE c.mms_company_num = a.mms_company_num)""")
ok &= check("  of which approved (approvalDate)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermit ; bsee:approvalDate ?d }",
            "SELECT COUNT(*) FROM bsee_apd WHERE apd_aprv_date IS NOT NULL")
ok &= check("APD submissions (eWell)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:DrillingPermitSubmission }",
            "SELECT COUNT(*) FROM bsee_apd_submission")
ok &= check("  of which revisions",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermitSubmission ; bsee:permitType ?t FILTER(STRSTARTS(?t, 'Revised')) }",
            "SELECT COUNT(*) FROM bsee_apd_submission WHERE permit_type LIKE 'Revised%'")
ok &= check("  of which with borehole link",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermitSubmission ; bsee:forBorehole ?b }",
            """SELECT COUNT(*) FROM bsee_apd_submission a
               WHERE EXISTS (SELECT 1 FROM bsee_borehole b WHERE b.api_well_number = a.api_well_number)""")
ok &= check("  of which with subsea BOP",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:DrillingPermitSubmission ; bsee:subseaBlowoutPreventer true }",
            "SELECT COUNT(*) FROM bsee_apd_submission WHERE subsea_bop_flag = 'Y'")
ok &= check("INCs (violations at platform inspections)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a bsee:IncidentOfNonCompliance }",
            "SELECT COUNT(*) FROM bsee_platform_inc")
ok &= check("  of which with platform in register (atPlatform)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:IncidentOfNonCompliance ; bsee:atPlatform ?p }",
            """SELECT COUNT(*) FROM bsee_platform_inc i WHERE EXISTS (SELECT 1 FROM bsee_platform x
                 WHERE x.complex_id_num = i.complex_id_num AND x.structure_number = i.structure_number)""")
ok &= check("  of which with company in register (issuedTo)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:IncidentOfNonCompliance ; bsee:issuedTo ?o }",
            """SELECT COUNT(*) FROM bsee_platform_inc i
               WHERE EXISTS (SELECT 1 FROM bsee_company c WHERE c.mms_company_num = i.mms_company_num)""")
ok &= check("  of which facility shut-in",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x bsee:enforcementAction 'facility shut-in' }",
            "SELECT COUNT(*) FROM bsee_platform_inc WHERE inc_enfrc_code = 'S'")
ok &= check("Accident investigations != INCs (classes filled disjointly)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x a bsee:Incident , bsee:IncidentOfNonCompliance }",
            "SELECT 0")
ok &= check("Long accident_type not truncated (max. length)",
            "SELECT (MAX(STRLEN(?t)) AS ?c) WHERE { ?x bsee:accidentType ?t }",
            "SELECT MAX(LENGTH(accident_type)) FROM bsee_incident")
ok &= check("Platforms with disposition after removal",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p a bsee:Platform ; bsee:removalDisposition ?d }",
            """SELECT COUNT(*) FROM bsee_platform_removal r JOIN bsee_platform p
               USING (complex_id_num, structure_number) WHERE r.removal_disposition IS NOT NULL""")
ok &= check("  of which rigs-to-reef",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p bsee:removalDisposition 'Rigs-to-Reef' }",
            """SELECT COUNT(*) FROM bsee_platform_removal r JOIN bsee_platform p
               USING (complex_id_num, structure_number) WHERE r.removal_disposition = 'Rigs-to-Reef'""")
ok &= check("Decommissioning costs, pipeline segment",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a bsee:PipelineDecommissioningCost }",
            "SELECT COUNT(*) FROM bsee_decom_cost_pipeline")
ok &= check("  of which with segment in register (decommissioningCostOf)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?d a bsee:PipelineDecommissioningCost ; bsee:decommissioningCostOf ?s }",
            """SELECT COUNT(*) FROM bsee_decom_cost_pipeline p
               WHERE EXISTS (SELECT 1 FROM bsee_pipeline_segment s WHERE s.segment_num = p.segment_num)""")
ok &= check("  sum P90 installed segments",
            """SELECT (SUM(?v) AS ?c) WHERE { ?d a bsee:PipelineDecommissioningCost ;
                 bsee:estimateBasis "installed" ; bsee:pipelineDecommissioningCostP90 ?v }""",
            "SELECT SUM(segment_dcom_p90)::bigint FROM bsee_decom_cost_pipeline WHERE kind = 'INST'")
ok &= check("Cost totals per authorization and item",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a bsee:DecommissioningCostTotal }",
            "SELECT COUNT(*) FROM bsee_decom_cost_total")
ok &= check("  sum totalCostP90",
            "SELECT (SUM(?v) AS ?c) WHERE { ?d a bsee:DecommissioningCostTotal ; bsee:totalCostP90 ?v }",
            "SELECT SUM(p90_cost)::bigint FROM bsee_decom_cost_total")
ok &= check("Well decommissioning costs without API number (no well link)",
            """SELECT (COUNT(*) AS ?c) WHERE { ?d a bsee:WellDecommissioningCost
                 FILTER NOT EXISTS { ?d bsee:decommissioningCostOf ?b } }""",
            "SELECT COUNT(*) FROM bsee_decom_cost_well WHERE api_well_number IS NULL")
ok &= check("Production records without lease number",
            """SELECT (COUNT(*) AS ?c) WHERE { ?p a bsee:LeaseProductionRecord
                 FILTER NOT EXISTS { ?p bsee:onLease ?l } }""",
            "SELECT COUNT(*) FROM bsee_production WHERE lease_number IS NULL")
ok &= check("qualifiedInRegion, untyped COUNT(*)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x bsee:qualifiedInRegion ?r }",
            """SELECT (SELECT COUNT(gom_region_code) + COUNT(pac_region_code)
                            + COUNT(alaska_rgn_code) + COUNT(atl_region_code) FROM bsee_company)""")

# Aggregation
print("-" * 94)
r = sparql("""SELECT (SUM(?v) AS ?c) WHERE {
                ?p a bsee:LeaseProductionRecord ; bsee:leaseOilProduction ?v }""")
s = sql("SELECT SUM(lease_oil_prod) FROM bsee_production")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) / max(abs(b), 1.0) < 1e-9
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Sum of oil production over all leases':56s} "
      f"SPARQL={a:.1f}  SQL={b:.1f}")
ok &= agg

# Predicates mapped by more than one predicateObjectMap
# Untyped COUNT(*) over Ontop against the distinct (subject, object) pairs that
# the mapping produces in SQL (several POMs or TriplesMaps of one predicate
# can make Ontop's COUNT drop rows).
print("-" * 94)
import os, re
import rdflib
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
mg = rdflib.Graph()
mg.parse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bsee.r2rml.ttl"),
         format="turtle")


def tmpl_sql(tmpl):
    parts = re.split(r"\{(\w+)\}", str(tmpl))
    out = []
    for j, part in enumerate(parts):
        if j % 2:
            out.append(f"CAST(t.{part} AS TEXT)")
        elif part:
            out.append("'" + part.replace("'", "''") + "'")
    return " || ".join(out)


poms = {}
for tm in set(mg.subjects(RR.subjectMap, None)):
    lt = mg.value(tm, RR.logicalTable)
    src = mg.value(lt, RR.sqlQuery)
    src = f"({src})" if src else str(mg.value(lt, RR.tableName))
    subj = tmpl_sql(mg.value(mg.value(tm, RR.subjectMap), RR.template))
    for pom in mg.objects(tm, RR.predicateObjectMap):
        pred = mg.value(pom, RR.predicate)
        om = mg.value(pom, RR.objectMap)
        if mg.value(om, RR.column) is not None:
            obj = f"CAST(t.{mg.value(om, RR.column)} AS TEXT) || '^^{mg.value(om, RR.datatype)}'"
        else:
            obj = tmpl_sql(mg.value(om, RR.template))
        poms.setdefault(pred, []).append(f"SELECT {subj} AS s, {obj} AS o FROM {src} t")
for pred in sorted(poms, key=str):
    if len(poms[pred]) < 2:
        continue
    short = mg.namespace_manager.normalizeUri(pred)
    union = " UNION ALL ".join(poms[pred])
    ok &= check(f"multi-POM {short} ({len(poms[pred])} POMs), COUNT(*)",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{pred}> ?o }}",
                f"SELECT COUNT(*) FROM (SELECT DISTINCT s, o FROM ({union}) u "
                f"WHERE s IS NOT NULL AND o IS NOT NULL) x")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
