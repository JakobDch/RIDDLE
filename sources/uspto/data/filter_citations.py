# -*- coding: utf-8 -*-
"""Cuts the citations of the slice out of g_us_patent_citation.

Input: g_us_patent_citation.tsv.zip (PVGPATDIS release 2026-04-10, 2.25 GB
zipped / 10.9 GB unpacked, manual download, data/DOWNLOAD.md section 4) and
data/patent.csv.gz (the slice).
Output: data/patent_citation.csv.gz (not part of the repository).

Rule:
  * keep a row if its citing patent_id is in the slice (136,168 patents);
    the cited patent may lie outside the slice (citation target only).
  * all columns verbatim except record_name, which is dropped: per the data
    dictionary it is the name of the first-named inventor/patentee of the
    cited patent, i.e. the surname of a natural person (personal data, like
    the inventors, which are not loaded).
  * dates are kept verbatim here; load_uspto.py sets implausible ones
    (year < 1790 or after the data cut 2025-12-31; 12 rows) to NULL.

The ZIP is streamed (nothing unpacked to disk) and pinned by SHA-256.
Runtime about 8 minutes (152.6 million source rows).

    python -I data/filter_citations.py <dir>/g_us_patent_citation.tsv.zip
"""
import csv
import gzip
import hashlib
import io
import os
import sys
import zipfile

csv.field_size_limit(10 ** 9)
SHA256 = "2f47e929065ba42f6e28fd089e776c6bd8847162ef5e79afd2ae39af3222a2f5"
SRC_COLS = ["patent_id", "citation_sequence", "citation_patent_id",
            "citation_date", "record_name", "wipo_kind", "citation_category"]
OUT_COLS = ["patent_id", "citation_sequence", "citation_patent_id",
            "citation_date", "wipo_kind", "citation_category"]
OUT = os.path.dirname(os.path.abspath(__file__))


def main(zp):
    h = hashlib.sha256()
    with open(zp, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    if h.hexdigest() != SHA256:
        sys.exit(f"sha256 mismatch: {h.hexdigest()}")

    with gzip.open(os.path.join(OUT, "patent.csv.gz"), "rt", encoding="utf-8",
                   newline="") as f:
        slice_ids = {r["patent_id"] for r in csv.DictReader(f)}

    n = kept = max_id = 0
    citing, targets = set(), set()
    with zipfile.ZipFile(zp) as z, z.open(z.infolist()[0]) as raw, \
            gzip.open(os.path.join(OUT, "patent_citation.csv.gz"), "wt",
                      encoding="utf-8", newline="") as fo:
        rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""),
                        delimiter="\t", quotechar='"')
        if next(rd) != SRC_COLS:
            sys.exit("unexpected header")
        w = csv.writer(fo)
        w.writerow(OUT_COLS)
        for r in rd:
            n += 1
            pid = r[0]
            if pid.isdigit() and int(pid) > max_id:
                max_id = int(pid)
            if pid in slice_ids:
                kept += 1
                citing.add(pid)
                targets.add(r[2])
                w.writerow([pid, r[1], r[2], r[3], r[5], r[6]])
    print(f"source rows {n:,} (max numeric citing patent_id {max_id:,}); "
          f"kept {kept:,} rows, {len(citing):,} citing patents, "
          f"{len(targets):,} distinct cited patents "
          f"({len(targets & slice_ids):,} inside the slice)")


if __name__ == "__main__":
    main(sys.argv[1])
