#!/usr/bin/env python3
"""Fetches the EEA Air Quality raw data (Parquet + station metadata).

Downloads 1.9 GB:

    mkdir -p ~/eea_aq && cd ~/eea_aq
    python3 fetch_eea_airquality.py

Produces:
    ~/eea_aq/PanEuropean_metadata.csv   26.9 MB, 69,342 rows (EU-wide)
    ~/eea_aq/parquet/*.parquet          1,843 files, 1.9 GB (DE, E1a)
    ~/eea_aq/eionet/aq_*.rdf            6 SKOS code lists

The Parquet files contain the entire history (2013-2024): the download API
has no year filter and delivers one file per sampling point covering all
years. The time filter therefore sits in the loader
(mapping/load_eea_airquality.py). Measured: 109,737,032 rows downloaded, of
which 18,519,274 fall in the 2022-2023 extract.
"""
import os
import sys
import csv
import io

import requests

API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net"
META_URL = "https://discomap.eea.europa.eu/map/fme/metadata/PanEuropean_metadata.csv"

# Extract
COUNTRY = "DE"
# Eionet pollutant URIs: 8 = NO2, 5 = PM10, 7 = O3
POLLUTANTS = [
    "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/8",
    "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/5",
    "http://dd.eionet.europa.eu/vocabulary/aq/pollutant/7",
]
DATASET = 2          # 1 = Unverified/UTD (E2a), 2 = Verified (E1a), 3 = Airbase

EIONET_VOCABS = ["pollutant", "observationvalidity", "observationverification",
                 "aggregationprocess", "measurementequipment", "timezone"]

BASE = os.path.expanduser("~/eea_aq")
PARQUET_DIR = os.path.join(BASE, "parquet")
EIONET_DIR = os.path.join(BASE, "eionet")


def fetch_metadata():
    dst = os.path.join(BASE, "PanEuropean_metadata.csv")
    if os.path.exists(dst) and os.path.getsize(dst) > 1_000_000:
        print(f"metadata: already present ({os.path.getsize(dst)} B)")
        return
    print("metadata: downloading ...")
    r = requests.get(META_URL, timeout=600)
    r.raise_for_status()
    with open(dst, "wb") as fh:
        fh.write(r.content)
    print(f"metadata: {os.path.getsize(dst)} B")


def fetch_eionet():
    os.makedirs(EIONET_DIR, exist_ok=True)
    for v in EIONET_VOCABS:
        dst = os.path.join(EIONET_DIR, f"aq_{v}.rdf")
        if os.path.exists(dst) and os.path.getsize(dst) > 1000:
            continue
        r = requests.get(f"https://dd.eionet.europa.eu/vocabulary/aq/{v}/rdf",
                         timeout=300)
        r.raise_for_status()
        with open(dst, "wb") as fh:
            fh.write(r.content)
        print(f"eionet {v}: {os.path.getsize(dst)} B")


def summary():
    """How many files / how large? (According to the docs the API unit of
    'size' is MB; read it as an upper bound.)"""
    r = requests.post(f"{API}/DownloadSummary", json={
        "countries": [COUNTRY], "cities": [], "pollutants": POLLUTANTS,
        "dataset": DATASET, "source": "API"}, timeout=300)
    r.raise_for_status()
    return r.json()


def fetch_urls():
    """List of Parquet URLs (CSV with a single column ParquetFileUrl)."""
    r = requests.post(f"{API}/ParquetFile/urls", json={
        "countries": [COUNTRY], "cities": [], "pollutants": POLLUTANTS,
        "dataset": DATASET, "source": "API"}, timeout=600)
    r.raise_for_status()
    text = r.content.decode("utf-8-sig")
    urls = [row[0].strip() for row in csv.reader(io.StringIO(text))
            if row and row[0].strip().endswith(".parquet")]
    return urls


def fetch_parquet(urls):
    os.makedirs(PARQUET_DIR, exist_ok=True)
    done = skipped = 0
    for i, u in enumerate(urls, 1):
        dst = os.path.join(PARQUET_DIR, os.path.basename(u))
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            skipped += 1
            continue
        try:
            with requests.get(u, stream=True, timeout=600) as r:
                r.raise_for_status()
                with open(dst, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
            done += 1
        except Exception as e:                       # a single file may fail
            print(f"  !! {os.path.basename(u)}: {e}")
        if i % 100 == 0:
            print(f"  .. {i}/{len(urls)} (new={done} cached={skipped})",
                  flush=True)
    print(f"parquet: {done} downloaded, {skipped} already present")


def main():
    os.makedirs(BASE, exist_ok=True)
    fetch_metadata()
    fetch_eionet()

    s = summary()
    print(f"API summary: numberFiles={s.get('numberFiles')} "
          f"size={s.get('size')} (MB per API doc — upper bound)")

    urls = fetch_urls()
    print(f"urls: {len(urls)}")
    with open(os.path.join(BASE, "urls_de.csv"), "w", encoding="utf-8") as fh:
        fh.write("ParquetFileUrl\n")
        fh.write("\n".join(urls))

    fetch_parquet(urls)

    n = len([f for f in os.listdir(PARQUET_DIR) if f.endswith(".parquet")])
    total = sum(os.path.getsize(os.path.join(PARQUET_DIR, f))
                for f in os.listdir(PARQUET_DIR))
    print(f"DONE: {n} files, {total/2**30:.2f} GiB in {PARQUET_DIR}")


if __name__ == "__main__":
    main()
