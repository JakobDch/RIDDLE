# -*- coding: utf-8 -*-
"""Downloads the EIA-860 annual dataset (US power plant register).

Source : U.S. Energy Information Administration, Form EIA-860
         "Annual Electric Generator Report"
Licence: work of a US federal agency -> public domain, no conditions.

The obvious path
   https://www.eia.gov/electricity/data/eia860/xls/eia8602023.zip
answers with HTTP 200 and text/html (an error page, not a 404). Only the
archive path delivers the ZIP:
   https://www.eia.gov/electricity/data/eia860/archive/xls/eia8602023.zip
The script therefore checks the ZIP magic bytes, not the status code.
"""
import os, ssl, sys, urllib.request, zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

YEAR = os.environ.get("EIA860_YEAR", "2023")
URL = (f"https://www.eia.gov/electricity/data/eia860/archive/xls/"
       f"eia860{YEAR}.zip")
OUT = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(OUT, f"eia860_{YEAR}.zip")

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def main():
    print("=" * 74)
    print(f"EIA-860 {YEAR}  (US EIA, Public Domain)")
    print("=" * 74)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=900, context=CTX) as r:
        blob = r.read()

    if blob[:2] != b"PK":                     # HTML error page instead of ZIP
        print(f"[FAIL] not a ZIP ({len(blob)} B, {blob[:60]!r})")
        print("       Check whether the archive path is still valid.")
        return 1

    open(DEST, "wb").write(blob)
    z = zipfile.ZipFile(DEST)
    print(f"[OK ] {os.path.basename(DEST)}  {len(blob)/1e6:.1f} MB")
    for n in sorted(z.namelist()):
        if n.lower().endswith((".xlsx", ".xls")):
            print(f"       {n:44s} {z.getinfo(n).file_size/1e6:6.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
