# -*- coding: utf-8 -*-
"""Fetches real OCDS instance data (Paraguay DNCP, CC BY 4.0).

Source : https://data.open-contracting.org/ (publication/63)
Bulk   : fastly.data.open-contracting.org/downloads/paraguay_dncp_records/3985/2026.jsonl.gz
         JSON Lines, one OCDS record (compiled release) per line.
Licence: CC BY 4.0 (publication detail page; checked 2026-07-27).

What is fetched: the 2026 year file. The stream stops at MAX_LINES (20,000), but the
retrieval of 2026-07-29 ended on its own after 5,027 lines (releases 2026-01-02 to
2026-06-18), so data/paraguay_sample.jsonl.gz is the complete 2026 year file as of
that date, not a sample of its first records. The publisher covers 2011-2026
(246,686 tenders); the 2026 file is about 2 % of them. A re-fetch returns the year
file at its current state.

The file is written to data/paraguay_sample.jsonl.gz, the input of
mapping/load_ocds.py.
"""
import gzip, io, json, os, sys
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = ("https://fastly.data.open-contracting.org/downloads/"
       "paraguay_dncp_records/3985/2026.jsonl.gz")
OUT = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(OUT, "paraguay_sample.jsonl.gz")

# Safety cap on the number of lines; the 2026 file had 5,027 lines on 2026-07-29.
MAX_LINES = int(os.environ.get("OCDS_FETCH_LINES", "20000"))


def main():
    print("=" * 74)
    print("OCDS Paraguay DNCP  (CC BY 4.0)")
    print("=" * 74)
    s = requests.Session()
    s.headers["User-Agent"] = "riddle-benchmark/1.0"
    h = s.head(URL, allow_redirects=True, timeout=90)
    print(f"Source: {int(h.headers.get('Content-Length', 0))/1e6:.1f} MB gzip, "
          f"last modified {h.headers.get('last-modified', '?')}")

    n, buf = 0, io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9) as out:
        with s.get(URL, stream=True, timeout=1800) as r:
            r.raise_for_status()
            gz = gzip.GzipFile(fileobj=r.raw)
            for raw in gz:
                out.write(raw)
                n += 1
                if n >= MAX_LINES:
                    break
                if n % 5000 == 0:
                    print(f"   ... {n:,} records")
    open(DEST, "wb").write(buf.getvalue())
    print(f"[OK ] {n:,} records -> {os.path.basename(DEST)} "
          f"({os.path.getsize(DEST)/1e6:.1f} MB)")

    # Report the structure of the file
    import collections
    tags, has = collections.Counter(), collections.Counter()
    with gzip.open(DEST, "rt", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i >= 3000:
                break
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            cr = d.get("compiledRelease") or d   # the lines are compiled releases
            for t in cr.get("tag", []) or []:
                tags[t] += 1
            for k in ("tender", "awards", "contracts", "parties", "planning"):
                if cr.get(k):
                    has[k] += 1
    print(f"   tags (first 3,000): {dict(tags.most_common(6))}")
    print(f"   sections           : {dict(has.most_common())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
