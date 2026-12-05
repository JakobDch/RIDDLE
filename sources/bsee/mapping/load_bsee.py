# -*- coding: utf-8 -*-
"""Loads the BSEE raw data into PostgreSQL (target schema for the R2RML).

Without arguments every table is dropped and rebuilt (the reproducible path).
`--tables a,b` drops and rebuilds only the named tables (their CREATE TABLE /
CREATE INDEX statements are taken from schema.sql); the result for those tables is
identical to a run without arguments.
"""
import argparse, csv, datetime as dt, io, os, re, sys, zipfile
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="bsee", user="riddle", password="riddle")

TABLES = ["bsee_decom_cost_total", "bsee_decom_cost_pipeline", "bsee_platform_removal",
          "bsee_platform_inc", "bsee_apd_submission", "bsee_apd", "bsee_completion",
          "bsee_incident", "bsee_pipeline_segment", "bsee_decom_cost_estimate",
          "bsee_decom_cost_platform", "bsee_decom_cost_well", "bsee_platform",
          "bsee_prod_by_platform", "bsee_production", "bsee_assignment",
          "bsee_lease_owner", "bsee_lease_area_block", "bsee_borehole",
          "bsee_company_name", "bsee_company"]


def rows(zipname, member):
    z = zipfile.ZipFile(os.path.join(DATA, zipname + ".zip"))
    d = z.read(member).decode("latin1")
    return list(csv.DictReader(io.StringIO(d)))


def s(v, n=None):
    if v is None:
        return None
    t = str(v).strip()
    if not t:
        return None
    return t[:n] if n else t


def f(v):
    t = s(v)
    if t is None:
        return None
    try:
        return float(t.replace(",", ""))
    except ValueError:
        return None


def i(v):
    x = f(v)
    return int(x) if x is not None else None


def d(v):
    """BSEE delivers dates as MM/DD/YYYY, partly with a time of day
    ("10/13/2023 10:37:54 AM"); the time is discarded."""
    t = s(v)
    if not t:
        return None
    t = t.split()[0]
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d-%b-%y", "%m/%d/%y"):
        try:
            return dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def ddl_for(tables):
    """CREATE TABLE / CREATE INDEX statements of schema.sql for the given tables."""
    sql = open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read()
    sql = "\n".join(l for l in sql.splitlines() if not l.lstrip().startswith("--"))
    out = []
    for stmt in sql.split(";"):
        m = (re.search(r"CREATE TABLE\s+(\w+)", stmt)
             or re.search(r"CREATE INDEX\s+\w+\s+ON\s+(\w+)", stmt))
        if m and m.group(1) in tables:
            out.append(stmt.strip() + ";")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", help="comma-separated subset of tables to rebuild")
    args = ap.parse_args()
    only = set(args.tables.split(",")) if args.tables else set(TABLES)
    unknown = only - set(TABLES)
    if unknown:
        sys.exit(f"unknown tables: {sorted(unknown)}")

    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    for t in TABLES:
        if t in only:
            cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(ddl_for(only))
    print("[OK] schema created:", ", ".join(t for t in TABLES[::-1] if t in only))
    n = {}

    def want(*tables):
        return any(t in only for t in tables)

    def ins(table, cols, data, page=2000):
        if not data or table not in only:
            return
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s']*len(cols))}) ON CONFLICT DO NOTHING",
                      data, page_size=page)
        n[table] = n.get(table, 0) + len(data)

    # 1. Companies: 'all' is the superset, 'active' supplies the flag
    active = {r["MMS_COMPANY_NUM"] for r in rows("company",
                                                 "CompanyRawData/mv_companies_active.txt")}
    # The file holds one row per name state of a company (MMS_START_DATE..MMS_TERM_DATE;
    # a renamed company ends the old state with TERMINATION_CODE "C"). The company record
    # takes the current state (no end date, else the latest start); its qualification date
    # is the earliest start. Every state goes to bsee_company_name.
    states = {}
    for r in rows("company", "CompanyRawData/mv_companies_all.txt"):
        k = s(r.get("MMS_COMPANY_NUM"), 20)
        if k:
            states.setdefault(k, []).append(r)
    data, names = [], []
    for k, rs in states.items():
        rs.sort(key=lambda r: (d(r.get("MMS_START_DATE")) or dt.date.min))
        for j, r in enumerate(rs, 1):
            names.append((k, j, s(r.get("BUS_ASC_NAME"), 300), d(r.get("MMS_START_DATE")),
                          d(r.get("MMS_TERM_DATE")), s(r.get("TERMINATION_CODE"), 20)))
        open_ = [r for r in rs if not d(r.get("MMS_TERM_DATE"))]
        r = (open_ or rs)[-1]
        first = min((d(x.get("MMS_START_DATE")) for x in rs if d(x.get("MMS_START_DATE"))), default=None)
        data.append((k, s(r.get("BUS_ASC_NAME"), 300), s(r.get("SORT_NAME"), 300),
                     s(r.get("SEARCH_NAME"), 300), first,
                     d(r.get("MMS_TERM_DATE")), s(r.get("DUNS_NUMBER"), 30),
                     s(r.get("TERMINATION_CODE"), 20), d(r.get("TERM_ACTN_EFF_DT")),
                     s(r.get("TERM_REMARK"), 1000),
                     s(r.get("DIVISION_NAME"), 300), s(r.get("LINE_1_ADDRESS"), 300),
                     s(r.get("LINE_2_ADDRESS"), 300), s(r.get("CITY_NAME"), 120),
                     s(r.get("POSTAL_ST_CODE"), 20), s(r.get("ZIP_CODE"), 30),
                     s(r.get("COUNTRY_NAME"), 120), s(r.get("PAC_REGION_CODE"), 10),
                     s(r.get("GOM_REGION_CODE"), 10), s(r.get("ALASKA_RGN_CODE"), 10),
                     s(r.get("ATL_REGION_CODE"), 10), k in active))
    ins("bsee_company", ["mms_company_num", "bus_asc_name", "sort_name",
                         "search_name", "mms_start_date", "mms_term_date",
                         "duns_number", "termination_code", "term_actn_eff_dt",
                         "term_remark",
                         "division_name", "line_1_address", "line_2_address",
                         "city_name", "postal_st_code", "zip_code", "country_name",
                         "pac_region_code", "gom_region_code", "alaska_rgn_code",
                         "atl_region_code", "is_active"], data)
    ins("bsee_company_name", ["mms_company_num", "seq", "bus_asc_name", "start_date",
                              "end_date", "termination_code"], names)

    # 2. Boreholes
    # The API list (api_well.zip) has the same 57,454 API numbers with identical
    # values in all shared columns; it adds the bottom-hole field code and the
    # surface area/block, which are joined in here.
    apilist = {s(r.get("API_WELL_NUMBER"), 20): r
               for r in rows("api_well", "APIRawData/mv_api_list_all.txt")}
    seen, data = set(), []
    for r in rows("borehole", "BoreholeRawData/mv_boreholes_all.txt"):
        k = s(r.get("API_WELL_NUMBER"), 20)
        if not k or k in seen:
            continue
        seen.add(k)
        a = apilist.get(k, {})
        data.append((k, s(r.get("WELL_NAME"), 200), s(r.get("WELL_NAME_SUFFIX"), 60),
                     s(r.get("COMPANY_NAME"), 300), s(r.get("BOTM_LEASE_NUMBER"), 20),
                     s(r.get("BOTM_AREA_CODE"), 20), s(r.get("BOTM_BLOCK_NUMBER"), 20),
                     s(r.get("SURF_LEASE_NUMBER"), 20), d(r.get("WELL_SPUD_DATE")),
                     d(r.get("TOTAL_DEPTH_DATE")), d(r.get("BOREHOLE_STAT_DT")),
                     s(r.get("WELL_TYPE_CODE"), 10), s(r.get("BOREHOLE_STAT_CD"), 10),
                     s(r.get("CASING_CUT_CODE"), 10), s(r.get("UNDWTR_COMP_STUB"), 10),
                     f(r.get("BH_TOTAL_MD")), f(r.get("WELL_BORE_TVD")),
                     f(r.get("WELL_TD_SS")), f(r.get("RKB_ELEVATION")),
                     f(r.get("WELL_BP_ST_KICKOFF_MD")), f(r.get("WATER_DEPTH")),
                     f(r.get("SURF_LATITUDE")), f(r.get("SURF_LONGITUDE")),
                     f(r.get("BOTM_LATITUDE")), f(r.get("BOTM_LONGITUDE")),
                     s(r.get("REGION_CODE"), 10), s(a.get("BOTM_FLD_NAME_CD"), 20),
                     s(a.get("SURF_AREA_CODE"), 20), s(a.get("SURF_BLOCK_NUMBER"), 20)))
    ins("bsee_borehole", ["api_well_number", "well_name", "well_name_suffix",
                          "company_name", "botm_lease_number", "botm_area_code",
                          "botm_block_number", "surf_lease_number", "well_spud_date",
                          "total_depth_date", "borehole_stat_dt", "well_type_code",
                          "borehole_stat_cd", "casing_cut_code", "undwtr_comp_stub",
                          "bh_total_md", "well_bore_tvd", "well_td_ss",
                          "rkb_elevation", "well_bp_st_kickoff_md", "water_depth",
                          "surf_latitude", "surf_longitude", "botm_latitude",
                          "botm_longitude", "region_code", "botm_fld_name_cd",
                          "surf_area_code", "surf_block_number"], data)

    # 2b. Completions (api_well.zip)
    data = []
    for k, r in enumerate(rows("api_well", "APIRawData/mv_api_wellcomps_all.txt"), 1):
        data.append((k, s(r.get("API_WELL_NUMBER"), 20), d(r.get("COMPLETION_DATE")),
                     s(r.get("PROD_INTERVAL_CD"), 10), s(r.get("COMP_STATUS_CD"), 10),
                     d(r.get("SQUEEZED_DATE")), s(r.get("LEASE_NUMBER"), 20),
                     s(r.get("COMP_UNIT_CODE"), 5), s(r.get("UNIT_NUMBER"), 20),
                     s(r.get("REGION_CODE"), 10)))
    ins("bsee_completion", ["seq", "api_well_number", "completion_date",
                            "prod_interval_cd", "comp_status_cd", "squeezed_date",
                            "lease_number", "comp_unit_code", "unit_number",
                            "region_code"], data, page=5000)

    # 2c. Drilling permits (apd.zip)
    data = []
    for k, r in enumerate(rows("apd", "APDRawData/mv_apddata_all.txt"), 1):
        data.append((k, s(r.get("API_WELL_NUMBER"), 20), s(r.get("MMS_COMPANY_NUM"), 20),
                     s(r.get("BUS_ASC_NAME"), 300), s(r.get("BOTM_AREA_CODE"), 20),
                     s(r.get("BOTM_BLOCK_NUM"), 20), s(r.get("BOTM_LEASE_NUM"), 20),
                     s(r.get("DISTRICT_CODE"), 20), d(r.get("APD_RECEIVED_DT")),
                     s(r.get("SURF_AREA_CODE"), 20), s(r.get("SURF_BLOCK_NUM"), 20),
                     s(r.get("SURF_LEASE_NUM"), 20), s(r.get("WELL_NAME"), 200),
                     s(r.get("WELL_NAME_SFIX"), 60), f(r.get("WATER_DEPTH")),
                     s(r.get("RIG_ID_NUM"), 20), s(r.get("RIG_NAME"), 200),
                     f(r.get("SURF_LATITUDE")), f(r.get("SURF_LONGITUDE")),
                     d(r.get("APD_APRV_DATE")), s(r.get("REGION_CODE"), 10)))
    ins("bsee_apd", ["seq", "api_well_number", "mms_company_num", "bus_asc_name",
                     "botm_area_code", "botm_block_num", "botm_lease_num",
                     "district_code", "apd_received_dt", "surf_area_code",
                     "surf_block_num", "surf_lease_num", "well_name", "well_name_sfix",
                     "water_depth", "rig_id_num", "rig_name", "surf_latitude",
                     "surf_longitude", "apd_aprv_date", "region_code"], data)

    # 78 SN_APD occur twice, differing only in BUS_ASC_NAME (two name states of
    # one company number); the first row is kept.
    seen, data = set(), []
    for r in rows("apd", "APDRawData/mv_apd_main_all.txt"):
        k = s(r.get("SN_APD"), 20)
        if not k or k in seen:
            continue
        seen.add(k)
        data.append((k, s(r.get("API_WELL_NUMBER"), 20), s(r.get("MMS_COMPANY_NUM"), 20),
                     s(r.get("BUS_ASC_NAME"), 300), f(r.get("KICKOFF_POINT_MD")),
                     s(r.get("WELL_NAME"), 200), s(r.get("WELL_NM_BP_SFIX"), 10),
                     s(r.get("WELL_NM_ST_SFIX"), 10), f(r.get("WATER_DEPTH")),
                     s(r.get("PERMIT_TYPE"), 60), f(r.get("PRP_RKB_ELEV")),
                     s(r.get("MINERAL_CODE"), 5), d(r.get("REQ_SPUD_DATE")),
                     s(r.get("SUBSEA_BOP_FLAG"), 1), s(r.get("WELL_TYPE_CODE"), 10),
                     f(r.get("DRIVE_DEPTH")), f(r.get("DRIVE_SIZE")),
                     s(r.get("SURF_AREA_CODE"), 20), s(r.get("SURF_BLOCK_NUMBER"), 20),
                     s(r.get("SURF_LEASE_NUMBER"), 20), f(r.get("SURF_LATITUDE")),
                     f(r.get("SURF_LONGITUDE")), s(r.get("BOTM_AREA_CODE"), 20),
                     s(r.get("BOTM_BLOCK_NUMBER"), 20), s(r.get("BOTM_LEASE_NUMBER"), 20),
                     s(r.get("RIG_ANCHOR_FLAG"), 1), s(r.get("RIG_NAME"), 200),
                     s(r.get("RIG_TYPE_CODE"), 60), s(r.get("RIG_ID_NUM"), 20),
                     s(r.get("RIG_FUNC_CODE"), 5), i(r.get("CONSTRUCTION_YR")),
                     s(r.get("SHIPYARD_NAME"), 120), i(r.get("REFURBISHED_YR")),
                     f(r.get("RATED_WTR_DEPTH")), f(r.get("RATE_DRIL_DEPTH")),
                     d(r.get("APD_SUB_STATUS_DT")), d(r.get("APD_STATUS_DT")),
                     s(r.get("REGION_CODE"), 10)))
    ins("bsee_apd_submission",
        ["sn_apd", "api_well_number", "mms_company_num", "bus_asc_name",
         "kickoff_point_md", "well_name", "well_nm_bp_sfix", "well_nm_st_sfix",
         "water_depth", "permit_type", "prp_rkb_elev", "mineral_code", "req_spud_date",
         "subsea_bop_flag", "well_type_code", "drive_depth", "drive_size",
         "surf_area_code", "surf_block_number", "surf_lease_number", "surf_latitude",
         "surf_longitude", "botm_area_code", "botm_block_number", "botm_lease_number",
         "rig_anchor_flag", "rig_name", "rig_type_code", "rig_id_num", "rig_func_code",
         "construction_yr", "shipyard_name", "refurbished_yr", "rated_wtr_depth",
         "rate_dril_depth", "apd_sub_status_dt", "apd_status_dt", "region_code"], data)

    # 3. Lease / Block
    seen, data = set(), []
    for r in rows("lease_area_block", "LABRawData/mv_lease_area_block.txt"):
        k = (s(r.get("LEASE_NUMBER"), 20), s(r.get("AREA_CODE"), 20),
             s(r.get("BLOCK_NUM"), 20))
        if None in k or k in seen:
            continue
        seen.add(k)
        data.append(k + (s(r.get("LEASE_STATUS_CD"), 20), d(r.get("LEASE_EFF_DATE")),
                         d(r.get("LEASE_EXPIR_DATE")), f(r.get("BLK_MAX_WTR_DPTH"))))
    ins("bsee_lease_area_block", ["lease_number", "area_code", "block_num",
                                  "lease_status_cd", "lease_eff_date",
                                  "lease_expir_date", "blk_max_wtr_dpth"], data)

    # 4. Lease owners (normalised)
    data = []
    for k, r in enumerate(rows("lease_owner",
                               "LeaseOwnerRawData/mv_lease_owners_main.txt"), 1):
        ln, cn = s(r.get("LEASE_NUMBER"), 20), s(r.get("MMS_COMPANY_NUM"), 20)
        if not ln or not cn:
            continue
        data.append((ln, cn, s(r.get("BUS_ASC_NAME"), 300), k,
                     s(r.get("ASGN_STATUS_CODE"), 20), s(r.get("OWNER_ALIQUOT_CD"), 40),
                     f(r.get("ASSIGNMENT_PCT")), s(r.get("OWNER_GROUP_CODE"), 20),
                     d(r.get("ASSGN_APRV_DATE")), d(r.get("MMS_STRT_DATE")),
                     d(r.get("ASSGN_TERM_DATE")), d(r.get("ASSGN_EFF_DATE"))))
    ins("bsee_lease_owner", ["lease_number", "mms_company_num", "bus_asc_name",
                             "seq", "asgn_status_code", "owner_aliquot_cd",
                             "assignment_pct", "owner_group_code", "assgn_aprv_date",
                             "mms_strt_date", "assgn_term_date", "assgn_eff_date"], data)

    # 5. Assignments
    data = [(k, s(r.get("LEASE_NUMBER"), 20), s(r.get("AREA"), 20),
             s(r.get("BLOCK"), 20), d(r.get("DATE_RECEIVED")),
             d(r.get("DATE_RETURNED")), d(r.get("APPROVED_DATE")),
             s(r.get("ASSIGNMENT_TYPE"), 60), s(r.get("ASSIGNOR_NAME"), 300),
             s(r.get("ASSIGNEE_NAME"), 300), s(r.get("RETURNED_REMARK"), 1000))
            for k, r in enumerate(rows("assignments",
                                       "AssignmentsRawData/mv_assignments.txt"), 1)]
    ins("bsee_assignment", ["seq", "lease_number", "area", "block", "date_received",
                            "date_returned", "approved_date", "assignment_type",
                            "assignor_name", "assignee_name", "returned_remark"], data)

    # 6. Production per lease
    data = []
    for k, r in enumerate(rows("production",
                               "ProductionRawData/mv_productiondata.txt"), 1):
        # 15 rows without LEASE_NUMBER (2024-03 .. 2026-05) are kept; seq is the key.
        ln, yr, mo = s(r.get("LEASE_NUMBER"), 20), i(r.get("PROD_YEAR")), i(r.get("PROD_MONTH"))
        if yr is None or mo is None:
            continue
        data.append((ln, yr, mo, f(r.get("LEASE_OIL_PROD")), f(r.get("LEASE_GWG_PROD")),
                     f(r.get("LEASE_CONDN_PROD")), f(r.get("LEASE_OWG_PROD")),
                     f(r.get("LEASE_WTR_PROD")), s(r.get("LEASE_PROD_COMP"), 20), k))
    ins("bsee_production", ["lease_number", "prod_year", "prod_month",
                            "lease_oil_prod", "lease_gwg_prod", "lease_condn_prod",
                            "lease_owg_prod", "lease_wtr_prod", "lease_prod_comp",
                            "seq"], data, page=5000)

    # 7. Production per platform (3rd aggregation level)
    data = [(k, s(r.get("COMPLEX_ID_NUM"), 20), s(r.get("STRUCTURE_NUMBER"), 20),
             s(r.get("AREA_CODE"), 20), s(r.get("BLOCK_NUMBER"), 20),
             s(r.get("LEASE_NUMBER"), 20), s(r.get("STRUCTURE_NAME"), 200),
             d(r.get("INSTALL_DATE")), d(r.get("REMOVAL_DATE")),
             s(r.get("PF_OPERATOR"), 300), s(r.get("PF_OPERATOR_NUM"), 20),
             d(r.get("PRODUCTION_DATE")), i(r.get("PRODUCING_WELLS")),
             f(r.get("BOPD")), f(r.get("MCFPD")), f(r.get("BOEPD")), f(r.get("BWPD")),
             s(r.get("REGION_CODE"), 10))
            for k, r in enumerate(rows(
                "prod_by_platform",
                "ProdByPlatformRawData/mv_prod_by_platform_all.txt"), 1)]
    ins("bsee_prod_by_platform",
        ["seq", "complex_id_num", "structure_number", "area_code", "block_number",
         "lease_number", "structure_name", "install_date", "removal_date",
         "pf_operator", "pf_operator_num", "production_date", "producing_wells",
         "bopd", "mcfpd", "boepd", "bwpd", "region_code"], data, page=5000)

    # 8. Platforms
    seen, data = set(), []
    for r in rows("platform", "PlatStrucRawData/mv_platstruc_structures.txt"):
        k = (s(r.get("STRUCTURE_NUMBER"), 20), s(r.get("COMPLEX_ID_NUM"), 20))
        if None in k or k in seen:
            continue
        seen.add(k)
        data.append(k + (s(r.get("STRUCTURE_NAME"), 200), s(r.get("STRUC_TYPE_CODE"), 20),
                         s(r.get("AREA_CODE"), 20), s(r.get("BLOCK_NUMBER"), 20),
                         s(r.get("FIELD_NAME_CODE"), 20), s(r.get("BUS_ASC_NAME"), 300),
                         s(r.get("LEASE_NUMBER"), 20), s(r.get("MAJ_STRUC_FLAG"), 10),
                         d(r.get("INSTALL_DATE")), d(r.get("REMOVAL_DATE")),
                         s(r.get("DISTRICT_CODE"), 20), s(r.get("HELIPORT_FLAG"), 10),
                         f(r.get("WATER_DEPTH")), f(r.get("LATITUDE")),
                         f(r.get("LONGITUDE")), s(r.get("ATTENDED_8_HR_FL"), 10),
                         s(r.get("MANNED_24_HR_FL"), 10), d(r.get("STE_CLRNCE_DATE"))))
    ins("bsee_platform", ["structure_number", "complex_id_num", "structure_name",
                          "struc_type_code", "area_code", "block_number",
                          "field_name_code", "bus_asc_name", "lease_number",
                          "maj_struc_flag", "install_date", "removal_date",
                          "district_code", "heliport_flag", "water_depth",
                          "latitude", "longitude", "attended_8_hr_fl",
                          "manned_24_hr_fl", "ste_clrnce_date"], data)

    # 8b. INCs per platform: all rows, including 14,629 identical ones
    # (BSEE's own count mv_platstruc_inccount counts them as separate INCs)
    data = [(k, s(r.get("ID_NUMBER"), 20), s(r.get("STRUCTURE_NUMBER"), 20),
             s(r.get("STRUCTURE_NAME"), 200), s(r.get("INC_NUMBER"), 20),
             s(r.get("INC_ENFRC_CODE"), 5), s(r.get("MMS_COMPANY_NUM"), 20),
             s(r.get("COMPANY_NAME"), 300), d(r.get("INC_ISSUE_DATE")),
             d(r.get("INSP_DATE")))
            for k, r in enumerate(rows("platform",
                                       "PlatStrucRawData/mv_platstruc_platformincs.txt"), 1)]
    ins("bsee_platform_inc", ["seq", "complex_id_num", "structure_number",
                              "structure_name", "inc_number", "inc_enfrc_code",
                              "mms_company_num", "company_name", "inc_issue_date",
                              "insp_date"], data, page=5000)

    # 8c. Disposition of removed platforms
    seen, data = set(), []
    for r in rows("platform", "PlatStrucRawData/mv_platstruc_removaldisp.txt"):
        k = (s(r.get("COMPLEX_ID_NUM"), 20), s(r.get("STRUCTURE_NUMBER"), 20))
        if None in k or k in seen:
            continue
        seen.add(k)
        data.append(k + (s(r.get("REMOVAL_DISPOSITION"), 60),))
    ins("bsee_platform_removal", ["complex_id_num", "structure_number",
                                  "removal_disposition"], data)

    # 9. Decommissioning costs (P50/P70/P90)
    # 14 proposed wells have no API_WELL_NUMBER. They are kept and numbered after
    # all rows with an API number, so the seq (and IRI) of keyed rows does not depend on them.
    def well_row(api, k, kind, r):
        return (api, k, kind, s(r.get("WELL_NAME"), 200),
                s(r.get("BOTM_LEASE_NUM"), 20), s(r.get("BOTM_AREA_CODE"), 20),
                s(r.get("BOTM_BLOCK_NUM"), 20), s(r.get("SURF_LEASE_NUM"), 20),
                s(r.get("BOREHOLE_STAT_CD"), 20),
                f(r.get("WELL_INST_DCOM_P50")), f(r.get("WELL_INST_DCOM_P70")),
                f(r.get("WELL_INST_DCOM_P90")), f(r.get("WELL_INST_DCOM_INDTR")),
                d(r.get("EFFECTIVE_DATE")))

    data, k, keyless = [], 0, []
    for kind, member in (("SPUD", "DecomCostEstRawData/mv_decom_cost_spud_well.txt"),
                         ("PROP", "DecomCostEstRawData/mv_decom_cost_prop_well.txt")):
        for r in rows("decom_cost_est", member):
            api = s(r.get("API_WELL_NUMBER"), 20)
            if not api:
                keyless.append((kind, r))
                continue
            k += 1
            data.append(well_row(api, k, kind, r))
    for kind, r in keyless:
        k += 1
        data.append(well_row(None, k, kind, r))
    ins("bsee_decom_cost_well",
        ["api_well_number", "seq", "kind", "well_name", "botm_lease_num",
         "botm_area_code", "botm_block_num", "surf_lease_num", "borehole_stat_cd",
         "well_inst_dcom_p50", "well_inst_dcom_p70", "well_inst_dcom_p90",
         "well_inst_dcom_indtr", "effective_date"], data)

    data, k = [], 0
    for kind, member in (("INST", "DecomCostEstRawData/mv_decom_cost_inst_plat.txt"),
                         ("PROP", "DecomCostEstRawData/mv_decom_cost_prop_plat.txt")):
        for r in rows("decom_cost_est", member):
            k += 1
            data.append((s(r.get("AUTH_TYPE_CODE"), 20), s(r.get("AUTH_NUMBER"), 40),
                         s(r.get("COMPLEX_ID_NUM"), 20), s(r.get("STRUCTURE_NUMBER"), 20),
                         k, kind, s(r.get("AREA_CODE"), 20), s(r.get("BLOCK_NUMBER"), 20),
                         s(r.get("STRUCTURE_NAME"), 200),
                         f(r.get("PLT_REMOVAL_DCOM_P50")), f(r.get("PLT_REMOVAL_DCOM_P70")),
                         f(r.get("PLT_REMOVAL_DCOM_P90")),
                         f(r.get("PLT_REMOVAL_DCOM_INDTR")),
                         f(r.get("PLT_SITE_CLRNC_DCOM_P50")),
                         f(r.get("PLT_SITE_CLRNC_DCOM_P70")),
                         f(r.get("PLT_SITE_CLRNC_DCOM_P90")),
                         f(r.get("PLT_SITE_CLRNC_DCOM_INDTR")), d(r.get("EFFECTIVE_DATE"))))
    ins("bsee_decom_cost_platform",
        ["auth_type_code", "auth_number", "complex_id_num", "structure_number",
         "seq", "kind", "area_code", "block_number", "structure_name",
         "plt_removal_dcom_p50", "plt_removal_dcom_p70", "plt_removal_dcom_p90",
         "plt_removal_dcom_indtr", "plt_site_clrnc_dcom_p50", "plt_site_clrnc_dcom_p70",
         "plt_site_clrnc_dcom_p90", "plt_site_clrnc_dcom_indtr", "effective_date"], data)

    data = []
    for k, r in enumerate(rows("decom_cost_est",
                               "DecomCostEstRawData/mv_decom_cost_estimates.txt"), 1):
        ln = s(r.get("LEASE_NUMBER"), 20)
        rw = s(r.get("ROW_NUMBER"), 20)
        ru = s(r.get("RUE_NUMBER"), 20)
        if not (ln or rw or ru):
            continue
        data.append((ln, rw, ru, k, s(r.get("LEASE_STATUS_CD"), 20),
                     f(r.get("BLK_MAX_WTR_DPTH")), s(r.get("PA_ADJUSTMENT_FL"), 1),
                     i(r.get("WELL_INST_DCOM_COUNT")),
                     i(r.get("WELL_PRP_DCOM_COUNT")), i(r.get("PTFRM_INST_DCOM_COUNT")),
                     i(r.get("PTFRM_PRP_DCOM_COUNT")),
                     i(r.get("PTFRM_INST_SITE_CLRNCE_COUNT")),
                     i(r.get("PTFRM_PRP_SITE_CLRNCE_COUNT")), i(r.get("PPL_INST_DCOM_COUNT")),
                     i(r.get("PPL_PRP_DCOM_COUNT")), s(r.get("AREA_CODE"), 20),
                     s(r.get("BLOCK_NUMBER"), 20), d(r.get("UPDATED_DATE"))))
    ins("bsee_decom_cost_estimate",
        ["lease_number", "row_number_", "rue_number", "seq", "lease_status_cd",
         "blk_max_wtr_dpth", "pa_adjustment_fl",
         "well_inst_dcom_count", "well_prp_dcom_count", "ptfrm_inst_dcom_count",
         "ptfrm_prp_dcom_count", "ptfrm_inst_site_clrnce_count",
         "ptfrm_prp_site_clrnce_count", "ppl_inst_dcom_count", "ppl_prp_dcom_count",
         "area_code", "block_number", "updated_date"], data)

    # 9b. Pipeline decommissioning costs (installed / proposed)
    data = []
    for kind, member in (("INST", "DecomCostEstRawData/mv_decom_cost_inst_pipe.txt"),
                         ("PROP", "DecomCostEstRawData/mv_decom_cost_prop_pipe.txt")):
        for r in rows("decom_cost_est", member):
            data.append((kind, s(r.get("SEGMENT_NUM"), 20), s(r.get("AUTH_TYPE_CODE"), 20),
                         s(r.get("AUTH_NUMBER"), 40), s(r.get("ORIG_LSE_NUM"), 20),
                         s(r.get("ORIG_AR_CODE"), 20), s(r.get("ORIG_BLK_NUM"), 20),
                         s(r.get("ORIG_ID_NAME"), 200), f(r.get("SEGMENT_DCOM_P50")),
                         f(r.get("SEGMENT_DCOM_P70")), f(r.get("SEGMENT_DCOM_P90")),
                         f(r.get("SEGMENT_DCOM_INDTR")), s(r.get("STATUS_CODE"), 20),
                         s(r.get("PPL_SIZE_CODE"), 20), s(r.get("PROD_CODE"), 40),
                         s(r.get("DEST_LSE_NUM"), 20), s(r.get("DEST_AR_CODE"), 20),
                         s(r.get("DEST_BLK_NUM"), 20), s(r.get("DEST_ID_NAME"), 200),
                         d(r.get("EFFECTIVE_DATE"))))
    ins("bsee_decom_cost_pipeline",
        ["kind", "segment_num", "auth_type_code", "auth_number", "orig_lse_num",
         "orig_ar_code", "orig_blk_num", "orig_id_name", "segment_dcom_p50",
         "segment_dcom_p70", "segment_dcom_p90", "segment_dcom_indtr", "status_code",
         "ppl_size_code", "prod_code", "dest_lse_num", "dest_ar_code", "dest_blk_num",
         "dest_id_name", "effective_date"], data)

    # 9c. Cost totals per authorization and item
    data = [(k, s(r.get("AUTH_TYPE_CODE"), 20), s(r.get("AUTH_NUMBER"), 40),
             s(r.get("TYPE"), 60), i(r.get("CNT")), f(r.get("P50_COST")),
             f(r.get("P70_COST")), f(r.get("P90_COST")), f(r.get("DTR_COST")))
            for k, r in enumerate(rows("decom_cost_est",
                                       "DecomCostEstRawData/mv_decom_cost_totals.txt"), 1)]
    ins("bsee_decom_cost_total", ["seq", "auth_type_code", "auth_number", "item_type",
                                  "item_count", "p50_cost", "p70_cost", "p90_cost",
                                  "dtr_cost"], data)

    # 10. Pipeline segments
    # Some segments appear twice in the source; the rows differ only in
    # ROW_STATUS_CODE (set once, empty once). The first row wins, the set
    # status is taken over.
    pipe = rows("pipeline_permit", "PipePermRawData/mv_pipeperm_segments.txt")
    row_status = {}
    for r in pipe:
        k, v = s(r.get("SEGMENT_NUM"), 20), s(r.get("ROW_STATUS_CODE"), 20)
        if k and v and k not in row_status:
            row_status[k] = v
    seen, data = set(), []
    for r in pipe:
        k = s(r.get("SEGMENT_NUM"), 20)
        if not k or k in seen:
            continue
        seen.add(k)
        r = dict(r, ROW_STATUS_CODE=row_status.get(k))
        data.append((k, s(r.get("ORIG_ID_NAME"), 200), s(r.get("ORIG_AR_CODE"), 20),
                     s(r.get("ORIG_BLK_NUM"), 20), s(r.get("ORIG_LSE_NUM"), 20),
                     s(r.get("DEST_ID_NAME"), 200), s(r.get("DEST_AR_CODE"), 20),
                     s(r.get("DEST_BLK_NUM"), 20), s(r.get("DEST_LSE_NUM"), 20),
                     d(r.get("APPROVED_DATE")), s(r.get("STATUS_CODE"), 20),
                     s(r.get("PPL_SIZE_CODE"), 20), s(r.get("ROW_NUMBER"), 40),
                     s(r.get("PROD_CODE"), 40), s(r.get("FACIL_OPERATOR"), 20),
                     s(r.get("FACIL_OPERATOR_NAME"), 300),
                     f(r.get("SEG_LENGTH")), f(r.get("MAX_WTR_DPTH")), f(r.get("MAOP_PRSS")),
                     s(r.get("ROW_STATUS_CODE"), 20), s(r.get("AUTHCODE"), 10),
                     (s(r.get("BIDIR_FLAG"), 1) or "").upper() or None,
                     d(r.get("INIT_HS_DT")), d(r.get("ABAN_APROV_DT")), d(r.get("ABAN_DATE")),
                     d(r.get("OUT_OF_SERVICE_DATE")), d(r.get("TEMP_CESS_DATE")),
                     d(r.get("FLUSH_AND_FILL_DATE"))))
    ins("bsee_pipeline_segment",
        ["segment_num", "orig_id_name", "orig_ar_code", "orig_blk_num",
         "orig_lse_num", "dest_id_name", "dest_ar_code", "dest_blk_num",
         "dest_lse_num", "approved_date", "status_code", "ppl_size_code",
         "row_number_", "prod_code", "facil_operator", "facil_operator_name",
         "seg_length", "max_wtr_dpth", "maop_prss", "row_status_code", "authcode",
         "bidir_flag", "init_hs_dt", "aban_aprov_dt", "aban_date",
         "out_of_service_date", "temp_cess_date", "flush_and_fill_date"], data)

    # 11. Incidents
    data = [(k, d(r.get("DATE_OCCURRED")), s(r.get("MILITARY_TIME"), 10),
             s(r.get("LEASE_NUMBER"), 20), s(r.get("AREA_BLOCK"), 60),
             s(r.get("ACCIDENT_TYPE"), 400), s(r.get("PANEL_DISTRICT"), 60),
             s(r.get("STATUS"), 60))
            for k, r in enumerate(rows("incident_inv",
                                       "IncInvRawData/mv_acc_investigations.txt"), 1)]
    ins("bsee_incident", ["seq", "date_occurred", "military_time", "lease_number",
                          "area_block", "accident_type", "panel_district",
                          "status"], data)

    conn.commit()
    print("-" * 70)
    for t in TABLES[::-1]:
        if t in n:
            print(f"[OK] {t:30s} {n[t]:>9d}")
    print(f"{'TOTAL':32s} {sum(n.values()):>9d}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
