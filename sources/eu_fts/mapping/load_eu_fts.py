# -*- coding: utf-8 -*-
"""Loads the EU FTS annual files (XLSX) into PostgreSQL.

"N/A - Not applicable" is a frequent placeholder in the source (registration
number, VAT, call/project ID). It is normalised to NULL, so that it does not
appear as a value such as a registration number.

The column NUTS2 contains region names, not codes, and the spelling varies
between years. The loader resolves them against the official NUTS SKOS
labels (accent-normalised, prefLabel + altLabel). Unresolved values are kept
as plain text (nuts2_label).
"""
import datetime as dt
import json
import os
import re
import sys
import unicodedata

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
HERE = os.path.dirname(os.path.abspath(__file__))
DSN = dict(host="127.0.0.1", port=55432, dbname="eu_fts",
           user="riddle", password="riddle")

YEARS = ["2023", "2024"]
NA = {"n/a - not applicable", "n/a", "not applicable", "-", ""}

# Source column -> target column. The source titles appear exactly like this
# in the XLSX (incl. typographic apostrophe U+2019 and double spaces).
COLS = [
    ("Year",                                            "year", "int"),
    ("Budget",                                          "budget", "str"),
    ("Reference of the Legal Commitment (LC)",          "commitment_reference", "str"),
    ("Reference (Budget)",                              "budget_reference", "str"),
    ("Name of beneficiary",                             "beneficiary_name", "str"),
    ("Main registration number of beneficiary",         "beneficiary_registration_no", "str"),
    ("VAT number of beneficiary",                       "beneficiary_vat_no", "str"),
    ("Not-for-profit organisation (NFPO)",              "is_nfpo", "bool"),
    ("Non-governmental organisation (NGO)",             "is_ngo", "bool"),
    ("Coordinator",                                     "is_coordinator", "bool"),
    ("Address",                                         "address", "str"),
    ("City",                                            "city", "str"),
    ("Postal code",                                     "postal_code", "str"),
    ("Beneficiary country",                             "beneficiary_country", "str"),
    ("NUTS2",                                           "nuts2_label", "str"),
    ("Beneficiary’s contracted amount (EUR)",           "beneficiary_contracted_amount", "num"),
    ("Beneficiary’s estimated contracted amount (EUR)", "beneficiary_estimated_contracted_amount", "num"),
    ("Beneficiary’s estimated consumed amount (EUR)",   "beneficiary_estimated_consumed_amount", "num"),
    ("Commitment contracted amount (EUR) (A)",          "commitment_contracted_amount", "num"),
    ("Additional/Reduced amount (EUR) (B)",             "additional_reduced_amount", "num"),
    ("Commitment  total amount (EUR) (A+B)",            "commitment_total_amount", "num"),
    ("Commitment consumed amount (EUR)",                "commitment_consumed_amount", "num"),
    ("Source of (estimated) detailed amount",           "amount_source", "str"),
    ("Expense type",                                    "expense_type", "str"),
    ("Call ID",                                         "call_id", "str"),
    ("Project ID",                                      "project_id", "str"),
    ("Project Acronym",                                 "project_acronym", "str"),
    ("Subject of grant or contract",                    "subject", "str"),
    ("Responsible department",                          "responsible_department", "str"),
    ("Budget line number",                              "budget_line_number", "str"),
    ("Budget line name",                                "budget_line_name", "str"),
    ("Programme name",                                  "programme_name", "str"),
    ("Beneficiary Group Code",                          "beneficiary_group_code", "str"),
    ("Beneficiary type",                                "beneficiary_type", "str"),
    ("Project start date",                              "project_start_date", "date"),
    ("Project end date",                                "project_end_date", "date"),
    ("Type of contract*",                               "contract_type", "str"),
    ("Management type",                                 "management_type", "str"),
    ("Benefiting country",                              "benefiting_country", "str"),
]


def norm_label(s):
    """Accent- and spelling-independent key for NUTS labels."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return " ".join(s.lower().replace("/", " ").split())


def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return None if t.lower() in NA else (t or None)


def i(v):
    t = s(v)
    if t is None:
        return None
    try:
        return int(float(t))
    except ValueError:
        return None


def num(v):
    t = s(v)
    if t is None:
        return None
    try:
        return float(str(t).replace(",", ""))
    except ValueError:
        return None


def b(v):
    t = s(v)
    if t is None:
        return None
    return t.strip().lower() in ("yes", "y", "true", "1")


def d(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    t = s(v)
    if not t:
        return None
    t = t.split(" ")[0]
    try:
        return dt.date.fromisoformat(t)
    except ValueError:
        return None


CONV = {"str": s, "int": i, "num": num, "bool": b, "date": d}


def load_nuts_index():
    """Reads the label index derived from the NUTS SKOS file: normalised label -> (code, level)."""
    path = os.path.join(HERE, "nuts_label2code.json")
    if not os.path.exists(path):
        print("  WARNING: nuts_label2code.json missing - no NUTS resolution")
        return {}, {}
    raw = json.load(open(path, encoding="utf-8"))
    lab2code = {}
    for lab, code in raw["labels"].items():
        lab2code.setdefault(norm_label(lab), code)
    return lab2code, raw["levels"]


def main():
    import openpyxl

    lab2code, levels = load_nuts_index()
    print(f"NUTS index: {len(lab2code)} labels")

    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    print("Creating schema ...")
    cur.execute(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())
    conn.commit()

    target = [c[1] for c in COLS] + ["nuts2_code"]
    sql = "INSERT INTO fts_commitment ({}) VALUES ({})".format(
        ", ".join(target), ", ".join(["%s"] * len(target)))

    used_codes = {}
    total = 0
    resolved = 0
    unresolved = 0

    for y in YEARS:
        path = os.path.join(DATA, f"{y}_FTS_dataset_en.xlsx")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        it = ws.iter_rows(values_only=True)
        hdr = list(next(it))
        ix = {h: k for k, h in enumerate(hdr)}
        missing = [c[0] for c in COLS if c[0] not in ix]
        if missing:
            print(f"  {y}: MISSING COLUMNS {missing}")
            # Continuing would load the missing columns as NULL.
            raise SystemExit(1)

        buf = []
        n = 0
        for row in it:
            if row[0] is None:
                continue
            vals = [CONV[t](row[ix[src]]) for src, _dst, t in COLS]
            lbl = vals[COLS.index(("NUTS2", "nuts2_label", "str"))]
            code = lab2code.get(norm_label(lbl)) if lbl else None
            if lbl:
                if code:
                    resolved += 1
                    used_codes[code] = (lbl, levels.get(code))
                else:
                    unresolved += 1
            buf.append(tuple(vals + [code]))
            n += 1
            if len(buf) >= 2000:
                execute_batch(cur, sql, buf, page_size=2000)
                buf = []
        if buf:
            execute_batch(cur, sql, buf, page_size=2000)
        conn.commit()
        wb.close()
        total += n
        print(f"  {y}: {n} rows")

    # Materialise NUTS regions
    if used_codes:
        execute_batch(cur,
                      "INSERT INTO nuts_region (nuts_code, nuts_label, nuts_level)"
                      " VALUES (%s,%s,%s) ON CONFLICT (nuts_code) DO NOTHING",
                      [(c, l, lv) for c, (l, lv) in used_codes.items()],
                      page_size=1000)
        conn.commit()

    print(f"total {total} rows | NUTS resolved {resolved}, "
          f"open {unresolved}, distinct regions {len(used_codes)}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
