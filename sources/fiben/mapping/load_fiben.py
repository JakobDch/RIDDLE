# -*- coding: utf-8 -*-
"""Loads FIBEN (152 headerless CSVs from data.zip) into Postgres.

All rows are loaded (FIBEN_MAX>0 sets a per-table head cap for quick tests). Rows go in through COPY in batches.

FIBEN_SCHEMA (default: public) selects the target schema. For a live endpoint,
load into a staging schema and swap it in afterwards, so the endpoint never
sees a half-loaded database:
    FIBEN_SCHEMA=fiben_stage python load_fiben.py
    BEGIN; ALTER SCHEMA public RENAME TO fiben_old;
           ALTER SCHEMA fiben_stage RENAME TO public; COMMIT;
"""
import sys, os, re, io, csv, zipfile, time, datetime, collections
import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(50_000_000)

B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # sources/fiben
DSN = dict(host="127.0.0.1", port=55432, dbname="fiben", user="riddle", password="riddle")
MAX_ROWS = int(os.environ.get("FIBEN_MAX", "0"))        # 0 = all rows
SCHEMA = os.environ.get("FIBEN_SCHEMA", "public")
BATCH = int(os.environ.get("FIBEN_BATCH", "50000"))     # rows per COPY

sqltext = open(os.path.join(B, "data", "FIBEN.sql"), encoding="utf-8",
               errors="replace").read()

# DB2 -> Postgres.
# Postgres truncates identifiers at 63 characters; 6 FIBEN table names are
# longer and 4 of them collide after truncation (all SHAREBASEDCOMPENSATION...
# OPTION*). Too long names are therefore shortened deterministically: first 54
# characters + "_" + 8-character hash of the original. The map is written as
# JSON so that the R2RML generator uses the same names.
import hashlib, json as _json
NAME_MAP = {}
def shorten(name):
    if len(name) <= 63:
        return name
    short = name[:54] + "_" + hashlib.md5(name.encode()).hexdigest()[:8]
    NAME_MAP[name] = short
    return short

ddl = []
for line in sqltext.split("\n"):
    s = line.strip()
    if not s.upper().startswith("CREATE TABLE"):
        continue
    s = re.sub(r"\bCHARACTER\s*\((\d+)\)", r"VARCHAR(\1)", s, flags=re.I)
    # shorten all too long identifiers (tables and columns) consistently,
    # including their repetition in the PRIMARY KEY clause
    for long in sorted(set(re.findall(r"\b\w{64,}\b", s)), key=len, reverse=True):
        s = s.replace(long, shorten(long))
    ddl.append(s)

tables = {}
for s in ddl:
    m = re.match(r"CREATE TABLE (\w+)\s*\((.*)\);?$", s, re.I)
    if not m:
        continue
    name, body = m.group(1), m.group(2)
    parts, depth, cur = [], 0, ""
    for ch in body:
        if ch == "(": depth += 1
        if ch == ")": depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip(): parts.append(cur.strip())
    cols = []
    for p in parts:
        if p.upper().startswith(("PRIMARY KEY", "FOREIGN KEY", "CONSTRAINT", "UNIQUE")):
            continue
        cm = re.match(r"(\w+)\s+(.+)$", p)
        if cm: cols.append((cm.group(1), cm.group(2)))
    tables[name] = cols

conn = psycopg2.connect(**DSN); conn.autocommit = True
cur = conn.cursor()
cur.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
cur.execute(f"SET search_path TO {SCHEMA}")
cur.execute("SET maintenance_work_mem = '32MB'")
for t in tables:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
for s in ddl:
    try:
        cur.execute(s)
    except Exception as e:
        print("DDL error:", s[:70], type(e).__name__)
print(f"[OK] {len(tables)} tables created in schema {SCHEMA}")
conn.autocommit = False

_json.dump(NAME_MAP, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "generators", "fiben_namemap.json"), "w"), indent=1)
print(f"[OK] {len(NAME_MAP)} too long identifiers shortened")

z = zipfile.ZipFile(os.path.join(B, "data", "data.zip"))
byname = {os.path.basename(i.filename).upper(): i for i in z.infolist()
          if i.filename.endswith(".csv") and "__MACOSX" not in i.filename}
# shortened table names -> CSV file names
REV = {v: k for k, v in NAME_MAP.items()}

FAIL = collections.Counter()      # (table, column) -> values that became NULL

def conv(v, ty):
    v = (v or "").strip()
    if not v or v.upper() in ("NULL", "\\N"):
        return None
    t = ty.upper()
    if "BIGINT" in t or "INTEGER" in t:
        try: return int(float(v))
        except ValueError: return False
    if "DOUBLE" in t or "DECIMAL" in t or "NUMERIC" in t:
        try: return float(v)
        except ValueError: return False
    if "TIMESTAMP" in t or "DATE" in t:
        # DB2 format '2011-01-16-00.00.00.000000' -> ISO '2011-01-16 00:00:00'
        m = re.match(r"^(\d{4}-\d{2}-\d{2})-(\d{2})\.(\d{2})\.(\d{2})", v)
        if m:
            return f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}"
        # XBRL metric period dates are written as YYYYMMDD (e.g. 20150930)
        m = re.match(r"^(\d{4})(\d{2})(\d{2})$", v)
        if m:
            try:
                return datetime.date(*map(int, m.groups())).isoformat()
            except ValueError:
                return False
        return v if re.match(r"^\d{4}-\d{2}-\d{2}", v) else False
    return v

def esc(x):
    """Value -> COPY text format."""
    if x is None:
        return "\\N"
    s = str(x)
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))

total = 0
t0 = time.time()
for t, cols in sorted(tables.items()):
    csvname = REV.get(t, t)          # shortened -> original CSV name
    inf = byname.get(csvname.upper() + ".CSV")
    if not inf:
        continue
    colnames = ",".join(c for c, _ in cols)
    # The FIBEN CSVs have no header row; columns follow DDL order (checked on
    # CORPORATION.csv: 1000,7372,237,ACCL,Accelrys -> ID, ISCLASSIFIEDBY,
    # ISDOMICILEDIN, HASTICKERSYMBOL, HASLEGALNAME).
    buf, nbuf, n = io.StringIO(), 0, 0

    def flush():
        global buf, nbuf
        if nbuf:
            buf.seek(0)
            cur.copy_expert(f"COPY {t} ({colnames}) FROM STDIN", buf)
            conn.commit()
        buf, nbuf = io.StringIO(), 0

    with z.open(inf) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
        for row in r:
            n += 1
            if MAX_ROWS and n > MAX_ROWS:
                break
            rec = []
            for i, (c, ty) in enumerate(cols):
                x = conv(row[i] if i < len(row) else None, ty)
                if x is False:
                    FAIL[(t, c)] += 1
                    x = None
                rec.append(esc(x))
            buf.write("\t".join(rec) + "\n")
            nbuf += 1
            if nbuf >= BATCH:
                flush()
    flush()
    cur.execute(f"SELECT COUNT(*) FROM {t}")
    c = cur.fetchone()[0]
    conn.commit()
    total += c
    if c > 0:
        print(f"   {t:46s} {c:>10,}   ({time.time() - t0:6.0f}s)", flush=True)

print(f"\n[OK] total {total:,} rows")
if FAIL:
    print("[WARN] values not convertible -> NULL:")
    for (t, c), k in FAIL.most_common():
        print(f"   {t}.{c}: {k:,}")
else:
    print("[OK] no conversion failures")
conn.autocommit = True
for t in tables:
    cur.execute(f"ANALYZE {t}")
cur.close(); conn.close()
