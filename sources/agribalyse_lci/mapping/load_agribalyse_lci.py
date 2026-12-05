# -*- coding: utf-8 -*-
"""Load the Derby CSV export of AGRIBALYSE 3.2 Core into PostgreSQL.

Input : ../data/derby_export/*.csv  (written by extract_zolca.py)
Output: database `agribalyse_lci` (tables in schema.sql) and
        ../data/agribalyse_lci_counts.json (Derby vs PostgreSQL row counts)

Transformations (all documented in ../MODELING.md):
  * openLCA internal BIGINT keys are replaced by the REF_ID UUIDs; exchanges are
    keyed by (process REF_ID, INTERNAL_ID) like in ../../uslci.
  * category foreign keys become '/'-separated category paths.
  * LAST_CHANGE (epoch milliseconds, 0 = unset) -> TIMESTAMPTZ;
    VERSION (packed long) -> 'MM.mm.uuu' like the openLCA JSON-LD export.
  * DISTRIBUTION_TYPE + PARAMETER1..3 -> named uncertainty columns.
  * empty strings -> NULL.
  * e-mail addresses and labelled telephone/fax numbers inside free-text fields
    are replaced by a marker (personal contact data, same rule as uslci).
  * '[Ciqual code: X]' in the process name -> ciqual_code; '[Dummy]' name
    prefix -> is_placeholder.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(2**31 - 1)

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.join(HERE, "..", "data", "derby_export")
COUNTS_OUT = os.path.join(HERE, "..", "data", "agribalyse_lci_counts.json")
DB = "agribalyse_lci"
PG = dict(host="127.0.0.1", port=55432, user="riddle", password="riddle")


def rd(table):
    """Derby CSV: NULL = empty unquoted field, '' = quoted empty field."""
    with open(os.path.join(EXPORT, table + ".csv"), encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh, quoting=csv.QUOTE_NOTNULL))


# converters
# also matches the comma-obfuscated form 'first,last@domain,asso,fr' found in the source
EMAIL = re.compile(r"[\w.,+-]+@[\w-]+(?:[.,][\w-]+)+")
PHONE = re.compile(r"(?i)\b(telephone|telefax|tel\.?|phone|fax)(\s*:\s*)[+\d][\d ()./+-]{5,}\d")
redactions = {"email": 0, "phone": 0}


def txt(v, redact=False):
    if v is None or v == "":
        return None
    if redact:
        v, n = EMAIL.subn("[e-mail removed]", v)
        redactions["email"] += n
        v, n = PHONE.subn(lambda m: m.group(1) + m.group(2) + "[number removed]", v)
        redactions["phone"] += n
    return v


def flt(v):
    return None if v in (None, "") else float(v)


def boolean(v):
    return None if v in (None, "") else v not in ("0", "false", "FALSE")


def ts_ms(v):
    if v in (None, "", "0"):
        return None
    return dt.datetime.fromtimestamp(int(v) / 1000, tz=dt.timezone.utc).isoformat()


def ts_derby(v):
    return None if v in (None, "") else re.sub(r"\.\d+$", "", v) + "+00"


def version(v):
    if v in (None, ""):
        return None
    n = int(v)
    return f"{(n >> 32) & 0xFFFF:02d}.{(n >> 16) & 0xFFFF:02d}.{n & 0xFFFF:03d}"


UNC = {"1": "LOG_NORMAL_DISTRIBUTION", "2": "NORMAL_DISTRIBUTION",
       "3": "TRIANGLE_DISTRIBUTION", "4": "UNIFORM_DISTRIBUTION"}


def uncertainty(dtype, p1, p2, p3):
    """-> (type, mean, sd, geom_mean, geom_sd, minimum, mode, maximum)"""
    p1, p2, p3 = flt(p1), flt(p2), flt(p3)
    if dtype in (None, "", "0"):
        return (None,) * 8
    t = UNC[dtype]
    if dtype == "1":
        return (t, None, None, p1, p2, None, None, None)
    if dtype == "2":
        return (t, p1, p2, None, None, None, None, None)
    if dtype == "3":
        return (t, None, None, None, None, p1, p2, p3)
    return (t, None, None, None, None, p1, None, p2)


CIQUAL = re.compile(r"\[Ciqual code: ([^\]]+)\]")


# read
derby_counts = {}
for r in rd("derby_counts"):
    derby_counts[r[0].strip()] = int(r[1])

cats = {r[0]: (r[2], r[5]) for r in rd("tbl_categories")}


def path(cid):
    parts, seen = [], set()
    while cid and cid in cats and cid not in seen:
        seen.add(cid)
        name, parent = cats[cid]
        parts.append(name)
        cid = parent
    return "/".join(reversed(parts)) if parts else None


locs = rd("tbl_locations")
loc_ref = {r[0]: r[1] for r in locs}
ugs = rd("tbl_unit_groups")
units = rd("tbl_units")
unit_by_id = {r[0]: r for r in units}
ug_by_id = {r[0]: r for r in ugs}
fps = rd("tbl_flow_properties")
fp_by_id = {r[0]: r for r in fps}
flows = rd("tbl_flows")
flow_by_id = {r[0]: r for r in flows}
fpfs = rd("tbl_flow_property_factors")
fpf_by_id = {r[0]: r for r in fpfs}
procs = rd("tbl_processes")
proc_by_id = {r[0]: r for r in procs}
docs = {r[0]: r for r in rd("tbl_process_docs")}
exchanges = rd("tbl_exchanges")
exch_by_id = {r[0]: r for r in exchanges}
sources = rd("tbl_sources")
src_ref = {r[0]: r[1] for r in sources}
srclinks = rd("tbl_source_links")
params = rd("tbl_parameters")
allocs = rd("tbl_allocation_factors")

dropped = {}

# build rows
# units / unit groups / flow properties
ref_unit_ids = {g[9] for g in ugs if g[9]}
unit_rows = []
for u in units:
    g = ug_by_id.get(u[6])
    unit_rows.append((u[1], g[1] if g else None, g[2] if g else None, txt(u[2]),
                      txt(u[3]), txt(u[5]), flt(u[4]), u[0] in ref_unit_ids))
ug_rows = [(g[1], txt(g[2]), path(g[5]),
            unit_by_id[g[9]][1] if g[9] in unit_by_id else None,
            fp_by_id[g[10]][1] if g[10] in fp_by_id else None) for g in ugs]
fp_rows = [(p[1], txt(p[2]), path(p[5]), txt(p[8], True), txt(p[9]),
            ug_by_id[p[10]][1] if p[10] in ug_by_id else None) for p in fps]

# flows
flow_rows = []
for f in flows:
    rfp = fp_by_id.get(f[14])
    ref_unit = None
    if rfp:
        g = ug_by_id.get(rfp[10])
        if g and g[9] in unit_by_id:
            ref_unit = unit_by_id[g[9]][2]
    flow_rows.append((f[1], txt(f[2]), path(f[5]), txt(f[8], True), txt(f[10]),
                      boolean(f[11]), txt(f[12]), txt(f[13]), txt(f[6]), ref_unit,
                      rfp[1] if rfp else None, loc_ref.get(f[15]) if f[15] else None,
                      version(f[3]), ts_ms(f[4])))
fpf_rows = []
for x in fpfs:
    f = flow_by_id[x[2]]
    fpf_rows.append((f[1], fp_by_id[x[3]][1], flt(x[1]), x[3] == f[14]))

# processes
proc_rows = []
quant_ref = {}
for p in procs:
    d = docs[p[14]]
    m = CIQUAL.search(p[2])
    quant_ref[p[0]] = p[12]
    proc_rows.append((
        p[1], txt(p[2]), path(p[5]), txt(p[8], True), txt(p[9]), boolean(p[11]),
        loc_ref.get(p[13]) if p[13] else None, txt(p[10]), txt(p[6]),
        version(p[3]), ts_ms(p[4]),
        ts_derby(d[19]), txt(d[6], True), txt(d[10], True), txt(d[11], True),
        txt(d[16], True), boolean(d[23]),
        m.group(1).strip() if m else None, p[2].startswith("[Dummy]")))

# exchanges
ex_rows = []
for e in exchanges:
    p = proc_by_id[e[1]]
    fpf = fpf_by_id.get(e[6])
    u = unit_by_id.get(e[4])
    ex_rows.append((
        p[1], int(e[2]), flow_by_id[e[3]][1], boolean(e[5]), e[0] == quant_ref[e[1]],
        boolean(e[9]), flt(e[7]), txt(e[8]), u[1] if u else None, u[2] if u else None,
        fp_by_id[fpf[3]][1] if fpf else None, txt(e[12], True))
        + uncertainty(e[16], e[17], e[18], e[19]))

# locations / sources
loc_rows = [(l[1], txt(l[2]), txt(l[11]), path(l[5]), txt(l[8], True),
             flt(l[10]), flt(l[9])) for l in locs]
src_rows = [(s[1], txt(s[2]), path(s[5]), txt(s[8], True), txt(s[11])) for s in sources]
doc_to_proc = {p[14]: p[1] for p in procs}
ps_rows, n_orphan_links, n_dup_links = set(), 0, 0
for o, s in srclinks:
    if o in doc_to_proc:
        k = (doc_to_proc[o], src_ref[s])
        if k in ps_rows:
            n_dup_links += 1
        ps_rows.add(k)
    else:
        n_orphan_links += 1
ps_rows = sorted(ps_rows)
dropped["TBL_SOURCE_LINKS"] = {
    "rows": n_orphan_links + n_dup_links,
    "reason": f"{n_orphan_links} rows: owner id is not a process documentation (nor any "
              "other exported or LCIA table), link rows left over in the source database; "
              f"{n_dup_links} rows: exact duplicates of another (process, source) link"}

# parameters
par_rows, n_impact, n_orphan_par = [], 0, 0
for a in params:
    if a[11] == "IMPACT":
        n_impact += 1
        continue
    if a[10] not in proc_by_id:
        n_orphan_par += 1
        continue
    if a[14] not in (None, "", "0", "1"):
        raise SystemExit(f"unexpected parameter distribution type {a[14]}")
    u = uncertainty(a[14], a[15], a[16], a[17])
    par_rows.append((a[1], proc_by_id[a[10]][1], txt(a[2]), txt(a[8], True),
                     boolean(a[9]), flt(a[12]), txt(a[13]), u[0], u[3], u[4]))
dropped["TBL_PARAMETERS"] = {
    "rows": n_impact + n_orphan_par,
    "reason": f"{n_impact} parameters of scope IMPACT belong to the bundled LCIA methods "
              f"(not part of the inventory); {n_orphan_par} PROCESS parameters point to "
              "an owner id that exists in no table of the source database"}

# allocation factors
af_rows = []
for a in allocs:
    p = proc_by_id[a[4]]
    xi = None
    if a[6]:
        e = exch_by_id[a[6]]
        assert e[1] == a[4], "allocation factor exchange belongs to another process"
        xi = int(e[2])
    af_rows.append((int(a[0]), p[1], flow_by_id[a[5]][1], txt(a[1]), flt(a[2]),
                    txt(a[3]), xi))

# write
def ensure_db():
    c = psycopg2.connect(dbname="postgres", **PG)
    c.autocommit = True
    cur = c.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,))
    if not cur.fetchone():
        cur.execute(f"CREATE DATABASE {DB}")
        print("[OK] database created:", DB)
    c.close()


def copy(cur, table, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    for r in rows:
        w.writerow(["\\N" if v is None else v for v in r])
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)
    print(f"[OK] {table:26s} {len(rows):>9,}")


ensure_db()
conn = psycopg2.connect(dbname=DB, **PG)
cur = conn.cursor()
TABLES = ["lci_allocation_factor", "lci_parameter", "lci_process_source", "lci_source",
          "lci_location", "lci_flow_property_factor", "lci_unit", "lci_unit_group",
          "lci_flow_property", "lci_exchange", "lci_flow", "lci_process"]
for t in TABLES:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())
copy(cur, "lci_process", proc_rows)
copy(cur, "lci_flow", flow_rows)
copy(cur, "lci_exchange", ex_rows)
copy(cur, "lci_flow_property", fp_rows)
copy(cur, "lci_unit_group", ug_rows)
copy(cur, "lci_unit", unit_rows)
copy(cur, "lci_flow_property_factor", fpf_rows)
copy(cur, "lci_location", loc_rows)
copy(cur, "lci_source", src_rows)
copy(cur, "lci_process_source", ps_rows)
copy(cur, "lci_parameter", par_rows)
copy(cur, "lci_allocation_factor", af_rows)
# Licence: the 142 processes whose description carries
# "Copyright protected data: 3=Restricted ACYVIA" are not republished.
# No other process references them (links run via flows), so nothing dangles.
cur.execute("CREATE TEMP TABLE restricted AS SELECT process_id FROM lci_process "
            "WHERE description ILIKE '%Restricted ACYVIA%'")
for t in ("lci_exchange", "lci_allocation_factor", "lci_parameter",
          "lci_process_source", "lci_process"):
    cur.execute(f"DELETE FROM {t} WHERE process_id IN (SELECT process_id FROM restricted)")
    print(f"restricted ACYVIA: {cur.rowcount} rows removed from {t}")
conn.commit()
cur.execute("ANALYZE")
conn.commit()

# reconcile
PAIRS = {"TBL_PROCESSES": "lci_process", "TBL_EXCHANGES": "lci_exchange",
         "TBL_FLOWS": "lci_flow", "TBL_FLOW_PROPERTIES": "lci_flow_property",
         "TBL_FLOW_PROPERTY_FACTORS": "lci_flow_property_factor", "TBL_UNITS": "lci_unit",
         "TBL_UNIT_GROUPS": "lci_unit_group", "TBL_LOCATIONS": "lci_location",
         "TBL_SOURCES": "lci_source", "TBL_SOURCE_LINKS": "lci_process_source",
         "TBL_PARAMETERS": "lci_parameter", "TBL_ALLOCATION_FACTORS": "lci_allocation_factor"}
report = {"derby": derby_counts, "postgres": {}, "dropped": dropped,
          "redactions": redactions,
          "not_loaded_tables": {
              "TBL_PROCESS_DOCS": "merged into lci_process (1:1)",
              "TBL_CATEGORIES": "resolved into category path columns",
              "TBL_ACTORS": "empty in the source",
              "TBL_DQ_SYSTEMS": "not referenced by any process or exchange",
              "TBL_CURRENCIES": "not referenced by any exchange (no cost data)"}}
ok = True
print()
for d, p in PAIRS.items():
    cur.execute(f"SELECT COUNT(*) FROM {p}")
    n = cur.fetchone()[0]
    report["postgres"][p] = n
    drop = dropped.get(d, {}).get("rows", 0)
    good = derby_counts[d] == n + drop
    ok &= good
    print(f"[{'OK ' if good else 'LOSS'}] {d:26s} derby={derby_counts[d]:>8,}  "
          f"pg={n:>8,}  dropped={drop:,}")
cur.close()
conn.close()
with open(COUNTS_OUT, "w", encoding="utf-8") as fh:
    json.dump(report, fh, indent=2)
print("\nredactions:", redactions)
print("RESULT:", "no unexplained loss" if ok else "UNEXPLAINED DIFFERENCES")
