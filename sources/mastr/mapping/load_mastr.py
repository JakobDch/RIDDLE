# -*- coding: utf-8 -*-
"""Loads the MaStR CSVs into PostgreSQL (type conversion as declared in schema.sql).

Every table is loaded in full (no row caps). Rows are streamed with COPY.

Environment:
  MASTR_SRC     ';'-separated directories with the Zenodo CSVs
                (default: sources/mastr/data, where fetch_mastr.py writes them)
  MASTR_TABLES  ','-separated table names without the mastr_ prefix (default: all tables
                of schema.sql whose CSV is present); only these tables are dropped and reloaded
  MASTR_SCHEMA  target schema (default public); use a staging schema and swap afterwards
                so that a live endpoint never sees a half-loaded table
  MASTR_PORT    PostgreSQL port on 127.0.0.1 (default 55432)
  MASTR_LIMIT   optional row cap per table for a quick test (default 0 = no cap)

Personal-data columns (GDPR) are not part of schema.sql / the column map and are never
loaded: market_actors Email, Telefon, Fax, Webseite, MarktakteurVorname,
MarktakteurNachname; market_roles KontaktdatenMarktrolle.
"""
import csv, io, os, sys, json, re
import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(50_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get("MASTR_SRC", os.path.join(BASE, "data")).split(";")
ONLY = {t for t in os.environ.get("MASTR_TABLES", "").split(",") if t}
SCHEMA = os.environ.get("MASTR_SCHEMA", "public")
LIMIT = int(os.environ.get("MASTR_LIMIT", "0")) or None
DSN = dict(host="127.0.0.1", port=int(os.environ.get("MASTR_PORT", "55432")),
           dbname="mastr", user="riddle", password="riddle")

colmap = json.load(open(os.path.join(BASE, "mapping", "generators", "mastr_colmap.json"),
                        encoding="utf-8"))
CM = {}
for k, v in colmap.items():
    t, c = k.split("|", 1)
    CM.setdefault(t, {})[c] = v

sql = open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read()
TYPES, DDL, IDX = {}, {}, {}
for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", sql, re.S):
    d = {}
    for line in m.group(2).split("\n"):
        line = line.strip().rstrip(",")
        mm = re.match(r"(\w+)\s+(.+)$", line)
        if mm and not line.startswith("--"):
            d[mm.group(1)] = mm.group(2).strip()
    TYPES[m.group(1)] = d
    DDL[m.group(1)] = m.group(0)
for m in re.finditer(r"CREATE INDEX (\w+) ON (\w+) \((\w+)\);", sql):
    IDX.setdefault(m.group(2), []).append((m.group(1), m.group(3)))

TRUE = {"true", "1", "1.0", "ja", "yes", "wahr"}
FALSE = {"false", "0", "0.0", "nein", "no", "falsch"}


def conv(val, typ):
    v = (val or "").strip()
    if not v:
        return None
    if typ.startswith("BOOLEAN"):
        lv = v.lower()
        if lv in TRUE: return "t"
        if lv in FALSE: return "f"
        return None
    if typ.startswith("NUMERIC"):
        try:
            return str(float(v.replace(",", ".")))
        except ValueError:
            return None
    if typ.startswith("TIMESTAMP"):
        return v if re.match(r"^\d{4}-\d{2}-\d{2}", v) else None
    return v


files = {}
for d in SRC:
    if not os.path.isdir(d):
        continue
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".csv"):
            t = fn.replace("bnetza_mastr_", "").replace("_raw.csv", "").replace(".csv", "")
            if f"mastr_{t}" in TYPES and t in CM and (not ONLY or t in ONLY):
                files[t] = os.path.join(d, fn)
if ONLY - set(files):
    sys.exit(f"no CSV for: {sorted(ONLY - set(files))}")

conn = psycopg2.connect(**DSN); conn.autocommit = False
cur = conn.cursor()
cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
cur.execute(f'SET search_path TO "{SCHEMA}"')
targets_tabs = [f"mastr_{t}" for t in files] if ONLY else list(TYPES)
for tab in targets_tabs:
    cur.execute(f"DROP TABLE IF EXISTS {tab} CASCADE")
    cur.execute(DDL[tab])
conn.commit()
print(f"[OK] schema {SCHEMA}: {len(targets_tabs)} tables (re)created")

total = 0
for t, path in sorted(files.items()):
    tab = f"mastr_{t}"
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.reader(f)
        hdr = next(r)
        idx = {h: i for i, h in enumerate(hdr)}
        targets = [(c, CM[t][c]) for c in hdr if c in CM[t]]
        sqlcols = [sc for _, sc in targets]
        types = [TYPES[tab][sc] for sc in sqlcols]
        copy = f"COPY {tab} ({','.join(sqlcols)}) FROM STDIN WITH (FORMAT csv)"
        buf, w, n = io.StringIO(), None, 0
        w = csv.writer(buf, lineterminator="\n")
        for row in r:
            n += 1
            if LIMIT and n > LIMIT:
                break
            w.writerow([conv(row[idx[c]] if idx[c] < len(row) else "", ty)
                        for (c, _), ty in zip(targets, types)])
            if n % 50000 == 0:
                buf.seek(0); cur.copy_expert(copy, buf)
                buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n")
        buf.seek(0); cur.copy_expert(copy, buf)
    for iname, icol in IDX.get(tab, []):
        cur.execute(f"CREATE INDEX {iname} ON {tab} ({icol})")
    cur.execute(f"ANALYZE {tab}")
    conn.commit()
    cur.execute(f"SELECT COUNT(*) FROM {tab}")
    c = cur.fetchone()[0]
    total += c
    print(f"   {tab:38s} {c:>10,} rows ({len(sqlcols)} columns)", flush=True)

print(f"\n[OK] total {total:,} rows into schema {SCHEMA}")
cur.close(); conn.close()
