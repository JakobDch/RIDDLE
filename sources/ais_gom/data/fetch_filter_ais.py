#!/usr/bin/env python3
"""
fetch_filter_ais.py -- Download NOAA/BOEM MarineCadastre AIS day-ZIPs, filter to
the Gulf-of-Mexico bounding box + commercial vessel types, resample to 5 minutes,
and delete the raw download immediately (disk pressure).

Source : https://coast.noaa.gov/htdata/CMSP/AISDataHandler/{YYYY}/AIS_{YYYY}_{MM}_{DD}.zip
License: CC0 1.0 Universal (NOAA Office for Coastal Management)

Input schema (17 columns, InPort item 73064):
  MMSI, BaseDateTime, LAT, LON, SOG, COG, Heading, VesselName, IMO, CallSign,
  VesselType, Status, Length, Width, Draft, Cargo, TransceiverClass

Output: one gzipped CSV per day in --outdir (positions), plus a per-day static
vessel-attribute dump used later to build the vessel master table.
"""
import argparse
import csv
import gzip
import io
import os
import sys
import time
import urllib.request
import zipfile

BASE = "https://coast.noaa.gov/htdata/CMSP/AISDataHandler"

# Geographic cut: bsee platform hull (26.04-30.20 N, -97.11..-87.76 W) + buffer
LAT_MIN, LAT_MAX = 25.5, 30.5
LON_MIN, LON_MAX = -97.5, -87.5

# Privacy / relevance filter
# AIS VesselType follows the ITU-R M.1371 "Ship and cargo type" code. Only
# commercial traffic is kept (allow-list below); pleasure craft, sailing and unspecified
# small craft are dropped because their MMSI+VesselName can be personally
# identifying (a private owner's boat).  See README.md for the full rationale.
#   30      Fishing                     (commercial fishing -- kept)
#   31,32   Towing / Towing >200m       (offshore supply & tug traffic)
#   33      Dredging or underwater ops
#   34      Diving ops
#   35      Military ops
#   50      Pilot vessel
#   51      Search and rescue
#   52      Tug
#   53      Port tender
#   55      Law enforcement
#   60-69   Passenger
#   70-79   Cargo
#   80-89   Tanker
#   1001-1025  MarineCadastre "vessel group" recodes (legacy)
COMMERCIAL_SINGLE = {30, 31, 32, 33, 34, 35, 50, 51, 52, 53, 55}


def is_commercial(vt: int) -> bool:
    if vt in COMMERCIAL_SINGLE:
        return True
    if 60 <= vt <= 89:          # passenger, cargo, tanker
        return True
    if 1001 <= vt <= 1025:      # legacy MarineCadastre recodes
        return True
    return False


# Temporal resampling
RESAMPLE_SECONDS = 300  # 5 minutes


def bucket(ts: str) -> str:
    """BaseDateTime is 'YYYY-MM-DDTHH:MM:SS'.  Floor to a 5-minute bucket."""
    # positions 14:16 are the minutes
    mm = int(ts[14:16])
    return ts[:14] + "%02d" % (mm - mm % 5) + ":00"


def process_day(year: int, month: int, day: int, outdir: str, keep_raw: bool) -> dict:
    name = "AIS_%04d_%02d_%02d" % (year, month, day)
    url = "%s/%d/%s.zip" % (BASE, year, name)
    zpath = os.path.join(outdir, name + ".zip")
    opath = os.path.join(outdir, name + ".pos.csv.gz")
    vpath = os.path.join(outdir, name + ".vessel.csv.gz")

    if os.path.exists(opath) and os.path.exists(vpath):
        sys.stderr.write("[skip] %s already done\n" % name)
        return {"day": name, "skipped": True}

    t0 = time.time()
    sys.stderr.write("[get ] %s\n" % url)
    urllib.request.urlretrieve(url, zpath)
    dl = time.time() - t0
    size_mb = os.path.getsize(zpath) / 1e6

    n_in = n_geo = n_type = n_out = 0
    vessels = {}   # mmsi -> [name, imo, callsign, vtype, length, width, draft, cargo, tclass, nobs]
    seen = set()   # (mmsi, bucket) dedup for resampling

    with zipfile.ZipFile(zpath) as zf:
        member = [m for m in zf.namelist() if m.lower().endswith(".csv")][0]
        with zf.open(member) as raw, gzip.open(opath, "wt", newline="", compresslevel=6) as fo:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"))
            header = next(reader)
            idx = {c.strip().upper(): i for i, c in enumerate(header)}
            I_MMSI, I_TS = idx["MMSI"], idx["BASEDATETIME"]
            I_LAT, I_LON = idx["LAT"], idx["LON"]
            I_SOG, I_COG, I_HDG = idx["SOG"], idx["COG"], idx["HEADING"]
            I_NAME, I_IMO, I_CALL = idx["VESSELNAME"], idx["IMO"], idx["CALLSIGN"]
            I_VT, I_ST = idx["VESSELTYPE"], idx["STATUS"]
            I_LEN, I_WID, I_DRA = idx["LENGTH"], idx["WIDTH"], idx["DRAFT"]
            I_CARGO, I_TC = idx["CARGO"], idx["TRANSCEIVERCLASS"]

            w = csv.writer(fo)
            w.writerow(["mmsi", "base_date_time", "lat", "lon", "sog", "cog",
                        "heading", "status", "vessel_type"])

            for row in reader:
                n_in += 1
                try:
                    lat = float(row[I_LAT]); lon = float(row[I_LON])
                except (ValueError, IndexError):
                    continue
                if not (LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX):
                    continue
                n_geo += 1

                vt_raw = row[I_VT].strip()
                if not vt_raw:
                    continue
                try:
                    vt = int(float(vt_raw))
                except ValueError:
                    continue
                if not is_commercial(vt):
                    continue
                n_type += 1

                mmsi = row[I_MMSI].strip()
                # MMSI check: must be 9 digits and start 2-7 (a real ship station).
                if len(mmsi) != 9 or not mmsi.isdigit() or mmsi[0] not in "234567":
                    continue

                ts = row[I_TS].strip()
                if len(ts) < 19:
                    continue
                b = bucket(ts)
                key = (mmsi, b)
                if key in seen:
                    continue
                seen.add(key)
                n_out += 1

                w.writerow([mmsi, ts, "%.5f" % lat, "%.5f" % lon,
                            row[I_SOG].strip(), row[I_COG].strip(),
                            row[I_HDG].strip(), row[I_ST].strip(), vt])

                v = vessels.get(mmsi)
                if v is None:
                    vessels[mmsi] = [row[I_NAME].strip(), row[I_IMO].strip(),
                                     row[I_CALL].strip(), vt, row[I_LEN].strip(),
                                     row[I_WID].strip(), row[I_DRA].strip(),
                                     row[I_CARGO].strip(), row[I_TC].strip(), 1]
                else:
                    v[9] += 1
                    # fill in blanks from later, more complete static reports
                    for j, src in ((0, I_NAME), (1, I_IMO), (2, I_CALL),
                                   (4, I_LEN), (5, I_WID), (6, I_DRA), (7, I_CARGO)):
                        if not v[j]:
                            v[j] = row[src].strip()

    with gzip.open(vpath, "wt", newline="", compresslevel=6) as fv:
        w = csv.writer(fv)
        w.writerow(["mmsi", "vessel_name", "imo", "call_sign", "vessel_type",
                    "length", "width", "draft", "cargo", "transceiver_class", "n_obs"])
        for mmsi, v in sorted(vessels.items()):
            w.writerow([mmsi] + v)

    if not keep_raw:
        os.remove(zpath)

    st = {"day": name, "zip_mb": round(size_mb, 1), "rows_in": n_in,
          "after_bbox": n_geo, "after_type": n_type, "rows_out": n_out,
          "vessels": len(vessels), "dl_s": round(dl, 1),
          "total_s": round(time.time() - t0, 1),
          "out_mb": round(os.path.getsize(opath) / 1e6, 1)}
    sys.stderr.write("[done] %s\n" % st)
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2023)
    ap.add_argument("--month", type=int, default=1)
    ap.add_argument("--days", default="1-31", help="e.g. 1-31 or 1,2,3")
    ap.add_argument("--outdir", default=os.path.expanduser("~/ais"))
    ap.add_argument("--keep-raw", action="store_true")
    a = ap.parse_args()

    days = []
    for part in a.days.split(","):
        if "-" in part:
            lo, hi = part.split("-")
            days.extend(range(int(lo), int(hi) + 1))
        else:
            days.append(int(part))

    os.makedirs(a.outdir, exist_ok=True)
    stats = []
    for d in days:
        for attempt in (1, 2, 3):
            try:
                stats.append(process_day(a.year, a.month, d, a.outdir, a.keep_raw))
                break
            except Exception as e:            # noqa: BLE001
                sys.stderr.write("[warn] %04d-%02d-%02d attempt %d: %s\n"
                                 % (a.year, a.month, d, attempt, e))
                time.sleep(10 * attempt)
        else:
            sys.stderr.write("[FAIL] %04d-%02d-%02d gave up\n" % (a.year, a.month, d))

    tot = sum(s.get("rows_out", 0) for s in stats)
    sys.stderr.write("[ALL ] days=%d rows_out=%d\n" % (len(stats), tot))


if __name__ == "__main__":
    main()
