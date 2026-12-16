# -*- coding: utf-8 -*-
"""Downloads the DWD CDC extract (hourly air temperature/relative humidity).

Extract: hourly/air_temperature, historical + recent, all stations,
period 2020-01-01 .. 2024-12-31.

The historical ZIPs carry their coverage period in the file name
(stundenwerte_TU_<id>_<from>_<to>_hist.zip); stations whose period does not
intersect the window are not downloaded. historical and recent overlap at the
seam; the duplicates are removed during loading via the primary key. Requests
are retried with backoff, because single 5xx answers occur among the many
small ZIPs.

Usage:  python3 fetch_dwd.py ~/dwd
"""
import os
import re
import sys
import time
import urllib.request
import urllib.error

BASE = ("https://opendata.dwd.de/climate_environment/CDC/"
        "observations_germany/climate/hourly/air_temperature")
STATION_FILE = "TU_Stundenwerte_Beschreibung_Stationen.txt"

YEAR_FROM, YEAR_TO = 2020, 2024
WINDOW_FROM, WINDOW_TO = YEAR_FROM * 10000 + 101, YEAR_TO * 10000 + 1231

UA = {"User-Agent": "riddle-benchmark/1.0 (research; https://github.com/JakobDch/RIDDLE)"}


def get(url, retries=5, timeout=120):
    """Fetches a URL with backoff. Returns bytes."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            last = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"fetch failed after {retries} tries: {url} ({last})")


def listing(url):
    """File names from the Apache autoindex."""
    html = get(url).decode("latin-1", "replace")
    return re.findall(r'href="([^"?][^"]*)"', html)


def main(dest):
    zips = os.path.join(dest, "zips")
    os.makedirs(zips, exist_ok=True)

    # 1) station list (fixed width, Latin-1) -- keep both variants.
    for sub in ("historical", "recent"):
        raw = get(f"{BASE}/{sub}/{STATION_FILE}")
        with open(os.path.join(dest, f"stations_{sub}.txt"), "wb") as fh:
            fh.write(raw)
        print(f"[ok] station list {sub}: {len(raw)} bytes")

    # 2) also keep the dataset description (contains e.g. the QN code list).
    for name in ("DESCRIPTION_obsgermany_climate_hourly_air_temperature_en.pdf",
                 "BESCHREIBUNG_obsgermany_climate_hourly_air_temperature_de.pdf"):
        try:
            with open(os.path.join(dest, name), "wb") as fh:
                fh.write(get(f"{BASE}/{name}"))
            print(f"[ok] {name}")
        except Exception as exc:                       # not critical
            print(f"[warn] {name}: {exc}")

    # 3) historical -- only ZIPs whose period intersects the window.
    hist = [n for n in listing(f"{BASE}/historical/") if n.endswith("_hist.zip")]
    pat = re.compile(r"stundenwerte_TU_(\d+)_(\d{8})_(\d{8})_hist\.zip")
    wanted = []
    for name in hist:
        m = pat.match(name)
        if not m:
            continue
        von, bis = int(m.group(2)), int(m.group(3))
        if bis >= WINDOW_FROM and von <= WINDOW_TO:    # intersection not empty
            wanted.append(("historical", name))
    print(f"[info] historical: {len(wanted)} of {len(hist)} ZIPs in window "
          f"{YEAR_FROM}-{YEAR_TO}")

    # 4) recent -- covers the last ~500 days; file names without period,
    #    so fetch all and filter by time later.
    rec = [n for n in listing(f"{BASE}/recent/") if n.endswith("_akt.zip")]
    wanted += [("recent", n) for n in rec]
    print(f"[info] recent: {len(rec)} ZIPs")

    # 5) download (idempotent: existing files are skipped).
    total = len(wanted)
    done = skipped = failed = 0
    for i, (sub, name) in enumerate(wanted, 1):
        out = os.path.join(zips, f"{sub}__{name}")
        if os.path.exists(out) and os.path.getsize(out) > 0:
            skipped += 1
            continue
        try:
            data = get(f"{BASE}/{sub}/{name}")
            tmp = out + ".part"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, out)                       # atomic -> no partial files
            done += 1
        except Exception as exc:
            failed += 1
            print(f"[fail] {sub}/{name}: {exc}")
        if i % 100 == 0 or i == total:
            print(f"  {i}/{total}  new={done} present={skipped} errors={failed}")

    print(f"[done] {done} downloaded, {skipped} already present, {failed} errors")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/dwd"))
