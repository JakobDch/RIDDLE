# -*- coding: utf-8 -*-
"""Loads the uspto slice (data/*.csv.gz) into PostgreSQL.

Connection: PostgreSQL at USPTO_PG_HOST:USPTO_PG_PORT (default
127.0.0.1:55432), DB uspto.

Cleaning (source -> PG):
  patent_date   'YYYY-MM-DD' -> DATE. The source contains occasional
                zero dates ('0000-01-01' or similar) -> NULL instead of a crash.
  withdrawn     '0'/'1' -> BOOLEAN
  num_claims    '' -> NULL
  assignee_type varchar (not integer): a leading '1' marks partial rights,
                so '12' is not the number twelve.
  assignee_label / is_individual
                precomputed and stored as columns, because Ontop
                optimises away a '::text' or a CASE expression in the
                SELECT. Rule:
                organization if set; otherwise "first name last name".
                Personal data: person names (name_first,
                name_last) are used only transiently to derive is_individual
                and are stored as NULL in every row, also on organisation
                rows, where the source carries them on 1,301 rows (9 assignee
                ids); assignee_label is NULL for natural persons.
  location      data/location.csv.gz (filter_locations.py): '' -> NULL,
                latitude/longitude -> float.
  patent_citation
                only if data/patent_citation.csv.gz exists
                (filter_citations.py) - else empty.
  Empty strings consistently become NULL (PatentsView writes '' instead of \\N).
"""
import csv
import gzip
import io
import os
import sys

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 ** 9)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host=os.environ.get("USPTO_PG_HOST", "127.0.0.1"),
           port=int(os.environ.get("USPTO_PG_PORT", "55432")),
           dbname="uspto", user="riddle", password="riddle")

TABLES = ["patent_cites", "patent_citation", "cpc_title", "patent_cpc",
          "cpc_concept", "location", "assignee", "patent"]


def _s(v):
    v = (v or "").strip()
    return v or None


def _i(v):
    v = (v or "").strip()
    try:
        return int(v)
    except ValueError:
        return None


def _b(v):
    v = (v or "").strip().lower()
    if v in ("1", "true", "yes"):
        return True
    if v in ("0", "false", "no"):
        return False
    return None


def _d(v):
    """PatentsView date -> DATE. Zero dates and garbage become NULL."""
    v = (v or "").strip()
    if len(v) < 10:
        return None
    v = v[:10]
    try:
        y, m, d = int(v[0:4]), int(v[5:7]), int(v[8:10])
    except ValueError:
        return None
    if y < 1790 or m < 1 or m > 12 or d < 1 or d > 31:
        return None
    return v


def _f(v):
    v = (v or "").strip()
    try:
        return float(v)
    except ValueError:
        return None


def rows(name):
    p = os.path.join(BASE, "data", name + ".csv.gz")
    with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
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
        collist = ",".join(f'"{c}"' for c in cols)
        execute_batch(cur, f"INSERT INTO {table} ({collist}) VALUES "
                           f"({','.join(['%s'] * len(cols))})",
                      data, page_size=5000)
        print(f"[OK] {table:16s} {len(data):>9,}")
        return len(data)

    n = 0
    n += load("patent", "patent",
              ["patent_id", "patent_type", "patent_date", "patent_title",
               "wipo_kind", "num_claims", "withdrawn"],
              lambda r: (r["patent_id"], _s(r["patent_type"]),
                         _d(r["patent_date"]), _s(r["patent_title"]),
                         _s(r["wipo_kind"]), _i(r["num_claims"]),
                         _b(r["withdrawn"])))

    def assignee_row(r):
        org = _s(r["organization"])
        fst, lst = _s(r["name_first"]), _s(r["name_last"])
        # Persistent helper columns (see module docstring)
        if org:
            label, indiv = org, False
        else:
            label = " ".join(x for x in (fst, lst) if x) or None
            indiv = label is not None
        # Personal data: person names are used only to
        # derive is_individual and are not stored, in any row (organisation
        # rows can carry a person's name in the source as well).
        fst = lst = None
        if indiv:
            label = None
        return (r["patent_id"], _i(r["assignee_sequence"]),
                _s(r["assignee_id"]), fst, lst, org, _s(r["assignee_type"]),
                _s(r["location_id"]), label, indiv)

    n += load("assignee", "assignee",
              ["patent_id", "assignee_sequence", "assignee_id", "name_first",
               "name_last", "organization", "assignee_type", "location_id",
               "assignee_label", "is_individual"],
              assignee_row)

    n += load("patent_cpc", "patent_cpc",
              ["patent_id", "cpc_sequence", "cpc_section", "cpc_class",
               "cpc_subclass", "cpc_group", "cpc_type"],
              lambda r: (r["patent_id"], _i(r["cpc_sequence"]),
                         _s(r["cpc_section"]), _s(r["cpc_class"]),
                         _s(r["cpc_subclass"]), _s(r["cpc_group"]),
                         _s(r["cpc_type"])))

    n += load("cpc_concept", "cpc_concept",
              ["cpc_code", "cpc_level", "broader_code"],
              lambda r: (r["cpc_code"], r["cpc_level"], _s(r["broader_code"])))

    n += load("location", "location", LOCATION_COLS, location_row)

    # CPC titles (official CPC Title List, see data/filter_cpc_titles.py)
    n += load("cpc_title", "cpc_title",
              ["cpc_code", "cpc_title", "title_depth", "cpc_version"],
              lambda r: (r["cpc_code"], r["cpc_title"], _i(r["title_depth"]),
                         r["cpc_version"]))

    if os.path.exists(os.path.join(BASE, "data", "patent_citation.csv.gz")):
        n += copy_citations(cur)
    else:
        print("[--] patent_citation  empty (no data/patent_citation.csv.gz)")

    conn.commit()
    cur.execute("ANALYZE")
    conn.commit()
    print("-" * 34)
    print(f"TOTAL {n:,} rows")
    cur.close()
    conn.close()


LOCATION_COLS = ["location_id", "disambig_city", "disambig_state",
                 "disambig_country", "latitude", "longitude", "county",
                 "state_fips", "county_fips"]


def location_row(r):
    return (r["location_id"], _s(r["disambig_city"]), _s(r["disambig_state"]),
            _s(r["disambig_country"]), _f(r["latitude"]), _f(r["longitude"]),
            _s(r["county"]), _s(r["state_fips"]), _s(r["county_fips"]))


def copy_citations(cur):
    """COPY data/patent_citation.csv.gz (several million rows) into
    patent_citation; '' -> NULL via COPY's NULL ''."""
    p = os.path.join(BASE, "data", "patent_citation.csv.gz")
    with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
        cur.copy_expert(
            "COPY patent_citation (patent_id, citation_sequence, "
            "citation_patent_id, citation_date, wipo_kind, citation_category) "
            "FROM STDIN WITH (FORMAT csv, HEADER true, NULL '')", f)
    # Implausible citation dates (same idea as _d for grant dates): year
    # before 1790 or after the data cut of the release (last grant
    # 2025-12-30) -> NULL. 12 rows in the 2026-04-10 release
    # (e.g. 0001-01-01, 9193-04-01).
    cur.execute("""UPDATE patent_citation SET citation_date = NULL
                   WHERE citation_date < DATE '1790-01-01'
                      OR citation_date > DATE '2025-12-31'""")
    print(f"[OK] patent_citation  implausible dates -> NULL: {cur.rowcount}")
    # distinct pairs for pv:cites (see schema.sql, patent_cites)
    cur.execute("""INSERT INTO patent_cites (patent_id, citation_patent_id)
                   SELECT DISTINCT patent_id, citation_patent_id
                   FROM patent_citation""")
    print(f"[OK] patent_cites     {cur.rowcount:>9,} distinct pairs")
    cur.execute("SELECT count(*) FROM patent_citation")
    k = cur.fetchone()[0]
    print(f"[OK] patent_citation  {k:>9,}")
    return k


def add_locations():
    """Additive step for an existing database: create and fill
    only `location` (+ index on assignee.location_id). Same DDL as schema.sql."""
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS location")
    cur.execute("""CREATE TABLE location (
        location_id       varchar(128) PRIMARY KEY,
        disambig_city     varchar(128),
        disambig_state    varchar(8),
        disambig_country  varchar(8),
        latitude          double precision,
        longitude         double precision,
        county            varchar(128),
        state_fips        varchar(4),
        county_fips       varchar(8))""")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_assignee_location "
                "ON assignee (location_id)")
    data = [location_row(r) for r in rows("location")]
    execute_batch(cur, "INSERT INTO location VALUES "
                       "(%s,%s,%s,%s,%s,%s,%s,%s,%s)", data, page_size=5000)
    conn.commit()
    cur.execute("ANALYZE location")
    conn.commit()
    print(f"[OK] location         {len(data):>9,}")
    conn.close()


def add_citations():
    """Additive step for an existing database: (re)fill only
    patent_citation from data/patent_citation.csv.gz."""
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    cur.execute("TRUNCATE patent_citation, patent_cites")
    copy_citations(cur)
    conn.commit()
    cur.execute("ANALYZE patent_citation")
    cur.execute("ANALYZE patent_cites")
    conn.commit()
    conn.close()


def add_cpc_titles():
    """Additive step for an existing database: create and fill
    only cpc_title, leaving the other tables untouched. Same DDL as in
    schema.sql."""
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS cpc_title")
    cur.execute("""CREATE TABLE cpc_title (
        cpc_code      varchar(32) PRIMARY KEY REFERENCES cpc_concept (cpc_code),
        cpc_title     text        NOT NULL,
        title_depth   smallint,
        cpc_version   varchar(10) NOT NULL)""")
    data = [(r["cpc_code"], r["cpc_title"], _i(r["title_depth"]),
             r["cpc_version"]) for r in rows("cpc_title")]
    execute_batch(cur, "INSERT INTO cpc_title VALUES (%s,%s,%s,%s)", data,
                  page_size=5000)
    conn.commit()
    cur.execute("ANALYZE cpc_title")
    conn.commit()
    print(f"[OK] cpc_title        {len(data):>9,}")
    conn.close()


def strip_individual_names():
    """In-place step for an existing database: NULL the names of
    natural-person assignees, as main() does on a rebuild."""
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    cur.execute("""UPDATE assignee
                   SET name_first = NULL, name_last = NULL, assignee_label = NULL
                   WHERE is_individual""")
    print(f"[OK] assignee: names removed from {cur.rowcount:,} individual rows")
    conn.commit()
    conn.close()


def strip_person_names():
    """In-place step for an existing database: NULL
    name_first / name_last in ALL rows (organisation rows carry a person's name
    in the source on 1,301 rows). assignee_label, organization, assignee_type
    and is_individual are not touched."""
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    cur.execute("""UPDATE assignee SET name_first = NULL, name_last = NULL
                   WHERE name_first IS NOT NULL OR name_last IS NOT NULL""")
    print(f"[OK] assignee: person names removed from {cur.rowcount:,} rows")
    conn.commit()
    conn.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--add-cpc-titles"]:
        add_cpc_titles()
    elif sys.argv[1:] == ["--strip-individual-names"]:
        strip_individual_names()
    elif sys.argv[1:] == ["--strip-person-names"]:
        strip_person_names()
    elif sys.argv[1:] == ["--add-locations"]:
        add_locations()
    elif sys.argv[1:] == ["--add-citations"]:
        add_citations()
    else:
        main()
