# -*- coding: utf-8 -*-
"""Cut the official CPC title list down to the CPC concepts of the slice.

Source: CPC Title List, version 2026.08 (in force since 2026-08-01), bulk
download of the Cooperative Patent Classification website (managed by the
EPO on behalf of EPO and USPTO):

    https://www.cooperativepatentclassification.org/sites/default/files/cpc/bulk/CPCTitleList202608.zip
    (page: https://www.cooperativepatentclassification.org/cpcSchemeAndDefinitions/bulk)

The ZIP holds one tab-separated file per CPC section
(cpc-section-<S>_20260801.txt) with three columns per line:

    symbol <TAB> depth <TAB> title

`depth` is empty for sections, classes and subclasses and is the dot level
(0 = main group, 1 = one-dot subgroup, ...) for groups. A subgroup title is
written, as in the printed scheme, as a continuation of the title of its
next-higher group; it is taken over verbatim (including CPC's curly braces
for CPC-specific text and the parenthesised references); nothing is
concatenated or shortened.

Only symbols that occur in data/cpc_concept.csv.gz are kept. Concepts whose
symbol is not in the title list (codes from g_cpc_current that are not
in the 2026.08 scheme) get no row; the mapping falls back to the code as
label for them.

Usage (the ZIP is untrusted input; pass its path, do not run from its folder):

    python -I filter_cpc_titles.py <path/to/CPCTitleList202608.zip>

Output: data/cpc_title.csv.gz (cpc_code, cpc_title, title_depth,
cpc_version) and a line with the ZIP's SHA-256 in data/snapshot_info.txt.
"""
import csv
import gzip
import hashlib
import io
import os
import re
import sys
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OUT = os.path.dirname(os.path.abspath(__file__))
VERSION = "2026.08"
EXPECTED_SHA256 = "cd3a64318110395804de7df411e8036211fc3379d93b1a7deb77975777541f92"
MEMBER = re.compile(r"^cpc-section-[A-HY]_\d{8}\.txt$")


def main(zip_path):
    blob = open(zip_path, "rb").read()
    sha = hashlib.sha256(blob).hexdigest()
    if sha != EXPECTED_SHA256:
        sys.exit(f"SHA-256 mismatch: {sha} (expected {EXPECTED_SHA256})")

    with gzip.open(os.path.join(OUT, "cpc_concept.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        wanted = {r["cpc_code"]: r["cpc_level"] for r in csv.DictReader(f)}

    titles = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for info in z.infolist():
            if not MEMBER.match(info.filename):
                continue
            with z.open(info) as raw:
                for line in io.TextIOWrapper(raw, encoding="utf-8", newline=""):
                    line = line.rstrip("\r\n")
                    if not line:
                        continue
                    parts = line.split("\t")
                    if len(parts) != 3:
                        sys.exit(f"unexpected line in {info.filename}: {line!r}")
                    code, depth, title = parts
                    if code in wanted:
                        titles[code] = (title.strip(), depth.strip())

    out = os.path.join(OUT, "cpc_title.csv.gz")
    with gzip.open(out, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cpc_code", "cpc_title", "title_depth", "cpc_version"])
        for code in sorted(titles):
            title, depth = titles[code]
            w.writerow([code, title, depth, VERSION])

    by_level = {}
    for code, level in wanted.items():
        hit = code in titles
        by_level.setdefault(level, [0, 0])[0 if hit else 1] += 1
    print(f"CPC Title List {VERSION}: {len(titles):,} of {len(wanted):,} "
          f"slice concepts have a title")
    for level, (hit, miss) in sorted(by_level.items()):
        print(f"  {level:9s} titled {hit:>6,}  untitled {miss:>4,}")

    info_path = os.path.join(OUT, "snapshot_info.txt")
    stamp = (f"\nCPC titles: CPCTitleList202608.zip ({len(blob)} bytes, "
             f"sha256={sha}), CPC version {VERSION}, retrieved 2026-11-04\n"
             f"  cpc_title.csv.gz      {len(titles)}\n")
    text = io.open(info_path, encoding="utf-8").read()
    if "CPCTitleList202608.zip" not in text:
        with io.open(info_path, "a", encoding="utf-8") as f:
            f.write(stamp)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
