# -*- coding: utf-8 -*-
"""Cuts the CPC slice H01M + B60L out of the three PatentsView bulk ZIPs.

Reads the raw ZIPs from the directory USPTO_SRC (default $HOME/uspto/*.tsv.zip, together
1.1 GB zipped / ~4 GB unpacked) by streaming and writes filtered, gzipped
CSVs.

Procedure:
  1. Stream g_cpc_current, keep all rows with cpc_subclass IN (H01M, B60L)
     -> patent ID set P.
  2. Restrict g_patent to P.
  3. Restrict g_assignee_disambiguated to P.
  4. Take all CPC assignments for the patents in P (not only the two
     target subclasses); otherwise "which other technology fields does this
     battery patent touch?" would be unanswerable, and the CPC hierarchy
     would have only two branches.

The CPC hierarchy (section -> class -> subclass -> group) is derived from
the observed codes: g_cpc_current carries all four levels as separate
columns, so the tree edges are contained in the data. The source does not
supply titles (g_cpc_title would be a further file); the titles come from
the official CPC Title List 2026.08, see filter_cpc_titles.py.

Output to data/: patent.csv.gz, assignee.csv.gz, patent_cpc.csv.gz,
cpc_concept.csv.gz, snapshot_info.txt (SHA-256 of the source ZIPs).
"""
import csv
import gzip
import hashlib
import io
import os
import sys
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 ** 9)

SRC = os.environ.get("USPTO_SRC", os.environ.get("HOME", "~") + "/uspto")
OUT = os.path.dirname(os.path.abspath(__file__))

# The slice: batteries/fuel cells + electric vehicle propulsion.
SLICE = {"H01M", "B60L"}


def zrows(name):
    """Streams a PatentsView TSV from the ZIP as dict rows."""
    zp = os.path.join(SRC, name + ".tsv.zip")
    with zipfile.ZipFile(zp) as z:
        inner = z.infolist()[0].filename
        with z.open(inner) as raw:
            txt = io.TextIOWrapper(raw, encoding="utf-8", errors="replace",
                                   newline="")
            # PatentsView quotes with " and separates with tab; fields can
            # contain embedded tabs/line breaks -> csv instead of split.
            yield from csv.DictReader(txt, delimiter="\t", quotechar='"')


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def writer(name, cols):
    f = gzip.open(os.path.join(OUT, name + ".csv.gz"), "wt", encoding="utf-8",
                  newline="")
    w = csv.writer(f)
    w.writerow(cols)
    return f, w


def main():
    # Stream CPC: first determine the patent set, then fetch all CPC rows of
    # these patents in a second pass. Two passes cost time but save the memory
    # for 60 million rows.
    print("[1/4] g_cpc_current -> patent set (slice %s)" % ", ".join(sorted(SLICE)))
    keep = set()
    seen = 0
    for r in zrows("g_cpc_current"):
        seen += 1
        if r["cpc_subclass"] in SLICE:
            keep.add(r["patent_id"])
        if seen % 10_000_000 == 0:
            print(f"      ... {seen:,} rows, {len(keep):,} patents")
    print(f"      {seen:,} CPC rows in total -> {len(keep):,} patents in the slice")

    # All CPC assignments of these patents
    print("[2/4] g_cpc_current -> assignments + hierarchy")
    f_pc, w_pc = writer("patent_cpc", ["patent_id", "cpc_sequence",
                                       "cpc_section", "cpc_class",
                                       "cpc_subclass", "cpc_group",
                                       "cpc_type"])
    # Tree edges from the data: code -> (level, parent code)
    concepts = {}
    n_pc = 0
    for r in zrows("g_cpc_current"):
        if r["patent_id"] not in keep:
            continue
        w_pc.writerow([r["patent_id"], r["cpc_sequence"], r["cpc_section"],
                       r["cpc_class"], r["cpc_subclass"], r["cpc_group"],
                       r["cpc_type"]])
        n_pc += 1
        sec, cls, sub, grp = (r["cpc_section"], r["cpc_class"],
                              r["cpc_subclass"], r["cpc_group"])
        if sec:
            concepts[sec] = ("section", None)
        if cls:
            concepts[cls] = ("class", sec or None)
        if sub:
            concepts[sub] = ("subclass", cls or None)
        if grp:
            concepts[grp] = ("group", sub or None)
    f_pc.close()
    print(f"      {n_pc:,} CPC assignments, {len(concepts):,} distinct concepts")

    f_c, w_c = writer("cpc_concept", ["cpc_code", "cpc_level", "broader_code"])
    for code in sorted(concepts):
        lvl, br = concepts[code]
        w_c.writerow([code, lvl, br or ""])
    f_c.close()

    # Patents
    print("[3/4] g_patent")
    f_p, w_p = writer("patent", ["patent_id", "patent_type", "patent_date",
                                 "patent_title", "wipo_kind", "num_claims",
                                 "withdrawn"])
    n_p = 0
    for r in zrows("g_patent"):
        if r["patent_id"] not in keep:
            continue
        w_p.writerow([r["patent_id"], r["patent_type"], r["patent_date"],
                      r["patent_title"], r["wipo_kind"], r["num_claims"],
                      r["withdrawn"]])
        n_p += 1
    f_p.close()
    print(f"      {n_p:,} patents")

    # Assignees
    print("[4/4] g_assignee_disambiguated")
    f_a, w_a = writer("assignee", ["patent_id", "assignee_sequence",
                                   "assignee_id", "name_first", "name_last",
                                   "organization", "assignee_type",
                                   "location_id"])
    n_a = 0
    for r in zrows("g_assignee_disambiguated"):
        if r["patent_id"] not in keep:
            continue
        w_a.writerow([r["patent_id"], r["assignee_sequence"], r["assignee_id"],
                      r.get("disambig_assignee_individual_name_first", ""),
                      r.get("disambig_assignee_individual_name_last", ""),
                      r.get("disambig_assignee_organization", ""),
                      r.get("assignee_type", ""), r.get("location_id", "")])
        n_a += 1
    f_a.close()
    print(f"      {n_a:,} assignee rows")

    # Snapshot record
    with io.open(os.path.join(OUT, "snapshot_info.txt"), "w",
                 encoding="utf-8") as f:
        f.write("USPTO PatentsView Granted Patent Disambiguated Data (PVGPATDIS)\n")
        f.write("Obtained from https://data.uspto.gov/bulkdata (manually, see DOWNLOAD.md)\n")
        f.write("Slice: CPC subclasses %s\n\n" % ", ".join(sorted(SLICE)))
        for name in ("g_patent", "g_cpc_current", "g_assignee_disambiguated"):
            p = os.path.join(SRC, name + ".tsv.zip")
            f.write("%-32s %13d bytes  sha256=%s\n"
                    % (name + ".tsv.zip", os.path.getsize(p), sha256(p)))
        f.write("\nFiltered:\n")
        f.write("  patent.csv.gz        %8d\n" % n_p)
        f.write("  assignee.csv.gz      %8d\n" % n_a)
        f.write("  patent_cpc.csv.gz    %8d\n" % n_pc)
        f.write("  cpc_concept.csv.gz   %8d\n" % len(concepts))

    print("-" * 52)
    print(f"TOTAL {n_p + n_a + n_pc + len(concepts):,} rows in 4 tables")


if __name__ == "__main__":
    main()
