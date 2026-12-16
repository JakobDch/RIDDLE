# -*- coding: utf-8 -*-
"""Downloads the five Eurostat bulk TSVs (SDMX dissemination API, no key).

Published snapshot: 2026-08-07. Eurostat updates the bulk files continuously;
a fresh download returns different (more recent) values than the snapshot;
for reproducible benchmark figures use the published .tsv.gz files.
"""
import os
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
API = ("https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/"
       "{code}?format=TSV&compressed=true")

CUBES = ["nrg_inf_epc", "nrg_cb_pem", "demo_r_pjanaggr3",
         "nama_10r_2gdp", "hlth_rs_physreg"]

for code in CUBES:
    out = os.path.join(HERE, f"{code}.tsv.gz")
    urllib.request.urlretrieve(API.format(code=code), out)
    size = os.path.getsize(out)
    # check the gzip magic (HTTP 200 is no proof of payload data)
    with open(out, "rb") as f:
        assert f.read(2) == b"\x1f\x8b", f"{code}: not a gzip file"
    print(f"[OK] {code:18s} {size:>9,} Bytes")
