# -*- coding: utf-8 -*-
"""Loads the filtered EIA statistics CSVs into the Postgres DB `eia_stats`.

Expects in the data directory (default: ../data):
    capability.csv.gz            period,stateid,producertypeid,energysourceid,measure,value
    epod_annual.csv.gz           period,location,sectorid,fueltypeid,measure,value,units
    facility_fuel_annual.csv.gz  period,plantcode,fueltypeid,primemover,measure,value,units
    facets/*.json                code lists of the API v2 /facet/ endpoints

Additionally builds the table `eia_stats_codelist` (SKOS source) from the facet
JSONs and writes the hand-maintained fuel crosswalk to eia860 into
`eia_stats_fuel_crosswalk`.

Usage:  python3 load_eia_stats.py [DATA_DIR] [SCHEMA_SQL]
"""
import csv
import glob
import gzip
import io
import json
import os
import sys

import psycopg2

PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", "55432")),
          dbname="eia_stats",
          user=os.environ.get("PGUSER", "riddle"),
          password=os.environ.get("PGPASSWORD", "riddle"))

# Aggregate codes: values that are a sum over other codes of the same scheme.
# Counting them as well counts twice. Source: EIA route documentation +
# code-list meaning ("all fuels", "All sectors", "U.S. Total", ...).
AGGREGATE_CODES = {
    # The state scheme also carries the Census regions and the national total
    # (see FACET_FILES): everything that is not a single territorial unit is
    # an aggregate over states.
    "state": {"US", "NEW", "MAT", "ENC", "WNC", "SAT", "ESC", "WSC",
              "MTN", "PCC", "PCN", "90"},
    "producertype": {"TOT"},
    # Only ALL is a sum over the others in the 14-group classification used
    # here; COL/PET/SOL are already the finest level offered here
    # (unlike in the API route, where they would be parent codes).
    "energysource": {"ALL"},
    "location": {"US", "NEW", "MAT", "ENC", "WNC", "SAT", "ESC", "WSC",
                 "MTN", "PCC", "PCN", "90"},
    "sector": {"90", "94", "95", "96", "97", "98", "99"},
    "fueltype": {"ALL", "AOR", "BIO", "BIS", "COW", "FOS", "NGO", "ORW",
                 "PET", "REN", "SUN", "TPV", "TSN", "WND", "COL"},
    "primemover": {"ALL"},
}

# Facet file -> (scheme name)
#
# The `state` scheme is fed from `epod_location.json`, not from the
# /facet/stateId endpoint of the capability route: both routes map their area
# column (`stateid` and `location` respectively) to the same
# sdmx-dimension:refArea, and the location list is the superset (64 entries:
# 51 states + DC + PR + 11 Census regions + 'US'; stateId has only the
# states). Feeding the shared refArea code list from the subset would leave
# the region IRIs of the EIA-923 route without a skos:Concept.
FACET_FILES = {
    "epod_location.json": "state",
    "cap_producertypeid.json": "producertype",
    "cap_energysourceid.json": "energysource",
    "epod_sectorid.json": "sector",
    "epod_fueltypeid.json": "fueltype",
    "ff_primeMover.json": "primemover",
}

# Fuel crosswalk statistics -> eia860 register.
# Derived from the code lists of both sides (EIA-923 fuel types vs. EIA-860
# energy source codes, https://www.eia.gov/survey/form/eia_923/instructions.pdf).
# NULL in eia860_code = no counterpart in the register.
CROSSWALK = [
    ('fueltype', 'SPV', 'SUN', 'closeMatch', 'Utility-scale solar photovoltaic; the register uses the single solar code SUN.'),
    ('fueltype', 'DPV', None, 'noMatch', 'Estimated small-scale (distributed) photovoltaic; not covered by the register, which lists generating facilities of 1 MW and more.'),
    ('fueltype', 'TPV', 'SUN', 'closeMatch', "All photovoltaic (SPV plus DPV), an aggregate code; the register's SUN covers utility-scale photovoltaic and solar thermal."),
    ('fueltype', 'STH', 'SUN', 'closeMatch', 'Solar thermal; the register includes it in the solar code SUN.'),
    ('fueltype', 'SUN', 'SUN', 'closeMatch', 'Solar on both sides; the statistics include estimated small-scale photovoltaic (DPV), the register does not.'),
    ('fueltype', 'TSN', 'SUN', 'narrowMatch', "Estimated total solar including small-scale photovoltaic (DPV); broader than the register's SUN."),
    ('fueltype', 'WND', 'WND', 'closeMatch', 'Wind; the statistics additionally split it into WNT (onshore) and WNS (offshore).'),
    ('fueltype', 'WNT', 'WND', 'closeMatch', 'Onshore wind; register code WND.'),
    ('fueltype', 'WNS', 'WND', 'closeMatch', 'Offshore wind; register code WND.'),
    ('fueltype', 'NG', 'NG', 'exactMatch', 'Natural gas; same code.'),
    ('fueltype', 'NUC', 'NUC', 'exactMatch', 'Nuclear; same code.'),
    ('fueltype', 'GEO', 'GEO', 'exactMatch', 'Geothermal; same code.'),
    ('fueltype', 'BIT', 'BIT', 'exactMatch', 'Bituminous coal; same code.'),
    ('fueltype', 'SUB', 'SUB', 'exactMatch', 'Subbituminous coal; same code.'),
    ('fueltype', 'LIG', 'LIG', 'exactMatch', 'Lignite; same code.'),
    ('fueltype', 'RC', 'RC', 'exactMatch', 'Refined coal; same code.'),
    ('fueltype', 'DFO', 'DFO', 'exactMatch', 'Distillate fuel oil; same code.'),
    ('fueltype', 'RFO', 'RFO', 'exactMatch', 'Residual fuel oil; same code.'),
    ('fueltype', 'PC', 'PC', 'exactMatch', 'Petroleum coke; same code.'),
    ('fueltype', 'LFG', 'LFG', 'exactMatch', 'Landfill gas; same code.'),
    ('fueltype', 'HPS', 'WAT', 'closeMatch', 'Pumped storage; in the register pumped storage generators have the energy source WAT and the prime mover PS.'),
    ('fueltype', 'HYC', 'WAT', 'closeMatch', "Conventional hydroelectric; the register's energy source code is WAT."),
    ('fueltype', 'COL', None, 'broadMatch', 'Coal aggregate; the register records only the individual coal codes.'),
    ('energysource', 'SOL', 'SUN', 'closeMatch', 'Solar thermal and photovoltaic; the register uses the single code SUN.'),
    ('energysource', 'WND', 'WND', 'exactMatch', 'Wind; same code.'),
    ('energysource', 'NUC', 'NUC', 'exactMatch', 'Nuclear; same code.'),
    ('energysource', 'GEO', 'GEO', 'exactMatch', 'Geothermal; same code.'),
    ('energysource', 'HYC', 'WAT', 'closeMatch', "Conventional hydroelectric; the register's energy source code is WAT."),
    ('energysource', 'HPS', 'WAT', 'closeMatch', 'Pumped storage; in the register pumped storage generators have the energy source WAT and the prime mover PS.'),
    ('energysource', 'WOO', 'WDS', 'closeMatch', 'Wood and wood-derived fuels; the register codes wood solids WDS, wood liquids WDL and black liquor BLQ separately.'),
    ('energysource', 'OBM', 'OBG', 'narrowMatch', 'Other biomass; the register splits it into OBG, OBL, OBS and AB.'),
    ('energysource', 'OOG', 'OG', 'closeMatch', 'Other gases; register code OG (blast furnace gas BFG is coded separately).'),
    ('energysource', 'NG', 'NG', 'exactMatch', 'Natural gas; same code.'),
    ('energysource', 'COL', None, 'broadMatch', 'Coal group; the register records the individual codes BIT, SUB, LIG, WC and RC.'),
    ('energysource', 'PET', None, 'broadMatch', 'Petroleum group; the register records DFO, RFO, KER, JF, PC, WO and PG individually.'),
]

# Prime mover facet has no names; labels from Table 2 of the EIA-860 layout file.
PRIME_MOVER_LABELS = {'ALL': 'All prime movers', 'BA': 'Energy Storage, Battery', 'CE': 'Energy Storage, Compressed Air', 'CP': 'Energy Storage, Concentrated Solar Power', 'FW': 'Energy Storage, Flywheel', 'PS': 'Energy Storage, Reversible Hydraulic Turbine (Pumped Storage)', 'ES': 'Energy Storage, Other', 'ST': 'Steam Turbine, including nuclear, geothermal and solar steam (does not include combined cycle)', 'GT': 'Combustion (Gas) Turbine (does not include the combustion turbine part of a combined cycle)', 'IC': 'Internal Combustion Engine (diesel, piston, reciprocating)', 'CA': 'Combined Cycle Steam Part', 'CT': 'Combined Cycle Combustion Turbine Part', 'CS': 'Combined Cycle Single Shaft', 'CC': 'Combined Cycle Total Unit', 'HA': 'Hydrokinetic, Axial Flow Turbine', 'HB': 'Hydrokinetic, Wave Buoy', 'HK': 'Hydrokinetic, Other', 'HY': 'Hydroelectric Turbine', 'BT': 'Turbines Used in a Binary Cycle', 'PV': 'Photovoltaic', 'WT': 'Wind Turbine, Onshore', 'WS': 'Wind Turbine, Offshore', 'FC': 'Fuel Cell', 'OT': 'Other'}

# Measure codes of the three routes (measure dimension, qb:measureType).
MEASURES = [
    ('nameplate-capacity', 'Nameplate capacity'),
    ('summer-capacity', 'Net summer capacity'),
    ('generators', 'Number of generators'),
    ('facilities', 'Number of facilities'),
    ('GEN', 'Net generation'),
    ('CONS_TOT', 'Total fuel consumption for electricity generation and useful thermal output (physical units)'),
    ('CONS_TOT_BTU', 'Total fuel consumption for electricity generation and useful thermal output (Btu)'),
    ('CONS_EG', 'Fuel consumption for electricity generation (physical units)'),
    ('CONS_EG_BTU', 'Fuel consumption for electricity generation (Btu)'),
    ('CONS_UTO', 'Fuel consumption for useful thermal output (physical units)'),
    ('CONS_UTO_BTU', 'Fuel consumption for useful thermal output (Btu)'),
    ('RECEIPTS', 'Fuel receipts (physical units)'),
    ('RECEIPTS_BTU', 'Fuel receipts (Btu)'),
    ('COST', 'Average cost of fuel receipts per physical unit'),
    ('COST_BTU', 'Average cost of fuel receipts per million Btu'),
    ('STOCKS', 'Fuel stocks at end of period (physical units)'),
    ('ASH_CONTENT', 'Ash content of fuel receipts'),
    ('SULFUR_CONTENT', 'Sulfur content of fuel receipts'),
]


def connect():
    return psycopg2.connect(**PG)


def run_schema(cur, path):
    cur.execute(open(path, encoding="utf-8").read())


def copy_csv(cur, gz_path, table, columns, numeric=("value",)):
    """Streams a gzip CSV into the target table via COPY.

    In its publication tables the EIA uses '.' (and occasionally 'NM'/'--')
    as a placeholder for 'no value'; COPY aborts on it
    (InvalidTextRepresentation). Such cells become SQL NULL
    here; the row is kept because its combination of dimensions is still a
    reported observation.
    """
    buf = io.StringIO()
    w = csv.writer(buf)
    n = 0
    with gzip.open(gz_path, "rt", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            vals = []
            for c in columns:
                v = row[c]
                if c in numeric:
                    try:
                        float(v)
                    except (TypeError, ValueError):
                        v = ""      # -> NULL
                vals.append(v)
            w.writerow(vals)
            n += 1
    buf.seek(0)
    # FORCE_NULL for the numeric columns: empty fields would otherwise be read
    # as an empty string and fail on DOUBLE PRECISION.
    force = ",".join(c for c in columns if c in numeric)
    opts = "FORMAT csv" + (f", FORCE_NULL ({force})" if force else "")
    cur.copy_expert(
        f"COPY {table} ({','.join(columns)}) FROM STDIN WITH ({opts})", buf)
    return n


def load_codelists(cur, facet_dir):
    rows = []
    for fname, scheme in FACET_FILES.items():
        p = os.path.join(facet_dir, fname)
        if not os.path.exists(p):
            print(f"  ! Facet missing: {fname}")
            continue
        d = json.load(open(p, encoding="utf-8"))
        if "response" not in d:
            print(f"  ! Facet error response: {fname}")
            continue
        aggs = AGGREGATE_CODES.get(scheme, set())
        for fc in d["response"]["facets"]:
            code = (fc.get("id") or "").strip()
            if not code:
                continue
            label = fc.get("name")
            if scheme == "primemover" and not label:
                label = PRIME_MOVER_LABELS.get(code)
            rows.append((scheme, code, label, code in aggs))
    rows += [("measure", c, lab, False) for c, lab in MEASURES]
    cur.executemany(
        "INSERT INTO eia_stats_codelist (scheme,code,label,is_aggregate) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", rows)
    return len(rows)


def load_crosswalk(cur):
    cur.executemany(
        "INSERT INTO eia_stats_fuel_crosswalk "
        "(stat_scheme,stat_code,eia860_code,match_type,note) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", CROSSWALK)
    return len(CROSSWALK)


def main():
    data_dir = sys.argv[1] if len(sys.argv) > 1 else "../data"
    schema = sys.argv[2] if len(sys.argv) > 2 else "schema.sql"

    con = connect()
    cur = con.cursor()
    print("Creating schema …")
    run_schema(cur, schema)
    con.commit()

    cap = os.path.join(data_dir, "capability.csv.gz")
    if os.path.exists(cap) and os.path.getsize(cap) > 40:
        n = copy_csv(cur, cap, "eia_stats_capability",
                     ["period", "stateid", "producertypeid",
                      "energysourceid", "measure", "value", "units"])
        print(f"  capability          {n:>8d}")
    else:
        print("  ! capability.csv.gz missing/empty — route is skipped")

    n = copy_csv(cur, os.path.join(data_dir, "epod_annual.csv.gz"),
                 "eia_stats_epod",
                 ["period", "location", "sectorid", "fueltypeid",
                  "measure", "value", "units"])
    print(f"  epod                {n:>8d}")

    n = copy_csv(cur, os.path.join(data_dir, "facility_fuel_annual.csv.gz"),
                 "eia_stats_facility_fuel",
                 ["period", "plantcode", "fueltypeid", "primemover",
                  "measure", "value", "units"])
    print(f"  facility_fuel       {n:>8d}")

    # Monthly plant totals, built by
    # data/fetch_facility_fuel.py --monthly (see DOWNLOAD.md).
    mon = os.path.join(data_dir, "facility_fuel_monthly.csv.gz")
    if os.path.exists(mon):
        n = copy_csv(cur, mon, "eia_stats_facility_fuel_monthly",
                     ["period", "plantcode", "fueltypeid", "primemover",
                      "measure", "value", "units"])
        print(f"  facility_fuel_month {n:>8d}")
    else:
        print("  ! facility_fuel_monthly.csv.gz missing - monthly cube stays empty")

    n = load_codelists(cur, os.path.join(data_dir, "facets"))
    print(f"  codelist            {n:>8d}")
    n = load_crosswalk(cur)
    print(f"  fuel_crosswalk      {n:>8d}")

    con.commit()
    cur.close()
    con.close()
    print("done.")


if __name__ == "__main__":
    main()
