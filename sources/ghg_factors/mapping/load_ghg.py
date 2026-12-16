# -*- coding: utf-8 -*-
"""Loads DEFRA and EPA emission factors into a shared schema."""
import sys, os, re
import openpyxl
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # sources/ghg_factors
D = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="ghg", user="riddle", password="riddle")

conn = psycopg2.connect(**DSN); cur = conn.cursor()
for t in ["ghg_gwp", "ghg_factor", "ghg_registry"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
conn.commit()

execute_batch(cur, "INSERT INTO ghg_registry VALUES (%s,%s,%s,%s,%s,%s)", [
    ("DEFRA", "UK Government GHG Conversion Factors for Company Reporting",
     "UK Department for Energy Security and Net Zero (DESNZ) / DEFRA", 2026,
     "Open Government Licence v3.0",
     "https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting"),
    ("EPA", "GHG Emission Factors Hub",
     "US Environmental Protection Agency", 2025,
     "Public Domain (17 U.S.C. 105)",
     "https://www.epa.gov/climateleadership/ghg-emission-factors-hub"),
], 10)
conn.commit()
print("[OK] Schema + Registries")


def gas_of(unit):
    """'kg CO2e of CH4 per unit' -> CH4 ; 'kg CO2e' -> CO2e"""
    if not unit:
        return None
    m = re.search(r"\bof\s+([A-Za-z0-9]+)", str(unit))
    if m:
        return m.group(1)
    m = re.search(r"(CO2e|CO2|CH4|N2O|SF6|NF3|HFC[- ]?\w*|PFC\w*)", str(unit), re.I)
    return m.group(1) if m else None


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


# DEFRA
# Flat file version 1.2 (republished 2026-07-31; 125 values that v1.1 of
# 2026-06-11 reported as 0 are blank).
p = os.path.join(D, "defra_ghg_conversion_factors_2026_flat_v1.2.xlsx")
wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
ws = wb["Factors by Category"]
rows = list(ws.iter_rows(values_only=True))
wb.close()

# find the header row (the row containing 'ID' and 'Scope')
hdr_i = None
for i, r in enumerate(rows[:20]):
    vals = [str(x).strip() if x is not None else "" for x in r]
    if "ID" in vals and "Scope" in vals:
        hdr_i = i
        hdr = vals
        break
if hdr_i is None:
    raise SystemExit("DEFRA header row not found")
idx = {h: j for j, h in enumerate(hdr) if h}
print(f"[DEFRA] header in row {hdr_i}: {[h for h in hdr if h]}")

def cell(r, name):
    j = idx.get(name)
    if j is None or j >= len(r):
        return None
    v = r[j]
    return str(v).strip() if isinstance(v, str) else v

defra = []
for r in rows[hdr_i + 1:]:
    sid = cell(r, "ID")
    if not sid:
        continue
    unit = cell(r, "GHG/Unit")
    defra.append(("DEFRA", str(sid), cell(r, "Scope"), cell(r, "Level 1"),
                  cell(r, "Level 2"), cell(r, "Level 3"), cell(r, "Level 4"),
                  cell(r, "Column Text"), cell(r, "UOM"), unit,
                  gas_of(unit), num(cell(r, "Value") or cell(r, "GHG Conversion Factor 2026"))))

execute_batch(cur, """INSERT INTO ghg_factor
    (registry_code,source_ref,scope,level_1,level_2,level_3,level_4,column_text,
     activity_unit,ghg_unit,target_gas,value) VALUES (""" + ",".join(["%s"]*12) + ")",
              defra, 2000)
conn.commit()
print(f"[OK] DEFRA: {len(defra):,} factors")

# EPA: positional parser per table.
# Each EPA table has its own layout. A generic parser would read a single model
# year as a number, take header cells for factors (Model Year = 1975), and lose
# the vehicle type of Tables 3-5, the column group of Table 6 (total output vs.
# non-baseload), the unit columns of Tables 2/8/10 and the table unit of Table 9;
# the GWP Tables 11/12 are not emission factors. Each table is therefore parsed
# by position.
GAS_FORMULAS = {"CO2", "CH4", "N2O", "SF6", "NF3"}


def _s(v):
    return str(v).strip() if v is not None else ""


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def _gas_of(unit):
    if not unit:
        return None
    m = re.search(r"\bof\s+([A-Za-z0-9]+)", str(unit))
    if m:
        return m.group(1)
    m = re.search(r"(CO2e|CO2|CH4|N2O|SF6|NF3|HFC[- ]?\w*|PFC\w*)", str(unit), re.I)
    return m.group(1) if m else None


def _end(r):
    t = _s(r[2]) if len(r) > 2 else ""
    return (t.lower().startswith(("source", "notes", "note:")) or
            (len(r) > 1 and _s(r[1]).lower().startswith("table")))


def parse_epa(erows):
    tables = {}
    for i, r in enumerate(erows):
        if len(r) > 2 and _s(r[1]).lower().startswith("table ") and _s(r[2]):
            tables[_s(r[1])] = (i, _s(r[2]))
    get = lambda r, j: r[j] if j < len(r) else None
    out, gwps = {}, []

    def add(i, j, **kw):
        kw["value"] = _num(get(erows[i], j))
        kw.setdefault("target_gas", _gas_of(kw.get("ghg_unit")))
        out[(i, j)] = kw

    def rows_after(start):
        for i in range(start + 1, len(erows)):
            r = erows[i]
            if not any(_s(x) for x in r):
                continue
            if _end(r):
                return
            yield i, r

    def header_row(t0, key):
        for i in range(t0 + 1, t0 + 6):
            if key in [_s(x) for x in erows[i]]:
                return i
        raise ValueError(key)

    # Table 1: fuel groups as sub-headings, unit row below the header
    t0, title = tables["Table 1"]
    h = header_row(t0, "Fuel Type"); u = h + 1
    group = None
    for i, r in rows_after(u):
        vals = [j for j in range(3, 10) if _num(get(r, j)) is not None]
        texts = [_s(get(r, j)) for j in range(3, 10) if _s(get(r, j))]
        if not vals and _s(get(r, 2)) == "Fuel Type":
            h = i          # repeated header of a further section
            continue
        if not vals and texts and any(" per " in t for t in texts):
            u = i          # unit row of the section (short ton / scf / gallon)
            continue
        if not vals:
            group = _s(r[2]) or group
            continue
        for j in vals:
            add(i, j, level_1=title, level_2=group, level_3=_s(r[2]), level_4=_s(erows[h][j]),
                column_text=None, activity_unit=None, ghg_unit=_s(erows[u][j]))
    # Table 2: value column + unit column
    t0, title = tables["Table 2"]
    h = header_row(t0, "Fuel Type")
    for i, r in rows_after(h):
        if _num(get(r, 3)) is not None:
            add(i, 3, level_1=title, level_2=None, level_3=_s(r[2]), level_4=None, column_text=None,
                activity_unit=_s(get(r, 4)) or None, ghg_unit=_s(erows[h][3]))
    # Table 3: vehicle type (carried forward, two-line labels) x model year
    t0, title = tables["Table 3"]
    h = header_row(t0, "Vehicle Type"); veh = None
    for i, r in rows_after(h):
        v = _s(get(r, 2))
        if v:
            veh = (veh + " " + v) if v.startswith("(") and veh else v
        for j in (4, 5):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=veh, level_3=_s(get(r, 3)), level_4=_s(erows[h][j]),
                    column_text=None, activity_unit=None, ghg_unit=_s(erows[h][j]))
    # Table 4: vehicle type x fuel type (both carried forward) x model year
    t0, title = tables["Table 4"]
    h = header_row(t0, "Vehicle Type"); veh = fuel = None
    for i, r in rows_after(h):
        if _s(get(r, 2)):
            veh = _s(get(r, 2))
        if _s(get(r, 3)):
            fuel = _s(get(r, 3))
        for j in (5, 6):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=veh, level_3=fuel, level_4=_s(erows[h][j]),
                    column_text=_s(get(r, 4)) or None, activity_unit=None, ghg_unit=_s(erows[h][j]))
    # Table 5: vehicle type (carried forward) x fuel type
    t0, title = tables["Table 5"]
    h = header_row(t0, "Vehicle Type"); veh = None
    for i, r in rows_after(h):
        if _s(get(r, 2)):
            veh = _s(get(r, 2))
        for j in (4, 5):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=veh, level_3=_s(get(r, 3)), level_4=_s(erows[h][j]),
                    column_text=None, activity_unit=None, ghg_unit=_s(erows[h][j]))
    # Table 6: eGRID subregions, two column groups (total output / non-baseload)
    t0, title = tables["Table 6"]
    h = header_row(t0, "eGRID Subregion Acronym"); g = h - 1; u = h + 1
    grp = {}
    cur = None
    for j in range(4, 10):
        cur = _s(get(erows[g], j)) or cur
        grp[j] = cur
    # Grid gross loss: one column without a group heading and without a unit row;
    # the values are fractions although the heading says "(%)" (0.042 = 4.2 %).
    loss = [_s(x) for x in erows[h]].index("Grid Gross Loss (%)")
    for i, r in rows_after(u):
        for j in range(4, 10):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=grp[j], level_3=_s(r[2]), level_4=_s(erows[h][j]),
                    column_text=_s(get(r, 3)) or None, activity_unit=None, ghg_unit=_s(erows[u][j]))
        if _num(get(r, loss)) is not None:
            add(i, loss, level_1=title, level_2=None, level_3=_s(r[2]), level_4=_s(erows[h][loss]),
                column_text=_s(get(r, 3)) or None, activity_unit=None, ghg_unit=None, target_gas=None)
    # Table 7: steam and heat
    t0, title = tables["Table 7"]
    for i in range(t0 + 1, t0 + 4):
        if _s(get(erows[i], 3)).startswith("CO2 Factor"):
            h = i
            break
    for i, r in rows_after(h):
        for j in (3, 4, 5):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=None, level_3=_s(r[2]), level_4=_s(erows[h][j]),
                    column_text=None, activity_unit=None, ghg_unit=_s(erows[h][j]))
    # Tables 8 and 10: vehicle type, three gases, unit column
    for tn in ("Table 8", "Table 10"):
        t0, title = tables[tn]
        h = header_row(t0, "Vehicle Type")
        for i, r in rows_after(h):
            for j in (3, 4, 5):
                if _num(get(r, j)) is not None:
                    add(i, j, level_1=title, level_2=None, level_3=_s(r[2]), level_4=_s(erows[h][j]),
                        column_text=None, activity_unit=_s(get(r, 6)) or None, ghg_unit=_s(erows[h][j]))
    # Table 9: waste, one unit for the whole table, columns = treatment
    t0, title = tables["Table 9"]
    h = header_row(t0, "Material"); unit = _s(get(erows[h - 1], 3))
    for i, r in rows_after(h):
        for j in range(3, 9):
            if _num(get(r, j)) is not None:
                add(i, j, level_1=title, level_2=None, level_3=_s(r[2]), level_4=_s(erows[h][j]),
                    column_text=None, activity_unit=None, ghg_unit=unit, target_gas="CO2e")
    # Tables 11 and 12: global warming potentials (not emission factors)
    t0, _ = tables["Table 11"]
    h = header_row(t0, "100-Year GWP")
    for i, r in rows_after(h):
        name, formula, val = _s(get(r, 2)), _s(get(r, 3)).replace("\xa0", "").strip(), _num(get(r, 4))
        if val is not None:
            gwps.append((formula if formula in GAS_FORMULAS else name.replace("\xa0", "").strip(), val))
    t0, _ = tables["Table 12"]
    h = header_row(t0, "ASHRAE #")
    for i, r in rows_after(h):
        if _num(get(r, 3)) is not None:
            gwps.append((_s(get(r, 2)), _num(get(r, 3))))
    return out, gwps


p = os.path.join(D, "epa_ghg_emission_factors_hub_2025.xlsx")
wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
erows = [list(r) for r in wb["Emission Factors Hub"].iter_rows(values_only=True)]
wb.close()
cells, gwp_tab = parse_epa(erows)
epa = [("EPA", None, None, f["level_1"], f["level_2"], f["level_3"], f["level_4"],
        f["column_text"], f["activity_unit"], f["ghg_unit"], f["target_gas"], f["value"])
       for _, f in sorted(cells.items())]
# GWP: the two-cell header table (CH4, N2O) plus Tables 11 and 12
gwps = []
for r in erows[:12]:
    filled = [v for v in r if v is not None and str(v).strip()]
    if len(filled) == 2 and str(filled[0]).strip() in GAS_FORMULAS and num(filled[1]) is not None:
        gwps.append(("EPA", str(filled[0]).strip(), num(filled[1])))
seen = {g for _, g, _ in gwps}
gwps += [("EPA", g, v) for g, v in gwp_tab if g not in seen]

execute_batch(cur, """INSERT INTO ghg_factor
    (registry_code,source_ref,scope,level_1,level_2,level_3,level_4,column_text,
     activity_unit,ghg_unit,target_gas,value) VALUES (""" + ",".join(["%s"]*12) + ")",
              epa, 2000)
execute_batch(cur, "INSERT INTO ghg_gwp VALUES (%s,%s,%s)", gwps, 20)
conn.commit()
print(f"[OK] EPA: {len(epa):,} factors, {len(gwps)} GWPs")

cur.execute("SELECT registry_code, COUNT(*) FROM ghg_factor GROUP BY 1 ORDER BY 1")
for reg, n in cur.fetchall():
    print(f"     {reg}: {n:,}")
cur.execute("ANALYZE"); conn.commit()
cur.close(); conn.close()
print("[OK] done")
