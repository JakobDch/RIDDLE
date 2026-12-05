# -*- coding: utf-8 -*-
"""Load the USLCI JSON-LD export (release v1.2026-06.0), normalised, into PostgreSQL.

Sources
  data/uslci_jsonld.zip          the repository export (all object folders except
                                 currencies/ and the one global parameter)
  data/elci_library_objects.json the objects the export references but does not
                                 contain, taken from the openLCA library
                                 U.S._electricity_baseline_v1.2026-06.0
                                 (see extract_library_objects.py); loaded into the
                                 same tables with library = <library id>

The whole load runs in one transaction (DDL included), so a live Ontop endpoint
sees either the old or the new database, never a partial one.
"""
import json
import os
import re
import sys
import zipfile

import psycopg2
from psycopg2.extras import execute_values

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.normpath(os.path.join(HERE, ".."))
Z = os.path.join(BASE, "data", "uslci_jsonld.zip")
LIB = os.path.join(BASE, "data", "elci_library_objects.json")
DSN = dict(host="127.0.0.1", port=55432, dbname=os.environ.get("USLCI_DB", "uslci"),
           user="riddle", password="riddle")

z = zipfile.ZipFile(Z)
lib = json.load(open(LIB, encoding="utf-8"))
LIB_ID = lib["library"]
libobj = lib["objects"]


def load(folder):
    """Repository objects of one folder, plus the library objects of that folder."""
    out = []
    for n in z.namelist():
        if n.startswith(folder + "/") and n.count("/") == 1 and n.endswith(".json"):
            try:
                out.append((json.loads(z.read(n)), None))
            except json.JSONDecodeError:
                pass
    out += [(o, LIB_ID) for o in libobj.get(folder, [])]
    return out


def ts(v):
    if not v:
        return None
    s = str(v)
    return s if re.match(r"^\d{4}-\d{2}-\d{2}", s) else None


def ref(d, key):
    v = d.get(key)
    return v.get("@id") if isinstance(v, dict) else None


def refname(d, key):
    v = d.get(key)
    return v.get("name") if isinstance(v, dict) else None


def year(v):
    try:
        return int(str(v)[:4])
    except (TypeError, ValueError):
        return None


def insert(cur, table, rows, ncols):
    if rows:
        execute_values(cur, f"INSERT INTO {table} VALUES %s", rows, page_size=2000,
                       template="(" + ",".join(["%s"] * ncols) + ")")
    counts[table] = counts.get(table, 0) + len(rows)


counts = {}
conn = psycopg2.connect(**DSN)
cur = conn.cursor()
for t in ["lci_allocation_factor", "lci_parameter",
          "lci_process_source", "lci_flow_property_factor", "lci_exchange",
          "lci_source", "lci_actor", "lci_location", "lci_unit",
          "lci_flow_property", "lci_flow", "lci_process"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())

# Flows
frows, fprops, seen_fp = [], [], set()
for f, lb in load("flows"):
    syn = f.get("synonyms")
    frows.append((f["@id"], f.get("name"), f.get("category"), f.get("description"),
                  f.get("flowType"), f.get("isInfrastructureFlow"), f.get("cas"),
                  f.get("formula"), "; ".join(syn) if isinstance(syn, list) else syn,
                  None, f.get("version"), ts(f.get("lastChange")), lb))
    for fp in f.get("flowProperties", []) or []:
        pid = ref(fp, "flowProperty")
        if pid and (f["@id"], pid) not in seen_fp:
            seen_fp.add((f["@id"], pid))
            fprops.append((f["@id"], pid, fp.get("conversionFactor"),
                           bool(fp.get("isRefFlowProperty"))))
insert(cur, "lci_flow", frows, 13)
insert(cur, "lci_flow_property_factor", fprops, 4)

# Flow properties / unit groups
fps = load("flow_properties")
fp_rows = [(p["@id"], p.get("name"), p.get("category"), p.get("description"),
            p.get("flowPropertyType"), ref(p, "unitGroup"), lb) for p, lb in fps]
# The repository exports only one unit group (currencies); the library supplies
# the unit groups referenced by the loaded flow properties. The other units in
# use are only embedded in the exchanges and are collected there (below).
units = []
for ug, lb in load("unit_groups"):
    for u in ug.get("units", []) or []:
        units.append((u["@id"], ug["@id"], ug.get("name"), u.get("name"),
                      u.get("description"), u.get("conversionFactor"),
                      bool(u.get("isRefUnit")), lb))

# Locations / actors / sources
insert(cur, "lci_location",
       [(l["@id"], l.get("name"), l.get("code"), l.get("category"),
         l.get("description"), l.get("latitude"), l.get("longitude"), lb)
        for l, lb in load("locations")], 8)
# email/telephone/telefax are not loaded (personal data)
insert(cur, "lci_actor",
       [(a["@id"], a.get("name"), a.get("category"), a.get("description"),
         a.get("country"), a.get("city"), a.get("zipCode"),
         a.get("address"), a.get("website"), lb) for a, lb in load("actors")], 10)
insert(cur, "lci_source",
       [(s["@id"], s.get("name"), s.get("category"), s.get("description"),
         s.get("textReference"), year(s.get("year")), s.get("url"), lb)
        for s, lb in load("sources")], 8)

# Processes, exchanges, parameters, allocation factors
prows, exrows, psrc, par_rows, af_rows = [], [], [], [], []
flow_refunit, embedded_units, embedded_fprops = {}, {}, {}
seen_ex, seen_ps = set(), set()
for p, lb in load("processes"):
    pid = p["@id"]
    doc = p.get("processDocumentation") or {}
    prows.append((
        pid, p.get("name"), p.get("category"), p.get("description"),
        p.get("processType"), p.get("isInfrastructureProcess"),
        ref(p, "location"), p.get("defaultAllocationMethod"),
        p.get("version"), ts(p.get("lastChange")),
        ts(doc.get("validFrom")), ts(doc.get("validUntil")), ts(doc.get("creationDate")),
        doc.get("technologyDescription"), doc.get("geographyDescription"),
        doc.get("timeDescription"), doc.get("intendedApplication"),
        doc.get("inventoryMethodDescription"), doc.get("completenessDescription"),
        doc.get("dataSelectionDescription"), doc.get("dataTreatmentDescription"),
        doc.get("samplingDescription"), doc.get("restrictionsDescription"),
        doc.get("isCopyrightProtected"),
        ref(doc, "dataGenerator"), ref(doc, "dataDocumentor"), ref(doc, "publication"), lb))
    for s in doc.get("sources", []) or []:
        sid = s.get("@id") if isinstance(s, dict) else None
        if sid and (pid, sid) not in seen_ps:
            seen_ps.add((pid, sid))
            psrc.append((pid, sid))
    for e in p.get("exchanges", []) or []:
        fl = e.get("flow") or {}
        fid = fl.get("@id")
        if fid and fl.get("refUnit"):
            flow_refunit[fid] = fl["refUnit"]
        uid, uname = ref(e, "unit"), refname(e, "unit")
        if uid and uname:
            embedded_units[uid] = uname
        fpid, fpname = ref(e, "flowProperty"), refname(e, "flowProperty")
        if fpid and fpname:
            embedded_fprops[fpid] = fpname
        # exchanges without internalId or duplicate (process, internalId): none in
        # this release, kept as a guard
        if e.get("internalId") is None or (pid, e["internalId"]) in seen_ex:
            continue
        seen_ex.add((pid, e["internalId"]))
        unc = e.get("uncertainty") or {}
        exrows.append((
            pid, e.get("internalId"), fid, e.get("isInput"),
            bool(e.get("isQuantitativeReference")), bool(e.get("isAvoidedProduct")),
            e.get("amount"), e.get("amountFormula"),
            uid, uname, fpid, fpname,
            ref(e, "defaultProvider"), e.get("description"), e.get("dqEntry"),
            # openLCA writes geomMean/geomSd (log-normal), minimum/mode/maximum
            # (triangle, uniform) and mean/sd (normal)
            unc.get("distributionType"), unc.get("mean"), unc.get("sd"),
            unc.get("geomMean"), unc.get("geomSd"), unc.get("minimum"),
            unc.get("mode"), unc.get("maximum")))
    for q in p.get("parameters", []) or []:
        par_rows.append((pid, q["name"], q.get("description"), q.get("isInputParameter"),
                         q.get("value"), q.get("formula")))
    for n, a in enumerate(p.get("allocationFactors", []) or [], start=1):
        ex = a.get("exchange") or {}
        af_rows.append((pid, n, (a.get("allocationType") or "").replace("_ALLOCATION", "") or None,
                        ref(a, "product"), a.get("value"), ex.get("internalId")))

insert(cur, "lci_process", prows, 28)
insert(cur, "lci_exchange", exrows, 23)
insert(cur, "lci_process_source", psrc, 2)
insert(cur, "lci_parameter", par_rows, 6)
insert(cur, "lci_allocation_factor", af_rows, 6)

# reference unit of each flow, from the flow objects embedded in exchanges
cur.execute("CREATE TEMP TABLE t_refunit (flow_id VARCHAR(60), ref_unit VARCHAR(60)) ON COMMIT DROP")
execute_values(cur, "INSERT INTO t_refunit VALUES %s", list(flow_refunit.items()), page_size=5000)
cur.execute("UPDATE lci_flow f SET ref_unit = t.ref_unit FROM t_refunit t WHERE t.flow_id = f.flow_id")

# units: those of the loaded unit groups, then those only embedded in exchanges
known = {u[0] for u in units}
extra_u = [(uid, None, None, nm, None, None, None, None)
           for uid, nm in embedded_units.items() if uid not in known]
insert(cur, "lci_unit", units + extra_u, 8)
# flow properties: files, then those only embedded in exchanges
known_fp = {r[0] for r in fp_rows}
extra_fp = [(i, nm, None, None, None, None, None)
            for i, nm in embedded_fprops.items() if i not in known_fp]
insert(cur, "lci_flow_property", fp_rows + extra_fp, 7)

cur.execute("ANALYZE")
conn.commit()
cur.close()
conn.close()
for t, n in counts.items():
    print(f"[OK] {t:28s} {n:>8,}")
print(f"     units from unit groups {len(units)}, only embedded {len(extra_u)}; "
      f"flow properties from files {len(fp_rows)}, only embedded {len(extra_fp)}; "
      f"flows with reference unit {len(flow_refunit):,}")
