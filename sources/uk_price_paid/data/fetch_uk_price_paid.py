# -*- coding: utf-8 -*-
"""Fetches the Price Paid annual files from HM Land Registry.

    python3 fetch_uk_price_paid.py --years 2023 2024 --out ~/ukpp

Licence: the downloaded original file contains the address columns
(PAON, SAON, Street, Locality, Town/City, District, County). These columns
carry Royal Mail / OS third-party rights and must not be redistributed (see
ATTRIBUTION.md). The loader (mapping/load_uk_price_paid.py) therefore does
not load them into the database, and the postcode is truncated to the
outward code. The raw file must not be added to the repository.

With --strip this script directly writes a cleaned variant that contains
only the redistributable columns.
"""
import argparse
import csv
import hashlib
import os
import urllib.request

BASE = ("http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1"
        ".amazonaws.com")

# Column order of the headerless source file (About page)
SRC = ["transaction_id", "price", "date_of_transfer", "postcode",
       "property_type", "old_new", "duration", "paon", "saon", "street",
       "locality", "town_city", "district", "county", "ppd_category_type",
       "record_status"]
# Not redistributable (Royal Mail / Ordnance Survey PAF)
ADDRESS_COLS = ["paon", "saon", "street", "locality", "town_city",
                "district", "county"]
KEEP = ["transaction_id", "price", "date_of_transfer", "postcode_district",
        "property_type", "old_new", "duration", "ppd_category_type",
        "record_status"]


def download(url, dest):
    print(f"  {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "riddle-benchmark/1.0"})
    with urllib.request.urlopen(req, timeout=900) as r, open(dest, "wb") as f:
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


def strip_address(src, dst):
    """Writes a redistributable variant: address columns removed,
    postcode truncated to the outward code."""
    n = 0
    with open(src, newline="", encoding="utf-8", errors="replace") as fi, \
         open(dst, "w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(KEEP)
        for row in csv.reader(fi):
            if len(row) < len(SRC):
                continue
            pc = row[3].strip()
            w.writerow([row[0].strip().strip("{}"), row[1].strip(),
                        row[2].strip()[:10], pc.split()[0] if pc else "",
                        row[4].strip(), row[5].strip(), row[6].strip(),
                        row[14].strip(), row[15].strip()])
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="+", default=["2023", "2024"])
    ap.add_argument("--out", default=".")
    ap.add_argument("--strip", action="store_true",
                    help="additionally write an address-free variant")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    lines = []
    for y in a.years:
        dest = os.path.join(a.out, f"pp-{y}.csv")
        print(f"[{y}]")
        size = download(f"{BASE}/pp-{y}.csv", dest)
        d = digest(dest)
        with open(dest, encoding="utf-8", errors="replace") as f:
            n = sum(1 for _ in f)
        print(f"    {size:,} B  {n:,} rows  sha256={d[:16]}...")
        lines.append(f"pp-{y}.csv\t{size}\t{n}\t{d}")
        if a.strip:
            out = os.path.join(a.out, f"pp-{y}-noaddress.csv")
            m = strip_address(dest, out)
            print(f"    -> address-free: {out} ({m:,} rows, "
                  f"{len(ADDRESS_COLS)} columns removed)")

    cs = os.path.join(a.out, "checksums.txt")
    with open(cs, "w", encoding="utf-8") as f:
        f.write("# file\tbytes\trows\tsha256\n")
        f.write("\n".join(lines) + "\n")
    print(f"\n-> {cs}")
    print("\nNote: pp-*.csv contains address data (Royal Mail / OS); do not "
          "put it into the repository and do not redistribute it.")


if __name__ == "__main__":
    main()
