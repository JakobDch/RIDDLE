# -*- coding: utf-8 -*-
"""Loads the TRI Basic Data Files (2021-2023, US) + CAMD-EIA crosswalk
into PostgreSQL (DB `epa_tri`).

Input: data/tri_basic_2021_2023.zip (three CSVs, snapshot retrieved
2026-08-07) + data/camd_eia_crosswalk.csv + data/camd_frs_ids.csv.

The CSVs have 122 columns with numbered headers ("51. 5.1 - FUGITIVE
AIR"). The loader checks the header exactly against the expected list, so
that a change of the column structure by EPA (which has happened several
times) aborts the load instead of mixing up columns.

Duplicate rule: PK is (year, doc_ctrl_num, tri_chemical_compound_id).
Exact PK duplicates are skipped and counted (expected: 0).
"""
import csv
import io
import os
import sys
import zipfile

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host=os.environ.get("EPA_TRI_PG_HOST", "127.0.0.1"),
           port=int(os.environ.get("EPA_TRI_PG_PORT", "55432")),
           dbname="epa_tri", user="riddle", password="riddle")

# Expected header (without number prefix "51. ") -> DB column, in
# file order. NUM marks numeric columns (sanitisation).
NUM = object()
COLS = [
    ("YEAR", "year", NUM),
    ("TRIFD", "trifd", None),
    ("FRS ID", "frs_id", NUM),
    ("FACILITY NAME", "facility_name", None),
    ("STREET ADDRESS", "street_address", None),
    ("CITY", "city", None),
    ("COUNTY", "county", None),
    ("ST", "st", None),
    ("ZIP", "zip", None),
    ("BIA", "bia", None),
    ("TRIBE", "tribe", None),
    ("LATITUDE", "latitude", NUM),
    ("LONGITUDE", "longitude", NUM),
    ("HORIZONTAL DATUM", "horizontal_datum", None),
    ("PARENT CO NAME", "parent_co_name", None),
    ("PARENT CO DB NUM", "parent_co_db_num", None),
    ("STANDARD PARENT CO NAME", "standard_parent_co_name", None),
    ("FOREIGN PARENT CO NAME", "foreign_parent_co_name", None),
    ("FOREIGN PARENT CO DB NUM", "foreign_parent_co_db_num", None),
    ("STANDARD FOREIGN PARENT CO NAME", "standard_foreign_parent_co_name", None),
    ("FEDERAL FACILITY", "federal_facility", None),
    ("INDUSTRY SECTOR CODE", "industry_sector_code", None),
    ("INDUSTRY SECTOR", "industry_sector", None),
    ("PRIMARY SIC", "primary_sic", None),
    ("SIC 2", "sic_2", None),
    ("SIC 3", "sic_3", None),
    ("SIC 4", "sic_4", None),
    ("SIC 5", "sic_5", None),
    ("SIC 6", "sic_6", None),
    ("PRIMARY NAICS", "primary_naics", None),
    ("NAICS 2", "naics_2", None),
    ("NAICS 3", "naics_3", None),
    ("NAICS 4", "naics_4", None),
    ("NAICS 5", "naics_5", None),
    ("NAICS 6", "naics_6", None),
    ("DOC_CTRL_NUM", "doc_ctrl_num", None),
    ("CHEMICAL", "chemical", None),
    ("ELEMENTAL METAL INCLUDED", "elemental_metal_included", None),
    ("TRI CHEMICAL/COMPOUND ID", "tri_chemical_compound_id", None),
    ("CAS#", "cas_num", None),
    ("SRS ID", "srs_id", None),
    ("CLEAN AIR ACT CHEMICAL", "clean_air_act_chemical", None),
    ("CLASSIFICATION", "classification", None),
    ("METAL", "metal", None),
    ("METAL CATEGORY", "metal_category", None),
    ("CARCINOGEN", "carcinogen", None),
    ("PBT", "pbt", None),
    ("PFAS", "pfas", None),
    ("FORM TYPE", "form_type", None),
    ("UNIT OF MEASURE", "unit_of_measure", None),
    ("5.1 - FUGITIVE AIR", "s5_1_fugitive_air", NUM),
    ("5.2 - STACK AIR", "s5_2_stack_air", NUM),
    ("5.3 - WATER", "s5_3_water", NUM),
    ("5.4 - UNDERGROUND", "s5_4_underground", NUM),
    ("5.4.1 - UNDERGROUND CL I", "s5_4_1_underground_cl_i", NUM),
    ("5.4.2 - UNDERGROUND C II-V", "s5_4_2_underground_c_ii_v", NUM),
    ("5.5.1 - LANDFILLS", "s5_5_1_landfills", NUM),
    ("5.5.1A - RCRA C LANDFILL", "s5_5_1a_rcra_c_landfill", NUM),
    ("5.5.1B - OTHER LANDFILLS", "s5_5_1b_other_landfills", NUM),
    ("5.5.2 - LAND TREATMENT", "s5_5_2_land_treatment", NUM),
    ("5.5.3 - SURFACE IMPNDMNT", "s5_5_3_surface_impndmnt", NUM),
    ("5.5.3A - RCRA SURFACE IM", "s5_5_3a_rcra_surface_im", NUM),
    ("5.5.3B - OTHER SURFACE I", "s5_5_3b_other_surface_i", NUM),
    ("5.5.4 - OTHER DISPOSAL", "s5_5_4_other_disposal", NUM),
    ("ON-SITE RELEASE TOTAL", "on_site_release_total", NUM),
    ("6.1 - POTW - TRNS RLSE", "s6_1_potw_trns_rlse", NUM),
    ("6.1 - POTW - TRNS TRT", "s6_1_potw_trns_trt", NUM),
    ("POTW - TOTAL TRANSFERS", "potw_total_transfers", NUM),
    ("6.2 - M10", "s6_2_m10", NUM),
    ("6.2 - M41", "s6_2_m41", NUM),
    ("6.2 - M62", "s6_2_m62", NUM),
    ("6.2 - M40 METAL", "s6_2_m40_metal", NUM),
    ("6.2 - M61 METAL", "s6_2_m61_metal", NUM),
    ("6.2 - M71", "s6_2_m71", NUM),
    ("6.2 - M81", "s6_2_m81", NUM),
    ("6.2 - M82", "s6_2_m82", NUM),
    ("6.2 - M72", "s6_2_m72", NUM),
    ("6.2 - M63", "s6_2_m63", NUM),
    ("6.2 - M66", "s6_2_m66", NUM),
    ("6.2 - M67", "s6_2_m67", NUM),
    ("6.2 - M64", "s6_2_m64", NUM),
    ("6.2 - M65", "s6_2_m65", NUM),
    ("6.2 - M73", "s6_2_m73", NUM),
    ("6.2 - M79", "s6_2_m79", NUM),
    ("6.2 - M90", "s6_2_m90", NUM),
    ("6.2 - M94", "s6_2_m94", NUM),
    ("6.2 - M99", "s6_2_m99", NUM),
    ("OFF-SITE RELEASE TOTAL", "off_site_release_total", NUM),
    ("6.2 - M20", "s6_2_m20", NUM),
    ("6.2 - M24", "s6_2_m24", NUM),
    ("6.2 - M26", "s6_2_m26", NUM),
    ("6.2 - M28", "s6_2_m28", NUM),
    ("6.2 - M93", "s6_2_m93", NUM),
    ("OFF-SITE RECYCLED TOTAL", "off_site_recycled_total", NUM),
    ("6.2 - M56", "s6_2_m56", NUM),
    ("6.2 - M92", "s6_2_m92", NUM),
    ("OFF-SITE ENERGY RECOVERY T", "off_site_energy_recovery_t", NUM),
    ("6.2 - M40 NON-METAL", "s6_2_m40_non_metal", NUM),
    ("6.2 - M50", "s6_2_m50", NUM),
    ("6.2 - M54", "s6_2_m54", NUM),
    ("6.2 - M61 NON-METAL", "s6_2_m61_non_metal", NUM),
    ("6.2 - M69", "s6_2_m69", NUM),
    ("6.2 - M95", "s6_2_m95", NUM),
    ("OFF-SITE TREATED TOTAL", "off_site_treated_total", NUM),
    ("6.2 - UNCLASSIFIED", "s6_2_unclassified", NUM),
    ("6.2 - TOTAL TRANSFER", "s6_2_total_transfer", NUM),
    ("TOTAL RELEASES", "total_releases", NUM),
    ("8.1 - RELEASES", "s8_1_releases", NUM),
    ("8.1A - ON-SITE CONTAINED", "s8_1a_on_site_contained", NUM),
    ("8.1B - ON-SITE OTHER", "s8_1b_on_site_other", NUM),
    ("8.1C - OFF-SITE CONTAIN", "s8_1c_off_site_contain", NUM),
    ("8.1D - OFF-SITE OTHER R", "s8_1d_off_site_other_r", NUM),
    ("8.2 - ENERGY RECOVER ON", "s8_2_energy_recover_on", NUM),
    ("8.3 - ENERGY RECOVER OF", "s8_3_energy_recover_of", NUM),
    ("8.4 - RECYCLING ON SITE", "s8_4_recycling_on_site", NUM),
    ("8.5 - RECYCLING OFF SIT", "s8_5_recycling_off_sit", NUM),
    ("8.6 - TREATMENT ON SITE", "s8_6_treatment_on_site", NUM),
    ("8.7 - TREATMENT OFF SITE", "s8_7_treatment_off_site", NUM),
    ("PRODUCTION WSTE (8.1-8.7)", "production_wste_8_1_8_7", NUM),
    ("8.8 - ONE-TIME RELEASE", "s8_8_one_time_release", NUM),
    ("PROD_RATIO_OR_ ACTIVITY", "prod_ratio_or_activity", None),
    ("8.9 - PRODUCTION RATIO", "s8_9_production_ratio", NUM),
]

XWALK_COLS = [
    "sequence_number", "camd_state", "camd_facility_name", "camd_plant_id",
    "camd_unit_id", "camd_generator_id", "camd_nameplate_capacity",
    "camd_fuel_type", "camd_latitude", "camd_longitude", "camd_status",
    "camd_status_date", "camd_retire_year", "mod_camd_unit_id",
    "mod_camd_generator_id", "eia_state", "eia_plant_name", "eia_plant_id",
    "eia_generator_id", "eia_nameplate_capacity", "eia_boiler_id",
    "eia_unit_type", "eia_fuel_type", "eia_latitude", "eia_longitude",
    "eia_retire_year", "plant_id_change_flag", "mod_eia_plant_id",
    "mod_eia_boiler_id", "mod_eia_generator_id_boiler",
    "mod_eia_generator_id_gen", "match_type_gen", "match_type_boiler",
]


def strip_prefix(h):
    """'51. 5.1 - FUGITIVE AIR' -> '5.1 - FUGITIVE AIR'."""
    h = h.strip().lstrip("﻿")
    head, sep, tail = h.partition(". ")
    if sep and head.isdigit():
        return tail.strip()
    return h


def clean(val, kind):
    v = (val or "").strip()
    if not v:
        return None
    if kind is NUM:
        v = v.replace(",", "")
        try:
            float(v)
        except ValueError:
            return None
    return v


def copy_esc(v):
    if v is None:
        return r"\N"
    return (v.replace("\\", "\\\\").replace("\t", " ")
             .replace("\n", " ").replace("\r", " "))


def main():
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    for t in ("tri_form", "tri_facility", "tri_chemical",
              "camd_eia_crosswalk", "camd_frs_ids"):
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] Schema created")

    # tri_form: three annual CSVs from the ZIP
    z = zipfile.ZipFile(os.path.join(BASE, "data", "tri_basic_2021_2023.zip"))
    dbcols = [c for _, c, _ in COLS]
    # derive the years from the ZIP content, do not hard-code them
    members = sorted(n for n in z.namelist() if n.endswith("_us.csv"))
    if not members:
        raise SystemExit("No tri_*_us.csv found in the ZIP")
    seen, dups, total = set(), 0, 0
    for member in members:
        year = member.split("_")[1]
        rdr = csv.reader(io.TextIOWrapper(z.open(member), encoding="utf-8-sig",
                                          newline=""))
        header = [strip_prefix(h) for h in next(rdr)]
        expect = [h for h, _, _ in COLS]
        if header != expect:
            diff = [(i, a, b) for i, (a, b) in enumerate(zip(header, expect))
                    if a != b]
            raise SystemExit(f"HEADER DIFFERS ({member}): {diff[:5]} "
                             f"(len {len(header)} vs {len(expect)})")
        buf = io.StringIO()
        n = 0
        for row in rdr:
            if len(row) != len(COLS):
                raise SystemExit(f"{member}: row with {len(row)} fields")
            vals = [clean(v, k) for v, (_, _, k) in zip(row, COLS)]
            key = (vals[0], vals[35], vals[38])   # year, doc_ctrl_num, chem-id
            if key in seen:
                dups += 1
                continue
            seen.add(key)
            buf.write("\t".join(copy_esc(v) for v in vals) + "\n")
            n += 1
        buf.seek(0)
        cur.copy_expert(
            f"COPY tri_form ({','.join(dbcols)}) FROM STDIN", buf)
        total += n
        print(f"[OK] tri_form {year}: {n:,} rows")
    print(f"[OK] tri_form total: {total:,} rows, PK duplicates skipped: {dups}")

    # Derived master data (latest reporting year wins)
    cur.execute("""
        INSERT INTO tri_facility
        SELECT DISTINCT ON (trifd)
               trifd, year, frs_id, facility_name, street_address, city,
               county, st, zip, bia, tribe, latitude, longitude,
               parent_co_name, parent_co_db_num, standard_parent_co_name,
               foreign_parent_co_name, foreign_parent_co_db_num,
               standard_foreign_parent_co_name, federal_facility,
               industry_sector_code, industry_sector, primary_sic,
               primary_naics, horizontal_datum,
               sic_2, sic_3, sic_4, sic_5, sic_6,
               naics_2, naics_3, naics_4, naics_5, naics_6
        FROM tri_form
        ORDER BY trifd, year DESC, doc_ctrl_num DESC""")
    print(f"[OK] tri_facility: {cur.rowcount:,} rows")

    cur.execute(r"""
        INSERT INTO tri_chemical
        SELECT DISTINCT ON (tri_chemical_compound_id)
               tri_chemical_compound_id, chemical, cas_num,
               CASE WHEN cas_num ~ '^\d{1,7}-\d{2}-\d$'
                    THEN ltrim(replace(cas_num, '-', ''), '0') END,
               srs_id, clean_air_act_chemical, classification, metal,
               metal_category, carcinogen, pbt, pfas
        FROM tri_form
        ORDER BY tri_chemical_compound_id, year DESC, doc_ctrl_num DESC""")
    print(f"[OK] tri_chemical: {cur.rowcount:,} rows")

    # CAMD-EIA crosswalk
    with open(os.path.join(BASE, "data", "camd_eia_crosswalk.csv"),
              encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        next(rdr)
        buf = io.StringIO()
        n = 0
        numeric = {"sequence_number", "camd_plant_id", "camd_nameplate_capacity",
                   "camd_latitude", "camd_longitude", "camd_retire_year",
                   "eia_plant_id", "eia_nameplate_capacity", "eia_latitude",
                   "eia_longitude", "eia_retire_year"}
        for row in rdr:
            vals = [clean(v, NUM if c in numeric else None)
                    for v, c in zip(row, XWALK_COLS)]
            buf.write("\t".join(copy_esc(v) for v in vals) + "\n")
            n += 1
        buf.seek(0)
        cur.copy_expert(
            f"COPY camd_eia_crosswalk ({','.join(XWALK_COLS)}) FROM STDIN", buf)
    print(f"[OK] camd_eia_crosswalk: {n:,} rows")

    with open(os.path.join(BASE, "data", "camd_frs_ids.csv"),
              encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        next(rdr)
        rows = [(clean(a, NUM), clean(b, NUM)) for a, b in rdr]
        # a CAMD plant can be listed twice -> the last one wins
        uniq = {}
        for a, b in rows:
            uniq[a] = b
        for a, b in sorted(uniq.items(), key=lambda x: int(x[0])):
            cur.execute("INSERT INTO camd_frs_ids VALUES (%s, %s)", (a, b))
    print(f"[OK] camd_frs_ids: {len(uniq):,} rows")

    conn.commit()
    cur.close()
    conn.close()
    print("[OK] Commit — done.")


if __name__ == "__main__":
    main()
