# -*- coding: utf-8 -*-
"""Cuts the assignee locations of the slice out of g_location_disambiguated.

Input: g_location_disambiguated.tsv.zip (PVGPATDIS release 2026-04-10, manual
download, data/DOWNLOAD.md section 5) and data/assignee.csv.gz.
Output: data/location.csv.gz (all 9 source columns, verbatim).

Rule (personal data):
  * keep a location_id only if it occurs on at least one organisation assignee
    row (organization set in the source; the same rule as is_individual in
    mapping/load_uspto.py).
  * locations that occur only on rows of natural-person assignees are not
    kept: the city / coordinates of an individual are personal data (like
    their names). A location shared by an organisation and an
    individual is kept, but the individual is never linked to it (mapping).

The ZIP is streamed (nothing unpacked) and pinned by SHA-256.

    python -I data/filter_locations.py <dir>/g_location_disambiguated.tsv.zip
"""
import csv
import gzip
import hashlib
import io
import os
import sys
import zipfile

SHA256 = "526023908343f28491ebe6ea9d0568dfae219418f9c128d8a0c4f49e0ce9d6d9"
COLS = ["location_id", "disambig_city", "disambig_state", "disambig_country",
        "latitude", "longitude", "county", "state_fips", "county_fips"]
OUT = os.path.dirname(os.path.abspath(__file__))


def main(zp):
    h = hashlib.sha256()
    with open(zp, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    if h.hexdigest() != SHA256:
        sys.exit(f"sha256 mismatch: {h.hexdigest()}")

    used_org, used_ind = set(), set()
    with gzip.open(os.path.join(OUT, "assignee.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            loc = (r["location_id"] or "").strip()
            if not loc or not (r["assignee_id"] or "").strip():
                continue
            if (r["organization"] or "").strip():
                used_org.add(loc)
            else:
                used_ind.add(loc)

    kept, n = [], 0
    with zipfile.ZipFile(zp) as z, z.open(z.infolist()[0]) as raw:
        rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""),
                        delimiter="\t", quotechar='"')
        if next(rd) != COLS:
            sys.exit("unexpected header")
        for r in rd:
            n += 1
            if r[0] in used_org:
                kept.append(r)
    kept.sort()
    with gzip.open(os.path.join(OUT, "location.csv.gz"), "wt",
                   encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(kept)
    print(f"source rows {n:,}; used by assignee rows {len(used_org | used_ind):,} "
          f"(organisation {len(used_org):,}, individual only "
          f"{len(used_ind - used_org):,}); kept {len(kept):,}; "
          f"unresolved organisation ids {len(used_org) - len(kept):,}")


if __name__ == "__main__":
    main(sys.argv[1])
