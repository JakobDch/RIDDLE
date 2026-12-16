# -*- coding: utf-8 -*-
"""Verifies the GLEIF L1 VKG via SPARQL against the SQL ground truth."""
import os, requests, sys, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

# Defaults: endpoint and database on localhost. Other environments, e.g.:
#   GLEIF_L1_SPARQL=http://127.0.0.1:28160/sparql GLEIF_PGPORT=55442
EP = os.environ.get("GLEIF_L1_SPARQL", "http://127.0.0.1:18160/sparql")
PG = dict(host=os.environ.get("GLEIF_PGHOST", "127.0.0.1"),
          port=int(os.environ.get("GLEIF_PGPORT", "55432")),
          dbname=os.environ.get("GLEIF_PGDB", "gleif"), user="riddle", password="riddle")

PFX = """
PREFIX gleif-base: <https://www.gleif.org/ontology/Base/>
PREFIX gleif-L1:   <https://www.gleif.org/ontology/L1/>
PREFIX gleif-ext:  <https://www.gleif.org/ontology/L1-ext/>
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

def check(label, sparql_q, sql_q):
    sp = sparql(sparql_q)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(sql_q)[0][0]
    ok = "OK " if n_sp == n_sql else "MISMATCH"
    print(f"[{ok}] {label:52s} SPARQL={n_sp:9d}  SQL={n_sql:9d}")
    return n_sp == n_sql

print("=" * 84)
print("STRUCTURE VERIFICATION  (SPARQL via Ontop  vs.  SQL ground truth)")
print("=" * 84)
all_ok = True
# Via OWL inheritance, LegalEntity also covers the LOUs
# (LocalOperatingUnit rdfs:subClassOf LegalEntity) -> Ontop reasoning is correct.
all_ok &= check("Legal entities incl. inherited LOUs",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-L1:LegalEntity }",
    """SELECT (SELECT COUNT(*) FROM lei_entity)
            + (SELECT COUNT(DISTINCT reg_managing_lou) FROM lei_entity
               WHERE reg_managing_lou IS NOT NULL AND reg_managing_lou<>'')""")
all_ok &= check("  of which records from lei_entity",
    """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
         ?r gleif-L1:identifiesAndRecords ?e . ?e a gleif-L1:LegalEntity }""",
    "SELECT COUNT(*) FROM lei_entity")
all_ok &= check("of which funds (Fund)",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-L1:Fund }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_category='FUND'")
all_ok &= check("of which sole proprietors",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-L1:SoleProprietor }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_category='SOLE_PROPRIETOR'")
all_ok &= check("Addresses in total",
    "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a gleif-base:PhysicalAddress }",
    "SELECT COUNT(*) FROM lei_address")
all_ok &= check("Registry entries (bridge!)",
    "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?e gleif-L1:hasRegistrationIdentifier ?r . ?r a gleif-L1:BusinessRegistryIdentifier }",
    "SELECT COUNT(*) FROM lei_entity WHERE ra_id IS NOT NULL AND ra_id<>''")
all_ok &= check("  Registry identifier -> registration authority (hasRegisteredAuthority)",
    "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?e gleif-L1:hasRegistrationIdentifier ?r . ?r gleif-L1:hasRegisteredAuthority ?ra ; gleif-L1:hasEntityID ?id }",
    "SELECT COUNT(*) FROM lei_entity WHERE ra_id IS NOT NULL AND ra_id<>'' AND ra_entity_id IS NOT NULL")
all_ok &= check("  no legal entity typed as registry identifier",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-L1:LegalEntity ; a gleif-base:RegistryIdentifier }",
    "SELECT 0")
all_ok &= check("Validation identifiers (ValidationAuthority)",
    "SELECT (COUNT(DISTINCT ?v) AS ?c) WHERE { ?r gleif-L1:hasValidationIdentifier ?v . ?v gleif-L1:hasEntityID ?id }",
    "SELECT COUNT(*) FROM lei_entity WHERE val_authority_entity_id IS NOT NULL")
all_ok &= check("  of which authority other than the registration authority",
    """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r gleif-L1:identifiesAndRecords ?e ;
         gleif-L1:hasValidationIdentifier/gleif-L1:hasRegisteredAuthority ?va .
         ?e gleif-L1:hasRegistrationIdentifier/gleif-L1:hasRegisteredAuthority ?ra . FILTER(?va != ?ra) }""",
    "SELECT COUNT(*) FROM lei_entity WHERE val_authority_id <> ra_id")
all_ok &= check("further validation identifiers",
    "SELECT (COUNT(DISTINCT ?v) AS ?c) WHERE { ?r gleif-L1:hasOtherValidationIdentifier ?v }",
    "SELECT COUNT(*) FROM lei_other_validation_authority")
all_ok &= check("previous names (PREVIOUS_LEGAL_NAME)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e gleif-L1:hasPreviousLegalName ?n }",
    "SELECT COUNT(*) FROM (SELECT DISTINCT lei, name_value FROM lei_other_name WHERE name_type='PREVIOUS_LEGAL_NAME') x")
all_ok &= check("transliterated addresses (not 'other addresses')",
    "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?e gleif-L1:hasTransliteratedOtherAddresses ?a }",
    "SELECT COUNT(*) FROM lei_address WHERE addr_kind='TRANSLITERATED_OTHER'")
all_ok &= check("  other addresses without transliterations",
    "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?e gleif-L1:hasOtherAddresses ?a }",
    "SELECT COUNT(*) FROM lei_address WHERE addr_kind='OTHER'")
all_ok &= check("Legal entities with language of the name",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e gleif-ext:hasLegalNameLanguage ?l }",
    "SELECT COUNT(*) FROM lei_entity WHERE legal_name_lang IS NOT NULL")
all_ok &= check("Life-cycle events",
    "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a gleif-ext:LegalEntityEvent }",
    "SELECT COUNT(*) FROM lei_event")
all_ok &= check("managing LOUs",
    "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a gleif-L1:LocalOperatingUnit }",
    "SELECT COUNT(DISTINCT reg_managing_lou) FROM lei_entity WHERE reg_managing_lou IS NOT NULL AND reg_managing_lou<>''")
all_ok &= check("active legal entities",
    """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE {
         ?e gleif-base:hasEntityStatus <https://www.gleif.org/data/entitystatus/ACTIVE> }""",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_status='ACTIVE'")
all_ok &= check("LAPSED registrations",
    """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
         ?r gleif-base:hasRegistrationStatus <https://www.gleif.org/data/regstatus/LAPSED> }""",
    "SELECT COUNT(*) FROM lei_entity WHERE reg_status='LAPSED'")

# Associated entity (fund manager / fund family)
all_ok &= check("Associated entity (hasAssociatedEntity)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e gleif-L1:hasAssociatedEntity ?a }",
    "SELECT COUNT(*) FROM lei_entity WHERE associated_lei IS NOT NULL")
all_ok &= check("Associated entity name (hasAssociatedEntityName)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e gleif-L1:hasAssociatedEntityName ?n }",
    "SELECT COUNT(*) FROM lei_entity WHERE associated_entity_name IS NOT NULL")
# Untyped COUNT of a predicate fed by several columns (Ontop 5.4.0 keeps one value
# per subject with several POMs): one stacked rr:sqlQuery, one POM
all_ok &= check("Additional address lines, untyped COUNT(*)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?a gleif-base:hasAdditionalAddressLine ?l }",
    """SELECT COUNT(*) FROM (
         SELECT lei, addr_kind, addr_seq, additional_line_1 l FROM lei_address WHERE additional_line_1 IS NOT NULL
         UNION SELECT lei, addr_kind, addr_seq, additional_line_2 FROM lei_address WHERE additional_line_2 IS NOT NULL
         UNION SELECT lei, addr_kind, addr_seq, additional_line_3 FROM lei_address WHERE additional_line_3 IS NOT NULL) x""")
all_ok &= check("  same, typed (a PhysicalAddress)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?a a gleif-base:PhysicalAddress ; gleif-base:hasAdditionalAddressLine ?l }",
    """SELECT COUNT(*) FROM (
         SELECT lei, addr_kind, addr_seq, additional_line_1 l FROM lei_address WHERE additional_line_1 IS NOT NULL
         UNION SELECT lei, addr_kind, addr_seq, additional_line_2 FROM lei_address WHERE additional_line_2 IS NOT NULL
         UNION SELECT lei, addr_kind, addr_seq, additional_line_3 FROM lei_address WHERE additional_line_3 IS NOT NULL) x""")
# Class-bearing maps on the same entity IRI (EntityMap + EntityType*Map, the
# eia860 pattern): typed and untyped aggregates must agree with SQL
all_ok &= check("Creation date, untyped",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e gleif-ext:hasEntityCreationDate ?d }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_creation_date IS NOT NULL")
all_ok &= check("  same, typed (a LegalEntity)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e a gleif-L1:LegalEntity ; gleif-ext:hasEntityCreationDate ?d }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_creation_date IS NOT NULL")
all_ok &= check("Entity category, typed (a LegalEntity)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e a gleif-L1:LegalEntity ; gleif-ext:hasEntityCategory ?k }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_category IS NOT NULL")
all_ok &= check("  same, typed (a SoleProprietor)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e a gleif-L1:SoleProprietor ; gleif-ext:hasEntityCategory ?k }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_category='SOLE_PROPRIETOR'")
all_ok &= check("Legal name, typed (a Fund)",
    "SELECT (COUNT(*) AS ?c) WHERE { ?e a gleif-L1:Fund ; gleif-L1:hasLegalName ?n }",
    "SELECT COUNT(*) FROM lei_entity WHERE entity_category='FUND' AND legal_name IS NOT NULL")

print()
print("=" * 84)
print("CLUSTER 1 BRIDGE: Norwegian registry numbers (RA000472 = Bronnoysund)")
print("=" * 84)
q = """
SELECT ?lei ?name ?regnr WHERE {
  ?e a gleif-L1:LegalEntity ;
     gleif-L1:hasLegalName ?name ;
     gleif-L1:hasRegistrationIdentifier ?rid .
  ?rid gleif-L1:hasEntityID ?regnr ;
       gleif-L1:hasRegisteredAuthority <https://www.gleif.org/data/ra/RA000472> .
  ?reg gleif-L1:identifiesAndRecords ?e ; gleif-L1:LEI ?lei .
} ORDER BY ?name LIMIT 8
"""
rows = sparql(q)
print(f"{len(rows)} hits (examples):")
for r in rows:
    print(f"   {r['lei']['value']}  {r['regnr']['value']:16s}  {r['name']['value'][:48]}")

print()
print("=" * 84)
print("MULTI-STEP QUERY: legal entity -> address -> country, filtered")
print("=" * 84)
q2 = """
SELECT ?name ?city ?country WHERE {
  ?e a gleif-L1:LegalEntity ;
     gleif-L1:hasLegalName ?name ;
     gleif-L1:hasLegalAddress ?a .
  ?a gleif-base:hasCity ?city ;
     gleif-base:hasCountry <https://www.gleif.org/data/country/NO> .
  BIND("NO" AS ?country)
} LIMIT 5
"""
for r in sparql(q2):
    print(f"   {r['name']['value'][:44]:46s} {r['city']['value']}")

print()
print("=" * 84)
print("EVENT QUERY (CDF 3.1 via gleif-ext)")
print("=" * 84)
q3 = """
SELECT ?type (COUNT(*) AS ?n) WHERE {
  ?ev a gleif-ext:LegalEntityEvent ; gleif-ext:hasEventType ?type .
} GROUP BY ?type ORDER BY DESC(?n) LIMIT 6
"""
for r in sparql(q3):
    print(f"   {r['type']['value']:34s} {r['n']['value']}")

print()
print("=" * 84)
print("RESULT:", "ALL STRUCTURE CHECKS PASSED" if all_ok else "MISMATCHES FOUND")
print("=" * 84)
