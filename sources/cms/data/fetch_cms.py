# -*- coding: utf-8 -*-
"""Downloads the CMS datasets via the official data.json catalogue.

Source : https://data.cms.gov/data.json  (DCAT catalogue)
Licence: all datasets carry `https://www.usa.gov/government-works`
         = US federal agency, public domain (as of 2026-07-29).

The download paths contain date and UUID
(`.../2026-07/b35ffb60-.../Hospital_All_Owners_...`) and change with every
release; only the series title is stable, so files are located through the
catalogue. Every release is a separate entry "<series title> : <date>" with
`inSeries` and one CSV distribution (as of 2026-11-04).

Releases loaded:
* PECOS files (enrollments, owners, changes of ownership and their owners):
  one release, fixed via the extract date in the file name (`PECOS_RELEASE`).
  2026.07.17 = monthly release July 2026 (enrollments, owners) or quarterly
  release Q2 2026 (changes of ownership), fetched on 2026-07-29. The four
  files must come from the same extract, otherwise the keys of the
  change-of-ownership owners do not match the changes.
* "Medicare Inpatient Hospitals - by Provider": all data years (2013-2024),
  one file `cms_inpatient_<year>.csv.gz` per year. The year comes from
  `temporal.startDate` of the catalogue entry and is checked against `DYxx`
  in the file name.

Not loaded: HOSPITAL_CHOW_NPIS and the additional NPI file of the
enrollments (identifier lists only).
"""
import csv, gzip, io, json, os, re, ssl, sys, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CATALOG = "https://data.cms.gov/data.json"
OUT = os.path.dirname(os.path.abspath(__file__))
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

PECOS_RELEASE = "2026.07.17"

# series title -> (local name, release filter or None = all data years)
WANTED = {
    "Hospital All Owners": ("owners", PECOS_RELEASE),
    "Hospital Enrollments": ("enrollments", PECOS_RELEASE),
    "Hospital Change of Ownership": ("chow", PECOS_RELEASE),
    "Hospital Change of Ownership - Owner Information": ("chow_owners", PECOS_RELEASE),
    "Medicare Inpatient Hospitals - by Provider": ("inpatient", None),
}


def get(url, timeout=900):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.read()


def csv_urls(d):
    return [x["downloadURL"] for x in d.get("distribution", [])
            if x.get("downloadURL") and x.get("format", "CSV").upper() == "CSV"
            and x["downloadURL"].lower().endswith(".csv")]


def save(name, blob):
    head = blob[:200].decode("utf-8-sig", "replace")
    if "<html" in head.lower():
        raise RuntimeError(f"{name}: HTML instead of CSV")
    dest = os.path.join(OUT, f"cms_{name}.csv.gz")
    with gzip.open(dest, "wb", compresslevel=9) as f:
        f.write(blob)
    rdr = csv.reader(io.StringIO(blob.decode("utf-8-sig", "replace")))
    cols = len(next(rdr))
    rows = sum(1 for _ in rdr)
    print(f"[OK ] {name:18s} {os.path.getsize(dest)/1e6:6.1f} MB gz  "
          f"{rows:>8,} rows / {cols:>3} columns")
    return rows


def main():
    print("=" * 74)
    print("CMS Open Data  (US Dept. of Health & Human Services, Public Domain)")
    print("=" * 74)
    cat = json.loads(get(CATALOG, timeout=300))
    ds = cat.get("dataset", [])
    lic = {x.get("license") for d in ds for x in d.get("distribution", [])} - {None}
    print(f"Catalogue: {len(ds)} entries, licences of the distributions: {sorted(lic)}")

    jobs = {}           # local name -> URL
    for d in ds:
        series = d.get("title", "").split(" : ")[0]
        if series not in WANTED:
            continue
        name, release = WANTED[series]
        for url in csv_urls(d):
            if release is not None:
                if release in os.path.basename(url):
                    jobs[name] = url
                continue
            year = (d.get("temporal") or [{}])[0].get("startDate", "")[:4]
            m = re.search(r"_dy(\d\d)_", url.lower())
            if not year or not m or year[2:] != m.group(1):
                raise RuntimeError(f"data year unclear: {d.get('title')} {url}")
            jobs[f"{name}_{year}"] = url

    missing = [n for n, r in WANTED.values() if r and n not in jobs]
    if missing:
        raise RuntimeError(f"release {PECOS_RELEASE} not in the catalogue: {missing}")

    total = 0
    for name in sorted(jobs):
        total += save(name, get(jobs[name]))
    print("-" * 74)
    print(f"{total:,} rows in total in {len(jobs)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
