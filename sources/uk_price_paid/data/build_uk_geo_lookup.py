# -*- coding: utf-8 -*-
"""Postcode district -> LAD -> ITL3 -> NUTS3 lookup for uk_price_paid.

Reads the Price Paid CSVs given as arguments and writes uk_geo_lookup.csv.

The full NSPL (2.73 million postcodes) carries Royal Mail / OS third-party
rights. For the regional join the outward code (e.g. "PL6") suffices: 2,313
rows for the 2023+2024 data, so no postcode unit and no address resolution
goes into the repository, only the coarse district -> region lookup.

Postcode districts do not respect administrative boundaries; a district can
spread over several LADs. For each district the LAD with the most postcodes is
chosen (best fit, the same logic ONS uses for NSPL assignments), and the share
is recorded as a quality measure.
"""
import argparse
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

BASE = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
NSPL = (f"{BASE}/National_Statistics_Postcode_Lookup_(May_2026)_for_the_United_Kingdom"
        "/FeatureServer/0/query")
ITL = f"{BASE}/ITL125_ITL225_ITL325_LAU125_LAD24_UK_LU/FeatureServer/0/query"

NSPL_EDITION = "May 2026"
NUTS_REF = "nuts2021.csv"
OUT = "uk_geo_lookup.csv"
ITL_EDITION = "ITL Jan 2025 / LAD Dec 2024"


def q(url, params, retries=5):
    data = urllib.parse.urlencode(params).encode()
    last = None
    for a in range(retries):
        try:
            with urllib.request.urlopen(url, data=data, timeout=300) as r:
                d = json.loads(r.read().decode())
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:
            last = e
            time.sleep(2 * (a + 1))
    raise RuntimeError(f"query failed after {retries}: {last}")


def fetch_itl():
    print("[1/3] ITL lookup (LAD -> ITL3/ITL2/ITL1) ...", flush=True)
    d = q(ITL, {"where": "1=1", "returnGeometry": "false", "resultRecordCount": 2000,
                "outFields": "LAD24CD,LAD24NM,ITL325CD,ITL325NM,ITL225CD,ITL225NM,"
                             "ITL125CD,ITL125NM", "f": "json"})
    m = {}
    for f in d["features"]:
        a = f["attributes"]
        m[a["LAD24CD"]] = a
    print(f"      {len(m)} LADs", flush=True)
    return m


def fetch_district_lads(districts):
    """The LAD distribution per district.

    The service returns at most 1,000 rows per request and then sets
    exceededTransferLimit. Without paging only the first district of each
    batch would be returned. The function therefore pages with resultOffset
    until a page is not full.
    """
    print(f"[2/3] NSPL: {len(districts)} Districts -> LAD (paged) ...", flush=True)
    out = defaultdict(lambda: defaultdict(int))
    PAGE = 1000
    B = 25                      # districts per request (keeps the where length in bounds)
    for i in range(0, len(districts), B):
        batch = districts[i:i + B]
        # pcds is "PL6 6JX" -> LIKE 'PL6 %' hits exactly the district.
        ors = " OR ".join(f"pcds LIKE '{d} %'" for d in batch)
        offset = 0
        while True:
            d = q(NSPL, {
                "where": f"doterm=0 AND ({ors})",
                "groupByFieldsForStatistics": "pcds,itl25cd",
                "outStatistics": json.dumps([{"statisticType": "count",
                                              "onStatisticField": "itl25cd",
                                              "outStatisticFieldName": "n"}]),
                "resultRecordCount": PAGE, "resultOffset": offset,
                "orderByFields": "pcds", "returnGeometry": "false", "f": "json",
            })
            feats = d.get("features", [])
            for f in feats:
                a = f["attributes"]
                pc, lad = a.get("pcds"), a.get("itl25cd")
                if not pc or not lad:
                    continue
                out[pc.split()[0]][lad] += 1
            if len(feats) < PAGE:
                break
            offset += PAGE
        print(f"      {min(i+B,len(districts)):5d}/{len(districts)}"
              f"  (resolved so far: {len(out)})", flush=True)
    return out


def validate_nuts(rows):
    """Checks the derived NUTS3 codes against the GISCO NUTS 2021 list.

    The ITL->NUTS mirror is a prefix rule; a wrong prefix length would go
    unnoticed without this cross-check.
    """
    try:
        ref = {r["NUTS_ID"] for r in csv.DictReader(
            open(NUTS_REF, encoding="utf-8"))}
    except FileNotFoundError:
        print(f"      [warn] {NUTS_REF} missing — NUTS cross-check skipped")
        return
    report = {}
    for lvl in ("nuts3_code", "nuts1_code"):
        codes = {r[lvl] for r in rows if r[lvl]}
        ok = {c for c in codes if c in ref}
        bad = sorted(codes - ok)
        report[lvl] = (len(ok), bad)
        pct = 100.0 * len(ok) / len(codes) if codes else 0.0
        print(f"      {lvl}: {len(ok)}/{len(codes)} in NUTS-2021 ({pct:.1f} %)")
        if bad:
            print(f"        NOT in NUTS-2021 ({len(bad)}): {bad[:12]}")

    # The ITL geography was redrawn after Brexit. At ITL3/NUTS3 only
    # about two thirds of the codes mirror onto an existing NUTS 2021
    # concept (e.g. TLC31 -> UKC31 exists as an IRI but carries no
    # label); at ITL1/NUTS1 it is 100 %. The reliable shared geographic link
    # between FR and UK is therefore NUTS1; nuts3_code is kept as "best effort",
    # and its validity is counted here.
    return report


def districts_from_pp(paths):
    """Extracts the distinct outward codes from the Price Paid files.

    Only the districts that actually occur are resolved (2,313 for
    2023+2024) instead of all ~2,900 in the UK — this keeps the number of
    NSPL queries small and the output file restricted to what is needed.
    """
    seen = set()
    for p in paths:
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.reader(f):
                if len(row) < 4:
                    continue
                pc = row[3].strip()
                if pc:
                    seen.add(pc.split()[0])
    return sorted(seen)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pp_files", nargs="*",
                    help="Price Paid CSVs from which the districts are extracted")
    ap.add_argument("--districts", default=None,
                    help="alternatively: file with one outward code per line")
    ap.add_argument("--nuts", default="nuts2021.csv",
                    help="GISCO NUTS_AT_2021.csv for the cross-check")
    ap.add_argument("--out", default="uk_geo_lookup.csv")
    a = ap.parse_args()

    global NUTS_REF, OUT
    NUTS_REF, OUT = a.nuts, a.out

    if a.districts:
        districts = [l.strip() for l in open(a.districts) if l.strip()]
    elif a.pp_files:
        districts = districts_from_pp(a.pp_files)
    else:
        ap.error("specify either pp_files or --districts")
    print(f"Districts to resolve: {len(districts)}", flush=True)

    itl = fetch_itl()
    dist = fetch_district_lads(districts)

    print("[3/3] writing uk_geo_lookup.csv ...", flush=True)
    rows, unresolved = [], []
    for d in districts:
        lads = dist.get(d)
        if not lads:
            unresolved.append(d)
            continue
        total = sum(lads.values())
        lad, n = max(lads.items(), key=lambda kv: kv[1])
        a = itl.get(lad)
        if not a:
            unresolved.append(d)
            continue
        rows.append({
            "postcode_district": d, "lad_code": lad, "lad_name": a["LAD24NM"],
            "itl3_code": a["ITL325CD"], "itl3_name": a["ITL325NM"],
            "itl2_code": a["ITL225CD"], "itl2_name": a["ITL225NM"],
            "itl1_code": a["ITL125CD"], "itl1_name": a["ITL125NM"],
            # NUTS mirror: ITL codes are NUTS codes with "TL" instead of "UK"
            # as prefix, so exactly the 2-character prefix is replaced
            # (TLH27 -> UKH27); the result is checked against the GISCO
            # NUTS 2021 list (see validate_nuts()).
            "nuts3_code": "UK" + a["ITL325CD"][2:] if a["ITL325CD"].startswith("TL") else "",
            "nuts1_code": "UK" + a["ITL125CD"][2:] if a["ITL125CD"].startswith("TL") else "",
            "lad_share": round(n / total, 4), "n_postcodes": total,
        })
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    amb = [r for r in rows if r["lad_share"] < 1.0]
    print(f"      {len(rows)} districts resolved, {len(unresolved)} open")
    print(f"      of which LAD-ambiguous (share<1): {len(amb)}")
    if unresolved:
        print("      unresolved:", unresolved[:20])
    validate_nuts(rows)


if __name__ == "__main__":
    main()
