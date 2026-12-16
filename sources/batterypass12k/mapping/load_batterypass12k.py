# -*- coding: utf-8 -*-
"""Loads BatteryPass-12K (data/batterypass-12K.zip) into PostgreSQL.

Reads the 10,800 passport JSON files and the metadata workbook directly from
the zip (no intermediate CSV). Values whose JSON type varies across files are
stored twice: verbatim (``*_raw``) and parsed (typed column, NULL if unparsable).

Usage:  python load_batterypass12k.py            # PostgreSQL on 127.0.0.1:55432
        python load_batterypass12k.py --port N   # other PostgreSQL port
"""
import argparse
import collections
import datetime as dt
import io
import json
import os
import re
import sys
import zipfile

import openpyxl
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(BASE, "data", "batterypass-12K.zip")
DBNAME = "batterypass12k"

# Country names as printed in the passports -> EU Vocabularies country code
COUNTRIES = {"China": "CHN", "Australia": "AUS", "Chile": "CHL",
             "Zimbabwe": "ZWE", "Indonesia": "IDN", "Argentina": "ARG",
             "Congo": "COD", "Germany": "DEU", "Japan": "JPN",
             "Korea": "KOR", "South Korea": "KOR", "United States": "USA"}

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
     "Nov", "Dec"], 1)}


def s(v):
    if v is None:
        return None
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    t = str(v).strip()
    return t or None


def num(v):
    """Typed numeric or None (strings such as 'not disclosed' -> None)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    if v is None:
        return None
    t = str(v).strip().replace(",", "")
    m = re.match(r"^-?\d+(\.\d+)?$", t)
    return float(t) if m else None


def lifetime_cycles(v):
    """'1200' | 1200 | '2000 cycles' -> 1200/2000; unit is not stated by the source."""
    if v is None:
        return None
    m = re.search(r"\d+", str(v))
    return int(m.group(0)) if m else None


def date_dmy(v):
    """'07 Jan 2024' -> date; also accepts ISO."""
    t = s(v)
    if not t:
        return None
    for fmt in ("%d %b %Y", "%Y-%m-%d", "%d.%m.%Y", "%b %Y"):
        try:
            return dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def month(v):
    t = s(v)
    if not t:
        return None
    m = re.match(r"^([A-Za-z]{3})\w*\s+(\d{4})$", t)
    if m and m.group(1)[:3].title() in MONTHS:
        return dt.date(int(m.group(2)), MONTHS[m.group(1)[:3].title()], 1)
    return date_dmy(t)


def triple(v):
    """[min, nominal, max] -> 3 numbers, None where missing or malformed."""
    if isinstance(v, list) and len(v) == 3:
        return tuple(num(x) for x in v)
    return (None, None, None)


def pair(v):
    if isinstance(v, list) and len(v) == 2:
        return tuple(num(x) for x in v)
    return (None, None)


def slug(name):
    t = re.sub(r"[^A-Za-z0-9]+", "-", name.strip()).strip("-").lower()
    return t or "unnamed"


def read_metadata(z):
    """serial -> dict from the metadata workbook."""
    wb = openpyxl.load_workbook(io.BytesIO(z.read(
        "batterypass_metadata_training_validation_sets_shuffled.xlsx")),
        read_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    header = [str(h) for h in next(rows)]
    meta = {}
    for r in rows:
        d = dict(zip(header, r))
        if d.get("battery_serial_number"):
            meta[str(d["battery_serial_number"])] = d
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=55432)
    ap.add_argument("--user", default="riddle")
    ap.add_argument("--password", default="riddle")
    a = ap.parse_args()

    z = zipfile.ZipFile(ZIP)
    files = [n for n in z.namelist() if n.endswith(".json")]
    meta = read_metadata(z)
    print(f"[..] {len(files):,} passport files, {len(meta):,} metadata rows")

    # create database
    adm = psycopg2.connect(host=a.host, port=a.port, dbname="postgres",
                           user=a.user, password=a.password)
    adm.autocommit = True
    cur = adm.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DBNAME,))
    if not cur.fetchone():
        cur.execute(f"CREATE DATABASE {DBNAME}")
        print(f"[OK] database {DBNAME} created")
    adm.close()

    conn = psycopg2.connect(host=a.host, port=a.port, dbname=DBNAME,
                            user=a.user, password=a.password)
    cur = conn.cursor()
    for t in ["bp_comment", "bp_material_share", "bp_traced_material",
              "bp_assurance", "bp_inconsistency", "bp_passport",
              "bp_pilot_partner", "bp_pilot", "bp_organisation", "bp_country"]:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")

    pilots, partners = {}, {}
    orgs = collections.defaultdict(lambda: collections.Counter())
    passports, incons, assur, mats, shares, comments = [], [], [], [], [], []
    countries = set()

    def org(name, role):
        t = s(name)
        if not t or t.lower() in ("not applicable", "no applicable",
                                  "not disclosed", "not traced", "n/a"):
            return None
        orgs[t][role] += 1
        return t

    for n in files:
        d = json.loads(z.read(n).decode("utf-8", "replace"))
        split = n.split("/")[0]
        p, bi = d["pilot"], d["battery_information"]
        bom, m = d.get("bill_of_materials", {}), d.get("materials", {})
        serial = str(bi["battery_serial_number"])
        pid = p["pilot_id"]
        if pid not in pilots:
            pilots[pid] = dict(pilot_id=pid, pilot_year=p.get("year"),
                               source_url=d.get("source_url"),
                               programme=p.get("programme"),
                               primary_company=p.get("primary_company"),
                               n=0)
            partners[pid] = list(p.get("partners") or [])
            for pn in partners[pid]:
                org(pn, "partner")
        else:  # some files omit optional pilot fields; keep the first non-null
            for k in ("programme", "primary_company"):
                if pilots[pid][k] is None and p.get(k):
                    pilots[pid][k] = p[k]
        pilots[pid]["n"] += 1
        md = meta.get(serial, {})
        v = triple(bi.get("voltage_V_min_nominal_max"))
        t = pair(bi.get("temperature_range_C_min_max"))
        for c in (bi.get("country_of_battery_production"),
                  bi.get("country_of_cell_production"),
                  bi.get("country_of_ev_production")):
            if s(c):
                countries.add(s(c))
        passports.append((
            serial, pid, split,
            bool(md.get("is_conformant", "nonconformant" not in n)),
            s(md.get("conformant_group")),
            md.get("num_inconsistencies"),
            md.get("num_changed"),
            s(bi.get("battery_chemistry")), s(bi.get("material_flow_aggregation")),
            s(bi.get("battery_model")), s(bi.get("battery_cell_type")),
            s(bi.get("battery_status")),
            s(bi.get("tracing_period_start")), date_dmy(bi.get("tracing_period_start")),
            s(bi.get("tracing_period_end")), date_dmy(bi.get("tracing_period_end")),
            s(bi.get("manufacturing_date")), month(bi.get("manufacturing_date")),
            num(bi.get("number_of_cells_per_battery")),
            num(bi.get("weight_kg")), num(bi.get("lithium_carbonate_weight_note_kg")),
            org(bi.get("battery_producer"), "battery_producer"),
            org(bi.get("battery_cell_producer"), "cell_producer"),
            s(bi.get("ev_oem")),
            s(bi.get("country_of_battery_production")),
            s(bi.get("country_of_cell_production")),
            s(bi.get("country_of_ev_production")),
            num(bi.get("total_energy_kwh")), num(bi.get("rated_capacity_Ah")),
            num(bi.get("energy_density_Wh_per_kg")),
            s(bi.get("voltage_V_min_nominal_max")), v[0], v[1], v[2],
            s(bi.get("temperature_range_C_min_max")), t[0], t[1],
            s(bi.get("expected_lifetime")), lifetime_cycles(bi.get("expected_lifetime")),
            s((bi.get("traceability_level") or {}).get("score")),
            s((bi.get("traceability_level") or {}).get("description")),
            s((bi.get("interoperability_level") or {}).get("score")),
            s((bi.get("interoperability_level") or {}).get("description")),
            s((bi.get("verification_level") or {}).get("score")),
            s((bi.get("verification_level") or {}).get("description")),
            num(bom.get("raw_materials_count")),
            num(bom.get("raw_materials_share_percent")),
            num(bom.get("recycled_materials_share_percent")),
            s(bom.get("materials_traceability_in_pilot_percent")),
            num(bom.get("materials_traceability_in_pilot_percent")),
            num(bom.get("hazardous_components_traceability_percent")),
            s(d.get("esg_performance_summary_raw_table")),
        ))
        org(bi.get("ev_oem"), "ev_oem")
        for typ in (md.get("inconsistency_types") or "").split(","):
            if typ.strip():
                incons.append((serial, typ.strip()))
        for role, key in (("data_collection", "data_collection_assured_by"),
                          ("data_verification", "data_verification_assured_by")):
            val = bi.get(key)
            lst = val if isinstance(val, list) else ([val] if s(val) else [])
            for i, o in enumerate(lst, 1):
                assur.append((serial, role, i, s(o)))
                org(o, "assurer")
        for rank in ("primary", "secondary"):
            tm = m.get(f"{rank}_traced_material")
            if not tm:
                continue
            if s(tm.get("country")):
                countries.add(s(tm.get("country")))
            mats.append((
                serial, rank, s(tm.get("material")),
                s(tm.get("physical_amount_kg")), num(tm.get("physical_amount_kg")),
                s(tm.get("traced_amount_kg")), num(tm.get("traced_amount_kg")),
                num(tm.get("company_share_percent")), s(tm.get("country")),
                s(tm.get("esg_performance")),
                s(tm.get("other_companies_share_percent")),
                num(tm.get("other_companies_share_percent")),
                s(tm.get("other_companies_traceability")),
            ))
            for i, sh in enumerate(tm.get("company_shares") or [], 1):
                if not isinstance(sh, dict):
                    continue
                if s(sh.get("country")):
                    countries.add(s(sh.get("country")))
                shares.append((serial, rank, i, s(sh.get("company")),
                               num(sh.get("share_percent")), s(sh.get("country")),
                               s(sh.get("esg_performance")), s(sh.get("traceability"))))
        for sec, src in (("battery_information", bi), ("bill_of_materials", bom)):
            for i, c in enumerate(src.get("comments_and_disclaimers") or [], 1):
                if s(c):
                    comments.append((serial, sec, i, s(c)))

    # write
    def ins(table, cols, data, page=2000):
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s'] * len(cols))})", data, page_size=page)
        print(f"[OK] {table:22s} {len(data):>8,}")

    ins("bp_country", ["country_name", "eu_country_code"],
        [(c, COUNTRIES[c]) for c in sorted(countries) if c in COUNTRIES])
    unknown = [c for c in sorted(countries) if c not in COUNTRIES]
    if unknown:
        print(f"[..] countries without EU code (kept as text only): {unknown}")
    ins("bp_organisation",
        ["org_name", "org_slug", "n_as_battery_producer", "n_as_cell_producer",
         "n_as_ev_oem", "n_as_assurer", "n_as_pilot_partner"],
        [(o, slug(o), c["battery_producer"], c["cell_producer"], c["ev_oem"],
          c["assurer"], c["partner"]) for o, c in sorted(orgs.items())])
    ins("bp_pilot", ["pilot_id", "pilot_year", "source_url", "programme",
                     "primary_company", "n_passports"],
        [(p["pilot_id"], p["pilot_year"], p["source_url"], p["programme"],
          p["primary_company"], p["n"]) for p in pilots.values()])
    ins("bp_pilot_partner", ["pilot_id", "seq", "partner_name"],
        [(pid, i, pn) for pid, lst in partners.items()
         for i, pn in enumerate(lst, 1)])
    ins("bp_passport", [
        "serial_number", "pilot_id", "dataset_split", "is_conformant",
        "conformant_group", "num_inconsistencies", "num_changed_fields",
        "battery_chemistry", "material_flow_aggregation", "battery_model",
        "battery_cell_type", "battery_status",
        "tracing_period_start_raw", "tracing_period_start",
        "tracing_period_end_raw", "tracing_period_end",
        "manufacturing_date_raw", "manufacturing_month", "cells_per_battery",
        "weight_kg", "lithium_carbonate_weight_note_kg",
        "battery_producer", "battery_cell_producer", "ev_oem",
        "country_of_battery_production", "country_of_cell_production",
        "country_of_ev_production", "total_energy_kwh", "rated_capacity_ah",
        "energy_density_wh_per_kg", "voltage_raw", "voltage_min_v",
        "voltage_nominal_v", "voltage_max_v", "temperature_raw",
        "temperature_min_c", "temperature_max_c", "expected_lifetime_raw",
        "expected_lifetime_cycles", "traceability_score", "traceability_level",
        "interoperability_score", "interoperability_level",
        "verification_score", "verification_level", "raw_materials_count",
        "raw_materials_share_percent", "recycled_materials_share_percent",
        "materials_traceability_raw", "materials_traceability_percent",
        "hazardous_components_traceability_percent", "esg_summary_raw"],
        passports)
    ins("bp_inconsistency", ["serial_number", "inconsistency_type"], incons)
    ins("bp_assurance", ["serial_number", "assurance_role", "seq", "org_name"], assur)
    ins("bp_traced_material", [
        "serial_number", "material_rank", "material_name", "physical_amount_raw",
        "physical_amount_kg", "traced_amount_raw", "traced_amount_kg",
        "company_share_percent", "origin_country", "esg_performance",
        "other_companies_share_raw", "other_companies_share_percent",
        "other_companies_traceability"], mats)
    ins("bp_material_share", ["serial_number", "material_rank", "seq",
                              "company_name", "share_percent", "origin_country",
                              "esg_performance", "traceability"], shares)
    ins("bp_comment", ["serial_number", "section", "seq", "comment_text"], comments)
    conn.commit()
    cur.execute("ANALYZE")
    conn.commit()
    total = sum(len(x) for x in (passports, incons, assur, mats, shares, comments,
                                 partners, orgs)) + len(pilots) + len(countries)
    print(f"[OK] committed; ~{total:,} rows")


if __name__ == "__main__":
    main()
