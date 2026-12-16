# -*- coding: utf-8 -*-
"""Loads the cordis snapshot (data/*.csv[.gz]) into PostgreSQL.

Connection: PostgreSQL as configured below. DB: cordis.

Cleaning (source -> PG):
  amounts      EU decimal comma "2073781,25" is already normalised to a point
               in data/fetch_cordis.py; here only '' -> NULL.
  booleans     'true'/'false'/'' -> BOOLEAN/NULL (SME, active,
               endOfParticipation, uniqueProgrammePart)
  dates        'YYYY-MM-DD' -> DATE, '' -> NULL
  coordinates  already split from "lat,lon"; '' -> NULL
  DOI          already filtered (only '10.' prefix), '' -> NULL
  duplicates   organization.csv contains 271 rows in which the same pair
               (projectID, organisationID) occurs more than once, 48 of them
               with an identical role. They are kept: they are genuine
               multiple participations or source artefacts, and the mapping
               builds organisations via DISTINCT on the PIC anyway.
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
DSN = dict(host=os.environ.get("CORDIS_PG_HOST", "127.0.0.1"),
           port=int(os.environ.get("CORDIS_PG_PORT", "55432")),
           dbname="cordis", user="riddle", password="riddle")

TABLES = ["deliverable", "deliverable_type",
          "project_publication", "web_link", "topic", "legal_basis",
          "project_euroscivoc", "euroscivoc_concept", "organization",
          "project"]


def _s(v):
    v = (v or "").strip()
    return v or None


def _n(v):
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
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    return None


def _d(v):
    v = (v or "").strip()
    return v[:10] if len(v) >= 10 else None


def rows(name):
    """Reads data/<name>.csv or data/<name>.csv.gz."""
    p = os.path.join(BASE, "data", name)
    if os.path.exists(p + ".gz"):
        with gzip.open(p + ".gz", "rt", encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)
    else:
        with io.open(p, encoding="utf-8", newline="") as f:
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
        print(f"[OK] {table:22s} {len(data):>8,}")
        return len(data)

    n = 0
    n += load("project", "project.csv",
              ["id", "acronym", "status", "title", "startdate", "enddate",
               "totalcost", "ecmaxcontribution", "ecsignaturedate",
               "frameworkprogramme", "mastercall", "subcall", "fundingscheme",
               "legalbasis", "topics", "grantdoi", "rcn", "keywords"],
              lambda r: (r["id"], _s(r["acronym"]), _s(r["status"]),
                         _s(r["title"]), _d(r["startDate"]), _d(r["endDate"]),
                         _n(r["totalCost"]), _n(r["ecMaxContribution"]),
                         _d(r["ecSignatureDate"]), _s(r["frameworkProgramme"]),
                         _s(r["masterCall"]), _s(r["subCall"]),
                         _s(r["fundingScheme"]), _s(r["legalBasis"]),
                         _s(r["topics"]), _s(r["grantDoi"]), _s(r["rcn"]),
                         _s(r["keywords"])))

    n += load("organization", "organization.csv",
              ["projectid", "organisationid", "vatnumber", "name", "shortname",
               "sme", "activitytype", "street", "postcode", "city", "country",
               "nutscode", "latitude", "longitude", "organizationurl", "rcn",
               "order", "role", "eccontribution", "netecontribution",
               "totalcost", "endofparticipation", "active"],
              lambda r: (r["projectID"], r["organisationID"],
                         _s(r["vatNumber"]), _s(r["name"]), _s(r["shortName"]),
                         _b(r["SME"]), _s(r["activityType"]), _s(r["street"]),
                         _s(r["postCode"]), _s(r["city"]), _s(r["country"]),
                         _s(r["nutsCode"]), _n(r["latitude"]),
                         _n(r["longitude"]), _s(r["organizationURL"]),
                         _s(r["rcn"]), _i(r["order"]), _s(r["role"]),
                         _n(r["ecContribution"]), _n(r["netEcContribution"]),
                         _n(r["totalCost"]), _b(r["endOfParticipation"]),
                         _b(r["active"])))

    n += load("euroscivoc_concept", "euroscivoc_concept.csv",
              ["euroscivoccode", "notation", "title", "broadercode", "depth",
               "conceptiri"],
              lambda r: (r["euroSciVocCode"], r["notation"], _s(r["title"]),
                         _s(r["broaderCode"]), _i(r["depth"]),
                         r["conceptIri"]))

    n += load("project_euroscivoc", "project_euroscivoc.csv",
              ["projectid", "euroscivoccode"],
              lambda r: (r["projectID"], r["euroSciVocCode"].rstrip("/")))

    n += load("legal_basis", "legal_basis.csv",
              ["projectid", "legalbasis", "title", "uniqueprogrammepart"],
              lambda r: (r["projectID"], r["legalBasis"], _s(r["title"]),
                         _b(r["uniqueProgrammePart"])))

    n += load("topic", "topic.csv", ["projectid", "topic", "title"],
              lambda r: (r["projectID"], r["topic"], _s(r["title"])))

    n += load("web_link", "web_link.csv",
              ["id", "projectid", "physurl", "type", "source",
               "availablelanguages", "status"],
              lambda r: (r["id"], r["projectID"], _s(r["physUrl"]),
                         _s(r["type"]), _s(r["source"]),
                         _s(r["availableLanguages"]), _s(r["status"])))

    n += load("project_publication", "project_publication.csv",
              ["id", "projectid", "title", "ispublishedas", "authors",
               "journaltitle", "journalnumber", "publishedpages",
               "publishedyear", "publisher", "issn", "isbn", "doi", "rcn"],
              lambda r: (r["id"], r["projectID"], _s(r["title"]),
                         _s(r["isPublishedAs"]), _s(r["authors"]),
                         _s(r["journalTitle"]), _s(r["journalNumber"]),
                         _s(r["publishedPages"]), _i(r["publishedYear"]),
                         _s(r["publisher"]), _s(r["issn"]), _s(r["isbn"]),
                         _s(r["doi"]), _s(r["rcn"])))

    # Deliverables: without `description` (beneficiary text,
    # dropped in data/fetch_cordis.py). Every non-empty type label must have a
    # code in deliverable_type (schema.sql), otherwise the type would be lost
    # silently in the mapping.
    n += load("deliverable", "deliverable.csv",
              ["rcn", "projectid", "projectacronym", "deliverabletype", "url",
               "contentupdatedate", "collection"],
              lambda r: (_i(r["rcn"]), r["projectID"], _s(r["projectAcronym"]),
                         _s(r["deliverableType"]), _s(r["url"]),
                         _s(r["contentUpdateDate"]), _s(r["collection"])))
    cur.execute("""SELECT DISTINCT d.deliverabletype FROM deliverable d
                   LEFT JOIN deliverable_type t ON t.label = d.deliverabletype
                   WHERE d.deliverabletype IS NOT NULL AND t.code IS NULL""")
    unknown = [r[0] for r in cur.fetchall()]
    if unknown:
        raise SystemExit(f"deliverable types without code: {unknown}")
    cur.execute("SELECT COUNT(*) FROM deliverable d LEFT JOIN project p "
                "ON p.id = d.projectid WHERE p.id IS NULL")
    orphans = cur.fetchone()[0]
    if orphans:
        raise SystemExit(f"{orphans} deliverables without project in snapshot")

    conn.commit()
    cur.execute("ANALYZE")
    conn.commit()
    print("-" * 46)
    print(f"TOTAL {n:,} rows in {len(TABLES) - 1} tables "
          f"(+ reference table deliverable_type from schema.sql)")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
