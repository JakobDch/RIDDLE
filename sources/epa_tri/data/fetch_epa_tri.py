# -*- coding: utf-8 -*-
"""Fetches the TRI Basic Data Files (2021-2023, US) and the CAMD-EIA crosswalk.

Properties of the EPA service at retrieval time (2026-08-07):

 1. The TRI download page has no static URLs; the button is wired to
    `void(0);` and the URL is assembled by JavaScript. Only the efservice
    route is addressable:
        https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{YEAR}_US/csv

 2. `data.epa.gov/efservice` answers HEAD with HTTP 500 but serves the same
    URL via GET. The script therefore checks the content (122 columns,
    expected header, complete last row) instead of the status. An aborted
    download is otherwise not detectable: the partial file is valid CSV up
    to the point of abort.

 3. For 2022 the `{YEAR}_US` route delivers only ~10-24 MB and then stalls.
    The per-state route of the same API delivers the same data:
        .../mv_tri_basic_download/{YEAR}_{STATE}/csv
    The script falls back to the 56 per-state requests and assembles the
    annual file with the csv module, since TRI fields contain commas inside
    quotes. The 2022 file of the snapshot is assembled this way (80,040 rows,
    0 PK duplicates).
"""
import csv
import io
import os
import sys
import zipfile

import requests

csv.field_size_limit(10_000_000)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
YEARS = ("2021", "2022", "2023")
TRI_URL = ("https://data.epa.gov/efservice/downloads/tri/"
           "mv_tri_basic_download/{year}_US/csv")
XWALK = ("https://raw.githubusercontent.com/USEPA/camd-eia-crosswalk/master/"
         "epa_eia_crosswalk.csv")
FRS = ("https://raw.githubusercontent.com/USEPA/camd-eia-crosswalk/master/"
       "data/FRS_ids.csv")
LICENSE_URL = ("https://raw.githubusercontent.com/USEPA/camd-eia-crosswalk/"
               "master/LICENSE")
N_COLS = 122
FIRST_HEADER = "1. YEAR"
LAST_HEADER = "122. 8.9 - PRODUCTION RATIO"
STATES = (
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN "
    "MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA "
    "WV WI WY PR VI GU AS MP").split()


def get(url, timeout=3600):
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.content


def check_tri_csv(raw, year):
    """Structure check instead of status check — see module header."""
    text = raw.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    if len(lines) < 100:
        raise SystemExit(f"{year}: only {len(lines)} rows — not a TRI CSV")
    header = lines[0].split(",")
    if len(header) != N_COLS:
        raise SystemExit(f"{year}: header has {len(header)} instead of {N_COLS} columns")
    if header[0].strip() != FIRST_HEADER or header[-1].strip() != LAST_HEADER:
        raise SystemExit(f"{year}: unexpected header "
                         f"({header[0]!r} ... {header[-1]!r})")
    # An aborted download leaves a truncated last row.
    if lines[-1].count(",") != N_COLS - 1:
        raise SystemExit(
            f"{year}: LAST ROW INCOMPLETE "
            f"({lines[-1].count(',') + 1} fields instead of {N_COLS}) — "
            f"download aborted, please retry")
    return len(lines) - 1


def build_from_states(year):
    """Fallback: 56 individual requests per state into one annual file.

    Assembled with the csv module, not by text concatenation — TRI fields
    contain commas inside quotes.
    """
    print(f"[!!] {year}: US total file unusable -> "
          f"falling back to {len(STATES)} individual states")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    header, seen, n = None, set(), 0
    for st in STATES:
        raw = get(TRI_URL.format(year=f"{year}_{st}").replace("_US/", "/"),
                  timeout=1200)
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        if not rows:
            print(f"     {st}: empty")
            continue
        if header is None:
            header = rows[0]
            if len(header) != N_COLS:
                raise SystemExit(f"{year}/{st}: {len(header)} instead of {N_COLS} columns")
            w.writerow(header)
        elif rows[0] != header:
            raise SystemExit(f"{year}/{st}: differing header")
        for row in rows[1:]:
            if len(row) != N_COLS:
                raise SystemExit(f"{year}/{st}: row with {len(row)} fields")
            key = (row[0], row[35], row[38])     # year, doc_ctrl_num, chem-id
            if key in seen:
                continue
            seen.add(key)
            w.writerow(row)
            n += 1
        print(f"     {st}: {len(rows)-1:>6,} rows")
    print(f"[OK] {year}: {n:,} rows assembled from {len(STATES)} states")
    return buf.getvalue().encode("utf-8"), n


def main():
    out = os.path.join(HERE, "tri_basic_2021_2023.zip")
    zf = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9)
    for year in YEARS:
        url = TRI_URL.format(year=year)
        print(f"[..] {year}: {url}")
        raw = get(url)
        try:
            n = check_tri_csv(raw, year)
        except SystemExit as e:
            print(f"     {e}")
            raw, n = build_from_states(year)
        zf.writestr(f"tri_{year}_us.csv", raw)
        print(f"[OK] {year}: {n:,} data rows, {len(raw)/1e6:.1f} MB raw")
    zf.close()
    print(f"[OK] {out} — {os.path.getsize(out)/1e6:.1f} MB")

    for url, name in ((XWALK, "camd_eia_crosswalk.csv"),
                      (FRS, "camd_frs_ids.csv"),
                      (LICENSE_URL, "CAMD_EIA_LICENSE.txt")):
        raw = get(url, timeout=300)
        with open(os.path.join(HERE, name), "wb") as f:
            f.write(raw)
        print(f"[OK] {name}: {len(raw)/1e3:.1f} kB")


if __name__ == "__main__":
    main()
