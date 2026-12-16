# -*- coding: utf-8 -*-
"""Converts the EIA capacity table (XLSX) into the long format capability.csv.gz.

The route `electricity/state-electricity-profiles/capability` delivers the same
statistic, but DEMO_KEY is a shared quota that can answer with
`OVER_RATE_LIMIT` / HTTP 429 for hours, independently of the calling IP, and a
personal API key requires registration. The official publication file of the
same agency is used instead:
    https://www.eia.gov/electricity/data/state/existcapacity_annual.xlsx
    "Existing Nameplate and Net Summer Capacity by Energy Source,
     Producer Type and State, 1990-2024"

Difference from the API route:

| | API route | XLSX (used) |
|---|---|---|
| Rows | 56,719 | 55,890 |
| Producer types | 3 codes (EU/IPP/TOT) | 8 plain-text categories |
| Energy sources | 26 codes | 14 plain-text groups |
| Measures | 1 (capability) | 4 (nameplate, summer, generators, facilities) |

The XLSX is coarser in its dimensions but has more measures: nameplate and
net summer capacity as well as generator and facility counts. eia860_generator
carries the same two capacities (`nameplate_capacity_mw`,
`summer_capacity_mw`), which the micro-macro comparison needs.

The plain-text categories are normalised to stable codes (see PRODUCER_MAP
and SOURCE_MAP) so that the dataset's code-list logic applies. The original
caption is kept as the label in the code-list table.

Usage: python3 convert_capability_xlsx.py [XLSX] [OUT_DIR]
"""
import csv
import gzip
import json
import os
import sys

import openpyxl

# Producer-type plain text -> code. The codes follow the EIA classification
# (EU = Electric Utilities, IPP = Independent Power Producers,
#  CHP_* = Combined Heat and Power by sector, TOT = total industry).
PRODUCER_MAP = {
    "Electric Generators, Electric Utilities": "EU",
    "Electric Generators, Independent Power Producers": "IPP",
    "Combined Heat and Power, Electric Power": "CHP_ELEC",
    "Combined Heat and Power, Commercial Power": "CHP_COM",
    "Combined Heat and Power, Industrial Power": "CHP_IND",
    "Commercial Power": "COM",
    "Industrial Power": "IND",
    "Total Electric Power Industry": "TOT",
}

# Energy-source plain text -> code, aligned with the codes of the API route.
SOURCE_MAP = {
    "All Sources": "ALL",
    "Coal": "COL",
    "Petroleum": "PET",
    "Natural Gas": "NG",
    "Other Gases": "OOG",
    "Nuclear": "NUC",
    "Hydroelectric": "HYC",
    "Other Renewables": "ORW",
    "Wind": "WND",
    "Solar Thermal and Photovoltaic": "SOL",
    "Wood and Wood Derived Fuels": "WOO",
    "Geothermal": "GEO",
    "Other Biomass": "OBM",
    "Pumped Storage": "HPS",
    "Other": "OT",
}

# Aggregate codes of this route (sums over other codes of the same scheme).
AGG_PRODUCER = {"TOT"}
AGG_SOURCE = {"ALL"}

# Column -> (measure code, unit)
MEASURES = [
    (6, "nameplate-capacity", "megawatts"),
    (7, "summer-capacity", "megawatts"),
    (4, "generators", "number of generators"),
    (5, "facilities", "number of facilities"),
]


def main(xlsx, out_dir):
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    ws = wb["Existing Capacity"]

    prod_seen, src_seen, state_seen = {}, {}, set()
    n = 0
    with gzip.open(os.path.join(out_dir, "capability.csv.gz"),
                   "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["period", "stateid", "producertypeid", "energysourceid",
                    "measure", "value", "units"])
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i < 2 or row[0] is None:
                continue
            year, state, prod_txt, src_txt = row[0], row[1], row[2], row[3]
            src_txt = (src_txt or "").strip()
            if not src_txt:
                continue
            prod = PRODUCER_MAP.get(prod_txt)
            src = SOURCE_MAP.get(src_txt)
            if prod is None or src is None:
                raise SystemExit(
                    f"Unknown category in row {i+1}: "
                    f"producer={prod_txt!r} source={src_txt!r}")
            prod_seen[prod] = prod_txt
            src_seen[src] = src_txt
            state_seen.add(state)
            for col, measure, unit in MEASURES:
                v = row[col]
                if v is None or v == "":
                    continue
                w.writerow([year, state, prod, src, measure, v, unit])
                n += 1

    # Store this route's code lists as facet-style JSONs so that the loader
    # can process them like the API /facet/ responses.
    fdir = os.path.join(out_dir, "facets")
    os.makedirs(fdir, exist_ok=True)
    for fname, seen, aggs in (
            ("cap_producertypeid.json", prod_seen, AGG_PRODUCER),
            ("cap_energysourceid.json", src_seen, AGG_SOURCE)):
        json.dump({"response": {"totalFacets": len(seen),
                                "facets": [{"id": k, "name": v}
                                           for k, v in sorted(seen.items())]}},
                  open(os.path.join(fdir, fname), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)

    print(f"capability rows: {n}")
    print(f"  producer types: {len(prod_seen)}  {sorted(prod_seen)}")
    print(f"  energy sources: {len(src_seen)}  {sorted(src_seen)}")
    print(f"  states/regions: {len(state_seen)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "existcapacity_annual.xlsx",
         sys.argv[2] if len(sys.argv) > 2 else ".")
