# -*- coding: utf-8 -*-
"""Verifies the CMS VKG via SPARQL against the SQL ground truth."""
import collections, os, re, sys
import psycopg2
import rdflib
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18129/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="cms",
          user="riddle", password="riddle")

PFX = """
PREFIX cms:  <https://data.cms.gov/ontology/medicare#>
PREFIX syn:  <https://synthetichealth.github.io/synthea/ontology#>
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
print("CMS Medicare — STRUCTURE VERIFICATION  (SPARQL via Ontop vs. SQL ground truth)")
print("=" * 94)
ok = True

ok &= check("Hospitals (enrollments)",
            "SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h a cms:Hospital }",
            "SELECT COUNT(*) FROM cms_enrollment")
# Alignment with synthea: Hospital is a subclass of syn:Organization
ok &= check("  also typed as syn:Organization (alignment)",
            "SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h a syn:Organization }",
            "SELECT COUNT(*) FROM cms_enrollment")
ok &= check("Inpatient aggregates (level contrast to synthea)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a cms:InpatientProviderSummary }",
            "SELECT COUNT(*) FROM cms_inpatient_provider")
ok &= check("Changes of ownership",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a cms:ChangeOfOwnership }",
            "SELECT COUNT(*) FROM cms_change_of_ownership")

# Ownership
print("-" * 94)
ok &= check("Ownership interests (5th variant in the benchmark)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:OwnershipInterest }",
            "SELECT COUNT(*) FROM cms_owner")
ok &= check("distinct owners (both owner files)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:Owner }",
            """SELECT COUNT(DISTINCT owner_associate_id) FROM (
                 SELECT owner_associate_id FROM cms_owner
                 UNION SELECT owner_associate_id FROM cms_chow_owner) u
               WHERE owner_associate_id IS NOT NULL""")
ok &= check("Hospitals with owner information",
            "SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h cms:hasOwnershipInterest ?o }",
            "SELECT COUNT(DISTINCT enrollment_id) FROM cms_owner")
ok &= check("Ownership interests with percentage",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:OwnershipInterest ; cms:percentageOwnership ?p }",
            "SELECT COUNT(*) FROM cms_owner WHERE percentage_ownership IS NOT NULL")

# The 15 type flags: an owner can carry several
print("-" * 94)
ok &= check("Owner categories in total (15 flags + OTHER via unpivot)",
            "SELECT (COUNT(?cat) AS ?c) WHERE { ?o a cms:OwnershipInterest ; cms:ownerCategory ?cat }",
            """SELECT (SELECT COUNT(*) FROM cms_owner WHERE other_type='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_corporation='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_llc='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_medical_provider='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_management_services='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_medical_staffing='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_holding_company='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_investment_firm='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_financial_institution='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_consulting_firm='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_for_profit='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_non_profit='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_private_equity='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_reit='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE is_chain_home_office='Y')
                    + (SELECT COUNT(*) FROM cms_owner WHERE created_for_acquisition='Y')""")
ok &= check("  of which private equity interests",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o cms:ownerCategory 'PRIVATE_EQUITY' }""",
            "SELECT COUNT(*) FROM cms_owner WHERE is_private_equity='Y'")
ok &= check("  of which REIT interests",
            """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
                 ?o cms:ownerCategory 'REIT' }""",
            "SELECT COUNT(*) FROM cms_owner WHERE is_reit='Y'")

# Hospital type: 13 flags, multiple entries possible
print("-" * 94)
ok &= check("Hospital type entries (13 flags via unpivot)",
            "SELECT (COUNT(?sg) AS ?c) WHERE { ?h cms:hospitalSubgroup ?sg }",
            """SELECT (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_general='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_acute_care='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_alcohol_drug='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_childrens='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_long_term='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_psychiatric='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_rehabilitation='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_short_term='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_swing_bed='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_psych_unit='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_rehab_unit='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_specialty='Y')
                    + (SELECT COUNT(*) FROM cms_enrollment WHERE subgroup_other='Y')""")
ok &= check("Hospitals with MORE THAN ONE type (ambiguity case)",
            """SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE {
                 ?h cms:hospitalSubgroup ?a , ?b . FILTER(?a != ?b) }""",
            """SELECT COUNT(*) FROM (
                 SELECT enrollment_id FROM cms_enrollment
                 WHERE (CASE WHEN subgroup_general='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_acute_care='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_alcohol_drug='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_childrens='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_long_term='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_psychiatric='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_rehabilitation='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_short_term='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_swing_bed='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_psych_unit='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_rehab_unit='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_specialty='Y' THEN 1 ELSE 0 END
                      + CASE WHEN subgroup_other='Y' THEN 1 ELSE 0 END) > 1) x""")

# Three amounts for the same process
print("-" * 94)
ok &= check("Aggregates with ALL THREE amounts (ambiguity case)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s cms:submittedCoveredCharge ?a ;
                    cms:totalPayment ?b ; cms:medicarePayment ?d }""",
            """SELECT COUNT(*) FROM cms_inpatient_provider
               WHERE tot_submtd_cvrd_chrg IS NOT NULL
                 AND tot_pymt_amt IS NOT NULL
                 AND tot_mdcr_pymt_amt IS NOT NULL""")
ok &= check("  of which list price > actual payment",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s cms:submittedCoveredCharge ?a ; cms:totalPayment ?b .
                 FILTER(?a > ?b) }""",
            """SELECT COUNT(*) FROM cms_inpatient_provider
               WHERE tot_submtd_cvrd_chrg > tot_pymt_amt""")

# The bridge enrollment <-> inpatient care
print("-" * 94)
ok &= check("Aggregates linked to an enrollment (via CCN, per data year)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s cms:summaryFor ?h }",
            """SELECT COUNT(*) FROM (SELECT DISTINCT i.ccn, i.data_year
               FROM cms_inpatient_provider i
               JOIN cms_enrollment e ON e.ccn = i.ccn) x""")
ok &= check("Enrollments WITHOUT inpatient aggregate (anti-join)",
            """SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE {
                 ?h a cms:Hospital .
                 FILTER NOT EXISTS { ?s cms:summaryFor ?h } }""",
            """SELECT COUNT(*) FROM cms_enrollment e
               WHERE NOT EXISTS (SELECT 1 FROM cms_inpatient_provider i
                                 WHERE i.ccn = e.ccn)""")

# Aggregation
print("-" * 94)
r = sparql("""SELECT (COUNT(DISTINCT ?s) AS ?n) (SUM(?v) AS ?c) WHERE {
                ?s a cms:InpatientProviderSummary ; cms:medicarePayment ?v }""")
s = sql("""SELECT SUM(tot_mdcr_pymt_amt) FROM cms_inpatient_provider
           WHERE tot_mdcr_pymt_amt IS NOT NULL""")[0][0]
a, b = float(r[0]["c"]["value"]), float(s)
agg = abs(a - b) / max(abs(b), 1.0) < 1e-9
print(f"[{'OK ' if agg else 'MISMATCH'}] {'Sum of Medicare payments (aggregation)':58s} "
      f"SPARQL={a:.0f}  SQL={b:.0f}")
ok &= agg


# Further source columns
print("-" * 94)
ok &= check("Changes of ownership with type and date",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a cms:ChangeOfOwnership ; cms:transactionType ?t ; cms:transactionDate ?d }",
            "SELECT COUNT(*) FROM cms_change_of_ownership WHERE transaction_type IS NOT NULL AND transaction_date IS NOT NULL")
ok &= check("  of which acquisition/merger",
            'SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x cms:transactionType "ACQUISITION/MERGER" }',
            "SELECT COUNT(*) FROM cms_change_of_ownership WHERE transaction_type = 'ACQUISITION/MERGER'")
ok &= check("Sellers with CCN",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x cms:sellerCcn ?y }",
            "SELECT COUNT(*) FROM cms_change_of_ownership WHERE seller_ccn IS NOT NULL")
ok &= check("Hospitals with several NPIs (boolean)",
            "SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h cms:hasMultipleNpis true }",
            "SELECT COUNT(*) FROM cms_enrollment WHERE multiple_npi_flag = 'Y'")
ok &= check("Hospitals proprietary (P)",
            'SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h a cms:Hospital ; cms:proprietaryNonprofit "P" }',
            "SELECT COUNT(*) FROM cms_enrollment WHERE proprietary_nonprofit = 'P'")
ok &= check("REH conversions with date",
            "SELECT (COUNT(DISTINCT ?h) AS ?c) WHERE { ?h cms:convertedToRuralEmergencyHospital true ; cms:rehConversionDate ?d }",
            "SELECT COUNT(*) FROM cms_enrollment WHERE reh_conversion_flag = 'Y' AND reh_conversion_date IS NOT NULL")
ok &= check("Ownership interests with role code 34 (direct interest >= 5 %)",
            'SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:OwnershipInterest ; cms:roleCode "34" }',
            "SELECT COUNT(*) FROM cms_owner WHERE role_code = '34'")
ok &= check("Ownership interests with date",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:OwnershipInterest ; cms:associationDate ?d }",
            "SELECT COUNT(*) FROM cms_owner WHERE association_date IS NOT NULL")
ok &= check("Owner category OTHER",
            'SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a cms:OwnershipInterest ; cms:ownerCategory "OTHER" }',
            "SELECT COUNT(*) FROM cms_owner WHERE other_type = 'Y'")
ok &= check("Owners with last name (natural persons)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a cms:Owner ; cms:lastName ?n }",
            """SELECT COUNT(DISTINCT owner_associate_id) FROM (SELECT owner_associate_id, owner_last_name FROM cms_owner UNION ALL SELECT owner_associate_id, owner_last_name FROM cms_chow_owner) u WHERE owner_last_name IS NOT NULL""")
ok &= check("Aggregates with asthma share",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s cms:shareWithAsthma ?v }",
            "SELECT COUNT(*) FROM cms_inpatient_provider WHERE cc_asthma_pct IS NOT NULL")
ok &= check("Aggregates with number of Black beneficiaries (cells < 11 empty)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s cms:blackBeneficiaries ?v }",
            "SELECT COUNT(*) FROM cms_inpatient_provider WHERE bene_race_black_cnt IS NOT NULL")
r = sparql("SELECT (SUM(?v) AS ?c) WHERE { ?s cms:totalCoveredDays ?v }")
b = sql("SELECT SUM(tot_cvrd_days) FROM cms_inpatient_provider")[0][0]
agg2 = int(float(r[0]["c"]["value"])) == int(b)
print(f"[{'OK ' if agg2 else 'MISMATCH'}] {'Sum of Medicare days (totalCoveredDays)':58s} SPARQL={r[0]['c']['value']}  SQL={b}")
ok &= agg2


# All data years of the inpatient data
print("-" * 94)
for (y,) in sql("SELECT DISTINCT data_year FROM cms_inpatient_provider ORDER BY 1"):
    ok &= check(f"  Inpatient aggregates data year {y}",
                f"SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{ ?s a cms:InpatientProviderSummary ; cms:dataYear {y} }}",
                f"SELECT COUNT(*) FROM cms_inpatient_provider WHERE data_year = {y}")
ok &= check("Change-of-ownership parties: owner information (CHOW owners)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a cms:ChangeOfOwnershipPartyInterest }",
            "SELECT COUNT(*) FROM cms_chow_owner")
ok &= check("  changes with owner information on the buyer",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t cms:buyerOwnershipInterest ?x }",
            """SELECT COUNT(DISTINCT c.seq) FROM cms_change_of_ownership c
               JOIN cms_chow_owner o ON o.enrollment_id = c.buyer_enrollment_id""")
ok &= check("  changes with owner information on the seller",
            "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t cms:sellerOwnershipInterest ?x }",
            """SELECT COUNT(DISTINCT c.seq) FROM cms_change_of_ownership c
               JOIN cms_chow_owner o ON o.enrollment_id = c.seller_enrollment_id""")


# Generic: every class and every predicate of the mapping,
# SQL ground truth derived from the logical tables of the mapping.
#   class     : COUNT(DISTINCT ?s) { ?s a C }        vs. distinct subjects
#   predicate : COUNT(*) { ?s P ?o }   (untyped)      vs. distinct (s, o)
#   predicates mapped several times additionally: rows of SELECT ?s ?o
#   (Ontop's untyped COUNT(*) can deviate when one predicate reaches a
#   subject from several TriplesMaps)
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
MAPPING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cms.r2rml.ttl")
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
print(f"   predicates {p_ok}/{p_all}; of which mapped several times {m_ok}/{m_all} (COUNT = rows = SQL)")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
