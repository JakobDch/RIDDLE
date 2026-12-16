# -*- coding: utf-8 -*-
"""Filters the EIA bulk file ELEC.txt down to the eia_stats target routes.

Input:
  ELEC.txt                 unpacked from https://www.eia.gov/opendata/bulk/ELEC.zip
                           (1.4 GB JSON lines, one old-style series per line)
  eia860_plant_codes.txt   plant_code list exported from the eia860 database:
                           COPY (SELECT plant_code FROM eia860_plant ORDER BY 1) TO STDOUT

Output (small CSVs in OUT_DIR):
  epod_annual.csv.gz          route electric-power-operational-data (EIA-923),
                              annual series only, long format:
                              period,location,sectorid,fueltypeid,measure,value,units
  facility_fuel_annual.csv.gz route facility-fuel (EIA-923 per plant), annual,
                              fueltype=ALL and primeMover=ALL (plant totals) and
                              only plantCodes that exist in the eia860 database
                              (federation join demo; keeps the volume small):
                              period,plantcode,fueltypeid,primemover,measure,value,units

Series-id grammar of the bulk file (API v1 ids):
  ELEC.<MEASURE>.<fueltypeid>-<location>-<sectorid>.<freq>          state level
  ELEC.PLANT.<MEASURE>.<plantCode>-<fueltypeid>-<primeMover>.<freq> plant level

The <MEASURE> codes are EIA's own bulk codes (GEN, CONS_TOT, COST, ...); they are
kept verbatim in SQL. The mapping to the v2 API data-column names (generation,
total-consumption, ...) is documented in the ontology (skos:notation on the
eiastat:MeasureType code list).

Zero-value data points are kept as delivered: the bulk file pads some series
with 0 for years without activity, and dropping them would change counts.
"""
import csv
import gzip
import json
import re
import sys

# The 14 state-level measure families of the electric-power-operational-data
# route that occur in ELEC.txt (CUSTOMERS/PRICE/REV/SALES belong to the
# retail-sales route and are excluded on purpose).
EPOD_MEASURES = {
    "GEN", "CONS_TOT", "CONS_TOT_BTU", "CONS_EG", "CONS_EG_BTU",
    "CONS_UTO", "CONS_UTO_BTU", "COST", "COST_BTU",
    "RECEIPTS", "RECEIPTS_BTU", "STOCKS", "ASH_CONTENT", "SULFUR_CONTENT",
}
# Plant-level measures to keep (plant totals only -> GEN is the join demo).
PLANT_MEASURES = {"GEN"}

SID = re.compile(r'^\{"series_id":"(ELEC\.[^"]+)"')


def main(elec_txt, plant_codes_txt, out_dir):
    plants = set(open(plant_codes_txt).read().split())

    f_epod = gzip.open(f"{out_dir}/epod_annual.csv.gz", "wt", newline="")
    w_epod = csv.writer(f_epod)
    w_epod.writerow(["period", "location", "sectorid", "fueltypeid",
                     "measure", "value", "units"])

    f_ff = gzip.open(f"{out_dir}/facility_fuel_annual.csv.gz", "wt", newline="")
    w_ff = csv.writer(f_ff)
    w_ff.writerow(["period", "plantcode", "fueltypeid", "primemover",
                   "measure", "value", "units"])

    n_epod = n_ff = 0
    with open(elec_txt) as f:
        for line in f:
            m = SID.match(line)
            if not m:
                continue
            sid = m.group(1)
            if not sid.endswith(".A"):        # annual only
                continue
            parts = sid.split(".")
            if parts[1] == "PLANT":
                if parts[2] not in PLANT_MEASURES:
                    continue
                plant, fuel, pm = parts[3].split("-", 2)
                if fuel != "ALL" or pm != "ALL":   # plant totals only
                    continue
                if plant not in plants:            # eia860 join filter
                    continue
                d = json.loads(line)
                units = d.get("units", "")
                for period, value in d.get("data", []):
                    if value is None:
                        continue
                    w_ff.writerow([period, plant, fuel, pm,
                                   parts[2], value, units])
                    n_ff += 1
            elif parts[1] in EPOD_MEASURES:
                fuel, loc, sector = parts[2].split("-", 2)
                d = json.loads(line)
                units = d.get("units", "")
                for period, value in d.get("data", []):
                    if value is None:
                        continue
                    w_epod.writerow([period, loc, sector, fuel,
                                     parts[1], value, units])
                    n_epod += 1

    f_epod.close()
    f_ff.close()
    print(f"epod_annual rows:          {n_epod}")
    print(f"facility_fuel_annual rows: {n_ff}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "ELEC.txt",
         sys.argv[2] if len(sys.argv) > 2 else "eia860_plant_codes.txt",
         sys.argv[3] if len(sys.argv) > 3 else ".")
