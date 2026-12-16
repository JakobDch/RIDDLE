# -*- coding: utf-8 -*-
"""Loads IRS Form 990 (MeF XML) + EO BMF + filing index into PostgreSQL.

MeF XML is not XBRL: the fields are named differently across the schema
versions and sit at different depths. Instead of fixed XPaths the loader
therefore searches by element local name (the namespace
http://www.irs.gov/efile is ignored), the normalisation that the "Master
Concordance File" of the Nonprofit Open Data Collective provides, restricted
to the core-field subset.

Personal data: Form990PartVIISectionAGrp (names and compensation of
officers/key employees) is not extracted.

All twelve XML batches of 2024 are loaded. The filing step is incremental: one zip per batch,
one commit per batch, re-running a batch is idempotent (ON CONFLICT DO
NOTHING on object_id). Per batch the loader reports XML files, parsed
filings, rejected returns by reason, inserted rows and the comparison with
the index rows of that batch.

Usage:
    python load_irs990.py                       # schema + BMF + index + all 12 batches
    python load_irs990.py --steps filings --batches 05A,11A --workers 8
    python load_irs990.py --data /path/to/raw --delete-zip

Connection: IRS990_PG_HOST / IRS990_PG_PORT (default 127.0.0.1:55432).
"""
import argparse
import csv
import datetime as dt
import multiprocessing as mp
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(100_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
HERE = os.path.dirname(os.path.abspath(__file__))
DSN = dict(host=os.environ.get("IRS990_PG_HOST", "127.0.0.1"),
           port=int(os.environ.get("IRS990_PG_PORT", "55432")),
           dbname="irs990", user="riddle", password="riddle")

# The twelve XML batches of 2024 on
# https://www.irs.gov/charities-non-profits/form-990-series-downloads
# (zip key -> XML_BATCH_ID in index_2024.csv; the index spells batches 04-06
# with a lower-case "a", the zip files are upper-case). A batch is an IRS
# processing batch, not the filings of one calendar month: its returns cover
# tax periods 2019-2024.
XML_URL = "https://apps.irs.gov/pub/epostcard/990/xml/2024/2024_TEOS_XML_{}.zip"
XML_BATCHES = {
    "01A": "2024_TEOS_XML_01A", "02A": "2024_TEOS_XML_02A",
    "03A": "2024_TEOS_XML_03A", "04A": "2024_TEOS_XML_04a",
    "05A": "2024_TEOS_XML_05a", "06A": "2024_TEOS_XML_06a",
    "07A": "2024_TEOS_XML_07A", "08A": "2024_TEOS_XML_08A",
    "09A": "2024_TEOS_XML_09A", "10A": "2024_TEOS_XML_10A",
    "11A": "2024_TEOS_XML_11A", "12A": "2024_TEOS_XML_12A",
}
INDEX_CSV = "index_2024.csv"
BMF_FILES = ["eo1.csv", "eo2.csv", "eo3.csv", "eo4.csv"]

# Filings before 2013v3.0 are discarded (recommendation of the Nonprofit Open
# Data Collective documentation: older versions differ too much structurally).
MIN_VERSION = (2013, 3, 0)


def local(tag):
    """'{http://www.irs.gov/efile}EIN' -> 'EIN'."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def version_tuple(v):
    m = re.match(r"(\d{4})v(\d+)\.(\d+)", v or "")
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def n(v):
    t = s(v)
    if t is None:
        return None
    try:
        return int(float(t.replace(",", "")))
    except ValueError:
        return None


def d(v):
    t = s(v)
    if not t:
        return None
    try:
        return dt.date.fromisoformat(t[:10])
    except ValueError:
        return None


def ts(v):
    t = s(v)
    if not t:
        return None
    try:
        return dt.datetime.fromisoformat(t.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


# Target column -> searched MeF element name (local name).
# The first hit in the document wins; the searched elements are unique per
# return (Part I / balance sheet), repetitions occur only in schedules,
# which are not read here.
NUM_FIELDS = {
    "cy_total_revenue_amt":               "CYTotalRevenueAmt",
    "cy_total_expenses_amt":              "CYTotalExpensesAmt",
    "cy_contributions_grants_amt":        "CYContributionsGrantsAmt",
    "cy_program_service_revenue_amt":     "CYProgramServiceRevenueAmt",
    "cy_investment_income_amt":           "CYInvestmentIncomeAmt",
    "cy_other_revenue_amt":               "CYOtherRevenueAmt",
    "cy_grants_and_similar_paid_amt":     "CYGrantsAndSimilarPaidAmt",
    "cy_salaries_comp_emp_bnft_paid_amt": "CYSalariesCompEmpBnftPaidAmt",
    "total_assets_boy_amt":               "TotalAssetsBOYAmt",
    "total_assets_eoy_amt":               "TotalAssetsEOYAmt",
    "total_liabilities_boy_amt":          "TotalLiabilitiesBOYAmt",
    "total_liabilities_eoy_amt":          "TotalLiabilitiesEOYAmt",
    "net_assets_eoy_amt":                 "NetAssetsOrFundBalancesEOYAmt",
    "gross_receipts_amt":                 "GrossReceiptsAmt",
    "total_employee_cnt":                 "TotalEmployeeCnt",
    "total_volunteers_cnt":               "TotalVolunteersCnt",
    "formation_yr":                       "FormationYr",
}
TXT_FIELDS = {
    "mission_desc":             "MissionDesc",
    "activity_or_mission_desc": "ActivityOrMissionDesc",
    "legal_domicile_state_cd":  "LegalDomicileStateCd",
    "website_address_txt":      "WebsiteAddressTxt",
}

FILING_COLS = [
    "object_id", "ein", "return_type_cd", "return_version", "return_ts",
    "tax_period_begin_dt", "tax_period_end_dt", "business_name",
    "address_line1", "city_nm", "state_abbreviation_cd", "zip_cd",
] + list(NUM_FIELDS.keys()) + list(TXT_FIELDS.keys()) + [
    "is_501c3", "organization_501c_type_txt",
]


C3_INDICATORS = {"Organization501c3Ind", "Organization501c3ExemptPFInd",
                 "Organization501c3TaxablePFInd"}
OTHER_EXEMPTION_INDICATORS = {"Organization501cInd", "Organization4947a1NotPFInd",
                              "Organization4947a1TrtdPFInd", "Organization527Ind",
                              "Organization501cCorporationInd"}


def parse_return(xml_bytes, object_id):
    """Extracts the core-field subset from one MeF return.

    Name and address are read from ReturnHeader/Filer only. A "first element
    with this local name" rule would take them from PreparerFirmGrp, which
    precedes Filer in the header, i.e. from the paid preparer's firm. Body
    fields are searched in ReturnData only. The 501(c) type is the attribute
    organization501cTypeTxt of Organization501cInd, and a 990-PF states
    501(c)(3) status with Organization501c3ExemptPFInd.
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return "parse_error"

    version = root.attrib.get("returnVersion")
    if version_tuple(version) < MIN_VERSION:
        return "old_version"

    header = filer = data = None
    for child in root:
        if local(child.tag) == "ReturnHeader":
            header = child
        elif local(child.tag) == "ReturnData":
            data = child
    if header is not None:
        for child in header:
            if local(child.tag) == "Filer":
                filer = child

    def first_in(el):
        out = {}
        if el is None:
            return out
        for e in el.iter():
            name = local(e.tag)
            txt = (e.text or "").strip()
            if txt and name not in out:
                out[name] = txt
        return out

    h = first_in(header)
    f = first_in(filer)
    first = first_in(data)

    filer_ein = f.get("EIN")
    if not filer_ein:
        return "no_filer_ein"

    name1 = f.get("BusinessNameLine1Txt")
    name2 = f.get("BusinessNameLine2Txt")
    business_name = " ".join(x for x in (name1, name2) if x) or None

    indicators, c_type = set(), None
    if data is not None:
        for e in data.iter():
            name = local(e.tag)
            if name in C3_INDICATORS or name in OTHER_EXEMPTION_INDICATORS:
                indicators.add(name)
            if name == "Organization501cInd" and c_type is None:
                c_type = e.attrib.get("organization501cTypeTxt")
    c_type = c_type or first.get("Organization501cTypeTxt")
    if indicators & C3_INDICATORS or c_type == "3":
        is_c3 = True
    elif indicators:
        is_c3 = False
    else:
        is_c3 = None

    row = {
        "object_id": object_id,
        "ein": filer_ein.zfill(9)[:9],
        "return_type_cd": h.get("ReturnTypeCd"),
        "return_version": version,
        "return_ts": ts(h.get("ReturnTs")),
        "tax_period_begin_dt": d(h.get("TaxPeriodBeginDt")),
        "tax_period_end_dt": d(h.get("TaxPeriodEndDt")),
        "business_name": business_name,
        "address_line1": f.get("AddressLine1Txt"),
        "city_nm": f.get("CityNm"),
        "state_abbreviation_cd": (f.get("StateAbbreviationCd") or "")[:2] or None,
        "zip_cd": f.get("ZIPCd") or f.get("ForeignPostalCd"),
        "is_501c3": is_c3,
        "organization_501c_type_txt": c_type,
    }
    for col, tag in NUM_FIELDS.items():
        row[col] = n(first.get(tag))
    for col, tag in TXT_FIELDS.items():
        row[col] = s(first.get(tag))
    return row


def _parse_member(args):
    xml_bytes, object_id = args
    row = parse_return(xml_bytes, object_id)
    if isinstance(row, str):
        return row, None
    return "ok", tuple(row[c] for c in FILING_COLS)


def _members(zf, names):
    for nm in names:
        yield zf.read(nm), os.path.basename(nm).replace("_public.xml", "")


def load_batch(conn, data_dir, key, workers=1, delete_zip=False):
    """Loads one XML batch and commits once at its end (all or nothing)."""
    batch_id = XML_BATCHES[key]
    path = os.path.join(data_dir, f"2024_TEOS_XML_{key}.zip")
    zf = zipfile.ZipFile(path)
    names = [x for x in zf.namelist() if x.endswith(".xml")]
    cur = conn.cursor()
    sql = "INSERT INTO irs990_filing ({}) VALUES ({}) ON CONFLICT DO NOTHING".format(
        ", ".join(FILING_COLS), ", ".join(["%s"] * len(FILING_COLS)))
    stats = {"ok": 0, "parse_error": 0, "old_version": 0, "no_filer_ein": 0}
    cur.execute("SELECT count(*) FROM irs990_filing")
    before = cur.fetchone()[0]
    pool = mp.Pool(workers) if workers > 1 else None
    try:
        # Slices of 2,000 returns keep memory bounded (Pool.imap would read
        # the whole zip ahead of the inserts).
        for i in range(0, len(names), 2000):
            part = list(_members(zf, names[i:i + 2000]))
            res = (pool.map(_parse_member, part, chunksize=32) if pool
                   else [_parse_member(x) for x in part])
            buf = []
            for status, row in res:
                stats[status] += 1
                if row is not None:
                    buf.append(row)
            if buf:
                execute_batch(cur, sql, buf, page_size=2000)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if pool:
            pool.close()
            pool.join()
        zf.close()

    cur.execute("SELECT count(*) FROM irs990_filing")
    inserted = cur.fetchone()[0] - before
    cur.execute("SELECT count(*) FROM irs990_index WHERE xml_batch_id = %s", (batch_id,))
    n_index = cur.fetchone()[0]
    cur.execute("""SELECT count(*) FROM irs990_index i JOIN irs990_filing f
                   ON f.object_id = i.object_id WHERE i.xml_batch_id = %s""", (batch_id,))
    n_matched = cur.fetchone()[0]
    cur.close()
    print(f"  {batch_id}: {len(names):7d} XML | parsed {stats['ok']:7d} | "
          f"inserted {inserted:7d} | rejected: parse error {stats['parse_error']}, "
          f"version < 2013v3.0 {stats['old_version']}, no filer EIN {stats['no_filer_ein']} | "
          f"index rows {n_index:7d}, of which loaded {n_matched:7d}", flush=True)
    if delete_zip:
        os.remove(path)
        print(f"    deleted {path}", flush=True)
    return dict(batch=batch_id, xml=len(names), inserted=inserted,
                index=n_index, matched=n_matched, **stats)


def load_index(conn, data_dir):
    cur = conn.cursor()
    path = os.path.join(data_dir, INDEX_CSV)
    cols = ["return_id", "filing_type", "ein", "tax_period", "sub_date",
            "taxpayer_name", "return_type", "dln", "object_id", "xml_batch_id"]
    sql = ("INSERT INTO irs990_index ({}) VALUES ({}) ON CONFLICT DO NOTHING"
           .format(", ".join(cols), ", ".join(["%s"] * len(cols))))
    buf = []
    n_rows = 0
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        rd = csv.DictReader(fh)
        for r in rd:
            ein = s(r.get("EIN"))
            buf.append((
                s(r.get("RETURN_ID")), s(r.get("FILING_TYPE")),
                ein.zfill(9)[:9] if ein else None,
                s(r.get("TAX_PERIOD")), s(r.get("SUB_DATE")),
                s(r.get("TAXPAYER_NAME")), s(r.get("RETURN_TYPE")),
                s(r.get("DLN")), s(r.get("OBJECT_ID")), s(r.get("XML_BATCH_ID")),
            ))
            n_rows += 1
            if len(buf) >= 5000:
                execute_batch(cur, sql, buf, page_size=5000)
                buf = []
    if buf:
        execute_batch(cur, sql, buf, page_size=5000)
    conn.commit()
    cur.close()
    print(f"  irs990_index             {n_rows:9d} catalogue entries")


def load_bmf(conn, data_dir):
    cur = conn.cursor()
    cols = ["ein", "name", "ico", "street", "city", "state", "zip",
            "group_code", "subsection", "affiliation", "classification",
            "ruling", "deductibility", "foundation", "activity",
            "organization", "status", "tax_period", "asset_cd", "income_cd",
            "filing_req_cd", "pf_filing_req_cd", "acct_pd", "asset_amt",
            "income_amt", "revenue_amt", "ntee_cd", "sort_name"]
    src = ["EIN", "NAME", "ICO", "STREET", "CITY", "STATE", "ZIP", "GROUP",
           "SUBSECTION", "AFFILIATION", "CLASSIFICATION", "RULING",
           "DEDUCTIBILITY", "FOUNDATION", "ACTIVITY", "ORGANIZATION",
           "STATUS", "TAX_PERIOD", "ASSET_CD", "INCOME_CD", "FILING_REQ_CD",
           "PF_FILING_REQ_CD", "ACCT_PD", "ASSET_AMT", "INCOME_AMT",
           "REVENUE_AMT", "NTEE_CD", "SORT_NAME"]
    numeric = {"ASSET_AMT", "INCOME_AMT", "REVENUE_AMT"}
    sql = ("INSERT INTO eo_bmf ({}) VALUES ({}) ON CONFLICT (ein) DO NOTHING"
           .format(", ".join(cols), ", ".join(["%s"] * len(cols))))
    total = 0
    for f in BMF_FILES:
        path = os.path.join(data_dir, f)
        if not os.path.exists(path):
            print(f"  WARNING: {f} missing")
            continue
        buf = []
        cnt = 0
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            rd = csv.DictReader(fh)
            for r in rd:
                ein = s(r.get("EIN"))
                if not ein:
                    continue
                vals = []
                for c in src:
                    v = r.get(c)
                    vals.append(n(v) if c in numeric else s(v))
                vals[0] = ein.zfill(9)[:9]
                buf.append(tuple(vals))
                cnt += 1
                if len(buf) >= 5000:
                    execute_batch(cur, sql, buf, page_size=5000)
                    buf = []
        if buf:
            execute_batch(cur, sql, buf, page_size=5000)
        conn.commit()
        total += cnt
        print(f"    {f:10s} {cnt:9d}")
    cur.close()
    print(f"  eo_bmf                   {total:9d} organisations (before dedup)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DATA, help="directory with the raw files")
    ap.add_argument("--steps", default="schema,bmf,index,filings",
                    help="comma list of schema,bmf,index,filings")
    ap.add_argument("--batches", default=",".join(XML_BATCHES),
                    help="comma list of batch keys, e.g. 01A,05A")
    ap.add_argument("--workers", type=int, default=1,
                    help="parallel XML parser processes")
    ap.add_argument("--delete-zip", action="store_true",
                    help="delete each zip after its batch is committed")
    a = ap.parse_args()
    steps = set(a.steps.split(","))
    conn = psycopg2.connect(**DSN)

    if "schema" in steps:
        print("Creating schema ...")
        cur = conn.cursor()
        cur.execute(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())
        conn.commit()
        cur.close()

    print("Loading ...")
    if "bmf" in steps:
        load_bmf(conn, a.data)
        # Privacy: ICO ("in care of") often names a natural person; it is not
        # republished.
        cur = conn.cursor()
        cur.execute("UPDATE eo_bmf SET ico = NULL")
        conn.commit()
        cur.close()
    if "index" in steps:
        load_index(conn, a.data)
    if "filings" in steps:
        for key in a.batches.split(","):
            load_batch(conn, a.data, key.strip(), a.workers, a.delete_zip)
        cur = conn.cursor()
        cur.execute("ANALYZE irs990_filing")
        conn.commit()
        cur.close()

    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM eo_bmf")
    print(f"  eo_bmf final            {cur.fetchone()[0]:9d}")
    cur.execute("SELECT count(*) FROM irs990_index")
    print(f"  irs990_index final      {cur.fetchone()[0]:9d}")
    cur.execute("SELECT count(*) FROM irs990_filing")
    print(f"  irs990_filing final     {cur.fetchone()[0]:9d}")
    cur.execute("""SELECT count(*) FROM irs990_filing f
                   WHERE NOT EXISTS (SELECT 1 FROM irs990_index i
                                     WHERE i.object_id = f.object_id)""")
    print(f"  Filings without index entry {cur.fetchone()[0]:6d}")
    cur.execute("""SELECT count(*) FROM irs990_filing f
                   JOIN eo_bmf b ON b.ein = f.ein""")
    print(f"  Filing-BMF-Join (EIN)    {cur.fetchone()[0]:9d}")
    cur.close()
    conn.close()
    print("done.")


if __name__ == "__main__":
    main()
