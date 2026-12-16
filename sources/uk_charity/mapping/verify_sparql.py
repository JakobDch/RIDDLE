# -*- coding: utf-8 -*-
"""Verifies the UK Charity VKG via SPARQL against the SQL ground truth.

Expects the SPARQL endpoint on 127.0.0.1:18143 and PostgreSQL on
127.0.0.1:55432.
"""
import json
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# UKC_SPARQL overrides the endpoint (e.g. a local test container).
EP = os.environ.get("UKC_SPARQL", "http://127.0.0.1:18143/sparql")
PG = dict(host="127.0.0.1", port=55432, dbname="uk_charity",
          user="riddle", password="riddle")

# Pre-extracted from the GLEIF golden copy of 2026-08-07 (3,397,167 LEIs).
# The file sits next to this script and makes the check of the GLEIF link
# reproducible without a 500 MB download.
GLEIF_RA589 = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "gleif_ra589_ids.json")

PFX = """
PREFIX ccew: <https://register-of-charities.charitycommission.gov.uk/ontology#>
PREFIX org:  <http://www.w3.org/ns/org#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX gleif-L1:   <https://www.gleif.org/ontology/L1/>
PREFIX gleif-base: <https://www.gleif.org/ontology/Base/>
PREFIX fibo-fnd-acc-cur:  <https://spec.edmcouncil.org/fibo/ontology/FND/Accounting/CurrencyAmount/>
PREFIX fibo-fnd-acc-4217: <https://spec.edmcouncil.org/fibo/ontology/FND/Accounting/ISO4217-CurrencyCodes/>
PREFIX fibo-fnd-oac-own:  <https://spec.edmcouncil.org/fibo/ontology/FND/OwnershipAndControl/Ownership/>
"""

_n = [0, 0]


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


def one(rows, var="c"):
    if not rows:
        return 0
    return rows[0][var]["value"]


def check(label, sq, qq, cast=int):
    """Compares a SPARQL scalar against an SQL scalar."""
    _n[1] += 1
    try:
        a = cast(one(sparql(sq)))
        b = cast(sql(qq)[0][0])
    except Exception as e:                      # noqa: BLE001
        print(f"[ERROR   ] {label:60s} {e}")
        return
    ok = a == b
    _n[0] += ok
    mark = "OK " if ok else "MISMATCH"
    print(f"[{mark:8s}] {label:60s} SPARQL={a:>16}  SQL={b:>16}")


def check_val(label, got, want):
    _n[1] += 1
    ok = got == want
    _n[0] += ok
    mark = "OK " if ok else "MISMATCH"
    print(f"[{mark:8s}] {label:60s} GOT={got!r:>18}  WANT={want!r:>18}")


print("=" * 108)
print("UK CHARITY COMMISSION — STRUCTURE VERIFICATION (SPARQL via Ontop vs. SQL)")
print("=" * 108)

# 1-4 Entities
check("1. Charities in total (main + linked)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:Charity }",
      "SELECT count(*) FROM charity")
check("2. Main charities (linked_charity_number = 0)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
           ?s a ccew:Charity . FILTER NOT EXISTS { ?s a ccew:LinkedCharity } }""",
      "SELECT count(*) FROM charity WHERE linked_charity_number = 0")
check("3. Linked sub-charities",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:LinkedCharity }",
      "SELECT count(*) FROM charity WHERE linked_charity_number > 0")
check("4. Annual Returns Part B",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:AnnualReturnPartB }",
      "SELECT count(*) FROM charity_annual_return_partb")

# 5 Unpivot completeness
# 37 SoFA columns -> one item per reported value.
print("-" * 108)
check("5. Financial items in total (unpivot of the 37 columns)",
      "SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE { ?i a ccew:FinancialItem }",
      """SELECT sum(n) FROM (
           SELECT count(income_donations_and_legacies) n FROM charity_annual_return_partb
           UNION ALL SELECT count(income_other_trading_activities) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_charitable_activities) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_investments) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_total_income_and_endowments) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_legacies) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_endowments) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_raising_funds) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_charitable_expenditure) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_total) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_investment_management) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_grants_institution) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_governance) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_support_costs) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_depreciation) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_pension_fund) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_revaluation_fixed_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(reserves) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_fixed) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_own_use) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_long_term_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(defined_benefit_pension_scheme) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_other_assets) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_liabilities) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_current_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_assets_and_liabilities) FROM charity_annual_return_partb
           UNION ALL SELECT count(creditors_one_year_total_current) FROM charity_annual_return_partb
           UNION ALL SELECT count(creditors_falling_due_after_one_year) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_cash) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_endowment) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_unrestricted) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_restricted) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_total) FROM charity_annual_return_partb
         ) t""")

# 6 Financial aggregate against SQL
# RDF has set semantics. Two filings with an identical amount for the same
# position have different IRIs (regno/cyc/ord/pos) and remain two nodes, so
# the sum is taken over the item node, not over the value.
check("6. Sum 'expenditure_grants_institution' (GBP)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a ccew:FinancialItem ;
              ccew:position <https://register-of-charities.charitycommission.gov.uk/data/position/expenditure_grants_institution> ;
              fibo-fnd-acc-cur:hasAmount ?a . }""",
      """SELECT COALESCE(sum(expenditure_grants_institution),0)
         FROM charity_annual_return_partb""",
      cast=lambda v: int(float(v)))

check("7. Sum 'income_total_income_and_endowments' (GBP)",
      """SELECT (SUM(?a) AS ?c) WHERE {
           ?i a ccew:FinancialItem ;
              ccew:position <https://register-of-charities.charitycommission.gov.uk/data/position/income_total_income_and_endowments> ;
              fibo-fnd-acc-cur:hasAmount ?a . }""",
      """SELECT COALESCE(sum(income_total_income_and_endowments),0)
         FROM charity_annual_return_partb""",
      cast=lambda v: int(float(v)))

# 8-9 Code lists
print("-" * 108)
check("8. SoFA positions (code list)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a ccew:FinancialPosition }",
      "SELECT count(*) FROM sofa_position")
check("9. Classification concepts (What/Who/How)",
      "SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE { ?k a ccew:CharityClassification }",
      """SELECT count(*) FROM (SELECT DISTINCT classification_type, classification_code
         FROM charity_classification WHERE classification_code IS NOT NULL) t""")
check("10. Areas of operation (Country/Region/Local Authority)",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a ccew:AreaOfOperation }",
      """SELECT count(*) FROM (SELECT DISTINCT geographic_area_type,
           replace(replace(replace(lower(geographic_area_description),' ','_'),'/','-'),'''','')
         FROM charity_area_of_operation WHERE geographic_area_description IS NOT NULL) t""")

# Code list resolution: fetch the label, not just count
rows = sparql("""SELECT ?l WHERE {
  <https://register-of-charities.charitycommission.gov.uk/data/classification/How/302>
    skos:prefLabel ?l . }""")
check_val("11. Code list resolves (How/302)",
          rows[0]["l"]["value"] if rows else None,
          "Makes Grants To Organisations")

# 12 Assignments via org:classification (reused term)
print("-" * 108)
check("12. Classification assignments (org:classification)",
      """SELECT (COUNT(*) AS ?c) WHERE { ?s org:classification ?k .
           ?k a ccew:CharityClassification }""",
      """SELECT count(*) FROM charity_classification c
         WHERE classification_code IS NOT NULL
           AND EXISTS (SELECT 1 FROM charity ch
                       WHERE ch.registered_charity_number=c.registered_charity_number
                         AND ch.linked_charity_number=c.linked_charity_number)""")

# 13-14 GLEIF link
print("-" * 108)
check("13. Registry anchor RA000589 (one per main charity)",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
           ?r a gleif-L1:BusinessRegistryIdentifier ;
              gleif-base:isRegisteredIn <https://www.gleif.org/data/ra/RA000589> . }""",
      "SELECT count(*) FROM charity WHERE linked_charity_number = 0")
check("14. Registry anchor RA000585 (Companies House)",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
           ?r a gleif-L1:BusinessRegistryIdentifier ;
              gleif-base:isRegisteredIn <https://www.gleif.org/data/ra/RA000585> . }""",
      """SELECT count(DISTINCT charity_company_registration_number) FROM charity
         WHERE charity_company_registration_number IS NOT NULL
           AND charity_company_registration_number <> ''""")

# 15 Join against GLEIF data: the RA000589 EntityIDs from the GLEIF golden
# copy are joined against the VKG.
if os.path.exists(GLEIF_RA589):
    ids = json.load(open(GLEIF_RA589, encoding="utf-8"))
    vals = " ".join('"%s"' % i for i in ids if i)
    q = """SELECT (COUNT(DISTINCT ?charity) AS ?c) WHERE {
             VALUES ?eid { %s }
             ?rid gleif-L1:hasEntityID ?eid ;
                  gleif-base:isRegisteredIn <https://www.gleif.org/data/ra/RA000589> .
             ?charity ccew:gleifRegistryId ?rid . }""" % vals
    _n[1] += 1
    try:
        got = int(one(sparql(q)))
        c = psycopg2.connect(**PG)
        cur = c.cursor()
        cur.execute("""SELECT count(*) FROM charity
                       WHERE linked_charity_number = 0
                         AND registered_charity_number::text = ANY(%s)""",
                    ([i for i in ids if i],))
        want = cur.fetchone()[0]
        cur.close()
        c.close()
        ok = got == want
        _n[0] += ok
        print(f"[{'OK ' if ok else 'MISMATCH':8s}] "
              f"{'15. GLEIF JOIN RA000589 (real LEI data)':60s} "
              f"SPARQL={got:>16}  SQL={want:>16}")
        print(f"{'':11s}-> {len(ids)} LEIs carry RA000589; {got} hit a "
              f"main charity in the VKG")
    except Exception as e:                      # noqa: BLE001
        print(f"[ERROR   ] 15. GLEIF JOIN RA000589: {e}")
else:
    print(f"[skipped] 15. GLEIF JOIN — {GLEIF_RA589} missing")

# 16-17 Sample against the raw file
print("-" * 108)
# One concrete charity, looked up in the raw data.
rows = sparql("""SELECT ?n WHERE {
  <https://register-of-charities.charitycommission.gov.uk/data/charity/1120714-0>
    rdfs:label ?n . }""")
name = rows[0]["n"]["value"] if rows else None
want = sql("""SELECT charity_name FROM charity
              WHERE registered_charity_number=1120714
                AND linked_charity_number=0""")[0][0]
check_val("16. Sample charity 1120714 (name)", name, want)

# This charity is also a GLEIF hit (LEI 213800KI1QG5V5574944).
rows = sparql("""SELECT ?e WHERE {
  <https://register-of-charities.charitycommission.gov.uk/data/charity/1120714-0>
    ccew:gleifRegistryId ?r . ?r gleif-L1:hasEntityID ?e . }""")
check_val("17. Sample: its RA000589 EntityID",
          rows[0]["e"]["value"] if rows else None, "1120714")

# 18 Domain join: charity -> filing -> position
print("-" * 108)
check("18. Domain join: charities with reported grants > 1 million GBP",
      """SELECT (COUNT(DISTINCT ?ch) AS ?c) WHERE {
           ?ch ccew:hasAnnualReturn ?ar .
           ?ar ccew:hasFinancialItem ?i .
           ?i ccew:position <https://register-of-charities.charitycommission.gov.uk/data/position/expenditure_grants_institution> ;
              fibo-fnd-acc-cur:hasAmount ?a .
           FILTER(?a > 1000000) }""",
      """SELECT count(DISTINCT b.registered_charity_number)
         FROM charity_annual_return_partb b
         JOIN charity c ON c.registered_charity_number=b.registered_charity_number
                       AND c.linked_charity_number=0
         WHERE b.expenditure_grants_institution > 1000000""")

# 19 Currency is explicit
check("19. All financial items carry GBP",
      """SELECT (COUNT(DISTINCT ?i) AS ?c) WHERE {
           ?i a ccew:FinancialItem ;
              fibo-fnd-acc-cur:hasCurrency fibo-fnd-acc-4217:GBP . }""",
      """SELECT sum(n) FROM (
           SELECT count(income_donations_and_legacies) n FROM charity_annual_return_partb
           UNION ALL SELECT count(income_other_trading_activities) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_charitable_activities) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_investments) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_total_income_and_endowments) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_legacies) FROM charity_annual_return_partb
           UNION ALL SELECT count(income_endowments) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_raising_funds) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_charitable_expenditure) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_total) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_investment_management) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_grants_institution) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_governance) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_support_costs) FROM charity_annual_return_partb
           UNION ALL SELECT count(expenditure_depreciation) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_pension_fund) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_revaluation_fixed_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(gain_loss_other) FROM charity_annual_return_partb
           UNION ALL SELECT count(reserves) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_fixed) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_own_use) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_long_term_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(defined_benefit_pension_scheme) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_other_assets) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_liabilities) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_current_investment) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_total_assets_and_liabilities) FROM charity_annual_return_partb
           UNION ALL SELECT count(creditors_one_year_total_current) FROM charity_annual_return_partb
           UNION ALL SELECT count(creditors_falling_due_after_one_year) FROM charity_annual_return_partb
           UNION ALL SELECT count(assets_cash) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_endowment) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_unrestricted) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_restricted) FROM charity_annual_return_partb
           UNION ALL SELECT count(funds_total) FROM charity_annual_return_partb
         ) t""")

# 20 Annual return history (level contrast)
check("20. Annual return summaries (all charities)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:AnnualReturnSummary }",
      """SELECT count(*) FROM (SELECT DISTINCT registered_charity_number,
           ar_cycle_reference, fin_period_start_date
         FROM charity_annual_return_history) t""")

# 21-26 Financial period, CIO dissolution, history and area fields
print("-" * 108)
check("21. Charities with end of the latest financial period",
      "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x ccew:latestFinPeriodEndDate ?d }",
      "SELECT count(*) FROM charity WHERE latest_acc_fin_period_end_date IS NOT NULL")
check("22. CIO dissolution notices",
      "SELECT (COUNT(*) AS ?c) WHERE { ?x ccew:cioDissolutionNoticeDate ?d }",
      "SELECT count(*) FROM charity WHERE date_cio_dissolution_notice IS NOT NULL")
check("23. Summaries with accounts received date",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s ccew:accountsReceivedDate ?d }",
      """SELECT count(*) FROM (SELECT DISTINCT registered_charity_number, ar_cycle_reference,
           fin_period_start_date FROM charity_annual_return_history
           WHERE date_accounts_received IS NOT NULL) t""")
check("24. Suppressed summaries (Covid)",
      'SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s ccew:isSuppressed true ; ccew:suppressionType "Covid" }',
      """SELECT count(*) FROM (SELECT DISTINCT registered_charity_number, ar_cycle_reference,
           fin_period_start_date FROM charity_annual_return_history
           WHERE suppression_ind AND suppression_type = 'Covid') t""")
check("25. Welsh areas of operation",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a ccew:isWelshArea true }",
      """SELECT count(*) FROM (SELECT DISTINCT geographic_area_type, geographic_area_description
           FROM charity_area_of_operation WHERE welsh_ind) t""")
check("26. Areas of operation with Welsh flag (true/false)",
      "SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a ccew:isWelshArea ?w }",
      """SELECT count(*) FROM (SELECT DISTINCT geographic_area_type, geographic_area_description
           FROM charity_area_of_operation WHERE welsh_ind IS NOT NULL
           AND geographic_area_description IS NOT NULL) t""")

# 27-32 Registered sites + annual returns with Part A
print("-" * 108)
SITE_SQL = """SELECT count(*) FROM charity WHERE charity_contact_postcode IS NOT NULL
               OR charity_contact_address1 IS NOT NULL"""
check("27. org:Site (typed) = charities with postcode or address",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a org:Site }", SITE_SQL)
check("28. org:hasRegisteredSite, untyped COUNT(*)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?c0 org:hasRegisteredSite ?s }", SITE_SQL)
check("29. sites without any address property (expected 0)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?x org:hasRegisteredSite ?s .
           FILTER NOT EXISTS { ?s ccew:contactPostcode ?p }
           FILTER NOT EXISTS { ?s ccew:addressLine1 ?a } }""",
      "SELECT 0")
check("30. Annual returns Part A (state of 2026-08-07)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:AnnualReturnPartA }",
      "SELECT count(*) FROM charity_annual_return_parta WHERE in_snapshot")
check("31. Returns with Part A and Part B (same resource)",
      """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
           ?s a ccew:AnnualReturnPartA . ?s a ccew:AnnualReturnPartB }""",
      "SELECT count(*) FROM annual_return WHERE has_part_a AND has_part_b")
check("32. ccew:AnnualReturn (typed, Part A/B returns + summaries)",
      "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a ccew:AnnualReturn }",
      """SELECT (SELECT count(*) FROM annual_return) + (SELECT count(*) FROM
           (SELECT DISTINCT registered_charity_number, ar_cycle_reference,
                   fin_period_start_date FROM charity_annual_return_history) t)""")

# Predicates mapped by more than one TriplesMap: untyped COUNT(*) against the
# distinct (subject, object) pairs in SQL (Ontop 5.4.0 drops rows from
# aggregates when several TriplesMaps assert on one subject IRI).
HIST_DISTINCT = """(SELECT count(*) FROM (SELECT DISTINCT registered_charity_number,
                     ar_cycle_reference, fin_period_start_date{extra}
                   FROM charity_annual_return_history{where}) t)"""
for pred, ar_col in (("ccew:filedBy", None), ("ccew:cycleReference", None),
                     ("ccew:finPeriodStartDate", "fin_period_start_date"),
                     ("ccew:finPeriodEndDate", "fin_period_end_date"),
                     ("ccew:dueDate", "ar_due_date"),
                     ("ccew:receivedDate", "ar_received_date")):
    hist_col = {"fin_period_end_date": "fin_period_end_date",
                "ar_due_date": "reporting_due_date",
                "ar_received_date": "date_annual_return_received",
                "fin_period_start_date": "fin_period_start_date"}.get(ar_col)
    ar_sql = ("(SELECT count(*) FROM annual_return)" if ar_col is None else
              f"(SELECT count(*) FROM annual_return WHERE {ar_col} IS NOT NULL)")
    if hist_col is None or hist_col == "fin_period_start_date":
        h_sql = HIST_DISTINCT.format(extra="", where="")
    else:
        h_sql = HIST_DISTINCT.format(extra=", " + hist_col,
                                     where=f" WHERE {hist_col} IS NOT NULL")
    check(f"33. untyped COUNT(*) {pred} (returns + summaries)",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {pred} ?o }}",
          f"SELECT {ar_sql} + {h_sql}")
check("33. untyped COUNT(*) ccew:hasAnnualReturn (map + inverse of filedBy)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s ccew:hasAnnualReturn ?o }",
      "SELECT (SELECT count(*) FROM annual_return) + " + HIST_DISTINCT.format(extra="", where=""))
check("33. untyped COUNT(*) rdfs:label (charities, codes, regulators, policies)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s rdfs:label ?o }",
      """SELECT (SELECT count(*) FROM charity WHERE charity_name IS NOT NULL)
              + (SELECT count(*) FROM sofa_position)
              + (SELECT count(*) FROM (SELECT DISTINCT classification_type, classification_code,
                   classification_description FROM charity_classification
                   WHERE classification_code IS NOT NULL) t)
              + (SELECT count(*) FROM (SELECT DISTINCT geographic_area_type,
                   geographic_area_description FROM charity_area_of_operation
                   WHERE geographic_area_description IS NOT NULL) t)
              + (SELECT count(DISTINCT regulator_key) FROM charity_other_regulators WHERE in_snapshot)
              + (SELECT count(DISTINCT policy_key) FROM charity_policy WHERE in_snapshot)""")
check("33. untyped COUNT(*) skos:prefLabel (code lists)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s skos:prefLabel ?o }",
      """SELECT (SELECT count(*) FROM sofa_position)
              + (SELECT count(*) FROM (SELECT DISTINCT classification_type, classification_code,
                   classification_description FROM charity_classification
                   WHERE classification_code IS NOT NULL) t)
              + (SELECT count(*) FROM (SELECT DISTINCT geographic_area_type,
                   geographic_area_description FROM charity_area_of_operation
                   WHERE geographic_area_description IS NOT NULL) t)
              + (SELECT count(DISTINCT policy_key) FROM charity_policy WHERE in_snapshot)""")

# 34 Part A properties: untyped COUNT(*), typed COUNT, SUM
print("-" * 108)
PARTA = [
    ("totalGrossIncome", "total_gross_income"), ("totalGrossExpenditure", "total_gross_expenditure"),
    ("raisesFundsFromPublic", "charity_raises_funds_from_public"),
    ("worksWithProfessionalFundraiser", "charity_professional_fundraiser"),
    ("hasProfessionalFundraiserAgreement", "charity_agreement_professional_fundraiser"),
    ("worksWithCommercialParticipator", "charity_commercial_participator"),
    ("hasCommercialParticipatorAgreement", "charity_agreement_commerical_participator"),
    ("grantMakingIsMainActivity", "grant_making_is_main_activity"),
    ("receivesGovernmentContracts", "charity_receives_govt_funding_contracts"),
    ("countGovernmentContracts", "count_govt_contracts"),
    ("receivesGovernmentGrants", "charity_receives_govt_funding_grants"),
    ("countGovernmentGrants", "count_govt_grants"),
    ("incomeFromGovernmentContracts", "income_from_government_contracts"),
    ("incomeFromGovernmentGrants", "income_from_government_grants"),
    ("hasTradingSubsidiary", "charity_has_trading_subsidiary"),
    ("trusteeIsDirectorOfSubsidiary", "trustee_also_director_of_subsidiary"),
    ("trusteeReceivesAnyBenefit", "does_trustee_receive_any_benefit"),
    ("trusteePaidForActingAsTrustee", "trustee_payments_acting_as_trustee"),
    ("trusteePaidForServices", "trustee_receives_payments_services"),
    ("trusteeReceivesOtherBenefit", "trustee_receives_other_benefit"),
    ("trusteeResignedForEmployment", "trustee_resigned_employment"),
    ("hasEmployeesPaidOver60000", "employees_salary_over_60k"),
] + [("employeesSalary" + p, "count_salary_band_" + c) for c, p in (
    ("60001_70000", "60001To70000"), ("70001_80000", "70001To80000"),
    ("80001_90000", "80001To90000"), ("90001_100000", "90001To100000"),
    ("100001_110000", "100001To110000"), ("110001_120000", "110001To120000"),
    ("120001_130000", "120001To130000"), ("130001_140000", "130001To140000"),
    ("140001_150000", "140001To150000"), ("150001_200000", "150001To200000"),
    ("200001_250000", "200001To250000"), ("250001_300000", "250001To300000"),
    ("300001_350000", "300001To350000"), ("350001_400000", "350001To400000"),
    ("400001_450000", "400001To450000"), ("450001_500000", "450001To500000"),
    ("over_500000", "Over500000"))] + [("countVolunteers", "count_volunteers")]
for prop, column in PARTA:
    check(f"34. Part A ccew:{prop}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s ccew:{prop} ?o }}",
          f"SELECT count({column}) FROM charity_annual_return_parta WHERE in_snapshot")
check("34. Part A volunteers, typed SUM",
      "SELECT (SUM(?v) AS ?c) WHERE { ?r a ccew:AnnualReturnPartA ; ccew:countVolunteers ?v }",
      "SELECT sum(count_volunteers) FROM charity_annual_return_parta WHERE in_snapshot")
check("34. Part A government grant income, untyped SUM",
      "SELECT (SUM(?v) AS ?c) WHERE { ?r ccew:incomeFromGovernmentGrants ?v }",
      "SELECT sum(income_from_government_grants) FROM charity_annual_return_parta WHERE in_snapshot",
      cast=lambda v: int(float(v)))
check("34. Part B employees on returns that also have Part A (join)",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
           ?r ccew:countEmployees ?e ; ccew:countVolunteers ?v }""",
      """SELECT count(*) FROM charity_annual_return_partb b
           JOIN charity_annual_return_parta a
             ON a.registered_charity_number = b.registered_charity_number
            AND a.ar_cycle_reference = b.ar_cycle_reference
            AND a.fin_period_start_date = b.fin_period_start_date
          WHERE a.in_snapshot AND b.count_employees IS NOT NULL
            AND a.count_volunteers IS NOT NULL""")

# 35 Register events
print("-" * 108)
EVT = "FROM charity_event_history WHERE in_snapshot"
check("35. Register events",
      "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a ccew:RegisterEvent }",
      f"SELECT count(*) {EVT}")
for prop, column in (("eventOf", "registered_charity_number"),
                     ("eventType", "event_type"), ("eventDate", "date_of_event"),
                     ("eventReason", "reason"), ("eventOrder", "charity_event_order"),
                     ("associatedCharity", "assoc_regno")):
    check(f"35. untyped COUNT(*) ccew:{prop}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?e ccew:{prop} ?o }}",
          f"SELECT count({column}) {EVT}")
check("35. ccew:hasRegisterEvent (inverse)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?c0 ccew:hasRegisterEvent ?e }",
      f"SELECT count(*) {EVT}")
check("35. removals 'Amalgamated' (typed charity)",
      """SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?c0 a ccew:Charity ; ccew:hasRegisterEvent ?e .
           ?e ccew:eventType "Removed" ; ccew:eventReason "Amalgamated" }""",
      f"SELECT count(*) {EVT} AND event_type='Removed' AND reason='Amalgamated'")

# 36 Governing document, other names, regulators, policies, reports
print("-" * 108)
GOV = "FROM charity_governing_document WHERE in_snapshot"
for prop, column in (("governingDocument", "governing_document_description"),
                     ("charitableObjects", "charitable_objects"),
                     ("areaOfBenefit", "area_of_benefit")):
    check(f"36. untyped COUNT(*) ccew:{prop}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s ccew:{prop} ?o }}",
          f"SELECT count({column}) {GOV}")
for prop, typ in (("workingName", "Working name"), ("previousName", "Previous name")):
    check(f"36. untyped COUNT(*) ccew:{prop}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s ccew:{prop} ?o }}",
          f"""SELECT count(*) FROM (SELECT DISTINCT registered_charity_number,
                linked_charity_number, charity_name FROM charity_other_names
              WHERE in_snapshot AND charity_name_type = '{typ}'
                AND charity_name IS NOT NULL) t""")
    check(f"36. typed ccew:{prop} (?c a ccew:Charity)",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s a ccew:Charity ; ccew:{prop} ?o }}",
          f"""SELECT count(*) FROM (SELECT DISTINCT registered_charity_number,
                linked_charity_number, charity_name FROM charity_other_names
              WHERE in_snapshot AND charity_name_type = '{typ}'
                AND charity_name IS NOT NULL) t""")
check("36. Regulators",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a ccew:Regulator }",
      "SELECT count(DISTINCT regulator_key) FROM charity_other_regulators WHERE in_snapshot")
check("36. ccew:regulatorWebsite",
      "SELECT (COUNT(*) AS ?c) WHERE { ?r ccew:regulatorWebsite ?w }",
      """SELECT count(DISTINCT regulator_key) FROM charity_other_regulators
         WHERE in_snapshot AND regulator_web_url IS NOT NULL""")
check("36. ccew:otherRegulator",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s ccew:otherRegulator ?r }",
      """SELECT count(*) FROM (SELECT DISTINCT registered_charity_number, regulator_key
         FROM charity_other_regulators WHERE in_snapshot) t""")
check("36. Policies (code list)",
      "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a ccew:CharityPolicy }",
      "SELECT count(DISTINCT policy_key) FROM charity_policy WHERE in_snapshot")
check("36. ccew:hasPolicy",
      "SELECT (COUNT(*) AS ?c) WHERE { ?s ccew:hasPolicy ?p }",
      """SELECT count(*) FROM (SELECT DISTINCT registered_charity_number,
           linked_charity_number, policy_key FROM charity_policy WHERE in_snapshot) t""")
check("36. Published reports",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a ccew:PublishedReport }",
      "SELECT count(*) FROM charity_published_report WHERE in_snapshot")
for prop, column in (("reportAbout", "regno"), ("reportType", "report_name"),
                     ("datePublished", "date_published"),
                     ("reportLocation", "report_location")):
    check(f"36. untyped COUNT(*) ccew:{prop}",
          f"SELECT (COUNT(*) AS ?c) WHERE {{ ?r ccew:{prop} ?o }}",
          f"SELECT count({column}) FROM charity_published_report WHERE in_snapshot")

# 37 Sample against the source
rows = sparql("""SELECT ?n WHERE {
  <https://register-of-charities.charitycommission.gov.uk/data/charity/1120714-0>
    ccew:hasRegisterEvent ?e . ?e ccew:eventType ?n . }""")
want = sql("""SELECT event_type FROM charity_event_history
              WHERE registered_charity_number=1120714 AND linked_charity_number=0
                AND in_snapshot ORDER BY charity_event_order LIMIT 1""")
check_val("37. Sample charity 1120714: register event type",
          rows[0]["n"]["value"] if rows else None, want[0][0] if want else None)

print("=" * 108)
print(f"RESULT: {_n[0]}/{_n[1]} checks passed")
print("=" * 108)
sys.exit(0 if _n[0] == _n[1] else 1)
