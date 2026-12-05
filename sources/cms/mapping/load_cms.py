# -*- coding: utf-8 -*-
"""Loads the CMS CSVs into PostgreSQL."""
import csv, datetime as dt, glob, gzip, io, os, re, sys
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="cms",
           user="riddle", password="riddle")

# Further source columns of the inpatient data
INP_CNT = ["Bene_Age_LT_65_Cnt", "Bene_Age_65_74_Cnt", "Bene_Age_75_84_Cnt",
           "Bene_Age_GT_84_Cnt", "Bene_Race_Wht_Cnt", "Bene_Race_Black_Cnt",
           "Bene_Race_API_Cnt", "Bene_Race_Hspnc_Cnt", "Bene_Race_NatInd_Cnt",
           "Bene_Race_Othr_Cnt", "Bene_Ndual_Cnt"]
INP_CC = ["BH_ADHD_OthCD_V1", "BH_Alcohol_Drug_V1", "BH_Tobacco_V1", "BH_Alz_NonAlzdem_V2",
          "BH_Anxiety_V1", "BH_Bipolar_V1", "BH_Mood_V2", "BH_PD_V1", "BH_PTSD_V1",
          "BH_Schizo_OthPsy_V1", "PH_Asthma_V2", "PH_Afib_V2", "PH_Cancer6_V2",
          "PH_HF_NonIHD_V2", "PH_Hyperlipidemia_V2", "PH_IschemicHeart_V2",
          "PH_Osteoporosis_V2", "PH_Parkinson_V2", "PH_Arthritis_V2", "PH_Stroke_TIA_V2"]


def cc_col(c):
    """'BH_ADHD_OthCD_V1' -> 'cc_adhd_othcd_pct'"""
    return "cc_" + c.split("_", 1)[1].rsplit("_", 1)[0].lower() + "_pct"


TABLES = ["cms_inpatient_provider", "cms_chow_owner", "cms_change_of_ownership",
          "cms_owner", "cms_enrollment"]


def rows(name):
    with gzip.open(os.path.join(DATA, f"cms_{name}.csv.gz"), "rt",
                   encoding="utf-8-sig", errors="replace") as f:
        yield from csv.DictReader(f)


def inpatient_years():
    """Data years of the inpatient data: cms_inpatient_<year>.csv.gz"""
    ys = sorted(int(re.search(r"_(\d{4})\.csv\.gz$", p).group(1))
                for p in glob.glob(os.path.join(DATA, "cms_inpatient_*.csv.gz")))
    if not ys:
        raise SystemExit("no cms_inpatient_<year>.csv.gz - run data/fetch_cms.py first")
    return ys


def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def ccn(v):
    """The CMS Certification Number of a register entry, six characters or more.

    The enrollment file writes some numbers without their leading zero (five digits, '10001'
    for '010001': 934 of the 9,162 entries, all in the states with the codes 01-09), while the
    inpatient data always write six characters. Unpadded, 534 hospitals that are in the
    inpatient data would not meet their summaries. Rule: lpad(ccn, 6, '0') where
    length(ccn) = 5. Longer numbers (a suffix letter) stay."""
    t = s(v)
    return t.rjust(6, "0") if t and len(t) == 5 else t


def f(v):
    t = s(v)
    if t is None:
        return None
    try:
        return float(t.replace(",", "").replace("$", ""))
    except ValueError:
        return None


def i(v):
    x = f(v)
    return int(x) if x is not None else None


def d(v):
    t = s(v)
    if not t:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def main():
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    for t in TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")
    n = {}

    def ins(table, cols, data, page=2000):
        if not data:
            return
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s']*len(cols))}) ON CONFLICT DO NOTHING",
                      data, page_size=page)
        n[table] = len(data)
        print(f"[OK] {table:26s} {len(data):>9,}")

    # 1. Enrollments
    SUB = [("subgroup_general", "SUBGROUP - GENERAL"),
           ("subgroup_acute_care", "SUBGROUP - ACUTE CARE"),
           ("subgroup_alcohol_drug", "SUBGROUP - ALCOHOL DRUG"),
           ("subgroup_childrens", "SUBGROUP - CHILDRENS"),
           ("subgroup_long_term", "SUBGROUP - LONG-TERM"),
           ("subgroup_psychiatric", "SUBGROUP - PSYCHIATRIC"),
           ("subgroup_rehabilitation", "SUBGROUP - REHABILITATION"),
           ("subgroup_short_term", "SUBGROUP - SHORT-TERM"),
           ("subgroup_swing_bed", "SUBGROUP - SWING-BED APPROVED"),
           ("subgroup_psych_unit", "SUBGROUP - PSYCHIATRIC UNIT"),
           ("subgroup_rehab_unit", "SUBGROUP - REHABILITATION UNIT"),
           ("subgroup_specialty", "SUBGROUP - SPECIALTY HOSPITAL"),
           ("subgroup_other", "SUBGROUP - OTHER")]
    data, seen = [], set()
    for r in rows("enrollments"):
        eid = s(r.get("ENROLLMENT ID"))
        if not eid or eid in seen:
            continue
        seen.add(eid)
        data.append((eid, s(r.get("ASSOCIATE ID")), s(r.get("ORGANIZATION NAME")),
                     s(r.get("DOING BUSINESS AS NAME")), s(r.get("NPI")),
                     ccn(r.get("CCN")), s(r.get("ENROLLMENT STATE")),
                     s(r.get("PROVIDER TYPE CODE")), s(r.get("PROVIDER TYPE TEXT")),
                     d(r.get("INCORPORATION DATE")), s(r.get("INCORPORATION STATE")),
                     s(r.get("ORGANIZATION TYPE STRUCTURE")),
                     s(r.get("PROPRIETARY NONPROFIT")), s(r.get("ADDRESS LINE 1")),
                     s(r.get("CITY")), s(r.get("STATE")), s(r.get("ZIP CODE")),
                     s(r.get("PRACTICE LOCATION TYPE")))
                    + tuple(s(r.get(src)) for _, src in SUB)
                    + (s(r.get("MULTIPLE NPI FLAG")), s(r.get("ORGANIZATION OTHER TYPE TEXT")),
                       s(r.get("ADDRESS LINE 2")), s(r.get("LOCATION OTHER TYPE TEXT")),
                       s(r.get("SUBGROUP - OTHER TEXT")), s(r.get("REH CONVERSION FLAG")),
                       d(r.get("REH CONVERSION DATE")), ccn(r.get("CAH OR HOSPITAL CCN"))))  # padded like the CCN (5 values)
    ins("cms_enrollment",
        ["enrollment_id", "associate_id", "organization_name",
         "doing_business_as_name", "npi", "ccn", "enrollment_state",
         "provider_type_code", "provider_type_text", "incorporation_date",
         "incorporation_state", "organization_type_structure",
         "proprietary_nonprofit", "address_line_1", "city", "state",
         "zip_code", "practice_location_type"] + [c for c, _ in SUB]
        + ["multiple_npi_flag", "organization_other_type_text", "address_line_2",
           "location_other_type_text", "subgroup_other_text", "reh_conversion_flag",
           "reh_conversion_date", "cah_or_hospital_ccn"], data)

    # 2. Owners — 15 type flags
    FLAGS = [("created_for_acquisition", "CREATED FOR ACQUISITION - OWNER"),
             ("is_corporation", "CORPORATION - OWNER"),
             ("is_llc", "LLC - OWNER"),
             ("is_medical_provider", "MEDICAL PROVIDER SUPPLIER - OWNER"),
             ("is_management_services", "MANAGEMENT SERVICES COMPANY - OWNER"),
             ("is_medical_staffing", "MEDICAL STAFFING COMPANY - OWNER"),
             ("is_holding_company", "HOLDING COMPANY - OWNER"),
             ("is_investment_firm", "INVESTMENT FIRM - OWNER"),
             ("is_financial_institution", "FINANCIAL INSTITUTION - OWNER"),
             ("is_consulting_firm", "CONSULTING FIRM - OWNER"),
             ("is_for_profit", "FOR PROFIT - OWNER"),
             ("is_non_profit", "NON PROFIT - OWNER"),
             ("is_private_equity", "PRIVATE EQUITY COMPANY - OWNER"),
             ("is_reit", "REIT - OWNER"),
             ("is_chain_home_office", "CHAIN HOME OFFICE - OWNER")]
    data, seen = [], set()
    for k, r in enumerate(rows("owners"), 1):
        eid = s(r.get("ENROLLMENT ID"))
        oid = s(r.get("ASSOCIATE ID - OWNER"))
        if not eid or not oid:
            continue
        key = (eid, oid, k)
        if key in seen:
            continue
        seen.add(key)
        data.append(key + (
            s(r.get("ASSOCIATE ID")), s(r.get("ORGANIZATION NAME")),
            s(r.get("TYPE - OWNER")), s(r.get("ROLE CODE - OWNER")),
            s(r.get("ROLE TEXT - OWNER")), d(r.get("ASSOCIATION DATE - OWNER")),
            s(r.get("FIRST NAME - OWNER")), s(r.get("LAST NAME - OWNER")),
            s(r.get("TITLE - OWNER")), s(r.get("ORGANIZATION NAME - OWNER")),
            s(r.get("DOING BUSINESS AS NAME - OWNER")), s(r.get("CITY - OWNER")),
            s(r.get("STATE - OWNER")), s(r.get("ZIP CODE - OWNER")),
            f(r.get("PERCENTAGE OWNERSHIP")))
            + tuple(s(r.get(src)) for _, src in FLAGS)
            + (s(r.get("OWNED BY ANOTHER ORG OR IND - OWNER")),
               s(r.get("MIDDLE NAME - OWNER")), s(r.get("ADDRESS LINE 1 - OWNER")),
               s(r.get("ADDRESS LINE 2 - OWNER")), s(r.get("OTHER TYPE - OWNER")),
               s(r.get("OTHER TYPE TEXT - OWNER"))))
    ins("cms_owner",
        ["enrollment_id", "owner_associate_id", "seq", "associate_id",
         "organization_name", "owner_type", "role_code", "role_text",
         "association_date", "owner_first_name", "owner_last_name",
         "owner_title", "owner_organization_name", "owner_dba_name",
         "owner_city", "owner_state", "owner_zip", "percentage_ownership"]
        + [c for c, _ in FLAGS] + ["owned_by_another", "owner_middle_name",
                                   "owner_address_line_1", "owner_address_line_2",
                                   "other_type", "other_type_text"], data, page=5000)

    # 3. Changes of ownership
    data = []
    for k, r in enumerate(rows("chow"), 1):
        data.append((k, s(r.get("ENROLLMENT ID - BUYER")),
                     s(r.get("ORGANIZATION NAME - BUYER")), s(r.get("CCN - BUYER")),
                     s(r.get("NPI - BUYER")), s(r.get("ENROLLMENT STATE - BUYER")),
                     s(r.get("PROVIDER TYPE TEXT - BUYER")),
                     s(r.get("ENROLLMENT ID - SELLER")),
                     s(r.get("ORGANIZATION NAME - SELLER")),
                     s(r.get("CCN - SELLER")), s(r.get("NPI - SELLER")),
                     s(r.get("ENROLLMENT STATE - SELLER")),
                     s(r.get("PROVIDER TYPE TEXT - SELLER")),
                     # transaction type and date: source columns CHOW TYPE TEXT
                     # and EFFECTIVE DATE
                     s(r.get("CHOW TYPE TEXT")), d(r.get("EFFECTIVE DATE")),
                     s(r.get("CHOW TYPE CODE")),
                     s(r.get("PROVIDER TYPE CODE - BUYER")), s(r.get("MULTIPLE NPI FLAG - BUYER")),
                     s(r.get("ASSOCIATE ID - BUYER")), s(r.get("DOING BUSINESS AS NAME - BUYER")),
                     s(r.get("PROVIDER TYPE CODE - SELLER")), s(r.get("MULTIPLE NPI FLAG - SELLER")),
                     s(r.get("ASSOCIATE ID - SELLER")), s(r.get("DOING BUSINESS AS NAME - SELLER"))))
    ins("cms_change_of_ownership",
        ["seq", "buyer_enrollment_id", "buyer_organization_name", "buyer_ccn",
         "buyer_npi", "buyer_state", "buyer_provider_type",
         "seller_enrollment_id", "seller_organization_name", "seller_ccn",
         "seller_npi", "seller_state", "seller_provider_type",
         "transaction_type", "transaction_date", "chow_type_code",
         "buyer_provider_type_code", "buyer_multiple_npi_flag", "buyer_associate_id",
         "buyer_dba_name", "seller_provider_type_code", "seller_multiple_npi_flag",
         "seller_associate_id", "seller_dba_name"], data)

    # 4. Inpatient data per provider and data year
    # All data years (2013-2024). For 2013-2016 the 25 disease-burden columns
    # (Bene_CC_*) are missing in the source -> r.get() returns None -> NULL.
    data, seen = [], set()
    for year in inpatient_years():
        for r in rows(f"inpatient_{year}"):
            ccn = s(r.get("Rndrng_Prvdr_CCN"))
            if not ccn or (ccn, year) in seen:
                continue
            seen.add((ccn, year))
            data.append((ccn, year, s(r.get("Rndrng_Prvdr_Org_Name")),
                         s(r.get("Rndrng_Prvdr_St")), s(r.get("Rndrng_Prvdr_City")),
                         s(r.get("Rndrng_Prvdr_Zip5")),
                         s(r.get("Rndrng_Prvdr_State_Abrvtn")),
                         s(r.get("Rndrng_Prvdr_State_FIPS")),
                         s(r.get("Rndrng_Prvdr_RUCA")), s(r.get("Rndrng_Prvdr_RUCA_Desc")),
                         i(r.get("Tot_Benes")), f(r.get("Tot_Submtd_Cvrd_Chrg")),
                         f(r.get("Tot_Pymt_Amt")), f(r.get("Tot_Mdcr_Pymt_Amt")),
                         i(r.get("Tot_Dschrgs")), i(r.get("Tot_Cvrd_Days")),
                         i(r.get("Tot_Days")), f(r.get("Bene_Avg_Age")),
                         i(r.get("Bene_Feml_Cnt")), i(r.get("Bene_Male_Cnt")),
                         i(r.get("Bene_Dual_Cnt")), f(r.get("Bene_Avg_Risk_Scre")),
                         f(r.get("Bene_CC_PH_Diabetes_V2_Pct")),
                         f(r.get("Bene_CC_PH_Hypertension_V2_Pct")),
                         f(r.get("Bene_CC_PH_COPD_V2_Pct")),
                         f(r.get("Bene_CC_BH_Depress_V1_Pct")),
                         f(r.get("Bene_CC_PH_CKD_V2_Pct")))
                        + tuple(i(r.get(c)) for c in INP_CNT)
                        + tuple(f(r.get(f"Bene_CC_{c}_Pct")) for c in INP_CC))
    ins("cms_inpatient_provider",
        ["ccn", "data_year", "organization_name", "street", "city", "zip5", "state_abbrev",
         "state_fips", "ruca", "ruca_desc", "tot_benes", "tot_submtd_cvrd_chrg",
         "tot_pymt_amt", "tot_mdcr_pymt_amt", "tot_dschrgs", "tot_cvrd_days",
         "tot_days", "bene_avg_age", "bene_feml_cnt", "bene_male_cnt",
         "bene_dual_cnt", "bene_avg_risk_scre", "cc_diabetes_pct",
         "cc_hypertension_pct", "cc_copd_pct", "cc_depression_pct",
         "cc_ckd_pct"] + [c.lower() for c in INP_CNT]
        + [cc_col(c) for c in INP_CC], data)

    # 5. Owners of the buyer/seller enrollments (CHOW owners)
    CFLAGS = [c for c in FLAGS if c[0] not in
              ("is_private_equity", "is_reit", "is_chain_home_office")]
    data, seen = [], set()
    for r in rows("chow_owners"):
        key = (s(r.get("ENROLLMENT ID")), s(r.get("ASSOCIATE ID - OWNER")),
               s(r.get("ROLE CODE - OWNER")))
        if None in key or key in seen:
            continue
        seen.add(key)
        data.append(key + (
            s(r.get("ASSOCIATE ID")), s(r.get("ORGANIZATION NAME")),
            s(r.get("TYPE - OWNER")), s(r.get("ROLE TEXT - OWNER")),
            d(r.get("ASSOCIATION DATE - OWNER")),
            s(r.get("FIRST NAME - OWNER")), s(r.get("MIDDLE NAME - OWNER")),
            s(r.get("LAST NAME - OWNER")), s(r.get("TITLE - OWNER")),
            s(r.get("ORGANIZATION NAME - OWNER")),
            s(r.get("DOING BUSINESS AS NAME - OWNER")),
            s(r.get("ADDRESS LINE 1 - OWNER")), s(r.get("ADDRESS LINE 2 - OWNER")),
            s(r.get("CITY - OWNER")), s(r.get("STATE - OWNER")),
            s(r.get("ZIP CODE - OWNER")), f(r.get("PERCENTAGE OWNERSHIP")))
            + tuple(s(r.get(src)) for _, src in CFLAGS)
            + (s(r.get("OTHER TYPE - OWNER")), s(r.get("OTHER TYPE TEXT - OWNER"))))
    ins("cms_chow_owner",
        ["enrollment_id", "owner_associate_id", "role_code", "associate_id",
         "organization_name", "owner_type", "role_text", "association_date",
         "owner_first_name", "owner_middle_name", "owner_last_name", "owner_title",
         "owner_organization_name", "owner_dba_name", "owner_address_line_1",
         "owner_address_line_2", "owner_city", "owner_state", "owner_zip",
         "percentage_ownership"] + [c for c, _ in CFLAGS]
        + ["other_type", "other_type_text"], data)

    # Privacy: names of individual owners (owner_type 'I') are not
    # republished (see ATTRIBUTION.md).
    for t in ("cms_owner", "cms_chow_owner"):
        cur.execute(f"UPDATE {t} SET owner_first_name = NULL, owner_middle_name = NULL, "
                    f"owner_last_name = NULL WHERE owner_type = 'I'")
        print(f"{'privacy ' + t:28s} {cur.rowcount:>9,} individual names set to NULL")
    conn.commit()
    print("-" * 70)
    print(f"{'TOTAL':28s} {sum(n.values()):>9,} rows in {len(n)} tables")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
