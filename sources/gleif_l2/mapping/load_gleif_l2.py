# -*- coding: utf-8 -*-
"""Loads GLEIF Level 2 (relationship records + reporting exceptions) into PostgreSQL.

Both files are streamed from the zips in data/ and written with COPY. All
reporting exceptions are loaded by default (REPEX_LIMIT=0);
REPEX_LIMIT=<n> loads only the first n file rows (mapping tests).

Connection: GLEIF_PGHOST / GLEIF_PGPORT / GLEIF_PGDB (default 127.0.0.1:55432/gleif).
The DROP ... CASCADE also drops the partition views p_gleif_l1_* (they filter
the L2 tables as well); rebuild them afterwards:
`python partitions/build_partitions.py gleif_l1`.
The GLEIF Level 1 tables in the same database are not touched.
"""
import zipfile, csv, io, os, sys
import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host=os.environ.get("GLEIF_PGHOST", "127.0.0.1"),
           port=int(os.environ.get("GLEIF_PGPORT", "55432")),
           dbname=os.environ.get("GLEIF_PGDB", "gleif"), user="riddle", password="riddle")

# 0 = load every reporting-exception row (6,461,043 in the 2026-11-04 publish)
REPEX_LIMIT = int(os.environ.get("REPEX_LIMIT", "0"))


def copy_rows(cur, table, rows):
    """COPY a list of tuples; None -> NULL (unquoted empty field in CSV format)."""
    if not rows:
        return
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv)", buf)

conn = psycopg2.connect(**DSN)
cur = conn.cursor()
for t in ["repex_reason", "repex_exception", "rr_quantifier", "rr_qualifier",
          "rr_period", "rr_relationship"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
conn.commit()
print("[OK] schema created")


def rows_of(fn):
    z = zipfile.ZipFile(os.path.join(BASE, "data", fn))
    nm = [x for x in z.namelist() if x.endswith(".csv")][0]
    f = z.open(nm)
    r = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig"))
    hdr = next(r)
    return hdr, r


def nz(s):
    s = (s or "").strip()
    return s if s else None


# RR
hdr, rdr = rows_of("rr-golden-copy.csv.zip")
idx = {h: i for i, h in enumerate(hdr)}

def v(row, c):
    i = idx.get(c)
    return nz(row[i]) if i is not None and i < len(row) else None

rel, per, qual, quant = [], [], [], []
n = 0
for row in rdr:
    n += 1
    rid = n  # rr_id assigned explicitly (overrides the BIGSERIAL)
    rel.append((rid,
                v(row, "Relationship.StartNode.NodeID"),
                v(row, "Relationship.StartNode.NodeIDType"),
                v(row, "Relationship.EndNode.NodeID"),
                v(row, "Relationship.EndNode.NodeIDType"),
                v(row, "Relationship.RelationshipType"),
                v(row, "Relationship.RelationshipStatus"),
                v(row, "Registration.InitialRegistrationDate"),
                v(row, "Registration.LastUpdateDate"),
                v(row, "Registration.RegistrationStatus"),
                v(row, "Registration.NextRenewalDate"),
                v(row, "Registration.ManagingLOU"),
                v(row, "Registration.ValidationSources"),
                v(row, "Registration.ValidationDocuments"),
                v(row, "Registration.ValidationReference")))
    for k in range(1, 6):
        st = v(row, f"Relationship.Period.{k}.startDate")
        en = v(row, f"Relationship.Period.{k}.endDate")
        pt = v(row, f"Relationship.Period.{k}.periodType")
        if st or en or pt:
            per.append((rid, k, pt, st, en))
        qd = v(row, f"Relationship.Qualifiers.{k}.QualifierDimension")
        qc = v(row, f"Relationship.Qualifiers.{k}.QualifierCategory")
        if qd or qc:
            qual.append((rid, k, qd, qc))
        mm = v(row, f"Relationship.Quantifiers.{k}.MeasurementMethod")
        qa = v(row, f"Relationship.Quantifiers.{k}.QuantifierAmount")
        qu = v(row, f"Relationship.Quantifiers.{k}.QuantifierUnits")
        if mm or qa or qu:
            quant.append((rid, k, mm, qa, qu))

copy_rows(cur, "rr_relationship", rel)
copy_rows(cur, "rr_period", per)
copy_rows(cur, "rr_qualifier", qual)
copy_rows(cur, "rr_quantifier", quant)
conn.commit()
print(f"[OK] RR: relationship={len(rel)} period={len(per)} "
      f"qualifier={len(qual)} quantifier={len(quant)}")

# REPEX
hdr2, rdr2 = rows_of("repex-golden-copy.csv.zip")
idx2 = {h: i for i, h in enumerate(hdr2)}

def v2(row, c):
    i = idx2.get(c)
    return nz(row[i]) if i is not None and i < len(row) else None

exc, rsn = [], []
seen = set()
m = 0
for row in rdr2:
    m += 1
    if REPEX_LIMIT and m > REPEX_LIMIT:
        break
    lei = v2(row, "LEI")
    cat = v2(row, "Exception.Category")
    if not lei or not cat:
        continue
    key = (lei, cat)
    if key in seen:
        continue
    seen.add(key)
    exc.append((lei, cat))
    for k in range(1, 6):
        rc = v2(row, f"Exception.Reason.{k}")
        rf = v2(row, f"Exception.Reference.{k}")
        if rc or rf:
            rsn.append((lei, cat, k, rc, rf))

copy_rows(cur, "repex_exception", exc)
copy_rows(cur, "repex_reason", rsn)
conn.commit()
print(f"[OK] REPEX (file rows read: {m}): exception={len(exc)} reason={len(rsn)}")

cur.execute("ANALYZE")
conn.commit()
cur.close(); conn.close()
print("[OK] done")
