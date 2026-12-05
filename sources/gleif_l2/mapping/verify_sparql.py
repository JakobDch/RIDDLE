# -*- coding: utf-8 -*-
"""Verifies the GLEIF L2 VKG and the merge with L1."""
import os, requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

# The L1<->L2 merge section needs an endpoint that serves both mappings
# (GLEIF_L2_SPARQL pointing at a combined L1+L2 endpoint); the structural checks
# run on the gleif_l2 endpoint alone. Defaults: endpoint + DB on localhost.
# Combined environment, e.g.:
#   GLEIF_L2_SPARQL=http://127.0.0.1:28162/sparql GLEIF_PGPORT=55442   (combined L1+L2)
EP = os.environ.get("GLEIF_L2_SPARQL", "http://127.0.0.1:18161/sparql")
PG = dict(host=os.environ.get("GLEIF_PGHOST", "127.0.0.1"),
          port=int(os.environ.get("GLEIF_PGPORT", "55432")),
          dbname=os.environ.get("GLEIF_PGDB", "gleif"), user="riddle", password="riddle")
PFX = """
PREFIX gleif-base:  <https://www.gleif.org/ontology/Base/>
PREFIX gleif-L1:    <https://www.gleif.org/ontology/L1/>
PREFIX gleif-L2:    <https://www.gleif.org/ontology/L2/>
PREFIX gleif-l2ext: <https://www.gleif.org/ontology/L2-ext/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""

def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=1800)
    r.raise_for_status()
    return r.json()["results"]["bindings"]

def sql(q):
    c = psycopg2.connect(**PG); cur = c.cursor(); cur.execute(q)
    v = cur.fetchall(); cur.close(); c.close(); return v

ok_all = True
def check(label, sq, sqlq):
    global ok_all
    sp = sparql(sq)
    a = int(sp[0]["c"]["value"]) if sp else 0
    b = sql(sqlq)[0][0]
    good = a == b
    ok_all &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:50s} SPARQL={a:9d}  SQL={b:9d}")

print("=" * 82)
print("L2 STRUCTURE VERIFICATION")
print("=" * 82)
check("Relationships in total",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-base:LegalEntityRelationship }",
      "SELECT COUNT(*) FROM rr_relationship")
check("  of which DirectConsolidation",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-L2:DirectConsolidation }",
      "SELECT COUNT(*) FROM rr_relationship WHERE relationship_type='IS_DIRECTLY_CONSOLIDATED_BY'")
check("  of which UltimateConsolidation",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-L2:UltimateConsolidation }",
      "SELECT COUNT(*) FROM rr_relationship WHERE relationship_type='IS_ULTIMATELY_CONSOLIDATED_BY'")
check("  of which InternationalBranch",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-L2:InternationalBranchRelationship }",
      "SELECT COUNT(*) FROM rr_relationship WHERE relationship_type='IS_INTERNATIONAL_BRANCH_OF'")
check("Relationship records",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-L2:LegalEntityRelationshipRecord }",
      "SELECT COUNT(*) FROM rr_relationship")
check("Periods",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a gleif-base:Period }",
      "SELECT COUNT(*) FROM rr_period")
# The official ontology declares 3 AccountingStandard individuals
# (AccountingStandardIFRS/USGAAP/OtherAccountingStandard). Hence count only
# those generated from the data (recognisable by the /data/ namespace).
check("Accounting standards (from data)",
      """SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
           ?a a gleif-L2:AccountingStandard .
           FILTER(STRSTARTS(STR(?a), "https://www.gleif.org/data/")) }""",
      "SELECT COUNT(DISTINCT qualifier_category) FROM rr_qualifier WHERE qualifier_dimension='ACCOUNTING_STANDARD' AND qualifier_category IS NOT NULL AND qualifier_category<>''")
check("Reporting exceptions (RepEx)",
      "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-l2ext:ReportingException }",
      "SELECT COUNT(*) FROM repex_exception")
check("Exception reasons",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a gleif-l2ext:ExceptionReason }",
      "SELECT COUNT(*) FROM repex_reason")
check("Relationships with ownership share",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r gleif-base:isQuantifiedBy ?q }",
      "SELECT COUNT(DISTINCT rr_id) FROM rr_quantifier WHERE quantifier_amount IS NOT NULL")

print()
print("=" * 82)
print("MERGE L1 <-> L2  (the actual test)")
print("=" * 82)
q = """
SELECT ?childName ?parentName ?type WHERE {
  ?rel a gleif-base:LegalEntityRelationship ;
       gleif-L2:hasChild  ?child ;
       gleif-L2:hasParent ?parent ;
       gleif-l2ext:hasRelationshipTypeCode ?type .
  ?child  gleif-L1:hasLegalName ?childName .
  ?parent gleif-L1:hasLegalName ?parentName .
} LIMIT 8
"""
rows = sparql(q)
print(f"Relationships where BOTH nodes have an L1 name: {len(rows)} (examples)")
for r in rows:
    print(f"   {r['childName']['value'][:34]:36s} --{r['type']['value'][:26]:28s}--> "
          f"{r['parentName']['value'][:30]}")
if not rows:
    print("   !!! NONE - the merge does NOT work")
    ok_all = False

print()
print("=" * 82)
print("ANTI-JOIN: companies WITHOUT a reported parent, with reason")
print("=" * 82)
q2 = """
SELECT ?reason (COUNT(*) AS ?n) WHERE {
  ?exc a gleif-l2ext:ReportingException ;
       gleif-l2ext:hasExceptionReason ?r .
  ?r gleif-l2ext:hasReasonCode ?reason .
} GROUP BY ?reason ORDER BY DESC(?n) LIMIT 6
"""
for r in sparql(q2):
    print(f"   {r['reason']['value']:32s} {r['n']['value']}")

print()
print("=" * 82)
print("OWNERSHIP SHARES (Quantifier)")
print("=" * 82)
q3 = """
SELECT ?amount ?units WHERE {
  ?rel gleif-base:isQuantifiedBy ?amount ;
       gleif-l2ext:hasQuantifierUnits ?units .
  FILTER(?amount > 90)
} LIMIT 5
"""
for r in sparql(q3):
    print(f"   {r['amount']['value']:>10s} {r['units']['value']}")

print()
print("=" * 82)
print("RESULT:", "ALL CHECKS PASSED" if ok_all else "MISMATCHES")
print("=" * 82)
