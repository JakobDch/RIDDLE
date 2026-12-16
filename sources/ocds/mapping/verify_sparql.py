# -*- coding: utf-8 -*-
"""Verifies OCDS and the standards comparison with TED."""
import requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

OC = "http://127.0.0.1:18126/sparql"
TE = "http://127.0.0.1:18127/sparql"
PFX = """
PREFIX epo:   <http://data.europa.eu/a4g/ontology#>
PREFIX epox:  <http://data.europa.eu/a4g/ontology-ext#>
PREFIX ocdsx: <https://standard.open-contracting.org/ontology-ext#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX org:   <http://www.w3.org/ns/org#>
"""
def sp(ep, q, t=900):
    r = requests.post(ep, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=t)
    r.raise_for_status(); return r.json()["results"]["bindings"]

def sql(q):
    c = psycopg2.connect(host="127.0.0.1", port=55432, dbname="ocds",
                         user="riddle", password="riddle")
    cur = c.cursor(); cur.execute(q); v = cur.fetchall(); cur.close(); c.close(); return v

ok = True
def check(label, q, sqlq):
    global ok
    b = sp(OC, q); a = int(b[0]["c"]["value"]) if b else 0
    e = sql(sqlq)[0][0]
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:44s} SPARQL={a:>8,}  SQL={e:>8,}")

print("=" * 82)
print("OCDS STRUCTURE VERIFICATION")
print("=" * 82)
check("ContractingProcesses",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a ocdsx:ContractingProcess }",
      "SELECT COUNT(*) FROM ocds_release")
check("  also typed as epo:Procedure",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Procedure }",
      "SELECT COUNT(*) FROM ocds_release")
check("  typed as epo:Notice (expect 0)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Notice }",
      "SELECT 0")
check("Parties", "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a org:Organization }",
      "SELECT COUNT(*) FROM ocds_party")
# epo:Business is defined as a private law company: only parties with a role on the supplier side
check("  on the supplier side (epo:Business)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Business }",
      """SELECT COUNT(DISTINCT (ocid, party_id)) FROM ocds_party_role
           WHERE role IN ('supplier', 'tenderer', 'enquirer', 'candidate', 'subcontractor', 'payee',
                          'notifiedSupplier', 'submitter')""")
# Item->lot and award->lot links are mapped only to lots present in the tender,
# so every epo:Lot is a lot record (no lot IRI for the 202 dangling lot ids).
check("Lots (all, incl. range inference)",
      "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a epo:Lot }",
      "SELECT COUNT(*) FROM ocds_lot")
check("Items", "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a ocdsx:Item }",
      "SELECT COUNT(*) FROM ocds_item")
check("Awards", "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a epo:AwardDecision }",
      "SELECT COUNT(*) FROM ocds_award")
check("Parties with registry identifier",
      """SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
           ?p a org:Organization ; ocdsx:hasIdentifierId ?i }""",
      "SELECT COUNT(*) FROM ocds_party WHERE identifier_id IS NOT NULL")
check("Processes with value",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a ocdsx:ContractingProcess ; epo:hasEstimatedValue ?v }",
      "SELECT COUNT(*) FROM ocds_release WHERE tender_value_amount IS NOT NULL")

print()
print("=" * 82)
print("PARTY ROLES (OCDS models roles as a list, ePO as classes)")
print("=" * 82)
for r in sp(OC, """SELECT ?role (COUNT(DISTINCT ?p) AS ?n) WHERE {
      ?p ocdsx:hasPartyRole ?role } GROUP BY ?role ORDER BY DESC(?n)"""):
    print(f"   {r['role']['value']:22s} {int(r['n']['value']):>6,}")

print()
print("=" * 82)
print("ALIGNMENT CASE 2: same domain, two standards")
print("=" * 82)
oc_n = sp(OC, "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a epo:Procedure }")[0]["c"]["value"]
te_n = sp(TE, "SELECT (COUNT(DISTINCT ?n) AS ?c) WHERE { ?n a epo:Procedure }")[0]["c"]["value"]
print(f"   epo:Procedure OCDS: {int(oc_n):>7,}   TED: {int(te_n):>7,}")
oc_l = sp(OC, "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a epo:Lot }")[0]["c"]["value"]
te_l = sp(TE, "SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a epo:Lot }")[0]["c"]["value"]
print(f"   epo:Lot       OCDS: {int(oc_l):>7,}   TED: {int(te_l):>7,}")
oc_b = sp(OC, "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a epo:Business }")[0]["c"]["value"]
te_b = sp(TE, "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a epo:Business }")[0]["c"]["value"]
print(f"   epo:Business  OCDS: {int(oc_b):>7,}   TED: {int(te_b):>7,}")
print("\n   -> The same SPARQL query runs against both endpoints, because both")
print("      use ePO. The ANSWERS, however, are not comparable:")

print("\n   Classification schemes:")
for r in sp(OC, """SELECT ?s (COUNT(?i) AS ?n) WHERE {
      ?i ocdsx:hasClassificationScheme ?s } GROUP BY ?s ORDER BY DESC(?n) LIMIT 4"""):
    print(f"      OCDS: {r['s']['value']:28s} {int(r['n']['value']):>7,} Items")
for r in sp(TE, """SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {
      ?p a epo:Purpose ; epo:hasMainClassification ?c }"""):
    print(f"      TED : {'CPV (data.europa.eu)':28s} {int(r['n']['value']):>7,} Purposes")
print("\n   -> NO shared classification scheme. A comparison 'which")
print("      procurement category' has to go via description texts.")

print("\n   Identifier schemes:")
for r in sp(OC, """SELECT ?s (COUNT(DISTINCT ?p) AS ?n) WHERE {
      ?p ocdsx:hasIdentifierScheme ?s } GROUP BY ?s ORDER BY DESC(?n)"""):
    print(f"      OCDS: {r['s']['value']:28s} {int(r['n']['value']):>7,}")
print(f"      TED : {'national registry no. w/o scheme':28s}")

print()
print("=" * 82)
print("Buyers, tenders, lots, awards, contracts")
print("=" * 82)
check("Process -> buyer",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasBuyer ?b . ?b a org:Organization }",
      "SELECT COUNT(buyer_party_id) FROM ocds_release")
check("Process -> procuring entity",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasProcuringEntity ?b . ?b a org:Organization }",
      "SELECT COUNT(procuring_entity_id) FROM ocds_release")
check("Procuring entity differs from buyer",
      """SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasProcuringEntity ?e ; ocdsx:hasBuyer ?b
           FILTER (?e != ?b) }""",
      "SELECT COUNT(*) FROM ocds_release WHERE procuring_entity_id <> buyer_party_id")
check("Sum of number of tenderers",
      "SELECT (SUM(?n) AS ?c) WHERE { ?p ocdsx:hasNumberOfTenderers ?n }",
      "SELECT SUM(number_of_tenderers) FROM ocds_release")
check("Processes with enquiries",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasEnquiries true }",
      "SELECT COUNT(*) FROM ocds_release WHERE has_enquiries")
check("Processes with tender period end",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasTenderPeriodEnd ?d }",
      "SELECT COUNT(tender_period_end) FROM ocds_release")
check("Processes with national procedure type",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasProcurementMethodDetails ?d }",
      "SELECT COUNT(procurement_method_details) FROM ocds_release")
check("Budget total PYG (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?p ocdsx:hasBudgetValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(budget_amount)::numeric) FROM ocds_release WHERE budget_currency = 'PYG'")
check("Process -> lot",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p a ocdsx:ContractingProcess ; epo:hasProcurementScopeDividedIntoLot ?l }",
      "SELECT COUNT(*) FROM ocds_lot")
check("Lots with estimated value",
      "SELECT (COUNT(*) AS ?c) WHERE { ?l a epo:Lot ; epo:hasEstimatedValue/ocdsx:hasAmountValue ?v }",
      "SELECT COUNT(value_amount) FROM ocds_lot")
check("Lot value total PYG (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?l a epo:Lot ; epo:hasEstimatedValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(value_amount)::numeric) FROM ocds_lot WHERE value_currency = 'PYG'")
check("Parties with region",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasRegion ?r }",
      "SELECT COUNT(region) FROM ocds_party")
check("Items with unit price",
      "SELECT (COUNT(*) AS ?c) WHERE { ?i ocdsx:hasUnitPrice/ocdsx:hasAmountValue ?v }",
      "SELECT COUNT(unit_value_amount) FROM ocds_item")
check("UNSPSC classifications",
      """SELECT (COUNT(*) AS ?c) WHERE { ?i ocdsx:hasAdditionalClassification ?k .
           ?k ocdsx:hasSchemeCode "UNSPSC" }""",
      "SELECT COUNT(*) FROM ocds_item_classification WHERE scheme = 'UNSPSC'")
check("Process -> award",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p a ocdsx:ContractingProcess ; ocdsx:hasAward ?a }",
      "SELECT COUNT(*) FROM ocds_award")
check("Award value total PYG (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?a epo:hasAwardedValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(value_amount)::numeric) FROM ocds_award WHERE value_currency = 'PYG'")
check("Award -> lot (lots present in the tender)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?a ocdsx:awardsLot ?l }",
      """SELECT COUNT(*) FROM ocds_award_lot al JOIN ocds_lot l
           ON l.ocid = al.ocid AND l.lot_id = al.lot_id""")
check("Contracts (with award or value)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract }",
      "SELECT COUNT(*) FROM ocds_contract WHERE (award_id IS NOT NULL OR value_amount IS NOT NULL)")
check("Contracts with status",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; ocdsx:hasContractStatus ?s }",
      "SELECT COUNT(status) FROM ocds_contract")
check("Contracts signed",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k epo:hasContractConclusionDate ?d }",
      "SELECT COUNT(date_signed) FROM ocds_contract")
check("Contract -> award",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k ocdsx:implementsAward ?a }",
      "SELECT COUNT(award_id) FROM ocds_contract")
check("Contract value total PYG (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?k epo:hasContractValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(value_amount)::numeric) FROM ocds_contract WHERE value_currency = 'PYG'")
check("Process -> contract",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p a ocdsx:ContractingProcess ; ocdsx:hasContract ?k }",
      "SELECT COUNT(*) FROM ocds_contract WHERE (award_id IS NOT NULL OR value_amount IS NOT NULL)")

print()
print("=" * 82)
print("Transactions, bids, budget entries")
print("=" * 82)
check("Budget entries (process -> entry)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasBudgetEntry ?e }",
      "SELECT COUNT(*) FROM ocds_contract WHERE award_id IS NULL AND value_amount IS NULL")
check("Budget entries typed epo:Contract (expect 0)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p ocdsx:hasBudgetEntry ?e . ?e a epo:Contract }",
      "SELECT 0")
check("Transactions",
      "SELECT (COUNT(DISTINCT ?t) AS ?c) WHERE { ?t a ocdsx:Transaction }",
      "SELECT COUNT(*) FROM ocds_transaction")
check("Typed contract -> transaction",
      "SELECT (COUNT(*) AS ?c) WHERE { ?k a epo:Contract ; ocdsx:hasTransaction ?t . ?t a ocdsx:Transaction }",
      "SELECT COUNT(*) FROM ocds_transaction")
check("Contracts with payments",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a epo:Contract ; ocdsx:hasTransaction ?t }",
      "SELECT COUNT(DISTINCT (ocid, contract_id)) FROM ocds_transaction")
check("Payments PYG total, typed (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?k a epo:Contract ; ocdsx:hasTransaction ?t .
           ?t a ocdsx:Transaction ; ocdsx:hasTransactionValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(value_amount)::numeric) FROM ocds_transaction WHERE value_currency = 'PYG'")
check("Payments PYG total, untyped (rounded)",
      """SELECT (ROUND(SUM(?v)) AS ?c) WHERE { ?t ocdsx:hasTransactionValue ?m .
           ?m ocdsx:hasAmountValue ?v ; ocdsx:hasCurrencyCode "PYG" }""",
      "SELECT ROUND(SUM(value_amount)::numeric) FROM ocds_transaction WHERE value_currency = 'PYG'")
check("Payer is a party of the process",
      "SELECT (COUNT(*) AS ?c) WHERE { ?t ocdsx:hasPayer ?b . ?b a org:Organization }",
      """SELECT COUNT(*) FROM ocds_transaction t JOIN ocds_party p
           ON p.ocid = t.ocid AND p.party_id = t.payer_party_id""")
check("Bids",
      "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a epo:Tender }",
      "SELECT COUNT(*) FROM ocds_bid")
check("Processes with bids",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a ocdsx:ContractingProcess ; ocdsx:hasBid ?b }",
      "SELECT COUNT(DISTINCT ocid) FROM ocds_bid")
check("Bid -> tenderer (party of the process)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?b a epo:Tender ; ocdsx:hasTenderer ?t . ?t a epo:Business }",
      """SELECT COUNT(*) FROM ocds_bid_tenderer t JOIN ocds_party p
           ON p.ocid = t.ocid AND p.party_id = t.tenderer_party_id""")
check("Bid -> lot (lot of the process)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?p epo:hasProcurementScopeDividedIntoLot ?l . ?p ocdsx:hasBid ?b . ?b epo:concernsLot ?l }",
      """SELECT COUNT(*) FROM ocds_bid_lot b JOIN ocds_lot l
           ON l.ocid = b.ocid AND l.lot_id = b.lot_id""")

print()
print("=" * 82)
print("TYPED vs UNTYPED value checks (Ontop aggregation bug)")
print("=" * 82)
for label, typed, untyped, sqlq in [
    ("Award values",
     "?a a epo:AwardDecision ; epo:hasAwardedValue ?m . ?m ocdsx:hasAmountValue ?v",
     "?a epo:hasAwardedValue ?m . ?m ocdsx:hasAmountValue ?v",
     "SELECT COUNT(value_amount), ROUND(SUM(value_amount)::numeric) FROM ocds_award"),
    ("Lot values",
     "?l a epo:Lot ; epo:hasEstimatedValue ?m . ?m ocdsx:hasAmountValue ?v",
     "?p epo:hasProcurementScopeDividedIntoLot ?l . ?l epo:hasEstimatedValue ?m . ?m ocdsx:hasAmountValue ?v",
     "SELECT COUNT(value_amount), ROUND(SUM(value_amount)::numeric) FROM ocds_lot"),
    ("Contract values",
     "?k a epo:Contract ; epo:hasContractValue ?m . ?m ocdsx:hasAmountValue ?v",
     "?k epo:hasContractValue ?m . ?m ocdsx:hasAmountValue ?v",
     "SELECT COUNT(value_amount), ROUND(SUM(value_amount)::numeric) FROM ocds_contract"),
    ("Transaction values",
     "?t a ocdsx:Transaction ; ocdsx:hasTransactionValue ?m . ?m a epo:MonetaryValue ; ocdsx:hasAmountValue ?v",
     "?t ocdsx:hasTransactionValue ?m . ?m ocdsx:hasAmountValue ?v",
     "SELECT COUNT(value_amount), ROUND(SUM(value_amount)::numeric) FROM ocds_transaction"),
    ("Bid values",
     "?b a epo:Tender ; epo:hasFinancialOfferValue ?m . ?m ocdsx:hasAmountValue ?v",
     "?b epo:hasFinancialOfferValue ?m . ?m ocdsx:hasAmountValue ?v",
     "SELECT COUNT(value_amount), ROUND(SUM(value_amount)::numeric) FROM ocds_bid"),
]:
    e = sql(sqlq)[0]
    for kind, pat in (("typed", typed), ("untyped", untyped)):
        r = sp(OC, f"SELECT (COUNT(?v) AS ?n) (ROUND(SUM(?v)) AS ?s) WHERE {{ {pat} }}")[0]
        n, sm = int(r["n"]["value"]), int(float(r["s"]["value"]))
        good = (n, sm) == (int(e[0]), int(e[1])); ok &= good
        print(f"[{'OK ' if good else 'MISMATCH'}] {label + ' ' + kind:30s} SPARQL={n:>7,} / {sm:>22,}  SQL={int(e[0]):>7,} / {int(e[1]):>22,}")

print()
print("=" * 82)
print("ALL CLASSES AND PREDICATES OF THE MAPPING (SQL rows vs untyped SPARQL)")
print("=" * 82)
import os, re, collections, rdflib
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
_g = rdflib.Graph().parse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocds.r2rml.ttl"))
_pred, _cls = collections.defaultdict(list), collections.defaultdict(list)


def _cols(tmpl):
    return re.findall(r"\{([^}]+)\}", tmpl)


for _tm in set(_g.subjects(RR.logicalTable, None)):
    _lt = _g.value(_tm, RR.logicalTable)
    _src = str(_g.value(_lt, RR.sqlQuery) or ("SELECT * FROM " + str(_g.value(_lt, RR.tableName))))
    _sm = _g.value(_tm, RR.subjectMap)
    _scols = _cols(str(_g.value(_sm, RR.template)))
    for _c in _g.objects(_sm, RR["class"]):
        _cls[str(_c)].append((_src, _scols))
    for _pom in _g.objects(_tm, RR.predicateObjectMap):
        _om = _g.value(_pom, RR.objectMap)
        _oc = [str(_g.value(_om, RR.column))] if _g.value(_om, RR.column) is not None \
            else _cols(str(_g.value(_om, RR.template)))
        _pred[str(_g.value(_pom, RR.predicate))].append((_src, _scols + _oc))


def _sqlcount(parts):
    n = 0
    for src, cols in parts:
        where = " AND ".join(f'x."{c}" IS NOT NULL' for c in dict.fromkeys(cols))
        n += sql(f"SELECT COUNT(*) FROM ({src}) x WHERE {where}")[0][0]
    return n


for _c in sorted(_cls):
    e = _sqlcount(_cls[_c])
    a = int(sp(OC, f"SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{ ?s a <{_c}> }}")[0]["c"]["value"])
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] class {_c.split('#')[-1]:38s} SPARQL={a:>8,}  SQL={e:>8,}  maps={len(_cls[_c])}")
for _p in sorted(_pred):
    e = _sqlcount(_pred[_p])
    a = int(sp(OC, f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{_p}> ?o }}")[0]["c"]["value"])
    good = a == e; ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {_p.split('#')[-1]:44s} SPARQL={a:>8,}  SQL={e:>8,}  maps={len(_pred[_p])}")

print()
print("=" * 82)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 82)
