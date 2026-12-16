# -*- coding: utf-8 -*-
"""Loads the NSTA JSON dumps into PostgreSQL (target schema for the R2RML)."""
import datetime as dt
import json, os, re, sys, zipfile
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="nsta", user="riddle", password="riddle")
# Optional target schema (e.g. a staging schema that is swapped in afterwards).
SCHEMA = os.environ.get("NSTA_SCHEMA", "public")

TABLES = [
    "nsta_unlicensed_block", "nsta_subsea_point", "nsta_surface_installation",
    "nsta_pipeline",
    "nsta_carbon_storage_licence", "nsta_relinquishment", "nsta_licence_block",
    "nsta_licence_field", "nsta_licence_party", "nsta_licence_group", "nsta_licence",
    "nsta_field_production", "nsta_field", "nsta_wellbore",
]


def load(key):
    """Reads a layer — preferably from nsta_layers.zip (16 MB instead of 222 MB
    uncompressed), falls back to the raw .json files if the fetcher has
    just run."""
    zp = os.path.join(DATA, "nsta_layers.zip")
    if os.path.exists(zp):
        with zipfile.ZipFile(zp) as z:
            name = key + ".json"
            if name in z.namelist():
                return json.loads(z.read(name).decode("utf-8"))
    return json.load(open(os.path.join(DATA, key + ".json"), encoding="utf-8"))


def d(ms):
    """ArcGIS delivers dates as epoch milliseconds (also negative)."""
    if ms in (None, ""):
        return None
    try:
        return dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc) \
            .__add__(dt.timedelta(milliseconds=float(ms))).date()
    except (ValueError, OverflowError, OSError):
        return None


def s(v, n=None):
    if v is None:
        return None
    t = str(v).strip()
    if t in ("", "N/A", "No Data Available"):
        return None
    return t[:n] if n else t


def f(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def i(v):
    if v in (None, ""):
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def split_multi(v):
    """LICORG/FIELDS are comma-separated multi-values in one column."""
    if not v:
        return []
    return [p.strip() for p in str(v).split(",") if p.strip()]


# Company names may themselves contain ", " before a legal-form suffix
# ("ARCO BRITISH LIMITED, LLC (FC005677)"). A comma therefore separates two
# parties only if the next fragment does not start with such a suffix.
# In the data only "LLC" occurs; the other suffixes
# are listed so that the rule does not depend on the snapshot.
_PARTY_SEP = re.compile(r",(?!\s*(?:LLC|INC|L\.?P|LTD|PLC|B\.?V|S\.?A)\b)\s*")


def split_names(v):
    """Splits LICORG/SUBOPORG into company names (see _PARTY_SEP)."""
    if not v:
        return []
    return [p.strip() for p in _PARTY_SEP.split(str(v)) if p.strip()]


def main():
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    if SCHEMA != "public":
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    cur.execute(f"SET search_path TO {SCHEMA}")
    for t in TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")

    n = {}

    # Wellbores: both CRS in one table, distinguished by a column
    WB = ["wellregno", "wellorigin", "originstat", "parentwell", "name",
          "wellalias", "wellsuffix", "slotno", "multilat", "designated"]
    rows = []
    for crs, key in (("WGS84", "wellbore_tophole_wgs84"),
                     ("ED50", "wellbore_tophole_ed50")):
        for r in load(key)["rows"]:
            g = r.get
            rows.append((
                crs, i(g("OBJECTID")),
                s(g("WELLREGNO"), 60), s(g("WELLORIGIN"), 60), s(g("ORIGINSTAT"), 60),
                s(g("PARENTWELL"), 60), s(g("NAME"), 120), s(g("WELLALIAS"), 200),
                s(g("WELLSUFFIX"), 20), s(g("SLOTNO"), 20), s(g("MULTILAT"), 10),
                s(g("DESIGNATED"), 10),
                d(g("SPUDDATE")), d(g("DATETDREAC")), d(g("COMPLEDATE")), d(g("RELEASEDAT")),
                s(g("ORIGINTENT"), 80), s(g("CURRWELLIN"), 80), s(g("DEVTYPE"), 80),
                s(g("COMPLESTAT"), 80), s(g("WELLOPSTAT"), 80), s(g("WELLBRSTAT"), 80),
                s(g("TARGETFLD"), 120), s(g("PRIMARYTAR"), 40), s(g("PROSPECT"), 120),
                s(g("LICTYPE"), 40), s(g("LICNO"), 40), s(g("TDLICNO"), 40),
                s(g("SUBAREAOP"), 200), s(g("SUBOPPREV"), 400), s(g("SUBOPGRP"), 200),
                s(g("TDOPERATOR"), 200), s(g("TDOPPREV"), 400), s(g("TDOPGRP"), 200),
                s(g("RESWOP"), 200), s(g("RESWOPPREV"), 400), s(g("RESWOPGRP"), 200),
                s(g("RESWOPRES"), 200), s(g("RESDOP"), 200), s(g("RESDOPPREV"), 400),
                s(g("RESDOPGRP"), 200), s(g("RESDOPREAS"), 200),
                s(g("DEVIATTYP"), 80), s(g("DATUMTYPE"), 80),
                f(g("DATELEV_F")), f(g("DATELEV_M")), f(g("TDMDDEPF")), f(g("TDMDDEPM")),
                f(g("TDTVDSSF")), f(g("TDTVDSSM")), f(g("TDDATDEP_F")), f(g("TDDATDEP_M")),
                f(g("STMDDEPF")), f(g("STMDDEPM")), f(g("STTVDSSF")), f(g("STTVDSSM")),
                f(g("GRNDELEV_F")), f(g("GRNDELEV_M")), f(g("WATDEP_F")), f(g("WATDEP_M")),
                f(g("MXTDTEMPC")), f(g("MXTDTEMPF")), f(g("MNTDTEMPC")), f(g("MNTDTEMPF")),
                s(g("TD_AGE"), 120), s(g("SDTRKTYPE"), 80), s(g("PARENTROLE"), 80),
                s(g("FLUIDTYPES"), 120), s(g("FLOWCLASS"), 120), s(g("OTHERCLASS"), 120),
                s(g("WELLCONVEN"), 80), s(g("UNCWELTYP"), 80), s(g("TEMPCLASS"), 80),
                s(g("PRESSCLASS"), 80), s(g("PLATFORM"), 40), s(g("FACILITY"), 200),
                s(g("FACTYPE"), 80), s(g("FACSTATUS"), 80), s(g("FIXMOBILE"), 40),
                s(g("TOPHOLEXDD"), 40), s(g("TOPHOLEYDD"), 40),
                s(g("BOTHOLEXDD"), 40), s(g("BOTHOLEYDD"), 40),
                s(g("TOPHOLEDTM"), 40), s(g("BOTHOLEDTM"), 40),
                s(g("COUNTRYCOD"), 20), s(g("OPEN_DATA"), 10),
            ))
    cols = ("crs,objectid," + ",".join(WB) + ","
            "spuddate,datetdreac,completedate,releasedat,"
            "origintent,currwellin,devtype,complestat,wellopstat,wellbrstat,"
            "targetfld,primarytar,prospect,lictype,licno,tdlicno,"
            "subareaop,subopprev,subopgrp,tdoperator,tdopprev,tdopgrp,"
            "reswop,reswopprev,reswopgrp,reswopres,resdop,resdopprev,"
            "resdopgrp,resdopreas,deviattyp,datumtype,"
            "datelev_f,datelev_m,tdmddepf,tdmddepm,tdtvdssf,tdtvdssm,"
            "tddatdep_f,tddatdep_m,stmddepf,stmddepm,sttvdssf,sttvdssm,"
            "grndelev_f,grndelev_m,watdep_f,watdep_m,"
            "mxtdtempc,mxtdtempf,mntdtempc,mntdtempf,"
            "td_age,sdtrktype,parentrole,fluidtypes,flowclass,otherclass,"
            "wellconven,uncweltyp,tempclass,pressclass,platform,facility,"
            "factype,facstatus,fixmobile,topholexdd,topholeydd,"
            "botholexdd,botholeydd,topholedtm,botholedtm,countrycod,open_data")
    ph = ",".join(["%s"] * len(cols.split(",")))
    execute_batch(cur, f"INSERT INTO nsta_wellbore ({cols}) VALUES ({ph})",
                  rows, page_size=1000)
    n["nsta_wellbore"] = len(rows)

    # Fields incl. repeating group
    lic_cols, eq_cols = [], []
    for k in range(1, 21):
        lic_cols.append("currlic" if k == 1 else f"currlic{k}")
        eq_cols.append("equity" if k == 1 else f"equity{k}")
    rows = []
    for r in load("field")["rows"]:
        g = r.get
        base = [i(g("OBJECTID")), s(g("FIELDNAME"), 120), s(g("NAME_SHORT"), 120),
                s(g("FIELDTYPE"), 80), s(g("STATUS"), 120), s(g("STAT_CODE"), 40),
                s(g("DISC_DATE"), 20), s(g("PROD_DATE"), 20), s(g("DISC_WELL"), 120),
                f(g("DEPTH_M")), s(g("DET_STATUS"), 120), s(g("ORIG_OP"), 200),
                s(g("CURR_OPER"), 200), s(g("ORIG_LIC"), 80), s(g("ORIG_LIC_2"), 80),
                s(g("ORIG_LIC_3"), 80), s(g("ORIG_LIC_4"), 80), s(g("ORIG_LIC_5"), 80)]
        for k in range(1, 21):
            base.append(s(g("CURRLIC" if k == 1 else f"CURRLIC{k}"), 200))
            base.append(f(g("EQUITY" if k == 1 else f"EQUITY{k}")))
        rows.append(tuple(base))
    fcols = ("objectid,fieldname,name_short,fieldtype,status,stat_code,"
             "disc_date,prod_date,disc_well,depth_m,det_status,orig_op,"
             "curr_oper,orig_lic,orig_lic_2,orig_lic_3,orig_lic_4,orig_lic_5,"
             + ",".join(f"{a},{b}" for a, b in zip(lic_cols, eq_cols)))
    ph = ",".join(["%s"] * len(fcols.split(",")))
    execute_batch(cur, f"INSERT INTO nsta_field ({fcols}) VALUES ({ph})", rows)
    n["nsta_field"] = len(rows)

    # Production
    PC = ["OBJECTID", "FIELDNAME", "FIELDAREA", "LOCATION", "ORGGRPNM", "UNITNAME",
          "UNITTYPCOD", "UNITTYPDES", "PERIODYRMN", "PERIODYR", "PERIODMNTH",
          "PERIODMNNM", "PERIODDATE", "OILPRODMAS", "OILPRODM3", "OILPRODMBD",
          "OILPRDDENS", "AGASPRODMA", "AGASPROKSM", "AGASPROMMS", "AGASPRODEN",
          "DGASPRODMA", "DGASPROKSM", "DGASPROMMS", "DGASPRODEN", "GCONDMASS",
          "GCONDVOL", "GCONDMBD", "GCONDDEN", "GASINJCV", "GASINJVOL", "GASPIPCV",
          "GASPIPVOL", "GASPIPVOLM", "GASPIPDENS", "GASFLARVOL", "GASFLARDEN",
          "GASFLARNH", "GASVENTVOL", "GASVENTDEN", "GASVENTNH", "INJWATVOL",
          "INJWATMBD", "WATPRODVOL", "WATPRODMBD", "REINJWATVO"]
    TXT = {"FIELDNAME", "FIELDAREA", "LOCATION", "ORGGRPNM", "UNITNAME",
           "UNITTYPCOD", "UNITTYPDES", "PERIODYRMN", "PERIODMNNM"}
    rows = []
    for r in load("field_production")["rows"]:
        t = []
        for c in PC:
            v = r.get(c)
            if c == "PERIODDATE":
                t.append(d(v))
            elif c in ("OBJECTID", "PERIODYR", "PERIODMNTH"):
                t.append(i(v))
            elif c in TXT:
                t.append(s(v, 200))
            else:
                t.append(f(v))
        rows.append(tuple(t))
    ph = ",".join(["%s"] * len(PC))
    execute_batch(cur, f"INSERT INTO nsta_field_production ({','.join(c.lower() for c in PC)}) "
                       f"VALUES ({ph})", rows, page_size=2000)
    n["nsta_field_production"] = len(rows)

    # Licences + resolution of the multi-values
    rows, parties, groups, licfields = [], [], [], []
    for r in load("licence")["rows"]:
        g = r.get
        ref = s(g("LICREF"), 40)
        rows.append((
            i(g("OBJECTID")), i(g("DATAPID")), ref, i(g("LICNO")),
            s(g("LICPREFIX"), 20), s(g("LICTYPE"), 80), s(g("LICSTATUS"), 80),
            s(g("LOCATION"), 40), s(g("BLOCKREF"), 4000), s(g("FIELDS"), 4000),
            s(g("LICORG"), 4000), s(g("LICORGGRP"), 4000), s(g("SUBOPORG"), 4000),
            s(g("SUBOPGRPS"), 4000), s(g("REGIONS"), 400),
            d(g("LICSTARTDT")), d(g("LICENDDT")), d(g("LICEXPDT")),
            f(g("AGREED_KM2")), f(g("CALC_KM2")),
            d(g("PH_A_START")), d(g("PH_A_END")), d(g("PH_B_START")), d(g("PH_B_END")),
            d(g("PH_C_START")), d(g("PH_C_END")), s(g("CUR_PHASE"), 40),
            d(g("TM_1_START")), d(g("TM_1_END")), d(g("TM_2_START")), d(g("TM_2_END")),
            d(g("TM_3_START")), d(g("TM_3_END")), s(g("CUR_TERM"), 40),
            i(g("NO_EXTNS")), s(g("HASTM1"), 10), s(g("RNDTYPE"), 80), s(g("RNDNO"), 40),
            d(g("RNDSTARTDT")), d(g("RNDENDDT")), s(g("ADMORG"), 200),
            s(g("ADMHISTNME"), 400), s(g("ADMPRVNAMS"), 1000), s(g("ADMORGNO"), 60),
            s(g("ADMORGGRP"), 200), s(g("URL"), 600), s(g("OPEN_DATA"), 10),
        ))
        if not ref:
            continue
        # Names and groups are not paired: the group list is de-duplicated in
        # the source, so position k of the names is not position k of the
        # groups. Both lists are kept separately.
        for role, oc, gc in (("LICENSEE", "LICORG", "LICORGGRP"),
                             ("OPERATOR", "SUBOPORG", "SUBOPGRPS")):
            for k, nm in enumerate(split_names(g(oc)), 1):
                parties.append((ref, k, role, nm[:400]))
            for k, gr in enumerate(split_multi(g(gc)), 1):
                groups.append((ref, k, role, gr[:400]))
        for k, fn in enumerate(split_multi(g("FIELDS")), 1):
            licfields.append((ref, k, fn[:200]))
    lc = ("objectid,datapid,licref,licno,licprefix,lictype,licstatus,location,"
          "blockref,fields,licorg,licorggrp,suboporg,subopgrps,regions,"
          "licstartdt,licenddt,licexpdt,agreed_km2,calc_km2,"
          "ph_a_start,ph_a_end,ph_b_start,ph_b_end,ph_c_start,ph_c_end,cur_phase,"
          "tm_1_start,tm_1_end,tm_2_start,tm_2_end,tm_3_start,tm_3_end,cur_term,"
          "no_extns,hastm1,rndtype,rndno,rndstartdt,rndenddt,admorg,admhistnme,"
          "admprvnams,admorgno,admorggrp,url,open_data")
    execute_batch(cur, f"INSERT INTO nsta_licence ({lc}) VALUES "
                       f"({','.join(['%s']*len(lc.split(',')))})", rows)
    n["nsta_licence"] = len(rows)
    execute_batch(cur, "INSERT INTO nsta_licence_party "
                       "(licref,seq,role,org_name) VALUES (%s,%s,%s,%s) "
                       "ON CONFLICT DO NOTHING", parties)
    n["nsta_licence_party"] = len(parties)
    execute_batch(cur, "INSERT INTO nsta_licence_group "
                       "(licref,seq,role,org_group) VALUES (%s,%s,%s,%s) "
                       "ON CONFLICT DO NOTHING", groups)
    n["nsta_licence_group"] = len(groups)
    execute_batch(cur, "INSERT INTO nsta_licence_field (licref,seq,fieldname) "
                       "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", licfields)
    n["nsta_licence_field"] = len(licfields)

    # Licence blocks
    BC = ["OBJECTID", "LICBLOCKID", "QUADNO", "BLOCKNO", "BLOCKSUFFI", "BLOCKREF",
          "BLCKSTRTDT", "AGREED_KM2", "CALC_KM2", "LICTYPE", "LICNO", "LICREF",
          "LICSTARTDT", "INITENDDT", "SECENDDT", "LICENDDT", "LICSTATUS", "RNDTYPE",
          "RNDNO", "LOCATION", "LICSUBTYPE", "ORIGIDATUM", "ADMORG", "ADMORGGRP",
          "LICORG", "LICORGGRP", "OPORG", "OPORGGRP", "REGION", "RNDSTARTDT",
          "RNDENDDT", "OPEN_DATA"]
    DATE_C = {"BLCKSTRTDT", "LICSTARTDT", "INITENDDT", "SECENDDT", "LICENDDT",
              "RNDSTARTDT", "RNDENDDT"}
    NUM_C = {"AGREED_KM2", "CALC_KM2"}
    INT_C = {"OBJECTID", "LICBLOCKID", "BLOCKNO", "LICNO"}
    rows = []
    for r in load("licence_block")["rows"]:
        rows.append(tuple(d(r.get(c)) if c in DATE_C else
                          f(r.get(c)) if c in NUM_C else
                          i(r.get(c)) if c in INT_C else s(r.get(c))
                          for c in BC))   # no length cap
    execute_batch(cur, f"INSERT INTO nsta_licence_block "
                       f"({','.join(c.lower() for c in BC)}) VALUES "
                       f"({','.join(['%s']*len(BC))})", rows)
    n["nsta_licence_block"] = len(rows)

    # Relinquishments
    RC = ["OBJECTID", "REL_ID", "RELDATE", "BLOCKREF", "QUADNO", "BLOCKNO",
          "BLOCKSUFF", "LICREF", "LICTYPE", "LICNO", "RNDTYPE", "RNDNO", "ADMORG",
          "ADMORGGRP", "LICORG", "LICORGGRP", "SUBAREAORG", "SAREAORGRP",
          "LOCATION", "ORIGDATUM", "RELREPORT", "BLCKSTRTDT", "REL_CHECK",
          "LINK", "OPEN_DATA"]
    rows = []
    for r in load("licence_relinquished")["rows"]:
        rows.append(tuple(d(r.get(c)) if c in ("RELDATE", "BLCKSTRTDT") else
                          i(r.get(c)) if c in ("OBJECTID", "BLOCKNO", "LICNO") else
                          s(r.get(c)) for c in RC))   # no length cap
    execute_batch(cur, f"INSERT INTO nsta_relinquishment "
                       f"({','.join(c.lower() for c in RC)}) VALUES "
                       f"({','.join(['%s']*len(RC))})", rows, page_size=1000)
    n["nsta_relinquishment"] = len(rows)

    # CO2 storage licences
    CC = ["OBJECTID", "LICREF", "LICNAME", "LICTYPE", "LICSTATUS", "RNDNO",
          "EXPLO_OPR", "PART_ORG_1", "PART_ORG_2", "PART_ORG_3", "PART_ORG_4",
          "LICAWRDPRO", "LICSTARTDT", "LICDOCURL", "PUBREGURL", "PMIT_APRV",
          "PMIT_ST_DT", "PMITDOCURL", "STORE_OPR"]
    rows = [tuple(d(r.get(c)) if c in ("LICSTARTDT", "PMIT_ST_DT") else
                  i(r.get(c)) if c == "OBJECTID" else s(r.get(c), 600) for c in CC)
            for r in load("carbon_storage_licence")["rows"]]
    execute_batch(cur, f"INSERT INTO nsta_carbon_storage_licence "
                       f"({','.join(c.lower() for c in CC)}) VALUES "
                       f"({','.join(['%s']*len(CC))})", rows)
    n["nsta_carbon_storage_licence"] = len(rows)

    # Pipelines (active + removed)
    PL = ["OBJECTID", "FEATURE_ID", "NSTAPIPNO", "PIPE_NAME", "INF_TYPE",
          "REP_GROUP", "REP_OWNER", "REP_OPERTR", "REP_HOLDER", "FLUID", "PIPE_SYS",
          "DESCRIPTIO", "STATUS", "DIAMETERMM", "LENGTH_M", "INT_DIAM", "MX_OP_PRES",
          "THICKNESS", "INSUL_TYPE", "BUNDLE", "CRS_CODE", "CRS_NAME", "START_DATE",
          "END_DATE", "END_REAS", "UNTRENCHED", "EXPOSED", "UPD_DATE", "LEGACY_ID"]
    PNUM = {"DIAMETERMM", "LENGTH_M", "INT_DIAM", "MX_OP_PRES", "THICKNESS"}
    rows = []
    for rem, key in ((False, "pipeline"), (True, "pipeline_removed")):
        for r in load(key)["rows"]:
            rows.append((rem,) + tuple(
                d(r.get(c)) if c in ("START_DATE", "END_DATE", "UPD_DATE") else
                f(r.get(c)) if c in PNUM else
                i(r.get(c)) if c == "OBJECTID" else s(r.get(c), 1000) for c in PL))
    execute_batch(cur, f"INSERT INTO nsta_pipeline "
                       f"(removed,{','.join(c.lower() for c in PL)}) VALUES "
                       f"({','.join(['%s']*(len(PL)+1))})", rows, page_size=1000)
    n["nsta_pipeline"] = len(rows)

    # Subsea points
    SC = ["OBJECTID", "FEATURE_ID", "NAME", "INF_TYPE", "REP_GROUP", "DESCRIPTIO",
          "STATUS", "COMMENTS", "CRS_CODE", "CRS_NAME", "ORIG_X_LON", "ORIG_Y_LAT",
          "POINT_DESC", "PROTECT_BY", "START_DATE", "END_DATE", "END_REAS",
          "LEGACY_ID"]
    rows = [tuple(d(r.get(c)) if c in ("START_DATE", "END_DATE") else
                  f(r.get(c)) if c in ("ORIG_X_LON", "ORIG_Y_LAT") else
                  i(r.get(c)) if c == "OBJECTID" else s(r.get(c), 1000) for c in SC)
            for r in load("subsea_point")["rows"]]
    execute_batch(cur, f"INSERT INTO nsta_subsea_point "
                       f"({','.join(c.lower() for c in SC)}) VALUES "
                       f"({','.join(['%s']*len(SC))})", rows, page_size=2000)
    n["nsta_subsea_point"] = len(rows)

    # Surface installations (current + removed), snapshot 2026-11-04
    SI = ["OBJECTID", "FEATURE_ID", "NAME", "INF_TYPE", "REP_GROUP", "DESCRIPTIO",
          "PIPE_SYS", "POINT_DESC", "CRS_CODE", "CRS_NAME", "ORIG_X_LON", "ORIG_Y_LAT",
          "LONGITUDE_WGS84", "LATITUDE_WGS84", "STATUS", "COMMENTS", "START_DATE",
          "END_DATE", "END_REAS", "LEGACY_ID"]
    SNUM = {"ORIG_X_LON", "ORIG_Y_LAT", "LONGITUDE_WGS84", "LATITUDE_WGS84"}
    rows = []
    for rem, key in ((False, "surface_point"), (True, "surface_point_removed")):
        for r in load(key)["rows"]:
            rows.append((rem,) + tuple(
                d(r.get(c)) if c in ("START_DATE", "END_DATE") else
                f(r.get(c)) if c in SNUM else
                i(r.get(c)) if c == "OBJECTID" else s(r.get(c)) for c in SI))
    execute_batch(cur, f"INSERT INTO nsta_surface_installation "
                       f"(removed,{','.join(c.lower() for c in SI)}) VALUES "
                       f"({','.join(['%s']*(len(SI)+1))})", rows)
    n["nsta_surface_installation"] = len(rows)

    # Unlicensed blocks
    UC = ["OBJECTID", "QUADNO", "BLOCKNO", "BLOCKSUFFI", "BLOCKREF", "CALC_KM2",
          "LOCATION"]
    rows = [tuple(f(r.get(c)) if c == "CALC_KM2" else
                  i(r.get(c)) if c == "OBJECTID" else s(r.get(c), 40) for c in UC)
            for r in load("unlicensed_block")["rows"]]
    execute_batch(cur, f"INSERT INTO nsta_unlicensed_block "
                       f"({','.join(c.lower() for c in UC)}) VALUES "
                       f"({','.join(['%s']*len(UC))})", rows, page_size=1000)
    n["nsta_unlicensed_block"] = len(rows)

    conn.commit()
    print("-" * 70)
    for t, c in n.items():
        print(f"[OK] {t:32s} {c:>8d}")
    print(f"{'TOTAL':34s} {sum(n.values()):>8d}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
