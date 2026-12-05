# -*- coding: utf-8 -*-
"""Fetches the state-electricity-profiles/capability route from the EIA API v2.

The capability data (EIA-860 aggregate: existing net summer capability by
state x producer type x energy source, annual 1990-2024) is not contained in
the bulk file ELEC.zip (no CAP series family present).
It is small (~57k rows), so a paginated API pull is used instead.

DEMO_KEY is sufficient (12 x 5000-row pages) but rate limited per hour; the
script sleeps and retries on OVER_RATE_LIMIT. Output is the long-format CSV
  capability.csv.gz: period,stateid,producertypeid,energysourceid,measure,value
with measure in {capability} (net summer capability, megawatts) as delivered
by the route's single data column.

Usage: python3 fetch_capability.py [API_KEY]   (default DEMO_KEY)
"""
import csv
import gzip
import json
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://api.eia.gov/v2/electricity/state-electricity-profiles/capability/data/"
KEY = sys.argv[1] if len(sys.argv) > 1 else "DEMO_KEY"
PAGE = 5000


def get(offset):
    params = {
        "api_key": KEY,
        "frequency": "annual",
        "data[0]": "capability",
        "sort[0][column]": "period", "sort[0][direction]": "asc",
        "sort[1][column]": "stateid", "sort[1][direction]": "asc",
        "sort[2][column]": "producertypeid", "sort[2][direction]": "asc",
        "sort[3][column]": "energysourceid", "sort[3][direction]": "asc",
        "offset": str(offset), "length": str(PAGE),
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    while True:
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                d = json.loads(r.read())
        except Exception as e:
            print(f"offset {offset}: {e} — retry in 300 s", flush=True)
            time.sleep(300)
            continue
        if "response" in d:
            return d["response"]
        print(f"offset {offset}: {d.get('error')} — retry in 900 s", flush=True)
        time.sleep(900)


def main():
    out = gzip.open("capability.csv.gz", "wt", newline="")
    w = csv.writer(out)
    w.writerow(["period", "stateid", "producertypeid", "energysourceid",
                "measure", "value"])
    offset, total, n = 0, None, 0
    while total is None or offset < total:
        resp = get(offset)
        total = int(resp["total"])
        for row in resp["data"]:
            if row["capability"] is None:
                continue
            w.writerow([row["period"], row["stateid"], row["producertypeid"],
                        row["energysourceid"], "capability", row["capability"]])
            n += 1
        print(f"offset {offset}/{total} ok", flush=True)
        offset += PAGE
        time.sleep(10)
    out.close()
    print(f"capability rows written: {n} (API total incl. nulls: {total})")


if __name__ == "__main__":
    main()
