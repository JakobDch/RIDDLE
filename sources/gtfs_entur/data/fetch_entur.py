# -*- coding: utf-8 -*-
"""Downloads the nationwide Entur GTFS feed (Norway).

Source : https://storage.googleapis.com/marduk-production/outbound/gtfs/
         rb_norway-aggregated-gtfs.zip   (regenerated daily)
Licence: NLOD 2.0 (Norwegian Licence for Open Government Data), stated on
         developer.entur.org/stops-and-timetable-data.
         The same licence as the npd dataset in the benchmark.

Size: the feed of 2026-11-06 is 546 MB zipped, 3.36 GB uncompressed,
46.0 million rows. Of this, 2.40 GB (72 %) is shapes.txt (geometry vertices
only). By default the script writes a slim zip without shapes.txt
(entur_gtfs.zip) for a lighter build; --keep-shapes keeps the full zip for
the complete build.
"""
import os, ssl, sys, urllib.request, zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = ("https://storage.googleapis.com/marduk-production/outbound/gtfs/"
       "rb_norway-aggregated-gtfs.zip")
OUT = os.path.dirname(os.path.abspath(__file__))
FULL = os.path.join(OUT, "entur_gtfs_full.zip")
SLIM = os.path.join(OUT, "entur_gtfs.zip")
DROP = {"shapes.txt"}                       # pure geometry (2.40 GB uncompressed)

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def main():
    keep = "--keep-shapes" in sys.argv
    print("=" * 74)
    print("Entur Norway GTFS  (NLOD)")
    print("=" * 74)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    print("... downloading (613 MB, takes a while)")
    with urllib.request.urlopen(req, timeout=3600, context=CTX) as r:
        blob = r.read()
    if blob[:2] != b"PK":
        print(f"[FAIL] not a ZIP ({len(blob)} B) — endpoint changed?")
        return 1
    open(FULL, "wb").write(blob)
    print(f"[OK ] {os.path.basename(FULL)}  {len(blob)/1e6:.1f} MB")

    zin = zipfile.ZipFile(FULL)
    with zipfile.ZipFile(SLIM, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zo:
        for m in sorted(x for x in zin.namelist() if x.endswith(".txt")):
            base = os.path.basename(m)
            raw = zin.read(m)
            n = max(0, raw.decode("utf-8-sig", "replace").count("\n") - 1)
            if base in DROP and not keep:
                print(f"       {base[:-4]:18s} {n:>10,}  SKIPPED "
                      f"({len(raw)/1e6:.0f} MB pure geometry)")
                continue
            zo.writestr(base, raw)
            print(f"       {base[:-4]:18s} {n:>10,}")
    print(f"[OK ] {os.path.basename(SLIM)}  {os.path.getsize(SLIM)/1e6:.1f} MB")
    if not keep:
        os.remove(FULL)
        print(f"[OK ] full version deleted (keep it with --keep-shapes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
