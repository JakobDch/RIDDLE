# -*- coding: utf-8 -*-
"""Load the EU vocabularies into the Fuseki dataset of `eu_vocabularies`.

The endpoint is a native SKOS store (Apache Jena Fuseki, TDB2 dataset `/euvoc`,
container `euvoc-fuseki`, port 18180). There is no
mapping: the store content is exactly the union of the four files below, all in
the default graph (no named graphs).

    file (data/)                          vocabulary / distribution          triples
    cpv-skos-core.rdf                     CPV 2008 main vocabulary,          264,759
                                          SKOS core, 20260520-0
    countries-skos.rdf                    Country authority table,            40,018
                                          SKOS core, 20260617-0
    nuts-skos-ap-eu-20260701-0.rdf        NUTS, SKOS-AP-EU, 20260701-0       929,293
                                          (all NUTS versions 1999-2024)
    eurovoc-skos-core-20260708-0.zip      EuroVoc, SKOS core (concepts),     524,093
                                          20260708-0

Download URLs, versions and SHA-256 checksums: ../data/DOWNLOAD.md. The script
verifies the checksums before loading.

Every file is parsed locally with rdflib and posted to the Graph Store Protocol
endpoint in chunks of N-Triples (default 25,000 triples per request). Chunking
keeps the Fuseki heap small. Blank-node labels
in N-Triples are scoped to one request, so a file with blank nodes (the country
table: 1,224 `at:MappedCode` descriptions) is posted in a single request; the
other three files have none.

Usage (Fuseki reachable on 127.0.0.1:18180):

    python load_fuseki.py                      # load all four files
    python load_fuseki.py --only nuts eurovoc  # load selected files
    python load_fuseki.py --clear              # empty the default graph first

Writing (`/euvoc/data`, `/euvoc/update`) needs the Fuseki admin account (HTTP
basic auth, shiro.ini of the container): set FUSEKI_ADMIN_PASSWORD (on the
container: `docker exec euvoc-fuseki printenv ADMIN_PASSWORD`). Loading a file
twice adds no duplicates (RDF set semantics), so re-runs are safe.

Result of loading all four files: 1,758,163 triples = 264,759 + 40,018 + 929,293 + 524,093 (no overlap),
20,753 skos:Concept (9,454 CPV, 346 countries, 3,417 NUTS, 7,536 EuroVoc),
158 skos:ConceptScheme, default graph only.
"""
import argparse
import hashlib
import io
import os
import sys
import time
import urllib.parse
import urllib.request
import zipfile

from rdflib import BNode, Graph

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

# key -> (file name, format, sha256, expected triples)
FILES = {
    "cpv": ("cpv-skos-core.rdf", "xml",
            "d0ad0d33441ed60e61805b83e18f9d3e497ed498b1fc8f012f9a91809238b6f9",
            264759),
    "countries": ("countries-skos.rdf", "xml",
                  "d9eb83c4fb2a63ba0443e9e358035d829d0a809a91ef778508c4018d4ba01723",
                  40018),
    "nuts": ("nuts-skos-ap-eu-20260701-0.rdf", "xml",
             "f1cab7f9e35851616e916bf127e273b1a801a7f310380e2b7fc080284931d635",
             929293),
    "eurovoc": ("eurovoc-skos-core-20260708-0.zip", "zip",
                "26288b340e5f885dc37527691960455497084276144d6814e82642d47dd82057",
                524093),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse(key):
    name, fmt, digest, expected = FILES[key]
    path = os.path.join(DATA, name)
    got = sha256(path)
    if got != digest:
        sys.exit(f"{name}: checksum {got} != {digest} (see data/DOWNLOAD.md)")
    g = Graph()
    if fmt == "zip":
        with zipfile.ZipFile(path) as z:
            members = [m for m in z.namelist() if m.endswith(".rdf")]
            for m in members:
                g.parse(io.BytesIO(z.read(m)), format="xml")
    else:
        g.parse(path, format=fmt)
    if len(g) != expected:
        sys.exit(f"{name}: {len(g)} triples, expected {expected}")
    return g


def auth_header():
    import base64
    pw = os.environ.get("FUSEKI_ADMIN_PASSWORD")
    if not pw:
        sys.exit("set FUSEKI_ADMIN_PASSWORD (Fuseki admin account)")
    return "Basic " + base64.b64encode(f"admin:{pw}".encode()).decode()


def post(base, body):
    req = urllib.request.Request(
        base + "/data?default", data=body, method="POST",
        headers={"Content-Type": "application/n-triples; charset=utf-8",
                 "Authorization": auth_header()})
    with urllib.request.urlopen(req, timeout=600) as r:
        r.read()


def update(base, text):
    req = urllib.request.Request(
        base + "/update", data=("update=" + urllib.parse.quote(text)).encode(),
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Authorization": auth_header()})
    with urllib.request.urlopen(req, timeout=600) as r:
        r.read()


def count(base):
    q = urllib.parse.urlencode({"query": "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"})
    req = urllib.request.Request(base + "/sparql?" + q,
                                 headers={"Accept": "text/csv"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return int(r.read().decode().splitlines()[1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18180/euvoc")
    ap.add_argument("--only", nargs="*", choices=list(FILES), default=list(FILES))
    ap.add_argument("--chunk", type=int, default=25000)
    ap.add_argument("--pause", type=float, default=2.0,
                    help="seconds between chunks (lets Fuseki collect garbage)")
    ap.add_argument("--clear", action="store_true")
    a = ap.parse_args()

    if a.clear:
        update(a.base, "CLEAR DEFAULT")
    print("triples before:", count(a.base))
    for key in a.only:
        t0 = time.time()
        g = parse(key)
        has_bnodes = any(isinstance(t, BNode) for tr in g for t in tr)
        lines = g.serialize(format="nt", encoding="utf-8").splitlines(keepends=True)
        del g
        step = len(lines) if has_bnodes else a.chunk   # keep blank nodes in one document
        for i in range(0, len(lines), step):
            post(a.base, b"".join(lines[i:i + step]))
            time.sleep(a.pause)
        print(f"{key}: {len(lines):,} triples posted in {time.time() - t0:.0f} s;"
              f" store now {count(a.base):,}")


if __name__ == "__main__":
    main()
