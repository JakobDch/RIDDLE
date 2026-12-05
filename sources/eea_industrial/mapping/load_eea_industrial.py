# -*- coding: utf-8 -*-
"""Loads the EEA Industrial Reporting Database (v16.0) into PostgreSQL.

Two sources:
  1. data/data.zip — the 16 "user friendly" CSVs (thematic time series).
  2. data/*.csv.gz — four master tables extracted with mdbtools from the
     2 GB Access DB. Only they carry countryCode, NUTSRegionSourceCode and
     the NACE code; the CSVs only have countryName.
     For reproduction see ATTRIBUTION.md ("NUTS and country codes").

Pollutant codes: the CSVs give the pollutant only as text ("Sulphur oxides
(SOX)"). For the Eionet SKOS IRI the mapping needs the notation ("SOX"). The
loader derives it by matching the prefLabel of the downloaded code list
(data/eionet/) against the CSV text; 93/93 occurring names match exactly.
Values that cannot be matched (only 'CONFIDENTIAL') stay NULL.

Access additions: five further Access tables
(2f_PollutantRelease, 2f1_PollutantRelease_MethodClassification,
2a_ProductionFacilityDetails, 3f1_eSPIRSIdentifiers, 3f2_ETSIdentifiers) and
the national totals F3_1/F4_1/F5_1 of data.zip. 2f supplies the releases to
LAND (absent from the CSVs) and the method code of every release; its AIR/WATER
rows are not loaded a second time (they are the CSV rows, see ATTRIBUTION.md).

Usage:
    python load_eea_industrial.py              # full build (drops all tables)
    python load_eea_industrial.py --additions  # only the Access additions and
                                               # national totals, on a database
                                               # built without them
"""
import argparse, csv, gzip, io, os, re, sys, zipfile
import xml.etree.ElementTree as ET
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
ZIP = os.path.join(DATA, "data.zip")
EIONET = os.path.join(DATA, "eionet")
DSN = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
           port=int(os.environ.get("PGPORT", "55432")),
           dbname="eea_industrial", user="riddle", password="riddle")

NEW_TABLES = ["eea_release_method_classification", "eea_facility_detail",
              "eea_espirs_identifier", "eea_ets_identifier",
              "eea_national_transfer", "eea_national_waste_transfer",
              "eea_national_lcp"]
TABLES = NEW_TABLES + ["eea_pollutant_cas", "eea_national_release",
          "eea_waste_incineration_part", "eea_lcp_feature",
          "eea_competent_authority_inspection", "eea_installation",
          "eea_waste_transfer", "eea_pollutant_transfer",
          "eea_pollutant_release", "eea_facility_function",
          "eea_facility", "eea_site"]

SKOS = "{http://www.w3.org/2004/02/skos/core#}"
RDFAB = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about"


def vocab(fname):
    """prefLabel -> notation of the downloaded Eionet code list."""
    root = ET.parse(os.path.join(EIONET, fname)).getroot()
    out = {}
    for c in root.findall(SKOS + "Concept"):
        lab = c.findtext(SKOS + "prefLabel") or ""
        notn = c.findtext(SKOS + "notation") or ""
        if lab and notn:
            out[lab.strip()] = notn.strip()
    return out


def s(v):
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def f(v):
    t = s(v)
    if t is None:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def i(v):
    x = f(v)
    return int(x) if x is not None else None


def main():
    pol_map = vocab("EPRTRandLCP_EPRTRPollutantCodeValue.rdf")
    wt_map = vocab("EPRTRandLCP_WasteTreatmentValue.rdf")
    print(f"[OK] code lists: {len(pol_map)} pollutants, "
          f"{len(wt_map)} waste treatments")

    z = zipfile.ZipFile(ZIP)

    def csv_rows(member):
        with z.open(member) as fh:
            yield from csv.DictReader(
                io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace"))

    def gz_rows(name):
        with gzip.open(os.path.join(DATA, name), "rt",
                       encoding="utf-8", errors="replace") as fh:
            yield from csv.DictReader(fh)

    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("SET statement_timeout = 0")
    for t in TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")
    n = {}

    def ins(table, cols, data, page=5000):
        if not data:
            return
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s'] * len(cols))}) "
                           f"ON CONFLICT DO NOTHING", data, page_size=page)
        n[table] = n.get(table, 0) + len(data)
        print(f"[OK] {table:38s} {len(data):>9,}")

    # 1. Site (Access)
    rows, seen = [], set()
    for r in gz_rows("1_ProductionSite.csv.gz"):
        k = s(r["Site_INSPIRE_ID"])
        if not k or k in seen:
            continue
        seen.add(k)
        rows.append((k, s(r["fileId_EUReg"]),
                     s(r["ProductionSite_thematicId"]),
                     s(r["ProductionSite_thematicIdScheme"]),
                     f(r["pointGeometryLat"]), f(r["pointGeometryLon"]),
                     s(r["nameOfFeature"]), s(r["countryCode"])))
    ins("eea_site", ["site_inspire_id", "file_id_eureg",
                     "productionsite_thematicid",
                     "productionsite_thematicidscheme", "pointgeometrylat",
                     "pointgeometrylon", "name_of_feature", "country_code"],
        rows)

    # 2. Facility (Access), the only source of NUTS + countryCode
    rows, seen = [], set()
    for r in gz_rows("2_ProductionFacility.csv.gz"):
        k = s(r["Facility_INSPIRE_ID"])
        if not k or k in seen:
            continue
        seen.add(k)
        rows.append((
            k, s(r["Parent_Site_INSPIRE_ID"]), s(r["fileId_EUReg"]),
            s(r["ProductionFacility_thematicId"]),
            s(r["ProductionFacility_thematicIdScheme"]),
            s(r["parentCompanyName"]), s(r["parentCompanyURL"]),
            s(r["parentCompany_confidentialityReasonCode"]),
            s(r["nameOfFeature"]),
            s(r["facilityName_confidentialityReasonCode"]),
            s(r["facilityType"]), f(r["pointGeometryLat"]),
            f(r["pointGeometryLon"]), s(r["streetName"]),
            s(r["buildingNumber"]), s(r["city"]), s(r["postalCode"]),
            s(r["countryCode"]),
            s(r["addressDetails_confidentialityReasonCode"]),
            s(r["mainActivityCode"]), s(r["mainActivityName"]),
            s(r["dateOfStartOfOperation"]), s(r["RBDSourceCode"]),
            s(r["RBDSourceName"]), s(r["NUTSRegionSourceCode"]),
            s(r["NUTSRegionSourceName"])))
    ins("eea_facility",
        ["facility_inspire_id", "parent_site_inspire_id", "file_id_eureg",
         "productionfacility_thematicid",
         "productionfacility_thematicidscheme", "parent_company_name",
         "parent_company_url", "parentcompany_confidentialityreasoncode",
         "name_of_feature", "facilityname_confidentialityreasoncode",
         "facility_type", "pointgeometrylat", "pointgeometrylon",
         "street_name", "building_number", "city", "postal_code",
         "country_code", "addressdetails_confidentialityreasoncode",
         "main_activity_code", "main_activity_name",
         "date_of_start_of_operation", "rbd_source_code", "rbd_source_name",
         "nuts_region_source_code", "nuts_region_source_name"], rows)

    # 2c. NACE (Access)
    rows, seen = [], set()
    for r in gz_rows("2c_Function.csv.gz"):
        k = i(r["FunctionId"])
        if k is None or k in seen:
            continue
        seen.add(k)
        rows.append((k, s(r["Facility_INSPIRE_ID"]),
                     s(r["NACEMainEconomicActivityCode"]),
                     s(r["NACEMainEconomicActivityName"])))
    ins("eea_facility_function",
        ["function_id", "facility_inspire_id",
         "nace_main_economic_activity_code",
         "nace_main_economic_activity_name"], rows)

    # 3. Releases: air + water into one table
    RCOLS = ["publication_date", "country_name", "reporting_year",
             "eprtr_sector_code", "eprtr_sector_name",
             "eprtr_annexi_main_activity", "facility_inspire_id",
             "facility_name", "city", "longitude", "latitude",
             "address_confidentiality_reason", "target_release", "pollutant",
             "pollutant_code", "releases", "confidentiality_reason"]
    rows = []
    for member in ("F1_4_Air_Releases_Facilities.csv",
                   "F2_4_Water_Releases_Facilities.csv"):
        for r in csv_rows(member):
            pol = s(r["Pollutant"])
            rows.append((
                s(r["PublicationDate"]), s(r["countryName"]),
                i(r["reportingYear"]), s(r["EPRTR_SectorCode"]),
                s(r["EPRTR_SectorName"]), s(r["EPRTRAnnexIMainActivity"]),
                s(r["FacilityInspireId"]), s(r["facilityName"]), s(r["city"]),
                f(r["Longitude"]), f(r["Latitude"]),
                s(r["addressConfidentialityReason"]), s(r["TargetRelease"]),
                pol, pol_map.get(pol), f(r["Releases"]),
                s(r["confidentialityReason"])))
    ins("eea_pollutant_release", RCOLS, rows)
    rows = None

    # 4. Pollutant transfer (waste water)
    rows = []
    for r in csv_rows("F3_2_Transfers_Facilities.csv"):
        pol = s(r["Pollutant"])
        rows.append((
            s(r["PublicationDate"]), s(r["countryName"]),
            i(r["reportingYear"]), s(r["EPRTR_SectorCode"]),
            s(r["EPRTR_SectorName"]), s(r["EPRTRAnnexIMainActivity"]),
            s(r["FacilityInspireId"]), s(r["facilityName"]), s(r["city"]),
            f(r["Longitude"]), f(r["Latitude"]),
            s(r["addressConfidentialityReason"]), pol, pol_map.get(pol),
            f(r["transfers"]), s(r["confidentialityReason"])))
    ins("eea_pollutant_transfer",
        ["publication_date", "country_name", "reporting_year",
         "eprtr_sector_code", "eprtr_sector_name",
         "eprtr_annexi_main_activity", "facility_inspire_id", "facility_name",
         "city", "longitude", "latitude", "address_confidentiality_reason",
         "pollutant", "pollutant_code", "transfers",
         "confidentiality_reason"], rows)
    rows = None

    # 5. Waste transfer (tonnes)
    rows = []
    for r in csv_rows("F4_2_WasteTransfers_Facilities.csv"):
        wt = s(r["wasteTreatment"])
        rows.append((
            s(r["PublicationDate"]), s(r["countryName"]),
            i(r["reportingYear"]), s(r["EPRTR_SectorCode"]),
            s(r["EPRTR_SectorName"]), s(r["EPRTRAnnexIMainActivity"]),
            s(r["FacilityInspireId"]), s(r["facilityName"]), s(r["city"]),
            f(r["Longitude"]), f(r["Latitude"]),
            s(r["addressConfidentialityReason"]), wt, wt_map.get(wt),
            s(r["wasteClassification"]), f(r["wasteTransfers"]),
            s(r["confidentialityReason"])))
    ins("eea_waste_transfer",
        ["publication_date", "country_name", "reporting_year",
         "eprtr_sector_code", "eprtr_sector_name",
         "eprtr_annexi_main_activity", "facility_inspire_id", "facility_name",
         "city", "longitude", "latitude", "address_confidentiality_reason",
         "waste_treatment", "waste_treatment_code", "waste_classification",
         "waste_transfers", "confidentiality_reason"], rows)
    rows = None

    # 6. IED installations
    rows = []
    for r in csv_rows("F6_1_IED_Installations.csv"):
        rows.append((
            s(r["PublicationDate"]), s(r["CountryName"]),
            i(r["reportingYear"]), s(r["parent_facilityInspireId"]),
            s(r["EPRTRAnnexIMainActivity"]), s(r["InstallationInspireId"]),
            s(r["installationName"]),
            s(r["installationNameConfidentialityReason"]),
            s(r["City_of_Facility"]), f(r["Longitude"]), f(r["Latitude"]),
            s(r["addressConfidentialityReason"]), s(r["installationStatus"]),
            s(r["IEDAnnexIMainActivity"]), s(r["IEDMainActivityName"]),
            s(r["baselineReportIndicator"]), i(r["siteVisitNumber"]),
            s(r["siteVisitURL"]), s(r["dateOfStartOfOperation"]),
            s(r["publicEmissionMonitoring"]),
            s(r["publicEmissionMonitoringURL"]), s(r["permitGranted"]),
            s(r["dateOfGranting"]), s(r["permitReconsidered"]),
            s(r["permitUpdated"]), s(r["dateOfLastUpdate"]), s(r["permitURL"]),
            s(r["RelevantChapter"]), s(r["BATConclusion"]), s(r["BATAEL"]),
            s(r["BATAELStricterCondition"])))
    ins("eea_installation",
        ["publication_date", "country_name", "reporting_year",
         "parent_facility_inspire_id", "eprtr_annexi_main_activity",
         "installation_inspire_id", "installation_name",
         "installation_name_confidentiality_reason", "city_of_facility",
         "longitude", "latitude", "address_confidentiality_reason",
         "installation_status", "ied_annexi_main_activity",
         "ied_main_activity_name", "baseline_report_indicator",
         "site_visit_number", "site_visit_url", "date_of_start_of_operation",
         "public_emission_monitoring", "public_emission_monitoring_url",
         "permit_granted", "date_of_granting", "permit_reconsidered",
         "permit_updated", "date_of_last_update", "permit_url",
         "relevant_chapter", "bat_conclusion", "bat_ael",
         "bat_ael_stricter_condition"], rows)
    rows = None

    # 3g. Competent authority (Access)
    rows, seen = [], set()
    for r in gz_rows("3g_CompetentAuthorityInspections.csv.gz"):
        k = i(r["CompetentAuthorityInspectionsID"])
        if k is None or k in seen:
            continue
        seen.add(k)
        rows.append((k, s(r["Installation_INSPIRE_ID"]),
                     s(r["organisationName"]), s(r["telephoneNo"]),
                     s(r["streetName"]), s(r["buildingNumber"]), s(r["city"]),
                     s(r["postalCode"])))
    ins("eea_competent_authority_inspection",
        ["competent_authority_inspections_id", "installation_inspire_id",
         "organisation_name", "telephone_no", "street_name", "building_number",
         "city", "postal_code"], rows)

    # 7. LCP (EAV)
    rows = []
    for r in csv_rows("F5_2_LCP_Energy_Emissions.csv"):
        rows.append((
            s(r["PublicationDate"]), s(r["countryName"]),
            i(r["reportingYear"]), s(r["LCPInspireId"]),
            s(r["installationPartName"]),
            s(r["installationPartNameConfidentialityReason"]),
            s(r["City_Of_Facility"]), s(r["addressConfidentialityReason"]),
            f(r["Longitude"]), f(r["Latitude"]), s(r["featureType"]),
            s(r["unit"]), f(r["featureValue"]),
            s(r["confidentialityReason"])))
    ins("eea_lcp_feature",
        ["publication_date", "country_name", "reporting_year",
         "lcp_inspire_id", "installation_part_name",
         "installation_part_name_confidentiality_reason", "city_of_facility",
         "address_confidentiality_reason", "longitude", "latitude",
         "feature_type", "unit", "feature_value",
         "confidentiality_reason"], rows)
    rows = None

    # 8. Waste incineration
    rows = []
    for r in csv_rows("F7_1_IED_WI_coWI.csv"):
        rows.append((
            s(r["PublicationDate"]), s(r["countryName"]),
            i(r["reportingYear"]), s(r["InstallationPartInspireId"]),
            s(r["installationPartName"]),
            s(r["installationPartNameConfidentialityReason"]),
            s(r["City_Of_Facility"]), s(r["addressConfidentialityReason"]),
            f(r["Longitude"]), f(r["Latitude"]),
            f(r["totalNominalCapacityAnyWaste"]),
            f(r["permittedCapacityHazardous"]),
            f(r["permittedCapacityNonHazardous"]),
            s(r["Parent_FacilityInspireId"]),
            s(r["EPRTRAnnexIMainActivity"]),
            s(r["Parent_InstallationInspireId"]),
            s(r["IEDAnnexIMainActivity"])))
    ins("eea_waste_incineration_part",
        ["publication_date", "country_name", "reporting_year",
         "installation_part_inspire_id", "installation_part_name",
         "installation_part_name_confidentiality_reason", "city_of_facility",
         "address_confidentiality_reason", "longitude", "latitude",
         "total_nominal_capacity_any_waste", "permitted_capacity_hazardous",
         "permitted_capacity_non_hazardous", "parent_facility_inspire_id",
         "eprtr_annexi_main_activity", "parent_installation_inspire_id",
         "ied_annexi_main_activity"], rows)
    rows = None

    # 9. National aggregates
    rows = []
    for member, medium in (("F1_1_Air_Releases_National.csv", "AIR"),
                           ("F2_1_Water_Releases_National.csv", "WATER")):
        for r in csv_rows(member):
            pol = s(r["Pollutant"])
            rows.append((s(r["PublicationDate"]), s(r["countryName"]),
                         i(r["reportingYear"]), medium, pol,
                         pol_map.get(pol), f(r["Releases"])))
    ins("eea_national_release",
        ["publication_date", "country_name", "reporting_year",
         "target_release", "pollutant", "pollutant_code", "releases"], rows)

    # 10. CAS crosswalk
    rows = []
    with open(os.path.join(DATA, "pollutant_cas_crosswalk.csv"),
              encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append((s(r["eprtr_pollutant_code"]), i(r["annex2_no"]),
                         s(r["pollutant_name_annex2"]), s(r["cas_number"]),
                         s(r["cas_number_as_published"])))
    ins("eea_pollutant_cas",
        ["eprtr_pollutant_code", "annex2_no", "pollutant_name_annex2",
         "cas_number", "cas_number_as_published"], rows)

    # 11. Access additions + national totals
    n["eea_pollutant_release"] += additions(cur, ins, csv_rows, gz_rows,
                                            pol_map, wt_map)

    conn.commit()
    print("-" * 70)
    print(f"{'TOTAL':40s} {sum(n.values()):>9,} rows in {len(n)} tables")
    cur.close()
    conn.close()


# Access additions (2f, 2f1, 2a, 3f1, 3f2) and national totals (F3_1, F4_1, F5_1)
RELEASE_NEW_COLS = [("pollutant_release_id", "BIGINT"), ("method_code", "TEXT"),
                    ("method_name", "TEXT"), ("method_further_details", "TEXT")]


def canonical_ids(cur, table, col):
    """lower(id) -> id as spelled in the master table. Some Access tables write
    an INSPIRE ID in a different letter case than the master table / CSVs."""
    cur.execute(f"SELECT {col} FROM {table} WHERE {col} IS NOT NULL")
    out = {}
    for (v,) in cur.fetchall():
        out.setdefault(v.lower(), v)
    return out


def additions(cur, ins, csv_rows, gz_rows, pol_map, wt_map):
    label_of = {v: k for k, v in pol_map.items()}      # notation -> prefLabel

    # A. 2f_PollutantRelease: method of the CSV rows + LAND rows
    # Staging table with the Access rows; facility IDs brought to the master
    # spelling (3 LAND facilities and some AIR/WATER ones differ only in case).
    fac = canonical_ids(cur, "eea_facility", "facility_inspire_id")
    cur.execute("""CREATE TEMP TABLE stg_2f (
        pollutant_release_id BIGINT PRIMARY KEY, facility_inspire_id TEXT,
        reporting_year INTEGER, pollutant_code TEXT, pollutant TEXT,
        medium TEXT, quantity DOUBLE PRECISION, method_code TEXT,
        method_name TEXT, further_details TEXT, confidentiality_reason TEXT)
        ON COMMIT DROP""")
    rows, recased = [], 0
    for r in gz_rows("2f_PollutantRelease.csv.gz"):
        fid = s(r["Facility_INSPIRE_ID"])
        canon = fac.get(fid.lower(), fid) if fid else fid
        recased += canon != fid
        code = s(r["pollutantCode"])
        rows.append((i(r["PollutantReleaseId"]), canon, i(r["reportingYear"]),
                     code if code in label_of else None,
                     label_of.get(code, code), s(r["medium"]),
                     f(r["totalPollutantQuantityKg"]), s(r["methodCode"]),
                     s(r["methodName"]), s(r["furtherDetails"]),
                     s(r["confidentialityReasonCode"])))
    execute_batch(cur, "INSERT INTO stg_2f VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                  rows, page_size=5000)
    print(f"[OK] 2f staged {len(rows):,} rows ({recased:,} facility IDs re-cased)")
    rows = None

    # AIR/WATER: attach the Access key and method to the CSV row with the same
    # (facility, year, pollutant, medium) when the key is unique on both sides
    # and the quantity is identical. Not inserted again.
    cur.execute("""
        WITH a AS (
            SELECT s.*, count(*) OVER (PARTITION BY lower(facility_inspire_id),
                   reporting_year, pollutant_code, medium) AS n
            FROM stg_2f s WHERE medium IN ('AIR', 'WATER') AND pollutant_code IS NOT NULL),
        c AS (
            SELECT release_id, facility_inspire_id, reporting_year, pollutant_code,
                   target_release, releases,
                   count(*) OVER (PARTITION BY lower(facility_inspire_id),
                   reporting_year, pollutant_code, target_release) AS n
            FROM eea_pollutant_release
            WHERE target_release IN ('AIR', 'WATER') AND pollutant_code IS NOT NULL)
        UPDATE eea_pollutant_release r
        SET pollutant_release_id = a.pollutant_release_id,
            method_code = a.method_code, method_name = a.method_name,
            method_further_details = a.further_details
        FROM a, c
        WHERE c.release_id = r.release_id AND a.n = 1 AND c.n = 1
          AND lower(a.facility_inspire_id) = lower(c.facility_inspire_id)
          AND a.reporting_year = c.reporting_year
          AND a.pollutant_code = c.pollutant_code AND a.medium = c.target_release
          AND abs(a.quantity - c.releases::double precision)
              <= 1e-9 * greatest(1, abs(a.quantity))""")
    print(f"[OK] AIR/WATER releases matched to Access 2f: {cur.rowcount:,}")

    # LAND: new rows. Facility-level columns are filled the way the CSV
    # extracts fill them (all equal to the facility master, checked).
    cur.execute("""
        WITH cn AS (SELECT DISTINCT f.country_code, r.country_name
                    FROM eea_pollutant_release r
                    JOIN eea_facility f USING (facility_inspire_id)
                    WHERE r.target_release IN ('AIR', 'WATER')),
             sn AS (SELECT DISTINCT eprtr_sector_code, eprtr_sector_name
                    FROM eea_pollutant_release WHERE eprtr_sector_code IS NOT NULL),
             pd AS (SELECT min(publication_date) AS publication_date
                    FROM eea_pollutant_release WHERE target_release IN ('AIR', 'WATER'))
        INSERT INTO eea_pollutant_release (
            publication_date, country_name, reporting_year, eprtr_sector_code,
            eprtr_sector_name, eprtr_annexi_main_activity, facility_inspire_id,
            facility_name, city, longitude, latitude,
            address_confidentiality_reason, target_release, pollutant,
            pollutant_code, releases, confidentiality_reason,
            pollutant_release_id, method_code, method_name, method_further_details)
        SELECT pd.publication_date, cn.country_name, s.reporting_year,
               NULLIF(split_part(f.main_activity_code, '(', 1), ''),
               sn.eprtr_sector_name, f.main_activity_code, s.facility_inspire_id,
               f.name_of_feature, f.city, f.pointgeometrylon, f.pointgeometrylat,
               f.addressdetails_confidentialityreasoncode, s.medium, s.pollutant,
               s.pollutant_code, s.quantity, s.confidentiality_reason,
               s.pollutant_release_id, s.method_code, s.method_name, s.further_details
        FROM stg_2f s
        CROSS JOIN pd
        LEFT JOIN eea_facility f ON f.facility_inspire_id = s.facility_inspire_id
        LEFT JOIN cn ON cn.country_code = f.country_code
        LEFT JOIN sn ON sn.eprtr_sector_code = NULLIF(split_part(f.main_activity_code, '(', 1), '')
        WHERE s.medium = 'LAND'
        ORDER BY s.pollutant_release_id""")
    n_land = cur.rowcount
    print(f"[OK] {'eea_pollutant_release (LAND, Access 2f)':38s} {n_land:>9,}")

    # B. 2f1 method classification
    rows = [(i(r["PollutantRelease_methodClassificationID"]), i(r["PollutantReleaseId"]),
             s(r["methodClassificationCode"]), s(r["methodClassificationName"]),
             s(r["furtherDetails"]))
            for r in gz_rows("2f1_PollutantRelease_MethodClassification.csv.gz")]
    ins("eea_release_method_classification",
        ["method_classification_id", "pollutant_release_id",
         "method_classification_code", "method_classification_name",
         "further_details"], rows)

    # C. 2a facility details per reporting year
    rows = []
    for r in gz_rows("2a_ProductionFacilityDetails.csv.gz"):
        fid = s(r["Facility_INSPIRE_ID"])
        rows.append((i(r["ProductionFacilityDetailsID"]),
                     fac.get(fid.lower(), fid) if fid else fid,
                     i(r["reportingYear"]), s(r["status"]), s(r["remarks"]),
                     i(r["numberOfOperatingHours"]), i(r["numberOfEmployees"]),
                     s(r["stackHeightClass"]), i(r["representativeStackHeightM"]),
                     s(r["confidentialityReasonCode"])))
    ins("eea_facility_detail",
        ["facility_detail_id", "facility_inspire_id", "reporting_year", "status",
         "remarks", "number_of_operating_hours", "number_of_employees",
         "stack_height_class", "representative_stack_height_m",
         "confidentiality_reason_code"], rows)

    # D. 3f1 / 3f2 eSPIRS and EU ETS identifiers
    inst = canonical_ids(cur, "eea_installation", "installation_inspire_id")
    for fname, table, idcol, valcol, srcid, srcval in (
            ("3f1_eSPIRSIdentifiers.csv.gz", "eea_espirs_identifier",
             "espirs_identifier_id", "espirs_identifier", "eSPIRSIdentifierId",
             "eSPIRSIdentifier"),
            ("3f2_ETSIdentifiers.csv.gz", "eea_ets_identifier",
             "ets_identifier_id", "ets_identifier", "ETSIdentifierId",
             "ETSIdentifier")):
        rows = []
        for r in gz_rows(fname):
            iid = s(r["Installation_INSPIRE_ID"])
            rows.append((i(r[srcid]), inst.get(iid.lower(), iid) if iid else iid,
                         i(r["reportingYear"]), s(r[srcval])))
        ins(table, [idcol, "installation_inspire_id", "reporting_year", valcol], rows)

    # E. national totals F3_1 / F4_1 / F5_1
    rows = []
    for r in csv_rows("F3_1_Transfers_National.csv"):
        pol = s(r["Pollutant"])
        rows.append((s(r["PublicationDate"]), s(r["countryName"]),
                     i(r["reportingYear"]), pol, pol_map.get(pol), f(r["transfers"])))
    ins("eea_national_transfer",
        ["publication_date", "country_name", "reporting_year", "pollutant",
         "pollutant_code", "transfers"], rows)
    rows = []
    for r in csv_rows("F4_1_WasteTransfers_National.csv"):
        wt = s(r["wasteTreatment"])
        rows.append((s(r["PublicationDate"]), s(r["countryName"]),
                     i(r["reportingYear"]), wt, wt_map.get(wt),
                     s(r["wasteClassification"]), f(r["wasteTransfers"])))
    ins("eea_national_waste_transfer",
        ["publication_date", "country_name", "reporting_year", "waste_treatment",
         "waste_treatment_code", "waste_classification", "waste_transfers"], rows)
    rows = []
    for r in csv_rows("F5_1_LCP_Energy_Emissions_National.csv"):
        rows.append((s(r["PublicationDate"]), s(r["countryName"]),
                     i(r["reportingYear"]), s(r["featureType"]), s(r["unit"]),
                     f(r["featureValue"])))
    ins("eea_national_lcp",
        ["publication_date", "country_name", "reporting_year", "feature_type",
         "unit", "feature_value"], rows)
    return n_land


def schema_statements(names):
    """CREATE TABLE / CREATE INDEX statements of schema.sql that concern
    one of the given tables (used by --additions)."""
    sql = open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read()
    sql = re.sub(r"--[^\n]*", "", sql)
    out = []
    for st in (x.strip() for x in sql.split(";")):
        m = re.match(r"CREATE TABLE (\w+)", st) or re.match(r"CREATE INDEX \w+\s+ON (\w+)", st)
        if m and m.group(1) in names:
            out.append(st)
    return out


def main_additions(dry_run=False):
    """Apply only the Access additions and national totals to a database loaded without them."""
    pol_map = vocab("EPRTRandLCP_EPRTRPollutantCodeValue.rdf")
    wt_map = vocab("EPRTRandLCP_WasteTreatmentValue.rdf")
    z = zipfile.ZipFile(ZIP)

    def csv_rows(member):
        with z.open(member) as fh:
            yield from csv.DictReader(
                io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace"))

    def gz_rows(name):
        with gzip.open(os.path.join(DATA, name), "rt",
                       encoding="utf-8", errors="replace") as fh:
            yield from csv.DictReader(fh)

    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("SET statement_timeout = 0")
    cur.execute("SELECT count(*) FROM eea_pollutant_release WHERE target_release = 'LAND'")
    if cur.fetchone()[0]:
        sys.exit("LAND rows already present - additions were applied before")
    for col, typ in RELEASE_NEW_COLS:
        cur.execute(f"ALTER TABLE eea_pollutant_release ADD COLUMN IF NOT EXISTS {col} {typ}")
    for t in NEW_TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t}")
    for st in schema_statements(set(NEW_TABLES)):
        cur.execute(st)
    cur.execute("CREATE INDEX IF NOT EXISTS ix_eea_rel_prid ON eea_pollutant_release (pollutant_release_id)")

    def ins(table, cols, data, page=5000):
        if not data:
            return
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s'] * len(cols))}) "
                           f"ON CONFLICT DO NOTHING", data, page_size=page)
        print(f"[OK] {table:38s} {len(data):>9,}")

    additions(cur, ins, csv_rows, gz_rows, pol_map, wt_map)
    if dry_run:
        conn.rollback()
        print("[DRY RUN] rolled back")
    else:
        conn.commit()
        print("[OK] additions committed")
    cur.close()
    conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--additions", action="store_true",
                    help="load only the Access tables 2f/2f1/2a/3f and the national totals")
    ap.add_argument("--dry-run", action="store_true",
                    help="with --additions: report the counts, then roll back")
    a = ap.parse_args()
    if a.additions:
        main_additions(a.dry_run)
    else:
        main()
