# -*- coding: utf-8 -*-
"""Fetches the DVF annual files from the primary source (data.gouv.fr / Etalab).

    python3 fetch_dvf.py --years 2023 2024 --out ~/dvf
    python3 fetch_dvf.py --dep 01 --years 2024 --out .   # one département only

Additionally writes checksums.txt (SHA-256 + row count) so that a later
download can be checked against the documented snapshot; DVF is a
rolling 5-year window, and the files can change.
"""
import argparse
import gzip
import hashlib
import os
import sys
import urllib.request

BASE = "https://files.data.gouv.fr/geo-dvf/latest/csv"


def download(url, dest):
    print(f"  {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "riddle-benchmark/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
        total = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            total += len(chunk)
            print(f"\r    {total/1e6:8.1f} MB", end="", flush=True)
    print()
    return total


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_rows(path):
    """Data rows without header."""
    n = 0
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for _ in f:
            n += 1
    return max(0, n - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", default=["2023", "2024"])
    ap.add_argument("--dep", default=None,
                    help="Département code (e.g. 01). If omitted: full.csv.gz")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    lines = []
    for y in a.years:
        if a.dep:
            url = f"{BASE}/{y}/departements/{a.dep}.csv.gz"
            dest = os.path.join(a.out, f"dep{a.dep}_{y}.csv.gz")
        else:
            url = f"{BASE}/{y}/full.csv.gz"
            dest = os.path.join(a.out, f"full_{y}.csv.gz")
        print(f"[{y}]")
        size = download(url, dest)
        d = digest(dest)
        n = count_rows(dest)
        print(f"    {size:,} B  {n:,} rows  sha256={d[:16]}...")
        lines.append(f"{os.path.basename(dest)}\t{size}\t{n}\t{d}")

    cs = os.path.join(a.out, "checksums.txt")
    with open(cs, "w", encoding="utf-8") as f:
        f.write("# file\tbytes\tdata_rows\tsha256\n")
        f.write("\n".join(lines) + "\n")
    print(f"\n-> {cs}")


if __name__ == "__main__":
    main()
