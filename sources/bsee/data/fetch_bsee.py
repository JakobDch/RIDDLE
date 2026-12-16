# -*- coding: utf-8 -*-
"""Downloads the BSEE raw data (Outer Continental Shelf, USA).

Source: https://www.data.bsee.gov/Main/RawData.aspx  (47 files listed on the
page as of 2026-11-04; data downloaded 2026-07-28; delimited ASCII)
US federal agency -> public domain, no registration, no API key.

Unknown file names do not return 404 but HTTP 200 with an HTML error page,
so the script checks for the ZIP magic ("PK") instead of the status code. The
URLs below are taken from RawData.aspx.
"""
import os, ssl, sys, urllib.request, zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://www.data.bsee.gov"
OUT = os.path.dirname(os.path.abspath(__file__))
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

# Selection from the 47 files offered (as of 2026-11-04): everything that
# mirrors the entity spectrum of npd/nsta (wellbore, production,
# licence/lease, operator, platform, pipeline) plus what both lack
# (decommissioning costs, incidents). Seismic data and scans are left out.
# 13 of the 15 ZIPs are loaded; pipeline_loc (geometry vertices only) and
# ocs_production (OCS-wide totals) are not -- reasons per ZIP/member in
# README.md and MODELING.md.
FILES = {
    "borehole":        "/Well/Files/BoreholeRawData.zip",
    "api_well":        "/Well/Files/APIRawData.zip",
    "apd":             "/Well/Files/APDRawData.zip",
    "production":      "/Production/Files/ProductionRawData.zip",
    "prod_by_platform": "/Production/Files/ProdByPlatformRawData.zip",
    "ocs_production":  "/Production/Files/OCSProdRawData.zip",
    "lease_area_block": "/Leasing/Files/LABRawData.zip",
    "lease_owner":     "/Leasing/Files/LeaseOwnerRawData.zip",
    "assignments":     "/Leasing/Files/AssignmentsRawData.zip",
    "decom_cost_est":  "/Leasing/Files/DecomCostEstRawData.zip",
    "company":         "/Company/Files/CompanyRawData.zip",
    "platform":        "/Platform/Files/PlatStrucRawData.zip",
    "pipeline_loc":    "/Pipeline/Files/PipeLocRawData.zip",
    "pipeline_permit": "/Pipeline/Files/PipePermRawData.zip",
    "incident_inv":    "/Other/Files/IncInvRawData.zip",
}


def fetch(key, path):
    url = BASE + path
    dest = os.path.join(OUT, key + ".zip")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=900, context=CTX) as r:
        blob = r.read()

    if blob[:2] != b"PK":                       # HTML error page instead of ZIP
        print(f"[FAIL] {key:18s} not a ZIP ({len(blob)} B, {blob[:40]!r})")
        return None

    open(dest, "wb").write(blob)
    z = zipfile.ZipFile(dest)
    members = [(n, z.getinfo(n).file_size) for n in z.namelist()
               if not n.endswith("/")]
    rows = 0
    for n, _ in members:
        rows += max(0, z.read(n).decode("latin1").count("\n") - 1)
    print(f"[OK ] {key:18s} {len(blob)/1e6:7.1f} MB zip  {rows:>9d} rows"
          f"  {len(members)} file(s)")
    return rows


if __name__ == "__main__":
    print("=" * 78)
    print("BSEE Raw Data -> local ZIPs (Public Domain, US Dept. of the Interior)")
    print("=" * 78)
    got = {}
    for k, p in FILES.items():
        try:
            n = fetch(k, p)
            if n is not None:
                got[k] = n
        except Exception as e:                  # noqa: BLE001
            print(f"[FAIL] {k:18s} {type(e).__name__}: {e}")
    print("-" * 78)
    print(f"{len(got)}/{len(FILES)} files, {sum(got.values())} rows in total")
