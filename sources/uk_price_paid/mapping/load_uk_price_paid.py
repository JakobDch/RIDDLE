# -*- coding: utf-8 -*-
"""Loads UK Price Paid Data into PostgreSQL.

Usage:
    python3 load_uk_price_paid.py ~/ukpp/pp-2023.csv ~/ukpp/pp-2024.csv

The address columns (PAON, SAON, Street, Locality, Town/City, District, County)
carry Royal Mail / OS third-party rights and are never written to the database
(see DROP_IDX). The postcode is truncated to the outward code before it reaches
the database, so the protected fields cannot end up in the database, the RDF or
the repository.
"""
import csv
import io
import os
import sys

import psycopg2

PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", 55432)),
          dbname="uk_price_paid", user="riddle", password="riddle")
HERE = os.path.dirname(os.path.abspath(__file__))

# Column order of the headerless source file (HM Land Registry About page)
SRC = ["transaction_id", "price", "date_of_transfer", "postcode",
       "property_type", "old_new", "duration", "paon", "saon", "street",
       "locality", "town_city", "district", "county", "ppd_category_type",
       "record_status"]

# Not loaded (Royal Mail / Ordnance Survey PAF restriction, OGL exemption).
DROP_IDX = {SRC.index(c) for c in
            ("paon", "saon", "street", "locality", "town_city", "district", "county")}

DST = ["transaction_id", "price", "date_of_transfer", "postcode_district",
       "property_type", "old_new", "duration", "ppd_category_type",
       "record_status", "annee"]

PROPERTY_TYPES = [
    ("D", "Detached", "Detached house"),
    ("S", "Semi-detached", "Semi-detached house"),
    ("T", "Terraced", "Terraced house"),
    ("F", "Flat / maisonette", "Flat or maisonette"),
    ("O", "Other", "Other — typically non-residential or atypical property; "
                   "only recorded from October 2013 onwards (Category B)"),
]
TENURES = [
    ("F", "Freehold", "Freehold estate"),
    ("L", "Leasehold", "Leasehold estate. HM Land Registry records leases of "
                       "seven years and over."),
]
# What counts as a "sale": category A or also B
PPD_CATEGORIES = [
    ("A", "Standard Price Paid entry",
     "Standard Price Paid entry: a single residential property sold for value "
     "at full market value in an arm's length transaction, sold to a private "
     "individual. Recorded since 1995."),
    ("B", "Additional Price Paid entry",
     "Additional Price Paid entry: transfers under a power of sale "
     "(repossessions), buy-to-lets where they can be identified by a mortgage, "
     "transfers to non-private individuals and sales of property type 'Other'. "
     "Only recorded from October 2013 onwards."),
]


def run_sql_file(cur, path):
    with open(path, encoding="utf-8") as f:
        cur.execute(f.read())


def outward(postcode):
    """'PL6 6JX' -> 'PL6'. Only the outward code may enter the DB (licence)."""
    pc = (postcode or "").strip()
    if not pc:
        return None
    return pc.split()[0] or None


def load_transactions(cur, paths):
    total = 0
    for p in paths:
        year = int(os.path.basename(p).rsplit("-", 1)[1][:4])
        print(f"  -> {os.path.basename(p)} (year {year})", flush=True)
        buf = io.StringIO()
        n = 0
        with open(p, newline="", encoding="utf-8", errors="replace") as fh:
            for row in csv.reader(fh):
                if len(row) < len(SRC):
                    continue
                tid = row[0].strip().strip("{}")
                price = row[1].strip()
                date = row[2].strip()[:10]      # "2023-09-22 00:00" -> date
                pcd = outward(row[3])
                vals = [
                    tid, price, date,
                    pcd or "\\N",
                    row[4].strip() or "\\N",    # property_type
                    row[5].strip() or "\\N",    # old_new
                    row[6].strip() or "\\N",    # duration
                    row[14].strip() or "\\N",   # ppd_category_type
                    row[15].strip() or "\\N",   # record_status
                    str(year),
                ]
                vals = [v.replace("\\", "").replace("\t", " ")
                        if v != "\\N" else v for v in vals]
                buf.write("\t".join(vals) + "\n")
                n += 1
                if n % 500000 == 0:
                    buf.seek(0)
                    cur.copy_from(buf, "ukpp_transaction", sep="\t",
                                  null="\\N", columns=DST)
                    buf = io.StringIO()
                    print(f"     {n:,} rows", flush=True)
        buf.seek(0)
        cur.copy_from(buf, "ukpp_transaction", sep="\t", null="\\N", columns=DST)
        print(f"     {n:,} rows in total", flush=True)
        total += n
    return total


def load_codelists(cur):
    print("  -> code lists ...", flush=True)
    for code, lbl, d in PROPERTY_TYPES:
        cur.execute("INSERT INTO ukpp_property_type (code,label_en,definition) "
                    "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (code, lbl, d))
    for code, lbl, d in TENURES:
        cur.execute("INSERT INTO ukpp_tenure (code,label_en,definition) "
                    "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (code, lbl, d))
    for code, lbl, d in PPD_CATEGORIES:
        cur.execute("INSERT INTO ukpp_ppd_category (code,label_en,definition) "
                    "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (code, lbl, d))


def load_districts(cur):
    path = os.path.join(HERE, "..", "data", "uk_geo_lookup.csv")
    print("  -> Postcode-District -> NUTS ...", flush=True)
    n = 0
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cur.execute("""INSERT INTO ukpp_postcode_district
                (postcode_district, lad_code, lad_name, itl3_code, itl3_name,
                 itl2_code, itl2_name, itl1_code, itl1_name,
                 nuts3_code, nuts1_code, lad_share, n_postcodes)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING""",
                        (r["postcode_district"], r["lad_code"], r["lad_name"],
                         r["itl3_code"], r["itl3_name"], r["itl2_code"],
                         r["itl2_name"], r["itl1_code"], r["itl1_name"],
                         r["nuts3_code"] or None, r["nuts1_code"] or None,
                         r["lad_share"], r["n_postcodes"]))
            n += 1
    print(f"     {n:,} Districts", flush=True)


def main():
    paths = sys.argv[1:]
    if not paths:
        sys.exit("usage: load_uk_price_paid.py pp-2023.csv [pp-2024.csv ...]")
    conn = psycopg2.connect(**PG)
    conn.autocommit = False
    cur = conn.cursor()

    print("[1/4] Schema ...", flush=True)
    run_sql_file(cur, os.path.join(HERE, "schema.sql"))
    conn.commit()

    print("[2/4] transactions ...", flush=True)
    load_transactions(cur, paths)
    conn.commit()

    print("[3/4] code lists + districts ...", flush=True)
    load_codelists(cur)
    load_districts(cur)
    conn.commit()

    print("[4/4] ANALYZE ...", flush=True)
    conn.autocommit = True
    cur.execute("ANALYZE")
    for t in ("ukpp_transaction", "ukpp_postcode_district", "ukpp_property_type",
              "ukpp_tenure", "ukpp_ppd_category"):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:26s} {cur.fetchone()[0]:>10,}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
