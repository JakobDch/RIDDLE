# -*- coding: utf-8 -*-
"""Load the Synthea CSV sample into PostgreSQL (reproduces the `synthea` database behind the endpoint).

Steps
  1. (optional, --create) CREATE DATABASE <dbname>
  2. run `schema.sql` (18 tables `syn_*`, indexes)
  3. COPY each of the 18 CSVs straight from the ZIP (CSV, HEADER; the column order of
     every CSV equals the column order of its table, `row_seq` keeps its default 1)
  4. post-load step (schema.sql, end of file): `row_seq` for repeated event keys
     (patient, code, date/start) in observations, medications and supplies
  5. print the row count per table (expected total 216,926)

Usage
  python load_synthea.py [--zip PATH] [--host 127.0.0.1] [--port 55432]
                         [--user riddle] [--password riddle] [--dbname synthea] [--create]

The target database must be empty (schema.sql uses plain CREATE TABLE).
"""
import argparse
import io
import sys
import zipfile
from pathlib import Path

import psycopg2

HERE = Path(__file__).resolve().parent
DEFAULT_ZIP = HERE.parent / "data" / "synthea_sample_data_csv_latest.zip"

# CSV file -> table; load order is irrelevant (no foreign keys), kept alphabetical.
TABLES = {
    "allergies.csv": "syn_allergies",
    "careplans.csv": "syn_careplans",
    "claims.csv": "syn_claims",
    "claims_transactions.csv": "syn_claims_transactions",
    "conditions.csv": "syn_conditions",
    "devices.csv": "syn_devices",
    "encounters.csv": "syn_encounters",
    "imaging_studies.csv": "syn_imaging_studies",
    "immunizations.csv": "syn_immunizations",
    "medications.csv": "syn_medications",
    "observations.csv": "syn_observations",
    "organizations.csv": "syn_organizations",
    "patients.csv": "syn_patients",
    "payer_transitions.csv": "syn_payer_transitions",
    "payers.csv": "syn_payers",
    "procedures.csv": "syn_procedures",
    "providers.csv": "syn_providers",
    "supplies.csv": "syn_supplies",
}

# Same statements as at the end of schema.sql.
ROW_SEQ = [
    """UPDATE syn_observations x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
         (PARTITION BY patient, code, date ORDER BY value NULLS LAST, encounter NULLS LAST, ctid) AS rn
         FROM syn_observations) s WHERE x.ctid = s.c""",
    """UPDATE syn_medications x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
         (PARTITION BY patient, code, start ORDER BY stop NULLS LAST, dispenses NULLS LAST,
          totalcost NULLS LAST, ctid) AS rn FROM syn_medications) s WHERE x.ctid = s.c""",
    """UPDATE syn_supplies x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
         (PARTITION BY patient, code, date ORDER BY quantity NULLS LAST, encounter NULLS LAST, ctid) AS rn
         FROM syn_supplies) s WHERE x.ctid = s.c""",
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", default=str(DEFAULT_ZIP))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=55432)
    ap.add_argument("--user", default="riddle")
    ap.add_argument("--password", default="riddle")
    ap.add_argument("--dbname", default="synthea")
    ap.add_argument("--create", action="store_true", help="CREATE DATABASE first")
    a = ap.parse_args()
    conn_args = dict(host=a.host, port=a.port, user=a.user, password=a.password,
                     connect_timeout=30)

    if a.create:
        c = psycopg2.connect(dbname="postgres", **conn_args)
        c.autocommit = True
        c.cursor().execute(f'CREATE DATABASE "{a.dbname}"')
        c.close()
        print(f"created database {a.dbname}")

    conn = psycopg2.connect(dbname=a.dbname, **conn_args)
    cur = conn.cursor()
    cur.execute((HERE / "schema.sql").read_text(encoding="utf-8"))
    print("schema.sql applied")

    with zipfile.ZipFile(a.zip) as z:
        names = set(z.namelist())
        missing = set(TABLES) - names
        if missing:
            sys.exit(f"missing in ZIP: {sorted(missing)}")
        for csv_name, table in TABLES.items():
            with z.open(csv_name) as raw:
                header = raw.readline().decode("utf-8-sig").strip().lower().split(",")
                cols = ", ".join(header)
                cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv)",
                                io.TextIOWrapper(raw, encoding="utf-8"))
            print(f"  {table:26s} {cur.rowcount:>8,}")

    for stmt in ROW_SEQ:
        cur.execute(stmt)
    conn.commit()
    print("row_seq step applied")

    total = 0
    for table in TABLES.values():
        cur.execute(f"SELECT count(*) FROM {table}")
        total += cur.fetchone()[0]
    cur.execute("SELECT 'observations', count(*) FILTER (WHERE row_seq > 1) FROM syn_observations "
                "UNION ALL SELECT 'medications', count(*) FILTER (WHERE row_seq > 1) FROM syn_medications "
                "UNION ALL SELECT 'supplies', count(*) FILTER (WHERE row_seq > 1) FROM syn_supplies")
    print("rows with row_seq > 1:", dict(cur.fetchall()))
    print(f"total rows: {total:,} (expected 216,926)")
    conn.commit()
    conn.autocommit = True
    cur.execute("ANALYZE")
    conn.close()


if __name__ == "__main__":
    main()
