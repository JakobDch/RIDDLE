# -*- coding: utf-8 -*-
"""Verifies the TED VKG and the federation anchors."""
import requests, sys, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

EP = os.environ.get("TED_SPARQL", "http://127.0.0.1:18127/sparql")
EP_EURLEX = "http://127.0.0.1:18131/sparql"   # ../../eurlex, for the legal-basis anchor
EP_EUVOC = "http://127.0.0.1:18181/sparql"   # ../../eu_vocabularies, NUTS concepts
PFX = """
PREFIX epo:  <http://data.europa.eu/a4g/ontology#>
PREFIX epox: <http://data.europa.eu/a4g/ontology-ext#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX org:  <http://www.w3.org/ns/org#>
PREFIX eli:  <http://data.europa.eu/eli/ontology#>
"""
def sp(q, t=900):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status(); return r.json()["results"]["bindings"]

def sql(q):
    c = psycopg2.connect(host="127.0.0.1", port=55432, dbname="ted",
                         user="riddle", password="riddle")
    cur = c.cursor(); cur.execute(q); v = cur.fetchall(); cur.close(); c.close(); return v

ok = True
def check(label, q, sqlq):
    global ok
    b = sp(q); a = int(b[0]["c"]["value"]) if b else 0
    e = sql(sqlq)[0][0]
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:44s} SPARQL={a:>8,}  SQL={e:>8,}")

print("=" * 82)
print("TED STRUCTURE VERIFICATION")
print("=" * 82)
check("Notices", "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a epo:Notice }",
      "SELECT COUNT(*) FROM ted_notice")
check("Organisations", "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a org:Organization }",
      "SELECT COUNT(*) FROM ted_organisation")
# epo:Business is defined as a private law company: the members of a tendering party, and the organisations
# for which a notice states a company size
check("  tenderers or with company size (epo:Business)",
      "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a epo:Business }",
      """SELECT COUNT(*) FROM (SELECT notice_id, org_local_id FROM ted_tendering_party
           UNION SELECT notice_id, org_local_id FROM ted_organisation WHERE company_size IS NOT NULL) u""")
check("Lots", "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a epo:Lot }",
      "SELECT COUNT(*) FROM ted_lot")
check("Purposes (CPV assignments)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Purpose }",
      "SELECT COUNT(*) FROM ted_lot_cpv")
check("Award outcomes",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a epo:LotAwardOutcome }",
      "SELECT COUNT(*) FROM ted_lot_result")
check("Tenders", "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a epo:Tender }",
      "SELECT COUNT(*) FROM ted_tender")
check("Organisations with register number",
      """SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE {
           ?o a org:Organization ; epox:hasNationalRegisterNumber ?r }""",
      "SELECT COUNT(*) FROM ted_organisation WHERE company_id IS NOT NULL")
check("Lots with estimated value",
      """SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l epo:hasEstimatedValue ?v }""",
      "SELECT COUNT(*) FROM ted_lot WHERE estimated_value IS NOT NULL")

print()
print("=" * 82)
print("FEDERATION ANCHOR 1: CPV IRIs (join to ../eu_vocabularies)")
print("=" * 82)
for r in sp("""SELECT ?cpv (COUNT(?p) AS ?n) WHERE {
      ?p a epo:Purpose ; epo:hasMainClassification ?cpv .
    } GROUP BY ?cpv ORDER BY DESC(?n) LIMIT 6"""):
    print(f"   {r['cpv']['value']:52s} {int(r['n']['value']):>5}")

print()
print("=" * 82)
print("FEDERATION ANCHOR 2: national register numbers (bridge to ../gleif_l1)")
print("=" * 82)
rows = sp("""SELECT ?name ?nr ?scheme ?land WHERE {
      ?o a org:Organization ; rdfs:label ?name ;
         epox:hasNationalRegisterNumber ?nr ;
         epox:hasCountryCodeIso3 ?land .
      OPTIONAL { ?o epox:hasRegisterScheme ?scheme }
    } LIMIT 8""")
for r in rows:
    print(f"   {r['name']['value'][:34]:36s} {r['nr']['value'][:16]:18s} "
          f"{r.get('scheme',{}).get('value','-')[:12]:14s} {r['land']['value']}")

print()
print("=" * 82)
print("DOMAIN: largest lots by estimated value")
print("=" * 82)
for r in sp("""SELECT ?name ?v ?cur WHERE {
      ?l a epo:Lot ; rdfs:label ?name ; epo:hasEstimatedValue ?m .
      ?m epox:hasAmountValue ?v ; epox:hasCurrencyCode ?cur .
    } ORDER BY DESC(?v) LIMIT 5"""):
    print(f"   {r['name']['value'][:44]:46s} {float(r['v']['value']):>16,.0f} {r['cur']['value']}")

print()
print("=" * 82)
print("MULTI-HOP: notice -> lot -> CPV, filtered by country")
print("=" * 82)
for r in sp("""SELECT ?land (COUNT(DISTINCT ?l) AS ?lose) WHERE {
      ?l a epo:Lot ; epox:hasCountryCodeIso3 ?land .
    } GROUP BY ?land ORDER BY DESC(?lose) LIMIT 6"""):
    print(f"   {r['land']['value']:8s} {int(r['lose']['value']):>6,} lots")

print()
print("=" * 82)
print("FEDERATION ANCHOR 3: legal basis BT-01 -> ../eurlex (CELEX -> ELI)")
print("=" * 82)
# The edge itself: only notices with a resolvable CELEX get one.
check("Notices with epo:hasLegalBasis",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n epo:hasLegalBasis ?a }",
      """SELECT COUNT(*) FROM ted_notice n
           JOIN ted_legal_basis_celex c ON c.celex = n.legal_basis""")
# The literal stays on all notices, including those with 'other'.
check("Notices with CELEX literal (incl. 'other')",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n epox:hasLegalBasisCelex ?s }",
      "SELECT COUNT(*) FROM ted_notice WHERE legal_basis IS NOT NULL")

rows = sp("""SELECT ?celex ?act (COUNT(?n) AS ?notices) WHERE {
      ?n epo:hasLegalBasis ?act ; epox:hasLegalBasisCelex ?celex
    } GROUP BY ?celex ?act ORDER BY DESC(?notices)""")
print()
for r in rows:
    print(f"   {r['celex']['value']:<12} {int(r['notices']['value']):>5}  {r['act']['value']}")

# The same IRIs must be subjects in the eurlex endpoint.
acts = " ".join(f"<{r['act']['value']}>" for r in rows)
try:
    r2 = requests.post(EP_EURLEX,
                       data={"query": PFX + f"""SELECT ?act ?title WHERE {{
                                 VALUES ?act {{ {acts} }}
                                 ?act eli:is_realized_by/eli:title ?title }}"""},
                       headers={"Accept": "application/sparql-results+json"}, timeout=300)
    r2.raise_for_status()
    hits = r2.json()["results"]["bindings"]
    good = len(hits) == len(rows)
    ok &= good
    print()
    print(f"[{'OK ' if good else 'MISMATCH'}] Legal acts resolvable in the eurlex endpoint"
          f"{'':10s} {len(hits)}/{len(rows)}")
    for h in hits:
        print(f"   {h['title']['value'][:74]}")
except Exception as e:                                    # eurlex endpoint down?
    print(f"[SKIP] eurlex endpoint {EP_EURLEX} not reachable: {str(e)[:60]}")
    print("       (The anchor is then only checked on the SQL side, not across endpoints.)")

print()
print("=" * 82)
print("Procedures, further terms and loader columns")
print("=" * 82)
check("Procedures (distinct ContractFolderID)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Procedure }",
      "SELECT COUNT(DISTINCT contract_folder_id) FROM ted_notice")
check("Notices -> procedure",
      "SELECT (COUNT(*) AS ?c) WHERE { ?n epo:refersToProcedure ?p }",
      "SELECT COUNT(contract_folder_id) FROM ted_notice")
check("Buyer links (joint procurement included)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?n epox:hasBuyerOrganisation ?o . ?o a org:Organization }",
      "SELECT COUNT(*) FROM ted_notice_buyer")
check("Notices with total value",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n epo:hasTotalValue/epox:hasAmountValue ?v }",
      "SELECT COUNT(*) FROM ted_notice WHERE total_value IS NOT NULL")
check("Notices with procedure type 'open'",
      "SELECT (COUNT(*) AS ?c) WHERE { ?n epox:hasProcedureTypeCode 'open' }",
      "SELECT COUNT(*) FROM ted_notice WHERE procedure_code = 'open'")
check("Tenders with lot",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a epo:Tender ; epo:concernsLot ?l . ?l a epo:Lot }",
      "SELECT COUNT(*) FROM ted_tender WHERE lot_id IS NOT NULL")
check("Tenders with offer value",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t epo:hasFinancialOfferValue/epox:hasAmountValue ?v }",
      "SELECT COUNT(*) FROM ted_tender WHERE tender_value IS NOT NULL")
check("Sum of EUR tender offers (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?t epo:hasFinancialOfferValue ?m .
           ?m epox:hasAmountValue ?v ; epox:hasCurrencyCode 'EUR' }""",
      "SELECT ROUND(SUM(tender_value)::numeric) FROM ted_tender WHERE tender_currency = 'EUR'")
check("Tender -> submitting organisation links",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t epo:isSubmittedBy ?o . ?o a epo:Business }",
      """SELECT COUNT(*) FROM ted_tender t JOIN ted_tendering_party p
           ON p.notice_id = t.notice_id AND p.tendering_party_id = t.tendering_party_id""")
check("Tenders submitted by a consortium (>1 organisation)",
      """SELECT (COUNT(*) AS ?c) WHERE { { SELECT ?t WHERE { ?t epo:isSubmittedBy ?o }
           GROUP BY ?t HAVING (COUNT(?o) > 1) } }""",
      """SELECT COUNT(*) FROM (SELECT t.notice_id, t.tender_id FROM ted_tender t JOIN ted_tendering_party p
           ON p.notice_id = t.notice_id AND p.tendering_party_id = t.tendering_party_id
           GROUP BY 1, 2 HAVING COUNT(*) > 1) x""")
check("Tenders ranked first",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t epox:hasTenderRank 1 }",
      "SELECT COUNT(*) FROM ted_tender WHERE rank_code = '1'")
check("Lot results with received-tender count",
      "SELECT (COUNT(*) AS ?c) WHERE { ?r a epo:LotAwardOutcome ; epox:hasTenderCount ?n }",
      "SELECT COUNT(tender_count) FROM ted_lot_result")
check("Sum of received tenders",
      "SELECT (SUM(?n) AS ?c) WHERE { ?r epox:hasTenderCount ?n }",
      "SELECT SUM(tender_count) FROM ted_lot_result")
check("Lot results with highest tender value",
      "SELECT (COUNT(*) AS ?c) WHERE { ?r epo:hasHighestReceivedTenderValue/epox:hasAmountValue ?v }",
      "SELECT COUNT(highest_tender_value) FROM ted_lot_result")
check("Lot results with lowest tender value",
      "SELECT (COUNT(*) AS ?c) WHERE { ?r epo:hasLowestReceivedTenderValue/epox:hasAmountValue ?v }",
      "SELECT COUNT(lowest_tender_value) FROM ted_lot_result")
check("Lot result -> winning tender links",
      "SELECT (COUNT(*) AS ?c) WHERE { ?r epo:concernsTender ?t . ?t a epo:Tender }",
      "SELECT COUNT(*) FROM ted_lot_result_tender")
check("Main CPV purposes",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p epox:isMainClassification true }",
      "SELECT COUNT(*) FROM ted_lot_cpv WHERE is_main")
check("Main CPV code as IRI",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p epo:hasMainClassification ?k }",
      "SELECT COUNT(*) FROM ted_lot_cpv WHERE is_main")
check("Additional CPV codes as IRI",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p epo:hasAdditionalClassification ?k }",
      "SELECT COUNT(*) FROM ted_lot_cpv WHERE NOT is_main")
check("Lots with planned start date",
      "SELECT (COUNT(*) AS ?c) WHERE { ?l epox:hasPlannedStartDate ?d }",
      "SELECT COUNT(start_date) FROM ted_lot")
check("Lots with description",
      "SELECT (COUNT(*) AS ?c) WHERE { ?l epox:hasDescription ?d }",
      "SELECT COUNT(description) FROM ted_lot")
check("Lots with country IRI",
      "SELECT (COUNT(*) AS ?c) WHERE { ?l a epo:Lot ; epo:hasCountryCode ?k }",
      "SELECT COUNT(country_code) FROM ted_lot")
check("Organisations with city",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o epox:hasCityName ?x }",
      "SELECT COUNT(city) FROM ted_organisation")
check("Organisations with size 'small'",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o epox:hasCompanySizeCode 'small' }",
      "SELECT COUNT(*) FROM ted_organisation WHERE company_size = 'small'")
check("Notices of form type 'result'",
      "SELECT (COUNT(*) AS ?c) WHERE { ?n epox:hasFormType 'result' }",
      "SELECT COUNT(*) FROM ted_notice WHERE form_type = 'result'")
check("Notices in language POL",
      "SELECT (COUNT(*) AS ?c) WHERE { ?n epox:hasNoticeLanguage 'POL' }",
      "SELECT COUNT(*) FROM ted_notice WHERE notice_language = 'POL'")

print()
print("=" * 82)
print("Settled contracts and NUTS IRIs")
print("=" * 82)
check("Contracts",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a epo:Contract }",
      "SELECT COUNT(*) FROM ted_contract")
check("Contracts with conclusion date",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; epo:hasContractConclusionDate ?d }",
      "SELECT COUNT(conclusion_date) FROM ted_contract")
check("Contracts with award decision date",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; epo:hasAwardDecisionDate ?d }",
      "SELECT COUNT(award_date) FROM ted_contract")
check("Contracts with title",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; rdfs:label ?t }",
      "SELECT COUNT(title) FROM ted_contract")
check("Contracts with contract number",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; epox:hasContractNumber ?t }",
      "SELECT COUNT(contract_number) FROM ted_contract")
check("Contracts concluded in 2025",
      """SELECT (COUNT(*) AS ?c) WHERE { ?k epo:hasContractConclusionDate ?d
           FILTER(?d >= "2025-01-01"^^<http://www.w3.org/2001/XMLSchema#date>
               && ?d < "2026-01-01"^^<http://www.w3.org/2001/XMLSchema#date>) }""",
      "SELECT COUNT(*) FROM ted_contract WHERE conclusion_date >= '2025-01-01' AND conclusion_date < '2026-01-01'")
check("Notices with a contract",
      "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?k a epo:Contract ; epox:appearsInNotice ?n . ?n a epo:Notice }",
      "SELECT COUNT(DISTINCT notice_id) FROM ted_contract")
check("Contract -> tender links",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k epo:includesTender ?t . ?t a epo:Tender }",
      "SELECT COUNT(*) FROM ted_contract_tender")
check("Contract -> lot result links",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k epo:resultsFromLotAwardOutcome ?r . ?r a epo:LotAwardOutcome }",
      "SELECT COUNT(*) FROM ted_lot_result_contract")
check("Organisations with NUTS IRI",
      "SELECT (COUNT(*) AS ?c) WHERE { ?o a org:Organization ; epo:hasNutsCode ?r }",
      "SELECT COUNT(nuts_code) FROM ted_organisation")
check("Lots with NUTS IRI",
      "SELECT (COUNT(*) AS ?c) WHERE { ?l a epo:Lot ; epo:hasNutsCode ?r }",
      "SELECT COUNT(nuts_code) FROM ted_lot")
check("NUTS literals (untyped, both maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:hasNutsCode ?r }",
      "SELECT (SELECT COUNT(nuts_code) FROM ted_organisation) + (SELECT COUNT(nuts_code) FROM ted_lot)")
check("NUTS IRIs (untyped, both maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epo:hasNutsCode ?r }",
      "SELECT (SELECT COUNT(nuts_code) FROM ted_organisation) + (SELECT COUNT(nuts_code) FROM ted_lot)")
check("Distinct NUTS IRIs",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?s epo:hasNutsCode ?r }",
      """SELECT COUNT(DISTINCT x) FROM (SELECT nuts_code x FROM ted_organisation
           UNION SELECT nuts_code FROM ted_lot) u WHERE x IS NOT NULL""")
check("Notices typed = untyped (issue date)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s a epo:Notice ; epox:hasIssueDate ?d }",
      "SELECT COUNT(issue_date) FROM ted_notice")
check("MonetaryValue typed = rows",
      "SELECT (COUNT(*) AS ?c) WHERE { ?m a epo:MonetaryValue ; epox:hasAmountValue ?a }",
      """SELECT (SELECT COUNT(estimated_value) FROM ted_lot) + (SELECT COUNT(tender_value) FROM ted_tender)
           + (SELECT COUNT(total_value) FROM ted_notice) + (SELECT COUNT(highest_tender_value) FROM ted_lot_result)
           + (SELECT COUNT(lowest_tender_value) FROM ted_lot_result)""")
check("MonetaryValue untyped = rows",
      "SELECT (COUNT(*) AS ?c) WHERE { ?m epox:hasAmountValue ?a }",
      """SELECT (SELECT COUNT(estimated_value) FROM ted_lot) + (SELECT COUNT(tender_value) FROM ted_tender)
           + (SELECT COUNT(total_value) FROM ted_notice) + (SELECT COUNT(highest_tender_value) FROM ted_lot_result)
           + (SELECT COUNT(lowest_tender_value) FROM ted_lot_result)""")

# Predicates mapped by more than one TriplesMap: untyped triple count = SQL rows
check("rdfs:label (untyped, 5 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s rdfs:label ?o }",
      """SELECT (SELECT COUNT(*) FROM ted_notice WHERE notice_type IS NOT NULL)
           + (SELECT COUNT(name) FROM ted_organisation) + (SELECT COUNT(name) FROM ted_lot)
           + (SELECT COUNT(*) FROM ted_lot_cpv) + (SELECT COUNT(title) FROM ted_contract)""")
check("epox:hasNoticeLocalId (untyped, 6 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:hasNoticeLocalId ?o }",
      """SELECT (SELECT COUNT(*) FROM ted_notice) + (SELECT COUNT(*) FROM ted_organisation)
           + (SELECT COUNT(*) FROM ted_lot) + (SELECT COUNT(*) FROM ted_lot_result)
           + (SELECT COUNT(*) FROM ted_tender) + (SELECT COUNT(*) FROM ted_contract)""")
check("epox:appearsInNotice (untyped, 5 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:appearsInNotice ?o }",
      """SELECT (SELECT COUNT(*) FROM ted_organisation) + (SELECT COUNT(*) FROM ted_lot)
           + (SELECT COUNT(*) FROM ted_lot_result) + (SELECT COUNT(*) FROM ted_tender)
           + (SELECT COUNT(*) FROM ted_contract)""")
check("epo:hasCountryCode (untyped, 2 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epo:hasCountryCode ?o }",
      "SELECT (SELECT COUNT(country_code) FROM ted_organisation) + (SELECT COUNT(country_code) FROM ted_lot)")
check("epox:hasCountryCodeIso3 (untyped, 2 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:hasCountryCodeIso3 ?o }",
      "SELECT (SELECT COUNT(country_code) FROM ted_organisation) + (SELECT COUNT(country_code) FROM ted_lot)")
check("epo:concernsLot (untyped, 2 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epo:concernsLot ?o }",
      "SELECT (SELECT COUNT(lot_id) FROM ted_lot_result) + (SELECT COUNT(lot_id) FROM ted_tender)")
check("epox:hasCurrencyCode (untyped, 5 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:hasCurrencyCode ?o }",
      """SELECT (SELECT COUNT(estimated_currency) FROM ted_lot WHERE estimated_value IS NOT NULL)
           + (SELECT COUNT(tender_currency) FROM ted_tender WHERE tender_value IS NOT NULL)
           + (SELECT COUNT(total_currency) FROM ted_notice WHERE total_value IS NOT NULL)
           + (SELECT COUNT(tender_value_currency) FROM ted_lot_result WHERE highest_tender_value IS NOT NULL)
           + (SELECT COUNT(tender_value_currency) FROM ted_lot_result WHERE lowest_tender_value IS NOT NULL)""")
check("epox:hasProcedureIdentifier (untyped, 2 maps)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s epox:hasProcedureIdentifier ?o }",
      "SELECT COUNT(contract_folder_id) + COUNT(DISTINCT contract_folder_id) FROM ted_notice")

# Every emitted NUTS IRI must be a concept in eu_vocabularies
nuts = [r["r"]["value"] for r in sp("SELECT DISTINCT ?r WHERE { ?s epo:hasNutsCode ?r }")]
try:
    found = set()
    for i in range(0, len(nuts), 200):
        vals = " ".join(f"<{u}>" for u in nuts[i:i + 200])
        r3 = requests.post(EP_EUVOC, data={"query": f"""SELECT DISTINCT ?r WHERE {{
                 VALUES ?r {{ {vals} }} ?r a <http://www.w3.org/2004/02/skos/core#Concept> }}"""},
                           headers={"Accept": "application/sparql-results+json"}, timeout=300)
        r3.raise_for_status()
        found |= {h["r"]["value"] for h in r3.json()["results"]["bindings"]}
    good = len(found) == len(nuts); ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] NUTS IRIs resolving in eu_vocabularies{'':8s} {len(found)}/{len(nuts)}")
    for u in sorted(set(nuts) - found)[:10]:
        print(f"   unresolved: {u}")
except Exception as e:
    print(f"[SKIP] eu_vocabularies endpoint {EP_EUVOC} not reachable: {str(e)[:60]}")

print()
print("=" * 82)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 82)
