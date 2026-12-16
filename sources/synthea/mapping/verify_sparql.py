# -*- coding: utf-8 -*-
"""Verify the synthea VKG: every SPARQL count against SQL ground truth."""
import sys, requests, psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18166/sparql"
DSN = dict(host="127.0.0.1", port=55432, dbname="synthea",
           user="riddle", password="riddle")
SYN = "https://synthetichealth.github.io/synthea/ontology#"


def sparql(q):
    r = requests.post(EP, data={"query": q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=300)
    r.raise_for_status()
    b = r.json()["results"]["bindings"]
    return b


def scount(q):
    b = sparql(q)
    return int(b[0]["n"]["value"]) if b else 0


conn = psycopg2.connect(**DSN)
cur = conn.cursor()


def sql(q):
    cur.execute(q)
    return cur.fetchone()[0]


ok = fail = 0


def check(label, got, exp):
    global ok, fail
    good = got == exp
    if good:
        ok += 1
    else:
        fail += 1
    print(f"   [{'OK ' if good else 'FAIL'}] {label:44s} SPARQL {got:>8,}  SQL {exp:>8,}")


# Class instance counts
# Distinct rows per subject-IRI template, mirroring what the mapping produces.
print("\n1) Class instance counts")
CLASSES = [
    ("Patient",            "syn_patients",             "id"),
    ("Organization",       "syn_organizations",        "id"),
    ("Provider",           "syn_providers",            "id"),
    ("Payer",              "syn_payers",               "id"),
    ("Encounter",          "syn_encounters",           "id"),
    ("Condition",          "syn_conditions",           "patient,code,start"),
    ("Procedure",          "syn_procedures",           "patient,code,start"),
    ("MedicationRequest",  "syn_medications",          "patient,code,start,row_seq"),
    ("Observation",        "syn_observations",         "patient,code,date,row_seq"),
    ("Immunization",       "syn_immunizations",        "patient,code,date"),
    ("AllergyIntolerance", "syn_allergies",            "patient,code,start"),
    ("CarePlan",           "syn_careplans",            "id"),
    ("Device",             "syn_devices",              "patient,code,start"),
    ("Supply",             "syn_supplies",             "patient,code,date,row_seq"),
    ("ImagingStudy",       "syn_imaging_studies",      "id,series_uid,instance_uid"),
    ("Claim",              "syn_claims",               "id"),
    ("ClaimTransaction",   "syn_claims_transactions",  "id"),
    ("PayerTransition",    "syn_payer_transitions",    "patient,payer,start_date"),
]
for cls, tab, key in CLASSES:
    cols = ",".join(f'"{c.strip()}"' for c in key.split(","))
    where = " AND ".join(f'"{c.strip()}" IS NOT NULL' for c in key.split(","))
    exp = sql(f"SELECT COUNT(*) FROM (SELECT DISTINCT {cols} FROM {tab} "
              f"WHERE {where}) t")
    got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{SYN}{cls}> }}")
    check(cls, got, exp)

# Subclass inference
# ClinicalEvent has no mapping of its own; every instance must come from
# rdfs:subClassOf reasoning over the ten event classes.
print("\n2) Subclass inference (syn:ClinicalEvent)")
EVENTS = ["Condition", "Procedure", "MedicationRequest", "Observation",
          "Immunization", "AllergyIntolerance", "CarePlan", "Device",
          "Supply", "ImagingStudy"]
exp = 0
for cls, tab, key in CLASSES:
    if cls in EVENTS:
        cols = ",".join(f'"{c.strip()}"' for c in key.split(","))
        where = " AND ".join(f'"{c.strip()}" IS NOT NULL' for c in key.split(","))
        exp += sql(f"SELECT COUNT(*) FROM (SELECT DISTINCT {cols} FROM {tab} "
                   f"WHERE {where}) t")
got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{SYN}ClinicalEvent> }}")
check("ClinicalEvent (inferred)", got, exp)

# Object properties
print("\n3) Object property triple counts")
OBJ = [
    ("hasPatient", [("syn_encounters", "patient"), ("syn_conditions", "patient"),
                    ("syn_procedures", "patient"), ("syn_medications", "patient"),
                    ("syn_observations", "patient"), ("syn_immunizations", "patient"),
                    ("syn_allergies", "patient"), ("syn_careplans", "patient"),
                    ("syn_devices", "patient"), ("syn_supplies", "patient"),
                    ("syn_imaging_studies", "patient"), ("syn_claims", "patientid"),
                    ("syn_claims_transactions", "patientid"),
                    ("syn_payer_transitions", "patient")]),
    ("belongsToClaim", [("syn_claims_transactions", "claimid")]),
    ("hasOrganization", [("syn_providers", "organization"),
                         ("syn_encounters", "organization"),
                         ("syn_claims_transactions", "placeofservice")]),
    ("hasSecondaryPayer", [("syn_claims", "secondarypatientinsuranceid"),
                           ("syn_payer_transitions", "secondary_payer")]),
]
for prop, srcs in OBJ:
    # Count DISTINCT (subject, object) pairs — the mapping emits a set, not a bag.
    parts = []
    for tab, col in srcs:
        cls = [c for c in CLASSES if c[1] == tab][0]
        key = ",".join(f'"{k.strip()}"' for k in cls[2].split(","))
        kw = " AND ".join(f'"{k.strip()}" IS NOT NULL' for k in cls[2].split(","))
        parts.append(f'SELECT DISTINCT {key}, "{col}" AS o FROM {tab} '
                     f'WHERE {kw} AND "{col}" IS NOT NULL')
    exp = sum(sql(f"SELECT COUNT(*) FROM ({p}) t") for p in parts)
    got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{SYN}{prop}> ?o }}")
    check(prop, got, exp)

# Datatype properties
print("\n4) Datatype property triple counts")
DAT = [
    ("hasBirthDate",  [("syn_patients", "birthdate", "id")]),
    ("hasIncome",     [("syn_patients", "income", "id")]),
    ("hasEncounterClass", [("syn_encounters", "encounterclass", "id")]),
    ("hasValue",      [("syn_observations", "value", "patient,code,date,row_seq")]),
    ("hasValueType",  [("syn_observations", "type", "patient,code,date,row_seq")]),
    ("hasAmountCovered", [("syn_payers", "amount_covered", "id")]),
    ("hasPaymentMethod", [("syn_claims_transactions", "method", "id")]),
    ("hasPrimaryInsuranceStatus", [("syn_claims", "status1", "id")]),
    ("hasOutstandingPatient", [("syn_claims", "outstandingp", "id")]),
    ("hasAllergyType", [("syn_allergies", "type", "patient,code,start")]),
    ("hasMiddleName", [("syn_patients", "middle", "id")]),
    ("hasTransactionType", [("syn_claims_transactions", "type", "id")]),
    ("hasUdi",        [("syn_devices", "udi", "patient,code,start")]),
]
for prop, srcs in DAT:
    exp = 0
    for tab, col, key in srcs:
        k = ",".join(f'"{c.strip()}"' for c in key.split(","))
        kw = " AND ".join(f'"{c.strip()}" IS NOT NULL' for c in key.split(","))
        exp += sql(f'SELECT COUNT(*) FROM (SELECT DISTINCT {k}, "{col}" FROM {tab} '
                   f'WHERE {kw} AND "{col}" IS NOT NULL) t')
    got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{SYN}{prop}> ?o }}")
    check(prop, got, exp)

# An analytical join
# Clinical facts joined to the amounts they were billed.
print("\n5) Analytical join — billed amount per encounter class")
q = f"""
SELECT ?cls (ROUND(SUM(?c)) AS ?n) WHERE {{
  ?e a <{SYN}Encounter> ;
     <{SYN}hasEncounterClass> ?cls ;
     <{SYN}hasTotalClaimCost> ?c .
}} GROUP BY ?cls ORDER BY ?cls
"""
rows = sparql(q)
cur.execute("""SELECT encounterclass, ROUND(SUM(total_claim_cost))
               FROM syn_encounters WHERE encounterclass IS NOT NULL
                 AND total_claim_cost IS NOT NULL
               GROUP BY encounterclass ORDER BY encounterclass""")
sqlrows = {r[0]: float(r[1]) for r in cur.fetchall()}
for r in rows:
    c = r["cls"]["value"]
    v = float(r["n"]["value"])
    check(f"total_claim_cost[{c}]", int(v), int(sqlrows.get(c, -1)))

# Cross-table query
print("\n6) Cross-table — patients with a condition AND an outstanding claim")
q = f"""
SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {{
  ?cond a <{SYN}Condition> ;   <{SYN}hasPatient> ?p .
  ?cl   a <{SYN}Claim> ;       <{SYN}hasPatient> ?p ;
        <{SYN}hasOutstanding> ?o .
  FILTER(?o > 0)
}}
"""
got = scount(q)
exp = sql("""SELECT COUNT(DISTINCT c.patient) FROM syn_conditions c
             JOIN syn_claims cl ON cl.patientid = c.patient
             WHERE cl.outstanding1 > 0 AND c.patient IS NOT NULL""")
check("patients w/ condition + open claim", got, exp)


# Repeated event keys, claim diagnoses, allergy reactions
print("\n7) Repeated event keys, claim diagnoses, allergy reactions")
check("Observation rows with a repeated key (own IRI)",
      scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{SYN}Observation> . FILTER(STRENDS(STR(?s), '/2')) }}"),
      sql("SELECT COUNT(*) FROM syn_observations WHERE row_seq = 2"))
check("MedicationRequest total cost (all rows)",
      int(round(float(sparql(f"SELECT (SUM(?c) AS ?n) WHERE {{ ?s a <{SYN}MedicationRequest> ; <{SYN}hasTotalCost> ?c }}")[0]["n"]["value"]))),
      int(round(sql("SELECT SUM(totalcost) FROM syn_medications"))))
check("ClaimDiagnosis",
      scount(f"SELECT (COUNT(DISTINCT ?d) AS ?n) WHERE {{ ?c <{SYN}hasClaimDiagnosis> ?d . ?d <{SYN}hasCode> ?k }}"),
      sum(sql(f"SELECT COUNT(*) FROM syn_claims WHERE diagnosis{k} IS NOT NULL") for k in range(1, 9)))
check("Claim -> Encounter (appointment)",
      scount(f"SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {{ ?c a <{SYN}Claim> ; <{SYN}hasEncounter> ?e . ?e a <{SYN}Encounter> }}"),
      sql("SELECT COUNT(*) FROM syn_claims c JOIN syn_encounters e ON e.id = c.appointmentid"))
check("AllergyReaction",
      scount(f"SELECT (COUNT(DISTINCT ?r) AS ?n) WHERE {{ ?a <{SYN}hasReaction> ?r . ?r <{SYN}hasCode> ?k }}"),
      sql("SELECT (SELECT COUNT(*) FROM syn_allergies WHERE reaction1 IS NOT NULL) + "
          "(SELECT COUNT(*) FROM syn_allergies WHERE reaction2 IS NOT NULL)"))
check("ClaimTransaction diagnosis references",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?t <{SYN}hasDiagnosisReference> ?r }}"),
      sum(sql(f"SELECT COUNT(*) FROM syn_claims_transactions WHERE diagnosisref{k} IS NOT NULL") for k in range(1, 5)))

print(f"\n{'='*72}\n  {ok} OK, {fail} FAIL\n{'='*72}")
cur.close(); conn.close()
sys.exit(1 if fail else 0)
