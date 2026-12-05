# -*- coding: utf-8 -*-
"""Loads the UK Charity Commission extracts (tab text in ZIP) into PostgreSQL.

The source delivers tab-separated text files without quoting; QUOTE_NONE is
required, because some charity names contain quotation marks that would otherwise
swallow fields.

Not loaded: publicextract.charity_trustee (names of persons).

The seven further register tables (Part A, event history,
governing document, other names, other regulators, policies, published
reports; extract of 2026-11-04) are loaded after the five core tables, see
schema_supplementary.sql and load_supplementary(). Usage:

    python load_uk_charity.py                       # full build (12 tables)
    python load_uk_charity.py --supplementary-only  # only the seven tables
                                                    # + derived annual_return
"""
import csv
import datetime as dt
import io
import os
import sys
import zipfile

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(100_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="uk_charity",
           user="riddle", password="riddle")

BATCH = 5000


# Converters
def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def i(v):
    t = s(v)
    if t is None:
        return None
    try:
        return int(float(t.replace(",", "")))
    except ValueError:
        return None


def f(v):
    t = s(v)
    if t is None:
        return None
    try:
        return float(t.replace(",", "").replace("£", ""))
    except ValueError:
        return None


def d(v):
    """'2026-08-07 00:00:00.0000000' -> date."""
    t = s(v)
    if not t:
        return None
    t = t.split(" ")[0]
    try:
        return dt.date.fromisoformat(t)
    except ValueError:
        return None


def b(v):
    t = s(v)
    if t is None:
        return None
    tl = t.lower()
    if tl in ("true", "t", "y", "yes", "1"):
        return True
    if tl in ("false", "f", "n", "no", "0"):
        return False
    return None


def rows(stem):
    """Reads publicextract.<stem>.txt from <stem>.zip as a stream of dicts."""
    path = os.path.join(DATA, stem + ".zip")
    zf = zipfile.ZipFile(path)
    name = zf.namelist()[0]
    fh = io.TextIOWrapper(zf.open(name), encoding="utf-8-sig",
                          errors="replace", newline="")
    return csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)


def load(conn, table, stem, cols, conv):
    """cols = target columns (= source columns), conv = dict column -> converter."""
    cur = conn.cursor()
    sql = "INSERT INTO {} ({}) VALUES ({})".format(
        table, ", ".join(cols), ", ".join(["%s"] * len(cols)))
    buf = []
    n = 0
    for row in rows(stem):
        buf.append(tuple(conv.get(c, s)(row.get(c)) for c in cols))
        if len(buf) >= BATCH:
            execute_batch(cur, sql, buf, page_size=BATCH)
            n += len(buf)
            buf = []
    if buf:
        execute_batch(cur, sql, buf, page_size=BATCH)
        n += len(buf)
    conn.commit()
    cur.close()
    print(f"  {table:34s} {n:9d} rows")
    return n



# The seven further register tables (extract of 2026-11-04)
SNAPSHOT = "2026-08-07"   # date_of_extract of the five core tables

SUPPLEMENTARY = [
    # (table = stem, {column: converter}); every other column is text (s)
    ("charity_annual_return_parta", dict(
        {"date_of_extract": d, "organisation_number": i,
         "registered_charity_number": i, "latest_fin_period_submitted_ind": b,
         "fin_period_order_number": i, "fin_period_start_date": d,
         "fin_period_end_date": d, "ar_due_date": d, "ar_received_date": d,
         "total_gross_income": f, "total_gross_expenditure": f,
         "count_govt_contracts": i, "count_govt_grants": i,
         "income_from_government_contracts": f,
         "income_from_government_grants": f, "count_volunteers": i},
        **{c: b for c in (
            "charity_raises_funds_from_public", "charity_professional_fundraiser",
            "charity_agreement_professional_fundraiser",
            "charity_commercial_participator",
            "charity_agreement_commerical_participator",
            "grant_making_is_main_activity",
            "charity_receives_govt_funding_contracts",
            "charity_receives_govt_funding_grants",
            "charity_has_trading_subsidiary",
            "trustee_also_director_of_subsidiary",
            "does_trustee_receive_any_benefit",
            "trustee_payments_acting_as_trustee",
            "trustee_receives_payments_services",
            "trustee_receives_other_benefit", "trustee_resigned_employment",
            "employees_salary_over_60k")},
        **{"count_salary_band_" + band: i for band in (
            "60001_70000", "70001_80000", "80001_90000", "90001_100000",
            "100001_110000", "110001_120000", "120001_130000", "130001_140000",
            "140001_150000", "150001_200000", "200001_250000", "250001_300000",
            "300001_350000", "350001_400000", "400001_450000", "450001_500000",
            "over_500000")})),
    ("charity_event_history", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i,
        "charity_event_order": i, "date_of_event": d,
        "assoc_organisation_number": i, "assoc_registered_charity_number": i}),
    ("charity_governing_document", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i}),
    ("charity_other_names", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i,
        "charity_name_id": i}),
    ("charity_other_regulators", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "regulator_order": i}),
    ("charity_policy", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i}),
    ("charity_published_report", {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i,
        "date_published": d}),
]

_IN_CHARITY = """EXISTS (SELECT 1 FROM charity c
                       WHERE c.registered_charity_number = x.registered_charity_number
                         AND c.linked_charity_number = {link})"""

# Run after the load, in this order (ar_key before annual_return).
DERIVE = [
    # Part A -> order number of the same return in the 2026-08-07 Part B
    # (stable key: charity, cycle, period start; the order number itself is a
    # rolling slot that shifts between extracts).
    """UPDATE charity_annual_return_parta x
          SET ar_key = CAST(b.fin_period_order_number AS varchar)
         FROM charity_annual_return_partb b
        WHERE b.registered_charity_number = x.registered_charity_number
          AND b.ar_cycle_reference = x.ar_cycle_reference
          AND b.fin_period_start_date = x.fin_period_start_date""",
    """UPDATE charity_annual_return_parta
          SET ar_key = ccew_iso_date(fin_period_start_date)
        WHERE ar_key IS NULL""",
    # in the 2026-08-07 state: in Part B of that date, or received by then
    """UPDATE charity_annual_return_parta x SET in_snapshot = true
        WHERE """ + _IN_CHARITY.format(link="0") + """
          AND (x.ar_key !~ '-' OR x.ar_received_date <= DATE '{snap}')""",
    """UPDATE charity_event_history x
          SET assoc_regno  = CAST(c.registered_charity_number AS varchar),
              assoc_linkno = CAST(c.linked_charity_number AS varchar)
         FROM charity c
        WHERE c.organisation_number = x.assoc_organisation_number""",
    """UPDATE charity_event_history x SET in_snapshot = true
        WHERE x.date_of_event <= DATE '{snap}'
          AND """ + _IN_CHARITY.format(link="x.linked_charity_number"),
    """UPDATE charity_published_report x SET in_snapshot = true
        WHERE x.date_published <= DATE '{snap}'
          AND """ + _IN_CHARITY.format(link="x.linked_charity_number"),
    "UPDATE charity_governing_document x SET in_snapshot = true WHERE "
    + _IN_CHARITY.format(link="x.linked_charity_number"),
    "UPDATE charity_other_names x SET in_snapshot = true WHERE "
    + _IN_CHARITY.format(link="x.linked_charity_number"),
    "UPDATE charity_policy x SET in_snapshot = true WHERE "
    + _IN_CHARITY.format(link="x.linked_charity_number"),
    "UPDATE charity_other_regulators x SET in_snapshot = true WHERE "
    + _IN_CHARITY.format(link="0"),
    "TRUNCATE annual_return",
    """INSERT INTO annual_return
       SELECT CAST(b.registered_charity_number AS varchar),
              CAST(b.ar_cycle_reference AS varchar),
              CAST(b.fin_period_order_number AS varchar),
              b.registered_charity_number, b.ar_cycle_reference,
              b.fin_period_start_date, b.fin_period_end_date,
              b.ar_due_date, b.ar_received_date,
              EXISTS (SELECT 1 FROM charity_annual_return_parta a
                       WHERE a.in_snapshot
                         AND a.registered_charity_number = b.registered_charity_number
                         AND a.ar_cycle_reference = b.ar_cycle_reference
                         AND a.fin_period_start_date = b.fin_period_start_date),
              true
         FROM charity_annual_return_partb b""",
    """INSERT INTO annual_return
       SELECT a.regno, a.cyc, a.ar_key, a.registered_charity_number,
              a.ar_cycle_reference, a.fin_period_start_date,
              a.fin_period_end_date, a.ar_due_date, a.ar_received_date,
              true, false
         FROM charity_annual_return_parta a
        WHERE a.in_snapshot AND a.ar_key ~ '-'""",
    # indexes on the varchar join keys Ontop uses
    "CREATE INDEX IF NOT EXISTS ix_ara_snap  ON charity_annual_return_parta (regno, cyc, ar_key) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_evt_key   ON charity_event_history (regno, linkno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_evt_assoc ON charity_event_history (assoc_regno, assoc_linkno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_gov_key   ON charity_governing_document (regno, linkno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_onm_key   ON charity_other_names (regno, linkno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_reg_key   ON charity_other_regulators (regno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_pol_key   ON charity_policy (regno, linkno) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_pol_pol   ON charity_policy (policy_key) WHERE in_snapshot",
    "CREATE INDEX IF NOT EXISTS ix_ar_regno  ON annual_return (regno)",
]


def raw_rows(stem):
    """Rows of publicextract.<stem>.txt as lists; a line broken inside a field
    (published_report has one) is rejoined with the next line."""
    path = os.path.join(DATA, stem + ".zip")
    zf = zipfile.ZipFile(path)
    fh = io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8-sig",
                          errors="replace", newline="")
    rd = csv.reader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
    hdr = next(rd)
    pend = None
    repaired = 0
    for row in rd:
        if pend is not None:
            row = pend[:-1] + [pend[-1] + row[0]] + row[1:]
            pend = None
            repaired += 1
        if len(row) < len(hdr):
            pend = row
            continue
        if len(row) != len(hdr):
            raise ValueError(f"{stem}: {len(row)} fields, expected {len(hdr)}")
        yield hdr, row
    if pend is not None:
        raise ValueError(f"{stem}: truncated last line")
    if repaired:
        print(f"  {stem}: {repaired} line(s) rejoined")


def copy_load(conn, table, conv):
    """COPY all rows of one supplementary table (source columns only)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    cols = None
    n = 0
    for hdr, row in raw_rows(table):
        cols = hdr
        vals = [conv.get(c, s)(v) for c, v in zip(hdr, row)]
        w.writerow(["" if v is None else v for v in vals])
        n += 1
    buf.seek(0)
    cur = conn.cursor()
    cur.copy_expert("COPY {} ({}) FROM STDIN WITH (FORMAT csv)".format(
        table, ", ".join(cols)), buf)
    conn.commit()
    cur.close()
    print(f"  {table:34s} {n:9d} rows")
    return n


def load_supplementary(conn):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "schema_supplementary.sql"),
              encoding="utf-8") as fh:
        cur = conn.cursor()
        cur.execute(fh.read())
        conn.commit()
        cur.close()
    for table, conv in SUPPLEMENTARY:
        copy_load(conn, table, conv)
    cur = conn.cursor()
    for q in DERIVE:
        cur.execute(q.format(snap=SNAPSHOT))
        print(f"  derive {cur.rowcount:9d}  {' '.join(q.split())[:72]}")
    # Privacy: contact e-mail and phone are often private for small charities
    # and are not needed by the benchmark.
    cur.execute("UPDATE charity SET charity_contact_email = NULL, charity_contact_phone = NULL")
    print(f"  privacy {cur.rowcount:8d}  contact e-mail/phone set to NULL")
    conn.commit()
    for table, _ in SUPPLEMENTARY + [("annual_return", None)]:
        cur.execute(f"ANALYZE {table}")
    conn.commit()
    cur.close()


def main():
    conn = psycopg2.connect(**DSN)

    if "--supplementary-only" in sys.argv:
        print("Only the seven further tables ...")
        load_supplementary(conn)
        conn.close()
        print("done.")
        return

    print("Creating schema ...")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "schema.sql"), encoding="utf-8") as fh:
        cur = conn.cursor()
        cur.execute(fh.read())
        conn.commit()
        cur.close()

    print("Loading ...")

    # 1. charity
    charity_cols = [
        "date_of_extract", "organisation_number", "registered_charity_number",
        "linked_charity_number", "charity_name", "charity_type",
        "charity_registration_status", "date_of_registration",
        "date_of_removal", "charity_reporting_status",
        "latest_acc_fin_period_start_date", "latest_acc_fin_period_end_date",
        "latest_income", "latest_expenditure",
        "charity_contact_address1", "charity_contact_address2",
        "charity_contact_address3", "charity_contact_address4",
        "charity_contact_address5", "charity_contact_postcode",
        "charity_contact_phone", "charity_contact_email",
        "charity_contact_web", "charity_company_registration_number",
        "charity_insolvent", "charity_in_administration",
        "charity_previously_excepted", "charity_is_cdf_or_cif",
        "charity_is_cio", "cio_is_dissolved", "date_cio_dissolution_notice",
        "charity_activities", "charity_gift_aid", "charity_has_land",
    ]
    charity_conv = {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "linked_charity_number": i,
        "date_of_registration": d, "date_of_removal": d,
        "latest_acc_fin_period_start_date": d,
        "latest_acc_fin_period_end_date": d,
        "latest_income": f, "latest_expenditure": f,
        "charity_insolvent": b, "charity_in_administration": b,
        "charity_previously_excepted": b, "charity_is_cio": b,
        "cio_is_dissolved": b, "date_cio_dissolution_notice": d,
        "charity_gift_aid": b, "charity_has_land": b,
    }
    load(conn, "charity", "charity", charity_cols, charity_conv)

    # 2. annual_return_partb
    money = [
        "income_donations_and_legacies", "income_other_trading_activities",
        "income_charitable_activities", "income_investments", "income_other",
        "income_total_income_and_endowments", "income_legacies",
        "income_endowments", "expenditure_raising_funds",
        "expenditure_charitable_expenditure", "expenditure_other",
        "expenditure_total", "expenditure_investment_management",
        "expenditure_grants_institution", "expenditure_governance",
        "expenditure_support_costs", "expenditure_depreciation",
        "gain_loss_investment", "gain_loss_pension_fund",
        "gain_loss_revaluation_fixed_investment", "gain_loss_other",
        "reserves", "assets_total_fixed", "assets_own_use",
        "assets_long_term_investment", "defined_benefit_pension_scheme",
        "assets_other_assets", "assets_total_liabilities",
        "assets_current_investment", "assets_total_assets_and_liabilities",
        "creditors_one_year_total_current",
        "creditors_falling_due_after_one_year", "assets_cash",
        "funds_endowment", "funds_unrestricted", "funds_restricted",
        "funds_total",
    ]
    partb_cols = [
        "date_of_extract", "organisation_number", "registered_charity_number",
        "latest_fin_period_submitted_ind", "fin_period_order_number",
        "ar_cycle_reference", "fin_period_start_date", "fin_period_end_date",
        "ar_due_date", "ar_received_date",
    ] + money + [
        "count_employees", "charity_only_accounts", "consolidated_accounts",
    ]
    partb_conv = {c: f for c in money}
    partb_conv.update({
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i,
        "latest_fin_period_submitted_ind": b, "fin_period_order_number": i,
        "fin_period_start_date": d, "fin_period_end_date": d,
        "ar_due_date": d, "ar_received_date": d,
        "count_employees": i, "charity_only_accounts": b,
        "consolidated_accounts": b,
    })
    load(conn, "charity_annual_return_partb", "charity_annual_return_partb",
         partb_cols, partb_conv)

    # 3. annual_return_history
    hist_cols = [
        "date_of_extract", "organisation_number", "registered_charity_number",
        "fin_period_start_date", "fin_period_end_date", "ar_cycle_reference",
        "reporting_due_date", "date_annual_return_received",
        "date_accounts_received", "total_gross_income",
        "total_gross_expenditure", "accounts_qualified", "suppression_ind",
        "suppression_type",
    ]
    hist_conv = {
        "date_of_extract": d, "organisation_number": i,
        "registered_charity_number": i, "fin_period_start_date": d,
        "fin_period_end_date": d, "reporting_due_date": d,
        "date_annual_return_received": d, "date_accounts_received": d,
        "total_gross_income": f, "total_gross_expenditure": f,
        "accounts_qualified": b, "suppression_ind": b,
    }
    load(conn, "charity_annual_return_history",
         "charity_annual_return_history", hist_cols, hist_conv)

    # 4. classification
    cls_cols = [
        "date_of_extract", "organisation_number", "registered_charity_number",
        "linked_charity_number", "classification_code", "classification_type",
        "classification_description",
    ]
    cls_conv = {"date_of_extract": d, "organisation_number": i,
                "registered_charity_number": i, "linked_charity_number": i}
    load(conn, "charity_classification", "charity_classification",
         cls_cols, cls_conv)

    # 5. area_of_operation
    aoo_cols = [
        "date_of_extract", "organisation_number", "registered_charity_number",
        "linked_charity_number", "geographic_area_type",
        "geographic_area_description", "parent_geographic_area_type",
        "parent_geographic_area_description", "welsh_ind",
    ]
    aoo_conv = {"date_of_extract": d, "organisation_number": i,
                "registered_charity_number": i, "linked_charity_number": i,
                "welsh_ind": b}
    load(conn, "charity_area_of_operation", "charity_area_of_operation",
         aoo_cols, aoo_conv)

    # 6.-12. the seven further register tables (extract of 2026-11-04)
    print("Further tables ...")
    load_supplementary(conn)

    conn.close()
    print("done.")


if __name__ == "__main__":
    main()
