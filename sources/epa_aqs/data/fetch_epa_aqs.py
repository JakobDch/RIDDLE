# -*- coding: utf-8 -*-
"""Downloads the EPA AQS source files and checks them against the expected hashes.

Usage (on the machine where loading happens):
    python3 fetch_epa_aqs.py --dest ~/epa_aqs

The source files (hourly values about 98 MB ZIP / 3 GB unpacked) are not in
the repository, only this script and DOWNLOAD.md.

An aborted download can leave a smaller but syntactically valid file, so the
script checks size and SHA256 after downloading against the values below and
aborts on any deviation. The loader (mapping/load_epa_aqs.py) additionally checks the
field count of the last CSV row and counts against PG.
"""
import argparse
import hashlib
import os
import sys
import urllib.request
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://aqs.epa.gov/aqsweb/airdata/"

# Retrieval date 2026-08-08. The EPA regenerates the files twice a year;
# if the hashes differ, the EPA has republished the files; the check then
# fails and the values here and in DOWNLOAD.md no longer apply.
FILES = {
    "aqs_sites.zip": dict(
        size=1018314,
        sha256="56b322f6a3d5368d055bce53d0988275c0b27fbcced3d57a6ce8f2e2b539e15a",
        member="aqs_sites.csv", member_size=6046667, rows=20994),
    "aqs_monitors.zip": dict(
        size=6919360,
        sha256="e8325216d4ec5df462a23c201e6ffa1176b2fce363c9f6b0e3f18ce6ad958525",
        member="aqs_monitors.csv", member_size=160669269, rows=370090),
    "hourly_44201_2023.zip": dict(
        size=68819777,
        sha256="5172eb4c705fbfc8004ae08d0db1016f168b91ab32f419788a4156b9108361c9",
        member="hourly_44201_2023.csv", member_size=2058261765, rows=9025194),
    "hourly_42602_2023.zip": dict(
        size=29359161,
        sha256="e78fa842157fca0b99bc7dcc505887c0d704014d81450c4c38f7db65f8881103",
        member="hourly_42602_2023.csv", member_size=918966044, rows=3590973),
}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=".", help="target directory")
    ap.add_argument("--no-extract", action="store_true")
    args = ap.parse_args()
    dest = os.path.expanduser(args.dest)
    os.makedirs(dest, exist_ok=True)

    problems = []
    for name, meta in FILES.items():
        path = os.path.join(dest, name)
        if not os.path.exists(path):
            print(f"downloading {name} ...")
            urllib.request.urlretrieve(BASE + name, path)
        size = os.path.getsize(path)
        digest = sha256_of(path)
        ok_size = (size == meta["size"])
        ok_hash = (digest == meta["sha256"])
        print(f"  {name}: {size} bytes "
              f"[{'OK' if ok_size else 'SIZE MISMATCH'}] "
              f"sha256 {'OK' if ok_hash else 'MISMATCH: ' + digest}")
        if not (ok_size and ok_hash):
            problems.append(name)
            continue

        if not args.no_extract:
            with zipfile.ZipFile(path) as z:
                z.extractall(dest)
            csv_path = os.path.join(dest, meta["member"])
            csv_size = os.path.getsize(csv_path)
            ok_member = (csv_size == meta["member_size"])
            print(f"    -> {meta['member']}: {csv_size} bytes "
                  f"[{'OK' if ok_member else 'MISMATCH'}], expected "
                  f"{meta['rows']} data rows")
            if not ok_member:
                problems.append(meta["member"])

    # The parameter code table + the EU bridge are built by build_parameter_codelist.py
    print("\nNote: aqs_parameters.csv and parameter_eionet_crosswalk.csv "
          "are built by data/build_parameter_codelist.py")

    if problems:
        raise SystemExit(f"ABORTED — mismatching files: {', '.join(problems)}")
    print("\nall files complete and hash-identical.")


if __name__ == "__main__":
    main()
