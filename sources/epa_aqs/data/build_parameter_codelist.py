# -*- coding: utf-8 -*-
"""Builds the SKOS code list of the AQS parameters + the EU<->US bridge.

The EPA offers no dereferenceable RDF/SKOS vocabulary for the AQS parameter
codes (checked 2026-08-08: aqs.epa.gov only has CSV/HTML code tables, no /rdf
or content-negotiation endpoints; the AQS REST API returns JSON without
IRIs). The code list is therefore generated from the official parameter
table:

    https://aqs.epa.gov/aqsweb/documents/codetables/parameters.csv

Columns: "Parameter Code","Parameter","Parameter Abbreviation",
         "Parameter Alternate Name","CAS Number","Standard Units",
         "Still Valid","Round or Truncate"

Bridge EU <-> US: the Eionet code list `aq/pollutant` (used by
`eea_airquality`) carries no CAS numbers (checked 2026-08-08 on the CSV
output: there is no CAS column), so a CAS join as for epa_tri <-> uslci is not
possible here. Both sides carry a short chemical notation:
  * EPA: column "Parameter Abbreviation"  (e.g. O3, NO2, SO2, PM10)
  * Eionet: skos:notation                 (e.g. O3, NO2, SO2, PM10)

The match goes via the notation and is expressed as `skos:closeMatch`, not
exactMatch: the concepts mean the same substance but are not defined
identically. The EPA distinguishes e.g. measurement conditions (PM2.5 "Local
Conditions" 88101 vs. "STP" 81104), the Eionet list has only one PM2.5
concept. `skos:closeMatch` is also not transitive and is not turned into
identity by OWL reasoners, so the two code lists are not merged.

Output:
  aqs_parameters.csv            copy of the source (provenance)
  parameter_eionet_crosswalk.csv  parameter_code, abbreviation, eionet_uri,
                                  eionet_label, eionet_notation
Both are loaded into PG by the loader; the R2RML mappings build
sosa:ObservableProperty instances and skos:closeMatch triples from them.
"""
import csv
import io
import os
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))

EPA_PARAMS_URL = "https://aqs.epa.gov/aqsweb/documents/codetables/parameters.csv"
# CSV export of the Eionet code list used by the `eea_airquality`/`eea_industrial` family
EIONET_POLLUTANT_CSV = "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/csv"


def fetch(url, dest):
    """Downloads url to dest if dest is missing. Returns the text."""
    if not os.path.exists(dest):
        print(f"  download {url}")
        with urllib.request.urlopen(url, timeout=300) as r:
            data = r.read()
        with open(dest, "wb") as fh:
            fh.write(data)
    return io.open(dest, encoding="utf-8-sig", newline="")


def main():
    params_path = os.path.join(HERE, "aqs_parameters.csv")
    eionet_path = os.path.join(HERE, "eionet_aq_pollutant.csv")

    with fetch(EPA_PARAMS_URL, params_path) as fh:
        params = list(csv.DictReader(fh))
    with fetch(EIONET_POLLUTANT_CSV, eionet_path) as fh:
        eionet = list(csv.DictReader(fh))

    # Eionet: notation -> (uri, label). Status "valid" only; first hit wins
    # (the list contains deprecated duplicates with the same notation).
    by_notation = {}
    for row in eionet:
        note = (row.get("Notation") or "").strip()
        if not note or row.get("Status") != "valid":
            continue
        by_notation.setdefault(note, (row["URI"], row["Label"]))

    out = []
    for p in params:
        abbr = (p.get("Parameter Abbreviation") or "").strip()
        if not abbr:
            continue
        hit = by_notation.get(abbr)
        if not hit:
            continue
        out.append({
            "parameter_code": p["Parameter Code"].strip(),
            "abbreviation": abbr,
            "epa_parameter_name": p["Parameter"].strip(),
            "eionet_uri": hit[0],
            "eionet_label": hit[1],
            "eionet_notation": abbr,
        })

    dest = os.path.join(HERE, "parameter_eionet_crosswalk.csv")
    with io.open(dest, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[
            "parameter_code", "abbreviation", "epa_parameter_name",
            "eionet_uri", "eionet_label", "eionet_notation"])
        w.writeheader()
        w.writerows(out)

    print(f"EPA parameters total        : {len(params)}")
    print(f"of which with abbreviation  : {sum(1 for p in params if (p.get('Parameter Abbreviation') or '').strip())}")
    print(f"Eionet concepts (valid)     : {len(by_notation)}")
    print(f"closeMatch bridges EU<->US  : {len(out)}  -> {dest}")


if __name__ == "__main__":
    main()
