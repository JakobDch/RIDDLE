# -*- coding: utf-8 -*-
"""Loads the eurlex snapshot (data/*.csv) into PostgreSQL.

Connection: PostgreSQL on 127.0.0.1:55432 (EURLEX_PG_HOST / EURLEX_PG_PORT),
database eurlex.

Conversions (source -> PG):
  in_force   Cellar delivers xsd:boolean as '1'/'0' -> BOOLEAN, '' -> NULL
  is_seed    'true'/'false' -> BOOLEAN
  date_*     'YYYY-MM-DD' -> DATE ('' -> NULL)
"""
import csv
import io
import os
import sys

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host=os.environ.get("EURLEX_PG_HOST", "127.0.0.1"),
           port=int(os.environ.get("EURLEX_PG_PORT", "55432")),
           dbname="eurlex", user="riddle", password="riddle")

TABLES = ["act_eurovoc", "act_relation", "outside_work", "case_cites_act",
          "work_cites_work", "expression", "case_law", "legal_act"]


def _bool(v):
    if v in ("1", "true", "True"):
        return True
    if v in ("0", "false", "False"):
        return False
    return None


def _date(v):
    return v[:10] if v else None


def _s(v):
    return v if v else None


def rows(name):
    path = os.path.join(BASE, "data", name)
    with io.open(path, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def main():
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    for t in TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(io.open(os.path.join(BASE, "mapping", "schema.sql"),
                        encoding="utf-8").read())
    print("[OK] schema created")

    def load(table, csv_name, cols, conv):
        data = [tuple(conv(r)) for r in rows(csv_name)]
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s'] * len(cols))})",
                      data, page_size=2000)
        print(f"[OK] {table:18s} {len(data):>7,}")
        return len(data)

    n = 0
    n += load("legal_act", "legal_act.csv",
              ["work_iri", "cellar_iri", "eli_iri", "celex", "resource_type",
               "date_document", "in_force", "is_seed"],
              lambda r: (r["work_iri"], r["cellar_iri"], _s(r["eli_iri"]),
                         _s(r["celex"]), _s(r["resource_type"]),
                         _date(r["date_document"]), _bool(r["in_force"]),
                         _bool(r["is_seed"])))
    n += load("case_law", "case_law.csv",
              ["work_iri", "cellar_iri", "celex", "ecli", "resource_type",
               "date_document"],
              lambda r: (r["work_iri"], r["cellar_iri"], _s(r["celex"]),
                         _s(r["ecli"]), _s(r["resource_type"]),
                         _date(r["date_document"])))
    n += load("expression", "expression.csv",
              ["expr_iri", "work_iri", "lang", "title"],
              lambda r: (r["expr_iri"], r["work_iri"], r["lang"],
                         _s(r["title"])))
    n += load("work_cites_work", "work_cites_work.csv",
              ["citing_iri", "cited_iri"],
              lambda r: (r["citing_iri"], r["cited_iri"]))
    n += load("case_cites_act", "case_cites_act.csv",
              ["case_iri", "act_iri"],
              lambda r: (r["case_iri"], r["act_iri"]))
    n += load("act_relation", "act_relation.csv",
              ["source_iri", "rel_type", "target_iri"],
              lambda r: (r["source_iri"], r["rel_type"], r["target_iri"]))
    n += load("outside_work", "outside_work.csv",
              ["work_iri", "cellar_iri", "eli_iri", "celex", "resource_type",
               "expr_iri", "title"],
              lambda r: (r["work_iri"], r["cellar_iri"], _s(r["eli_iri"]),
                         _s(r["celex"]), _s(r["resource_type"]),
                         _s(r["expr_iri"]), _s(r["title"])))
    n += load("act_eurovoc", "act_eurovoc.csv",
              ["work_iri", "eurovoc_iri"],
              lambda r: (r["work_iri"], r["eurovoc_iri"]))

    conn.commit()
    print("-" * 40)
    print(f"TOTAL {n:,} rows in {len(TABLES)} tables")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
