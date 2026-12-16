# -*- coding: utf-8 -*-
"""Loads the two destatis flat CSVs (EVAS 43312) into PostgreSQL.

Flat CSV format (GENESIS ``format=ffcsv``): long format, one row per
observation, with code and German label per dimension:

    statistics_code;statistics_label;time_code;time_label;time;
    1_variable_code;1_variable_label;1_variable_attribute_code;
    1_variable_attribute_label; ... ;value;value_unit;
    value_variable_code;value_variable_label

Assignment in both tables:
    time                       -> reporting year (JAHR)
    1_variable_attribute_code  -> MONAT01..12    (month)
    2_variable_attribute_code  -> DG             (Germany, constant)
    3_variable_attribute_code  -> energy carrier (0001) or partner country (0002)
    value_variable_code        -> Merkmal = the measure dimension

Handled here:
1. The decimal separator is the comma ("3743,622") -> point before Decimal().
2. Missing-value markers '.' (confidential), '...' (available later) and '-'
   (nothing present) never end up in obs_value; the marker is kept in
   obs_marker.
3. The category "Insgesamt" has an empty code in the source. An empty key
   works neither as part of a PK nor in an IRI -> substitute code
   'INSGESAMT' (the label stays the original "Insgesamt").
4. Time axis: year + month code are combined into 'YYYY-MM'
   (xsd:gYearMonth in the mapping).
"""
import csv
import os
import sys
from decimal import Decimal, InvalidOperation

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host="127.0.0.1", port=55432, dbname="destatis",
           user="riddle", password="riddle")

MISSING = {".", "...", "-", "/", "x"}
TOTAL_CODE = "INSGESAMT"

# (CSV, target table, name of the 3rd dimension in SQL)
TABLES = [
    ("43312-0001", "tab_43312_0001", "energietraeger"),
    ("43312-0002", "tab_43312_0002", "land"),
]


def parse_value(raw):
    """-> (Decimal|None, marker|None)"""
    s = (raw or "").strip()
    if not s or s in MISSING:
        return None, (s or None)
    try:
        return Decimal(s.replace(".", "").replace(",", ".")
                       if s.count(",") == 1 and "." in s
                       else s.replace(",", ".")), None
    except InvalidOperation:
        print(f"[WARN] unreadable value {raw!r}")
        return None, s


def load(cur, csv_name, table, dim3):
    path = os.path.join(BASE, "data", f"{csv_name}.csv")
    cols = ["statistik_code", "jahr", "monat_code", "monat_label", "zeit",
            "region_code", "region_label", f"{dim3}_code", f"{dim3}_label",
            "merkmal_code", "merkmal_label", "einheit",
            "obs_value", "obs_marker"]
    ins = (f"INSERT INTO {table} ({','.join(cols)}) VALUES "
           f"({','.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING")

    rows, n_missing = [], 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            month = r["1_variable_attribute_code"]          # MONAT01..12
            assert month.startswith("MONAT"), month
            year = int(r["time"])
            zeit = f"{year:04d}-{int(month[5:]):02d}"

            code = r["3_variable_attribute_code"].strip() or TOTAL_CODE
            val, marker = parse_value(r["value"])
            if val is None:
                n_missing += 1

            rows.append((
                r["statistics_code"], year, month,
                r["1_variable_attribute_label"], zeit,
                r["2_variable_attribute_code"],
                r["2_variable_attribute_label"],
                code, r["3_variable_attribute_label"],
                r["value_variable_code"], r["value_variable_label"],
                r["value_unit"], val, marker,
            ))
    execute_batch(cur, ins, rows, page_size=5000)
    print(f"[OK] {table:16s} {len(rows):>7,} rows "
          f"({len(rows) - n_missing:,} with value, {n_missing:,} missing)")
    return len(rows), len(rows) - n_missing


def main():
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    # Drop all tables of schema.sql, including the three code-list tables
    # (filled by generate_codelists.py), so that a second run does not fail
    # with DuplicateTable.
    for t in [t for _, t, _ in TABLES] + ["codelist_energietraeger",
                                          "codelist_merkmal",
                                          "codelist_country"]:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")

    total = with_val = 0
    for csv_name, table, dim3 in TABLES:
        a, b = load(cur, csv_name, table, dim3)
        total += a
        with_val += b
    conn.commit()

    print("-" * 66)
    print(f"{'TOTAL':16s} {total:>7,} rows, of which {with_val:,} with value "
          f"(= future qb:Observations)")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
