# -*- coding: utf-8 -*-
"""Fetches the destatis GENESIS tables of EVAS 43312 as flat CSV (ffcsv).

Access path (retrieval of 2026-08-08; it differs from the API documentation
found online, details in DOWNLOAD.md): POST to ``genesis.destatis.de`` (the
``www-genesis`` host redirects there, GET returns the HTML web interface),
token in the HTTP header field ``username``, body
``application/x-www-form-urlencoded``. ``helloworld/logincheck`` does not
evaluate tokens and is no access test; the test is a data retrieval.

The token is read from the environment variable ``DESTATIS_TOKEN`` and is not
stored in a file.

Response format ``ffcsv`` ("flat file csv"): long format, one row per
observation, with code and German label per dimension, delivered as a ZIP.

Usage:
    set DESTATIS_TOKEN=...        (Windows)  /  export DESTATIS_TOKEN=...
    python data/fetch_destatis.py
"""
import hashlib
import io
import os
import sys
import urllib.parse
import urllib.request
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")

API = "https://genesis.destatis.de/genesisWS/rest/2020/data/tablefile"

# EVAS 43312 = monthly survey of electricity feed-in and feed-out at
# grid operators. The catalogue (catalogue/tables, selection=43312*) lists
# exactly these two tables. EVAS 43531 ("Energieverwendung im Verarbeitenden
# Gewerbe") is unrelated to electricity feed-in, although it is sometimes
# cited for it.
TABLES = {
    "43312-0001": "Stromeinspeisende Anlagen, Nettonennleistung, "
                  "Stromeinspeisung: Deutschland, Monate, Energietraeger",
    "43312-0002": "Ein- und Ausfuhr von Elektrizitaet: Deutschland, "
                  "Monate, Laender",
}


def fetch(name, token):
    body = urllib.parse.urlencode({
        "name": name,
        "area": "all",
        "format": "ffcsv",
        "compress": "false",
        "language": "de",
        "startyear": "1900",   # everything the table offers
    }).encode("ascii")
    req = urllib.request.Request(
        API, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 # the token goes in the header, not in the body
                 "username": token,
                 "User-Agent": "riddle-benchmark/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        blob = r.read()

    if not blob.startswith(b"PK"):
        raise SystemExit(f"[ERROR] {name}: not a ZIP response, but:\n"
                         f"{blob[:400].decode('utf-8', 'replace')}")

    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        member = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        csv_bytes = z.read(member)

    out = os.path.join(DATA, f"{name}.csv")
    with open(out, "wb") as f:
        f.write(csv_bytes)
    sha = hashlib.sha256(csv_bytes).hexdigest()
    n = csv_bytes.count(b"\n")
    print(f"[OK] {name}  {len(csv_bytes):>9,} B  {n:>6,} rows  "
          f"sha256={sha[:16]}...\n     (API-Member {member})")
    return sha


def main():
    token = os.environ.get("DESTATIS_TOKEN")
    if not token:
        raise SystemExit(
            "DESTATIS_TOKEN is not set. Create a free token at\n"
            "https://genesis.destatis.de/ -> Anmelden -> 'Webservice (API)'\n"
            "and set it as an environment variable (see DOWNLOAD.md).")
    os.makedirs(DATA, exist_ok=True)
    for name, title in TABLES.items():
        print(f"--- {name}: {title}")
        fetch(name, token)


if __name__ == "__main__":
    main()
