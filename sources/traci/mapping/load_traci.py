# -*- coding: utf-8 -*-
"""Loads the TRACI JSON-LD export, normalised, into Postgres."""
import zipfile, json, sys, os, re
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # sources/traci
Z = os.path.join(BASE, "data", "traci22_fedefl13_jsonld.zip")
DSN = dict(host="127.0.0.1", port=55432, dbname="traci", user="riddle", password="riddle")

z = zipfile.ZipFile(Z)

def ts(v):
    s = str(v) if v else ""
    return s if re.match(r"^\d{4}-\d{2}-\d{2}", s) else None

def ref(d, k):
    v = d.get(k)
    return v.get("@id") if isinstance(v, dict) else None

def rname(d, k):
    v = d.get(k)
    return v.get("name") if isinstance(v, dict) else None

conn = psycopg2.connect(**DSN); cur = conn.cursor()
for t in ["lcia_factor", "lcia_category", "lcia_method", "lcia_location", "lcia_source"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
conn.commit()
print("[OK] Schema created")

def files(folder):
    return [n for n in z.namelist() if n.startswith(folder + "/") and n.endswith(".json")]

# Method
methods, cat2method = [], {}
for n in files("lcia_methods"):
    m = json.loads(z.read(n))
    methods.append((m["@id"], m.get("name"), m.get("description"), m.get("version"),
                    ts(m.get("lastChange")), ref(m, "source")))
    for c in m.get("impactCategories", []) or []:
        if c.get("@id"):
            cat2method[c["@id"]] = m["@id"]
execute_batch(cur, "INSERT INTO lcia_method VALUES (%s,%s,%s,%s,%s,%s)", methods, 10)

# Locations / sources
locs = []
for n in files("locations"):
    l = json.loads(z.read(n))
    locs.append((l["@id"], l.get("name"), l.get("code"), l.get("category"),
                 l.get("description"), l.get("latitude"), l.get("longitude")))
execute_batch(cur, "INSERT INTO lcia_location VALUES (%s,%s,%s,%s,%s,%s,%s)", locs, 200)

def year(v):
    try:
        return int(str(v)[:4])
    except (TypeError, ValueError):
        return None

srcs = []
for n in files("sources"):
    s = json.loads(z.read(n))
    srcs.append((s["@id"], s.get("name"), s.get("description"),
                 s.get("textReference"), year(s.get("year")), s.get("url")))
execute_batch(cur, "INSERT INTO lcia_source VALUES (%s,%s,%s,%s,%s,%s)", srcs, 50)
conn.commit()
print(f"[OK] methods={len(methods)}  locations={len(locs)}  sources={len(srcs)}")

# Categories + factors
cats, facs = [], []
total = 0
for n in files("lcia_categories"):
    c = json.loads(z.read(n))
    cats.append((c["@id"], cat2method.get(c["@id"]), c.get("name"), c.get("category"),
                 c.get("description"), c.get("refUnit"), c.get("direction"),
                 c.get("version"), ts(c.get("lastChange"))))
    for f in c.get("impactFactors", []) or []:
        fl = f.get("flow") or {}
        if not fl.get("@id"):
            continue
        total += 1
        facs.append((c["@id"], fl["@id"], fl.get("name"), fl.get("category"),
                     f.get("value"), ref(f, "unit"), rname(f, "unit"),
                     ref(f, "flowProperty"), rname(f, "flowProperty"), ref(f, "location")))
    if len(facs) >= 50000:
        execute_batch(cur,
            "INSERT INTO lcia_factor (category_id,flow_id,flow_name,flow_category,value,"
            "unit_id,unit_name,flow_property_id,flow_property_name,location_id) "
            "VALUES (" + ",".join(["%s"]*10) + ")", facs, 5000)
        conn.commit(); facs.clear()

execute_batch(cur, "INSERT INTO lcia_category VALUES (" + ",".join(["%s"]*9) + ")", cats, 20)
if facs:
    execute_batch(cur,
        "INSERT INTO lcia_factor (category_id,flow_id,flow_name,flow_category,value,"
        "unit_id,unit_name,flow_property_id,flow_property_name,location_id) "
        "VALUES (" + ",".join(["%s"]*10) + ")", facs, 5000)
conn.commit()
cur.execute("SELECT COUNT(*) FROM lcia_factor")
print(f"[OK] categories={len(cats)}  factors={cur.fetchone()[0]:,}")

cur.execute("ANALYZE"); conn.commit()
cur.close(); conn.close()
print("[OK] done")
