# -*- coding: utf-8 -*-
"""Export the openLCA tables of `agribalyse 3.2 core.zolca` to CSV.

A .zolca file is a zipped Apache Derby database (openLCA 2 schema). No openLCA
installation is needed: the Derby command-line tool `ij` runs one
SYSCS_UTIL.SYSCS_EXPORT_QUERY per table and writes UTF-8 CSV files plus a
row-count file that `load_agribalyse_lci.py` checks against.

Usage (see ../data/DOWNLOAD.md):

    python extract_zolca.py --db <unzipped zolca>/db --jars <dir with derby jars>
                            [--out ../data/derby_export]

The column lists below are every column of the table except the BLOB columns
OTHER_PROPERTIES (non-empty in 1 of 89,860 flows, nowhere else) and
TBL_LOCATIONS.GEODATA (zipped GeoJSON outlines); see ../MODELING.md.
Only the tables of the process inventory are exported. The bundled LCIA
methods (TBL_IMPACT_*) are not part of the inventory and are left out.
"""
import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

TABLES = {
    "TBL_PROCESSES": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                     "DESCRIPTION, PROCESS_TYPE, DEFAULT_ALLOCATION_METHOD, "
                     "INFRASTRUCTURE_PROCESS, F_QUANTITATIVE_REFERENCE, F_LOCATION, "
                     "F_PROCESS_DOC, F_DQ_SYSTEM, DQ_ENTRY, F_EXCHANGE_DQ_SYSTEM, "
                     "F_SOCIAL_DQ_SYSTEM, LAST_INTERNAL_ID",
    "TBL_PROCESS_DOCS": "ID, VALID_FROM, VALID_UNTIL, TIME, GEOGRAPHY, TECHNOLOGY, "
                        "INVENTORY_METHOD, MODELING_CONSTANTS, DATA_COMPLETENESS, "
                        "DATA_SELECTION, DATA_TREATMENT, SAMPLING_PROCEDURE, "
                        "DATA_COLLECTION_PERIOD, USE_ADVICE, FLOW_COMPLETENESS, "
                        "INTENDED_APPLICATION, PROJECT, F_DATA_GENERATOR, "
                        "F_DATA_DOCUMENTOR, CREATION_DATE, PRECEDING_DATASET, "
                        "F_PUBLICATION, F_DATA_OWNER, COPYRIGHT, ACCESS_RESTRICTIONS",
    "TBL_EXCHANGES": "ID, F_OWNER, INTERNAL_ID, F_FLOW, F_UNIT, IS_INPUT, "
                     "F_FLOW_PROPERTY_FACTOR, RESULTING_AMOUNT_VALUE, "
                     "RESULTING_AMOUNT_FORMULA, AVOIDED_PRODUCT, F_DEFAULT_PROVIDER, "
                     "F_LOCATION, DESCRIPTION, COST_VALUE, COST_FORMULA, F_CURRENCY, "
                     "DISTRIBUTION_TYPE, PARAMETER1_VALUE, PARAMETER2_VALUE, "
                     "PARAMETER3_VALUE, DQ_ENTRY, BASE_UNCERTAINTY, DEFAULT_PROVIDER_TYPE",
    "TBL_FLOWS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                 "DESCRIPTION, SYNONYMS, FLOW_TYPE, INFRASTRUCTURE_FLOW, CAS_NUMBER, "
                 "FORMULA, F_REFERENCE_FLOW_PROPERTY, F_LOCATION",
    "TBL_FLOW_PROPERTIES": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, "
                           "LIBRARY, DESCRIPTION, FLOW_PROPERTY_TYPE, F_UNIT_GROUP",
    "TBL_FLOW_PROPERTY_FACTORS": "ID, CONVERSION_FACTOR, F_FLOW, F_FLOW_PROPERTY",
    "TBL_UNITS": "ID, REF_ID, NAME, DESCRIPTION, CONVERSION_FACTOR, SYNONYMS, F_UNIT_GROUP",
    "TBL_UNIT_GROUPS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                       "DESCRIPTION, F_REFERENCE_UNIT, F_DEFAULT_FLOW_PROPERTY",
    "TBL_LOCATIONS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                     "DESCRIPTION, LONGITUDE, LATITUDE, CODE",
    "TBL_CATEGORIES": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                      "DESCRIPTION, MODEL_TYPE",
    "TBL_SOURCES": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                   "DESCRIPTION, SOURCE_YEAR, TEXT_REFERENCE, URL, EXTERNAL_FILE",
    "TBL_SOURCE_LINKS": "F_OWNER, F_SOURCE",
    "TBL_ACTORS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                  "DESCRIPTION, WEBSITE, ADDRESS, ZIP_CODE, COUNTRY, CITY",
    "TBL_PARAMETERS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                      "DESCRIPTION, IS_INPUT_PARAM, F_OWNER, SCOPE, VALUE, FORMULA, "
                      "DISTRIBUTION_TYPE, PARAMETER1_VALUE, PARAMETER2_VALUE, "
                      "PARAMETER3_VALUE",
    "TBL_ALLOCATION_FACTORS": "ID, ALLOCATION_TYPE, VALUE, FORMULA, F_PROCESS, F_PRODUCT, "
                              "F_EXCHANGE",
    "TBL_DQ_SYSTEMS": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                      "DESCRIPTION, F_SOURCE, HAS_UNCERTAINTIES",
    "TBL_CURRENCIES": "ID, REF_ID, NAME, VERSION, LAST_CHANGE, F_CATEGORY, TAGS, LIBRARY, "
                      "DESCRIPTION, CODE, CONVERSION_FACTOR, F_REFERENCE_CURRENCY",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, help="unzipped Derby database directory (…/db)")
    ap.add_argument("--jars", required=True,
                    help="directory with derby.jar, derbytools.jar, derbyshared.jar (10.17.x)")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "data", "derby_export"))
    a = ap.parse_args()

    db = os.path.abspath(a.db).replace("\\", "/")
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    o = out.replace("\\", "/")

    lines = [f"connect 'jdbc:derby:{db}';"]
    for t, cols in TABLES.items():
        f = f"{o}/{t.lower()}.csv"
        if os.path.exists(f):
            os.remove(f)  # Derby refuses to overwrite
        order = " ORDER BY ID" if cols.startswith("ID,") else ""
        q = f"SELECT {cols} FROM {t}{order}"
        lines.append("CALL SYSCS_UTIL.SYSCS_EXPORT_QUERY("
                     f"'{q}', '{f}', null, null, 'UTF-8');")
    counts = f"{o}/derby_counts.csv"
    if os.path.exists(counts):
        os.remove(counts)
    union = " UNION ALL ".join(f"SELECT ''{t}'', COUNT(*) FROM {t}" for t in TABLES)
    lines.append(f"CALL SYSCS_UTIL.SYSCS_EXPORT_QUERY('{union}', '{counts}', null, null, 'UTF-8');")
    lines.append("disconnect; exit;")

    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False, encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
        script = fh.name

    cp = os.pathsep.join(os.path.join(a.jars, j)
                         for j in ("derby.jar", "derbytools.jar", "derbyshared.jar"))
    r = subprocess.run(["java", f"-Dderby.system.home={out}", "-cp", cp,
                        "org.apache.derby.tools.ij", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    os.remove(script)
    print(r.stdout[-3000:])
    if "ERROR" in r.stdout or r.returncode:
        sys.exit("ij reported an error, see output above")
    for t in TABLES:
        p = f"{out}/{t.lower()}.csv"
        print(f"{t:28s} {os.path.getsize(p):>12,} bytes")
    print(open(counts, encoding="utf-8").read())


if __name__ == "__main__":
    main()
