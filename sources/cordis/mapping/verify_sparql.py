# -*- coding: utf-8 -*-
"""Verifies the cordis VKG via SPARQL against the SQL ground truth.

Endpoint: the cordis Ontop endpoint (EP below); PostgreSQL connection in PG.

Reused vocabularies can contribute instances of their own; EURIO declares
no projects itself, but the class hierarchy produces inferences. Counts are
therefore restricted to the dataset's IRI space where it matters (STRSTARTS
on http://data.europa.eu/s66/resource/).

Inference expectations (EURIO, OWL 2 QL):
  - eurio:SME/ResearchOrganisation/HigherOrSecondaryEducation/PublicBody/
    ForProfitOrganisation ⊑ eurio:Organisation
    -> Organisation counts all organisations, not just the untyped ones
  - eurio:JournalPaper/ConferencePaper/... ⊑ eurio:ProjectPublication
  - eurio:hasFundingSchemeTopic/Call/Programme/Type ⊑ eurio:hasFundingScheme
    -> hasFundingScheme counts the sum of all four
  - cext:pic ⊑ eurio:identifier
    -> eurio:identifier counts project IDs and PICs
  - The cardinality/union axioms of EURIO are not OWL 2 QL; Ontop discards
    them at start-up (WARN, harmless) -> no phantom typing.
"""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18140/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="cordis",
          user="riddle", password="riddle")

PFX = """
PREFIX eurio: <http://data.europa.eu/s66#>
PREFIX cext:  <http://data.europa.eu/s66/ontology-ext#>
PREFIX skos:  <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:   <http://www.w3.org/2001/XMLSchema#>
"""
NS = "http://data.europa.eu/s66/resource/"


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=1800)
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
    n_sp = int(float(sp[0]["c"]["value"])) if sp and "c" in sp[0] else len(sp)
    n_sql = int(sql(qq)[0][0])
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:62s} "
          f"SPARQL={n_sp:9d}  SQL={n_sql:9d}")
    return ok


print("=" * 102)
print("cordis — STRUCTURE VERIFICATION  (SPARQL via Ontop vs. SQL ground truth)")
print("=" * 102)
ok = True

# 1-4: core entities
ok &= check("Projects (eurio:Project)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a eurio:Project }",
            "SELECT COUNT(*) FROM project")

ok &= check("Organisations via PIC (subclass inference)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a eurio:Organisation }",
            "SELECT COUNT(DISTINCT organisationid) FROM organization")

ok &= check("Participations (eurio:OrganisationRole)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a eurio:OrganisationRole }",
            "SELECT COUNT(DISTINCT (projectid, organisationid, role)) "
            "FROM organization")

ok &= check("Publications (eurio:ProjectPublication, incl. subclasses)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a eurio:ProjectPublication }",
            "SELECT COUNT(*) FROM project_publication")

# 5: role distribution (GROUP BY, value equality)
print("-" * 102)
sp = {b["r"]["value"]: int(b["c"]["value"]) for b in sparql(
    """SELECT ?r (COUNT(DISTINCT ?role) AS ?c) WHERE {
         ?role a eurio:OrganisationRole ; eurio:roleLabel ?r } GROUP BY ?r""")}
sq_ = {r: n for r, n in sql(
    "SELECT role, COUNT(DISTINCT (projectid, organisationid, role)) "
    "FROM organization GROUP BY role")}
rok = sp == sq_
print(f"[{'OK ' if rok else 'MISMATCH'}] "
      f"{'Role distribution (coordinator/participant/...)':62s} {sp}")
if not rok:
    print(f"        SQL={sq_}")
ok &= rok

# 6: coordinators — exactly one per project
ok &= check("  of which coordinators (1 per project)",
            """SELECT (COUNT(DISTINCT ?role) AS ?c) WHERE {
                 ?role a eurio:OrganisationRole ;
                       eurio:roleLabel "coordinator"^^xsd:string }""",
            "SELECT COUNT(*) FROM organization WHERE role='coordinator'")

# 7: funding amount aggregate (SUM over MonetaryAmount)
print("-" * 102)
sp = sparql("""SELECT (SUM(?v) AS ?c) WHERE {
                 ?g a eurio:Grant ; eurio:hasFundingAmount ?a .
                 ?a eurio:value ?v }""")
v_sp = float(sp[0]["c"]["value"])
v_sql = float(sql("SELECT SUM(ecmaxcontribution) FROM project")[0][0])
aok = abs(v_sp - v_sql) < 0.01
print(f"[{'OK ' if aok else 'MISMATCH'}] "
      f"{'Sum of EU contribution (ecMaxContribution, EUR)':62s} "
      f"SPARQL={v_sp:,.2f}  SQL={v_sql:,.2f}")
ok &= aok

# 8: publications with DOI
ok &= check("Publications with DOI (eurio:doi)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p eurio:doi ?d }",
            "SELECT (SELECT COUNT(*) FROM project_publication "
            "        WHERE doi IS NOT NULL)"
            " + (SELECT COUNT(*) FROM project WHERE grantdoi IS NOT NULL)")

ok &= check("  resolvable doi.org IRIs (rdfs:seeAlso, federation anchor)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p rdfs:seeAlso ?i }",
            "SELECT (SELECT COUNT(*) FROM project_publication "
            "        WHERE doi IS NOT NULL)"
            " + (SELECT COUNT(*) FROM project WHERE grantdoi IS NOT NULL)")

# 9-10: euroSciVoc as SKOS hierarchy
print("-" * 102)
ok &= check("euroSciVoc concepts (official IRIs)",
            """SELECT (COUNT(DISTINCT ?c0) AS ?c) WHERE {
                 ?c0 skos:inScheme
                 <http://data.europa.eu/8mn/euroscivoc/40c0f173-baa3-48a3-9fe6-d6e8fb366a00> }""",
            "SELECT COUNT(*) FROM euroscivoc_concept")

ok &= check("  skos:broader edges (hierarchy from the path)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a skos:broader ?b }",
            "SELECT COUNT(*) FROM euroscivoc_concept c "
            "JOIN euroscivoc_concept p ON p.euroscivoccode = c.broadercode")

ok &= check("  subject indexings project->concept",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p eurio:hasEuroSciVocClassification ?k }",
            "SELECT COUNT(*) FROM project_euroscivoc pe "
            "JOIN euroscivoc_concept c ON c.euroscivoccode = pe.euroscivoccode")

# 11: NUTS anchor (IRI form vs. SQL; live resolution in eu_vocabularies)
print("-" * 102)
ok &= check("NUTS regions as eurostat-compatible IRIs",
            """SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                 ?a a eurio:AdministrativeArea }""",
            "SELECT COUNT(DISTINCT split_part(nutscode,';',1)) "
            "FROM organization WHERE nutscode IS NOT NULL")

# The IRIs must be character-identical to ../eurostat.
sp = sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                 ?s eurio:hasGeographicalLocation ?a .
                 FILTER(STRSTARTS(STR(?a), "http://data.europa.eu/nuts/code/")) }""")
n_sp = int(sp[0]["c"]["value"])
n_sql = sql("SELECT COUNT(DISTINCT split_part(nutscode,';',1)) FROM organization "
            "WHERE nutscode IS NOT NULL")[0][0]
nok = n_sp == n_sql
print(f"[{'OK ' if nok else 'MISMATCH'}] "
      f"{'  prefix http://data.europa.eu/nuts/code/ (anchor eurostat)':62s} "
      f"SPARQL={n_sp:9d}  SQL={n_sql:9d}")
ok &= nok

# Live resolution: how many of the distinct NUTS IRIs are NUTS concepts in the
# eu_vocabularies store (Ontop variant :18181)? Expected gap: CORDIS writes the bare
# ISO country code into the NUTS field for organisations outside the NUTS area
# (e.g. "US", "CN"); those IRIs do not resolve (148 codes).
_iris = sorted(b["a"]["value"] for b in sparql(
    """SELECT DISTINCT ?a WHERE { ?a a eurio:AdministrativeArea }"""))
_hit = 0
for _i in range(0, len(_iris), 400):
    _r = requests.post(
        "http://127.0.0.1:18181/sparql",
        data={"query": "PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
                       "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { VALUES ?a { "
                       + " ".join(f"<{x}>" for x in _iris[_i:_i + 400])
                       + " } ?a skos:inScheme <http://data.europa.eu/nuts> }"},
        headers={"Accept": "application/sparql-results+json"}, timeout=300)
    _r.raise_for_status()
    _hit += int(_r.json()["results"]["bindings"][0]["c"]["value"])
print(f"[INFO] {'  NUTS IRIs resolved live in eu_vocabularies (:18181)':62s} "
      f"{_hit}/{len(_iris)} (rest = non-NUTS country codes)")

# 12: PIC uniqueness
print("-" * 102)
ok &= check("PIC numbers (cext:pic, 1 per organisation)",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?o cext:pic ?p }",
            "SELECT COUNT(DISTINCT organisationid) FROM organization")

sp = sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                 SELECT ?o (COUNT(DISTINCT ?p) AS ?n) WHERE {
                   ?o cext:pic ?p } GROUP BY ?o HAVING(COUNT(DISTINCT ?p) > 1) }""")
n_sp = int(sp[0]["c"]["value"]) if sp else 0
pok = n_sp == 0
print(f"[{'OK ' if pok else 'MISMATCH'}] "
      f"{'  organisations with >1 PIC (must be 0)':62s} SPARQL={n_sp:9d}")
ok &= pok

# 13: VAT numbers (soft GLEIF bridge)
ok &= check("VAT numbers (eurio:vatNumber, GLEIF bridge)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o eurio:vatNumber ?v }",
            "SELECT COUNT(DISTINCT organisationid) FROM organization "
            "WHERE vatnumber IS NOT NULL")

# 14: SMEs (class typing instead of a flag)
ok &= check("SMEs (eurio:SME as class)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a eurio:SME }",
            "SELECT COUNT(*) FROM (SELECT organisationid FROM organization "
            "GROUP BY organisationid "
            "HAVING MAX(CASE WHEN sme THEN 1 ELSE 0 END)=1) t")

# 15: programme part / FundingScheme subproperties
# RDF set semantics: the four subproperties (Type/Call/Topic/Programme) point
# into the same IRI space .../fundingscheme/{code}. For 6,846 projects the
# topic code is identical to the call code (masterCall), which yields the same
# triple twice (same subject, same object, and via the subproperty also the
# same predicate eurio:hasFundingScheme); a graph counts it once. The SQL side
# is therefore DISTINCT over (grant, scheme), not the sum of rows.
print("-" * 102)
ok &= check("hasFundingScheme in total (4 subproperties, set semantics)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?g eurio:hasFundingScheme ?s }",
            """SELECT COUNT(*) FROM (
                 SELECT id AS g, fundingscheme AS s FROM project
                   WHERE fundingscheme IS NOT NULL
                 UNION
                 SELECT id, mastercall FROM project WHERE mastercall IS NOT NULL
                 UNION
                 SELECT projectid, topic FROM topic
                 UNION
                 SELECT projectid, legalbasis FROM legal_basis) u""")

# 16: spot check of one concrete project (value equality)
print("-" * 102)
P = "http://data.europa.eu/s66/resource/project/101069359"
sp = sparql(f"""SELECT ?t ?st ?sd ?v WHERE {{
    <{P}> eurio:title ?t ; eurio:projectStatus ?st ;
          eurio:startDate ?sd ; eurio:hasTotalCost ?a . ?a eurio:value ?v }}""")
row = sql("""SELECT title, status, startdate::text, totalcost
             FROM project WHERE id='101069359'""")[0]
b = sp[0] if sp else {}
sok = (b.get("t", {}).get("value") == row[0]
       and b.get("t", {}).get("xml:lang") == "en"
       and b.get("st", {}).get("value") == row[1]
       and b.get("sd", {}).get("value") == row[2]
       and abs(float(b.get("v", {}).get("value", 0)) - float(row[3])) < 0.01)
print(f"[{'OK ' if sok else 'MISMATCH'}] "
      f"{'Spot check SolDAC 101069359 (title@en/status/date/cost)':62s} "
      f"'{b.get('t', {}).get('value', '')[:32]}...' {b.get('st', {}).get('value')}")
ok &= sok

# 17: coordinator join via the reified role
sp = sparql(f"""SELECT ?name ?pic WHERE {{
    <{P}> eurio:hasInvolvedParty ?r .
    ?r eurio:roleLabel "coordinator"^^xsd:string ; eurio:isRoleOf ?o .
    ?o eurio:legalName ?name ; cext:pic ?pic }}""")
row = sql("""SELECT name, organisationid FROM organization
             WHERE projectid='101069359' AND role='coordinator'""")[0]
cok = (len(sp) == 1 and sp[0]["name"]["value"] == row[0]
       and sp[0]["pic"]["value"] == row[1])
print(f"[{'OK ' if cok else 'MISMATCH'}] "
      f"{'Coordinator join project->role->organisation':62s} "
      f"{(sp[0]['name']['value'][:34] + ' / PIC ' + sp[0]['pic']['value']) if sp else '-'}")
ok &= cok

# 18: aggregate join — country with the most coordinations
print("-" * 102)
sp = sparql("""SELECT ?cn (COUNT(DISTINCT ?r) AS ?c) WHERE {
                 ?r a eurio:OrganisationRole ;
                    eurio:roleLabel "coordinator"^^xsd:string ;
                    eurio:isRoleOf ?o .
                 ?o eurio:hasSite ?s . ?s eurio:hasAddress ?ad .
                 ?ad eurio:addressCountry ?cn }
               GROUP BY ?cn ORDER BY DESC(?c) ?cn LIMIT 1""")
top_sp, n_sp = sp[0]["cn"]["value"], int(sp[0]["c"]["value"])
top_sql, n_sql = sql("""
    SELECT a.country, COUNT(DISTINCT (o.projectid, o.organisationid, o.role))
    FROM organization o
    JOIN (SELECT organisationid, MAX(country) AS country
          FROM organization GROUP BY organisationid) a
      ON a.organisationid = o.organisationid
    WHERE o.role='coordinator' AND a.country IS NOT NULL
    GROUP BY a.country ORDER BY 2 DESC, 1 LIMIT 1""")[0]
gok = top_sp == top_sql and n_sp == n_sql
print(f"[{'OK ' if gok else 'MISMATCH'}] "
      f"{'Country with the most coordinations (join+aggregate)':62s} "
      f"{top_sp} ({n_sp} vs SQL {n_sql})")
ok &= gok

# 19: web links (extension class)
ok &= check("Web links (cext:WebLink)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a cext:WebLink }",
            "SELECT COUNT(DISTINCT id) FROM web_link WHERE physurl IS NOT NULL")

# 20-23: participation amounts (net EU contribution, total cost)
ok &= check("Roles with net EU contribution (cext:netEcContribution)",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r cext:netEcContribution ?v }",
            """SELECT COUNT(DISTINCT (projectid, organisationid, role)) FROM organization
               WHERE netecontribution IS NOT NULL""")
ok &= check("Sum of net EU contribution (rounded, values distinct per role)",
            "SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?r cext:netEcContribution ?v }",
            """SELECT ROUND(SUM(v)) FROM (SELECT DISTINCT projectid, organisationid, role,
               netecontribution AS v FROM organization WHERE netecontribution IS NOT NULL) x""")
ok &= check("Roles with total cost of participation",
            "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r cext:participationTotalCost ?v }",
            """SELECT COUNT(DISTINCT (projectid, organisationid, role)) FROM organization
               WHERE totalcost IS NOT NULL""")
ok &= check("Sum of total cost of participations (rounded)",
            "SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?r cext:participationTotalCost ?v }",
            """SELECT ROUND(SUM(v)) FROM (SELECT DISTINCT projectid, organisationid, role,
               totalcost AS v FROM organization WHERE totalcost IS NOT NULL) x""")

# 24-37: deliverables
print("-" * 102)
ok &= check("Deliverables (eurio:ProjectDeliverable)",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?d a eurio:ProjectDeliverable }",
            "SELECT COUNT(*) FROM deliverable")
ok &= check("  untyped COUNT(*) ?d eurio:hasResultType ?t",
            "SELECT (COUNT(*) AS ?c) WHERE { ?d eurio:hasResultType ?t }",
            "SELECT COUNT(deliverabletype) FROM deliverable")
sp = {b["l"]["value"]: int(b["c"]["value"]) for b in sparql(
    """SELECT ?l (COUNT(DISTINCT ?d) AS ?c) WHERE {
         ?d a eurio:ProjectDeliverable ; eurio:hasResultType ?t .
         ?t skos:prefLabel ?l } GROUP BY ?l""")}
sq_ = {r: n for r, n in sql(
    "SELECT deliverabletype, COUNT(*) FROM deliverable "
    "WHERE deliverabletype IS NOT NULL GROUP BY 1")}
dok = sp == sq_
print(f"[{'OK ' if dok else 'MISMATCH'}] {'  per deliverable type (prefLabel)':62s} {sp}")
if not dok:
    print(f"        SQL={sq_}")
ok &= dok
ok &= check("  Deliverable types as skos:Concept (notation = CORDIS code)",
            f"""SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE {{ ?t a skos:Concept .
                 FILTER(STRSTARTS(STR(?t), "{NS}deliverabletype/")) }}""",
            "SELECT COUNT(DISTINCT deliverabletype) FROM deliverable")
ok &= check("  Data management plans (code DMP)",
            """SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE {
                 ?d a eurio:ProjectDeliverable ; eurio:hasResultType ?t .
                 ?t skos:notation "DMP"^^xsd:string }""",
            "SELECT COUNT(*) FROM deliverable WHERE deliverabletype='Data Management Plan'")
ok &= check("  Projects with at least one deliverable",
            """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                 ?p a eurio:Project ; eurio:hasResult ?d .
                 ?d a eurio:ProjectDeliverable }""",
            "SELECT COUNT(DISTINCT projectid) FROM deliverable")
ok &= check("eurio:Result (publications + deliverables, inferred)",
            f"""SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {{ ?r a eurio:Result .
                 FILTER(STRSTARTS(STR(?r), "{NS}")) }}""",
            "SELECT (SELECT COUNT(*) FROM project_publication)"
            " + (SELECT COUNT(*) FROM deliverable)")
ok &= check("skos:Concept (euroSciVoc + NUTS + deliverable types)",
            "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a skos:Concept }",
            "SELECT (SELECT COUNT(*) FROM euroscivoc_concept)"
            " + (SELECT COUNT(DISTINCT split_part(nutscode,';',1)) FROM organization"
            "    WHERE nutscode IS NOT NULL)"
            " + (SELECT COUNT(DISTINCT deliverabletype) FROM deliverable)")

# Untyped COUNT(*) for every predicate the deliverables share with other maps
# (set semantics: distinct (subject, object) pairs in SQL).
print("-" * 102)
ok &= check("untyped COUNT(*) eurio:isResultOf (publications + deliverables)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?r eurio:isResultOf ?p }",
            "SELECT (SELECT COUNT(*) FROM project_publication)"
            " + (SELECT COUNT(*) FROM deliverable)")
ok &= check("untyped COUNT(*) eurio:hasResult",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p eurio:hasResult ?r }",
            "SELECT (SELECT COUNT(*) FROM project_publication)"
            " + (SELECT COUNT(*) FROM deliverable)")
ok &= check("untyped COUNT(*) eurio:url (organisations + web links + deliverables)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eurio:url ?u }",
            """SELECT (SELECT COUNT(*) FROM (SELECT organisationid,
                         MAX(organizationurl) AS u FROM organization
                         GROUP BY organisationid) x WHERE u IS NOT NULL)
                    + (SELECT COUNT(DISTINCT (id, physurl)) FROM web_link
                         WHERE physurl IS NOT NULL)
                    + (SELECT COUNT(url) FROM deliverable)""")
ok &= check("untyped COUNT(*) eurio:rcn (projects + organisations + publications + deliverables)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eurio:rcn ?n }",
            """SELECT (SELECT COUNT(rcn) FROM project)
                    + (SELECT COUNT(*) FROM (SELECT organisationid, MAX(rcn) AS r
                         FROM organization GROUP BY organisationid) x
                         WHERE r IS NOT NULL)
                    + (SELECT COUNT(rcn) FROM project_publication)
                    + (SELECT COUNT(*) FROM deliverable)""")
ok &= check("untyped COUNT(*) skos:notation (euroSciVoc + deliverable types)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s skos:notation ?n }",
            "SELECT (SELECT COUNT(*) FROM euroscivoc_concept)"
            " + (SELECT COUNT(DISTINCT deliverabletype) FROM deliverable)")
ok &= check("untyped COUNT(*) skos:prefLabel (euroSciVoc + deliverable types)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s skos:prefLabel ?n }",
            "SELECT (SELECT COUNT(title) FROM euroscivoc_concept)"
            " + (SELECT COUNT(DISTINCT deliverabletype) FROM deliverable)")

# cext:activeParticipation is not mapped (source column `active` is empty).
ok &= check("no cext:activeParticipation triples (must be 0)",
            """SELECT (COUNT(*) AS ?c) WHERE {
                 ?r <http://data.europa.eu/s66/ontology-ext#activeParticipation> ?v }""",
            "SELECT COUNT(active) FROM organization")

print("=" * 102)
print("RESULT:", "ALL CHECKS PASSED" if ok
      else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
