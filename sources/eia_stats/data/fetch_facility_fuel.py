# -*- coding: utf-8 -*-
"""Fetches the facility-fuel plant totals from the EIA API v2.

Used instead of the plant-level part of filter_elec_bulk.py, because the
bulk file ELEC.zip leaves plant-years out that the API publishes (e.g. plant 3
Barry has no 2018/2020/2023/2025 in the bulk series ELEC.PLANT.GEN.3-ALL-ALL.A,
neither in the file of 2026-07-24 nor in that of 2026-10-23, while
api.eia.gov/v2/electricity/facility-fuel returns all four years).

Request (one route, one cut, same scope as the bulk filter):
  route      electricity/facility-fuel/data/
  frequency  annual
  facets     fuel2002=ALL, primeMover=ALL    (plant totals)
  data       generation                      (net generation, megawatthours)
  sort       period asc, plantCode asc       (stable paging)
  paging     offset/length, 5,000 rows per page (API maximum for JSON)

Each page is cached as JSON in CACHE_DIR, so an interrupted run (rate limit,
network) resumes without re-fetching. With --reverse the pages are fetched from
the last one backwards, so that two machines with separate quotas can share
the work on one cache (merge the two cache directories before --build).

Build step (--build): reads all cached pages, keeps only plant codes from the
eia860 register list (one code per line, see DOWNLOAD.md), skips null values
and writes
  facility_fuel_annual.csv.gz: period,plantcode,fueltypeid,primemover,measure,value,units
with the same columns and codes as the bulk filter (fueltypeid=ALL,
primemover=ALL, measure=GEN, units=megawatthours).

Key: env EIA_API_KEY, else DEMO_KEY (about 10 requests per hour; the script
waits and retries on OVER_RATE_LIMIT).

Monthly series (--monthly): the same request with
frequency=monthly and start=2001-01, end=2025-12 (no 2026 months, so that the
monthly series ends with the last complete annual year). Build writes
  facility_fuel_monthly.csv.gz: period,plantcode,fueltypeid,primemover,measure,value,units
with period as YYYY-MM. Use a separate cache directory for the monthly pages.
`reconcile` compares the monthly build with the annual CSV (sum of the
months of each plant-year against the annual value).

Usage:
  python3 fetch_facility_fuel.py fetch CACHE_DIR [--reverse] [--monthly]
  python3 fetch_facility_fuel.py build CACHE_DIR eia860_plant_codes.txt OUT_DIR [--monthly]
  python3 fetch_facility_fuel.py reconcile facility_fuel_annual.csv.gz facility_fuel_monthly.csv.gz
"""
import csv
import glob
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.eia.gov/v2/electricity/facility-fuel/data/"
KEY = os.environ.get("EIA_API_KEY", "DEMO_KEY")
PAGE = 5000
MONTHLY = "--monthly" in sys.argv
MONTH_START, MONTH_END = "2001-01", "2025-12"


def url_for(offset, length=PAGE):
    params = [
        ("api_key", KEY),
        ("frequency", "monthly" if MONTHLY else "annual"),
        ("data[0]", "generation"),
        ("facets[fuel2002][]", "ALL"),
        ("facets[primeMover][]", "ALL"),
        ("sort[0][column]", "period"), ("sort[0][direction]", "asc"),
        ("sort[1][column]", "plantCode"), ("sort[1][direction]", "asc"),
        ("offset", str(offset)), ("length", str(length)),
    ]
    if MONTHLY:
        params[1:1] = [("start", MONTH_START), ("end", MONTH_END)]
    return BASE + "?" + urllib.parse.urlencode(params)


def get(offset, length=PAGE):
    while True:
        try:
            with urllib.request.urlopen(url_for(offset, length), timeout=180) as r:
                d = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print(f"offset {offset}: HTTP 429 (rate limit) - retry in 600 s",
                      flush=True)
                time.sleep(600)
                continue
            print(f"offset {offset}: HTTP {e.code} - retry in 120 s", flush=True)
            time.sleep(120)
            continue
        except Exception as e:  # network
            print(f"offset {offset}: {e} - retry in 120 s", flush=True)
            time.sleep(120)
            continue
        if "response" in d:
            return d
        print(f"offset {offset}: {d.get('error')} - retry in 600 s", flush=True)
        time.sleep(600)


def fetch(cache, reverse=False):
    os.makedirs(cache, exist_ok=True)
    total = int(get(0, 1)["response"]["total"])
    offsets = list(range(0, total, PAGE))
    if reverse:
        offsets.reverse()
    print(f"API total {total} rows, {len(offsets)} pages", flush=True)
    for off in offsets:
        p = os.path.join(cache, f"page_{off:07d}.json")
        if os.path.exists(p):
            continue
        d = get(off)
        n = len(d["response"]["data"])
        if d["response"]["total"] != str(total):
            print(f"  ! total changed to {d['response']['total']}", flush=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, p)
        print(f"offset {off}: {n} rows", flush=True)
        time.sleep(2 if MONTHLY else 5)


def build(cache, codes_txt, out_dir):
    plants = set(open(codes_txt).read().split())
    rows, total, seen = [], None, set()
    for p in sorted(glob.glob(os.path.join(cache, "page_*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        total = int(d["response"]["total"])
        for r in d["response"]["data"]:
            key = (r["period"], r["plantCode"])
            if key in seen:
                raise SystemExit(f"duplicate {key} in {p}")
            seen.add(key)
            if r["fuel2002"] != "ALL" or r["primeMover"] != "ALL":
                raise SystemExit(f"unexpected cut {r}")
            if r["generation"] is None or r["plantCode"] not in plants:
                continue
            if MONTHLY:
                if not (MONTH_START <= r["period"] <= MONTH_END):
                    raise SystemExit(f"period outside {MONTH_START}..{MONTH_END}: {r}")
                period = r["period"]
            else:
                period = int(r["period"])
            rows.append((period, int(r["plantCode"]), r["generation"],
                         r["generation-units"]))
    if len(seen) != total:
        raise SystemExit(f"cache incomplete: {len(seen)} of {total} API rows")
    if MONTHLY:
        rows.sort(key=lambda x: (x[1], x[0]))
    else:
        rows.sort(key=lambda x: (x[1], -x[0]))
    name = "facility_fuel_monthly.csv.gz" if MONTHLY else "facility_fuel_annual.csv.gz"
    with gzip.open(os.path.join(out_dir, name), "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["period", "plantcode", "fueltypeid", "primemover",
                    "measure", "value", "units"])
        for period, plant, value, units in rows:
            w.writerow([period, plant, "ALL", "ALL", "GEN", value, units])
    print(f"API rows {total}, after eia860 plant filter and null skip: {len(rows)}")


def reconcile(annual_csv, monthly_csv):
    """Sum of the monthly values per plant-year against the annual value."""
    from collections import defaultdict
    annual = {}
    with gzip.open(annual_csv, "rt", newline="") as f:
        for r in csv.DictReader(f):
            annual[(int(r["period"]), int(r["plantcode"]))] = float(r["value"])
    msum, mcnt = defaultdict(float), defaultdict(int)
    with gzip.open(monthly_csv, "rt", newline="") as f:
        for r in csv.DictReader(f):
            k = (int(r["period"][:4]), int(r["plantcode"]))
            msum[k] += float(r["value"])
            mcnt[k] += 1
    stats = defaultdict(int)
    worst = []
    for k, a in annual.items():
        if k not in msum:
            stats["annual only (no month)"] += 1
            continue
        d = abs(msum[k] - a)
        full = mcnt[k] == 12
        if d <= 1e-6:
            cls = "exact"
        elif d <= 0.01 * mcnt[k] + 1e-6:
            cls = "rounding (<= 0.01 MWh per month)"
        else:
            cls = "differing"
            worst.append((d, k, a, msum[k], mcnt[k]))
        stats[cls + ("" if full else f", months missing")] += 1
    for k in msum:
        if k not in annual:
            stats["monthly only (no annual value)"] += 1
    print(f"annual plant-years {len(annual)}, monthly plant-years {len(msum)}")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")
    worst.sort(reverse=True)
    print("largest differences (|diff|, (year, plant), annual, sum of months, months):")
    for w in worst[:15]:
        print("  ", w)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fetch":
        fetch(sys.argv[2], "--reverse" in sys.argv)
    elif cmd == "build":
        build(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "reconcile":
        reconcile(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(__doc__)
