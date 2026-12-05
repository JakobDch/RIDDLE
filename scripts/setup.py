#!/usr/bin/env python3
"""Set up the RIDDLE data space on one machine with Docker.

  python scripts/setup.py download [--dir data/raw] [--only cms mastr ...]
      download the source-database packages from Zenodo (record 24338728)
  python scripts/setup.py db [--dir data/raw] [--only ...]
      start PostgreSQL 16 (container riddle-pg) and load the packages
  python scripts/setup.py dvf [--dir data/raw]
      fetch the source dvf from its publisher (not redistributed) and load it into riddle-pg
  python scripts/setup.py up [--only cms-ontop ...]
      write docker-compose.yml and start the Ontop endpoints and the federation endpoint
  python scripts/setup.py verify
      send a SPARQL query to every endpoint and report the ones that do not answer
  python scripts/setup.py down
      stop all containers (the database volume is kept)

All endpoints listen on 127.0.0.1 only, on the ports of the DCAT catalogue
(catalog/endpoints_catalog.ttl). Requirements: Docker with the compose plugin, Python 3.9+.
The full data space needs about 95 GB of disk for the databases and about 80 GB of memory
for all endpoints at once (see README.md); --only starts a subset.
"""
import argparse, csv, json, os, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_RECORD = "24338728"
KG_RECORD = "24338730"
EUVOC = "euvoc-fuseki"
FUSEKI_IMAGE = "stain/jena-fuseki:5.1.0"
# for a test next to a running installation: other container names, ports and network
PREFIX = os.environ.get("RIDDLE_TEST_PREFIX", "")
OFFSET = int(os.environ.get("RIDDLE_PORT_OFFSET", "0"))
NETWORK = PREFIX + "riddle-net"
PG = PREFIX + "riddle-pg"
ONTOP_IMAGE = "ontop/ontop:5.4.0"
PG_IMAGE = "postgres:16"
PG_ARGS = ["-c", "shared_buffers=8GB", "-c", "maintenance_work_mem=2GB", "-c", "max_connections=400",
           "-c", "max_locks_per_transaction=4096", "-c", "max_parallel_workers_per_gather=0",
           "-c", "max_wal_size=32GB", "-c", "statement_timeout=5min"]


def sh(cmd, check=True, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(list(map(str, cmd)), check=check, **kw)


def endpoints():
    return list(csv.DictReader(open(ROOT / "endpoints/endpoints.tsv", encoding="utf-8"), delimiter="\t"))


def download(a):
    """Raw packages (default) or, with --kg, knowledge graphs; --only restricts to some names."""
    out = Path(a.kg_dir if a.kg else a.dir); out.mkdir(parents=True, exist_ok=True)
    rec = json.load(urllib.request.urlopen(f"https://zenodo.org/api/records/{KG_RECORD if a.kg else RAW_RECORD}"))
    only = a.only or (["eu_vocabularies"] if a.kg and not a.all else [])
    for f in rec["files"]:
        name = f["key"]
        stem = name.split(".")[0]
        if only and stem not in only and (name.endswith(".tar") or name.endswith(".nt.gz")):
            continue
        dst = out / name
        if dst.exists() and dst.stat().st_size == f["size"]:
            print("have", name); continue
        print("get ", name, f["size"], flush=True)
        urllib.request.urlretrieve(f["links"]["self"], dst)


def db(a):
    raw = Path(a.dir).resolve()
    sh(["docker", "network", "create", NETWORK], check=False, capture_output=True)
    if sh(["docker", "inspect", PG], check=False, capture_output=True).returncode != 0:
        sh(["docker", "run", "-d", "--name", PG, "--network", NETWORK, "--network-alias", "riddle-pg", "--shm-size", "8g",
            "-e", "POSTGRES_USER=riddle", "-e", "POSTGRES_PASSWORD=riddle",
            "-v", f"{PREFIX}riddle-pgdata:/var/lib/postgresql/data", "-p", f"127.0.0.1:{55432 + OFFSET}:5432", PG_IMAGE, "postgres", *PG_ARGS])
        time.sleep(10)
    tars = sorted(p.name for p in raw.glob("*.tar") if not a.only or p.stem in a.only)
    if not tars:
        raise SystemExit(f"no packages in {raw}")
    # load_raw.py needs psql and python3; run it in a throw-away container next to the database
    script = ("apt-get update -qq >/dev/null && apt-get install -y -qq python3 >/dev/null && "
              "cd /raw && python3 /riddle/release/load_raw.py " + " ".join(tars))
    sh(["docker", "run", "--rm", "--network", NETWORK, "-e", f"PGHOST={PG}", "-e", "PGUSER=riddle",
        "-e", "PGPASSWORD=riddle", "-v", f"{raw}:/raw", "-v", f"{ROOT}:/riddle:ro", PG_IMAGE, "bash", "-c", script])


def dvf(a):
    """dvf is not on Zenodo: fetch 2023 and 2024 from the publisher and load them (sources/dvf/)."""
    raw = Path(a.dir).resolve()
    (raw / "dvf").mkdir(parents=True, exist_ok=True)
    sh(["docker", "exec", PG, "psql", "-U", "riddle", "-d", "postgres", "-c", "CREATE DATABASE dvf"], check=False)
    script = ("pip install -q psycopg2-binary && cd /raw/dvf && "
              "python /riddle/sources/dvf/data/fetch_dvf.py --years 2023 2024 --out /raw/dvf && "
              "python /riddle/sources/dvf/mapping/load_dvf.py /raw/dvf/full_2023.csv.gz /raw/dvf/full_2024.csv.gz")
    sh(["docker", "run", "--rm", "--network", NETWORK, "-e", f"PGHOST={PG}", "-e", "PGPORT=5432",
        "-v", f"{raw}:/raw", "-v", f"{ROOT}:/riddle:ro", "python:3.12-slim", "bash", "-c", script])
    with open(ROOT / "sources/dvf/mapping/built_units.sql", "rb") as f:  # derived tables, after every load
        sh(["docker", "exec", "-i", PG, "psql", "-U", "riddle", "-d", "dvf", "-v", "ON_ERROR_STOP=1", "-q"], stdin=f)


def compose(only):
    svc = {}
    for e in endpoints():
        if only and e["container"] not in only:
            continue
        d = f"/riddle/{e['endpoint_dir']}"
        env = {"ONTOP_MAPPING_FILE": f"{d}/{e['mapping']}", "ONTOP_ONTOLOGY_FILE": f"{d}/{e['ontology']}",
               "ONTOP_PROPERTIES_FILE": f"/riddle/{e['properties']}",
               "ONTOP_JAVA_ARGS": e["java_args"], "JAVA_TOOL_OPTIONS": e["java_args"]}
        if e["lenses"]:
            env["ONTOP_LENSES_FILE"] = f"{d}/{e['lenses']}"
        aliases = [x for x in e["aliases"].split(",") if x] + ([e["container"]] if PREFIX else [])
        svc[e["container"]] = {
            "image": ONTOP_IMAGE, "container_name": PREFIX + e["container"], "restart": "unless-stopped",
            "environment": env, "volumes": [f"{ROOT.as_posix()}:/riddle:ro"],
            "ports": [f"127.0.0.1:{int(e['port']) + OFFSET}:8080"],
            "networks": {NETWORK: {"aliases": aliases}} if aliases else [NETWORK]}
    if not only or EUVOC in only:
        # eu_vocabularies is a native RDF store (Fuseki); its graph comes from the KG record
        cfg = f"{ROOT.as_posix()}/endpoints/eu_vocabularies/fuseki"
        svc[EUVOC] = {"image": FUSEKI_IMAGE, "container_name": PREFIX + EUVOC, "restart": "unless-stopped",
                      "environment": {"ADMIN_PASSWORD": "riddle", "JVM_ARGS": "-Xmx4g"},
                      "command": ["/jena-fuseki/fuseki-server", "--config=/conf/fuseki.ttl"],
                      "volumes": ["riddle-euvoc:/fuseki", f"{cfg}:/conf:ro"],
                      "ports": [f"127.0.0.1:{18180 + OFFSET}:3030"],
                      "networks": {NETWORK: {"aliases": [EUVOC]}}}
    if not only or "riddle-fed" in only:
        svc["riddle-fed"] = {"build": {"context": f"{ROOT.as_posix()}/federation"}, "container_name": PREFIX + "riddle-fed",
                             "restart": "unless-stopped", "ports": [f"127.0.0.1:{18190 + OFFSET}:8080"], "networks": [NETWORK]}
    doc = {"services": svc, "networks": {NETWORK: {"external": True}},
           "volumes": {"riddle-euvoc": {"name": PREFIX + "riddle-euvoc"}}}
    path = ROOT / f"{PREFIX}docker-compose.yml"
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")  # JSON is valid YAML
    return path


def up(a):
    sh(["docker", "network", "create", NETWORK], check=False, capture_output=True)
    path = compose(a.only)
    sh(["docker", "compose", "-p", PREFIX + "riddle", "-f", path, "up", "-d", "--build"])
    if not a.only or EUVOC in a.only:
        load_euvoc(Path(a.kg_dir))


def sparql(url, query, timeout=300):
    q = urllib.parse.urlencode({"query": query}).encode()
    req = urllib.request.Request(url, data=q, headers={"Accept": "application/sparql-results+json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))["results"]["bindings"]


def load_euvoc(kg_dir):
    """Load eu_vocabularies.nt.gz into the Fuseki dataset once (skipped if it holds data)."""
    url = f"http://127.0.0.1:{18180 + OFFSET}/euvoc"
    for _ in range(60):
        try:
            n = int(sparql(url + "/sparql", "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")[0]["n"]["value"])
            break
        except Exception:
            time.sleep(5)
    else:
        raise SystemExit("Fuseki does not answer")
    if n:
        print("eu_vocabularies: dataset holds", n, "triples"); return
    f = kg_dir / "eu_vocabularies.nt.gz"
    if not f.exists():
        raise SystemExit(f"{f} missing: python scripts/setup.py download --kg")
    import base64, gzip
    # the graph of the KG record also holds the annotations of the Ontop ontology; the store does not
    skip = set((ROOT / "endpoints/eu_vocabularies/fuseki/not_in_store.nt").read_bytes().splitlines())
    data = b"\n".join(l for l in gzip.open(f, "rb").read().splitlines() if l not in skip) + b"\n"
    auth = base64.b64encode(b"admin:riddle").decode()
    req = urllib.request.Request(url + "/data", data=data, method="POST",
                                 headers={"Content-Type": "application/n-triples", "Authorization": f"Basic {auth}"})
    urllib.request.urlopen(req, timeout=3600).read()
    print("eu_vocabularies: loaded", f.name)


def verify(a):
    bad = []
    rows = [(e["container"], f"http://127.0.0.1:{int(e['port']) + OFFSET}/sparql") for e in endpoints()]
    rows += [(EUVOC, f"http://127.0.0.1:{18180 + OFFSET}/euvoc/sparql"),
             ("riddle-fed", f"http://127.0.0.1:{18190 + OFFSET}/sparql")]
    for name, url in rows:
        if a.only and name not in a.only:
            continue
        try:
            n = len(sparql(url, "SELECT * WHERE { ?s ?p ?o } LIMIT 1"))
            print(f"ok   {name:28s} {url} {n} row")
        except Exception as ex:
            print(f"FAIL {name:28s} {url} {ex}")
            bad.append(name)
    print(f"{len(bad)} endpoints did not answer" if bad else "all endpoints answer")
    sys.exit(1 if bad else 0)


def down(a):
    sh(["docker", "compose", "-p", PREFIX + "riddle", "-f", ROOT / f"{PREFIX}docker-compose.yml", "down"])
    sh(["docker", "stop", PG], check=False)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest="cmd", required=True)
for name, fn in (("download", download), ("db", db), ("dvf", dvf), ("up", up), ("verify", verify), ("down", down)):
    p = sub.add_parser(name)
    p.set_defaults(fn=fn)
    p.add_argument("--only", nargs="*", default=[])
    if name in ("download", "db", "dvf"):
        p.add_argument("--dir", default=str(ROOT / "data/raw"), help="folder of the raw packages")
    if name in ("download", "up"):
        p.add_argument("--kg-dir", default=str(ROOT / "data/kg"), help="folder of the knowledge graphs")
    if name == "download":
        p.add_argument("--kg", action="store_true", help="download knowledge graphs instead of raw packages "
                       "(only eu_vocabularies, which the setup needs, unless --all or --only is given)")
        p.add_argument("--all", action="store_true", help="with --kg: all graphs (31 GB)")
a = ap.parse_args()
a.fn(a)
