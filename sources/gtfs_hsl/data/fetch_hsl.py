# -*- coding: utf-8 -*-
"""Downloads the HSL Helsinki GTFS feed.

Source : https://dev.hsl.fi/gtfs/hsl.zip  (regenerated daily)
Licence: CC BY 4.0, as reported by Helsinki Region Infoshare
         (hri.fi CKAN: license_id = "CC-BY-4.0"). Attribution: "© HSL <year>".

The feed is ~78 MB zipped / ~13.3 million rows. It is stored unchanged and
loaded by mapping/load_hsl.py.
"""
import os, ssl, sys, urllib.request, zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "https://dev.hsl.fi/gtfs/hsl.zip"
OUT = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(OUT, "hsl_gtfs.zip")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def main():
    print("=" * 74)
    print("HSL Helsinki GTFS  (CC BY 4.0)")
    print("=" * 74)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=900, context=CTX) as r:
        blob = r.read()
    if blob[:2] != b"PK":
        print(f"[FAIL] not a ZIP ({len(blob)} B) — endpoint changed?")
        return 1
    open(DEST, "wb").write(blob)

    z = zipfile.ZipFile(DEST)
    print(f"[OK ] {DEST}  {len(blob)/1e6:.1f} MB")
    tot = 0
    for m in sorted(x for x in z.namelist() if x.endswith(".txt")):
        n = max(0, z.read(m).decode("utf-8-sig", "replace").count("\n") - 1)
        tot += n
        print(f"       {m[:-4]:18s} {n:>10,}")
    print(f"       {'TOTAL':18s} {tot:>10,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
