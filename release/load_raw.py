#!/usr/bin/env python3
"""Load one or more raw packages of the Zenodo data record into PostgreSQL.

Each package <name>.tar holds one folder per database with
  schema_pre.sql   tables, views (incl. partition views), functions
  tables/<schema>.<table>.csv.gz   one CSV per base table (header row; NULL = unquoted empty field)
  schema_post.sql  primary keys, foreign keys, indexes
  row_counts.tsv   expected row count per table (checked after loading)

The database name must stay the same as the folder name: the R2RML mappings and the
Ontop property files on GitHub refer to it.

Requirements: PostgreSQL 16 (tested; 14+ should work) with the contrib extensions
pg_trgm, tablefunc and uuid-ossp; `psql` and `createdb` on the PATH.

Usage:
  python load_raw.py mastr.tar cms.tar ...        # unpacks next to the tar and loads
  python load_raw.py --dir unpacked/mastr         # already unpacked
  PGHOST/PGPORT/PGUSER/PGPASSWORD are honoured as usual.
"""
import argparse, gzip, os, subprocess, sys, tarfile
from pathlib import Path


def run(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def psql(db, *args, **kw):
    run(["psql", "-v", "ON_ERROR_STOP=1", "-q", "-d", db, *args], **kw)


def load_db(folder: Path, drop: bool):
    folder = folder.resolve()
    db = folder.name
    if drop:
        run(["dropdb", "--if-exists", db])
    run(["createdb", db])
    psql(db, "-f", str(folder / "schema_pre.sql"))
    expected = {}
    for line in (folder / "row_counts.tsv").read_text(encoding="utf-8").splitlines():
        s, t, n = line.split("\t")
        expected[(s, t)] = int(n)
    for (s, t) in expected:
        f = folder / "tables" / f"{s}.{t}.csv.gz"
        cmd = ["psql", "-v", "ON_ERROR_STOP=1", "-q", "-d", db, "-c",
               f'\\copy "{s}"."{t}" from stdin with (format csv, header true)']
        print("+", " ".join(cmd), "<", f.name, flush=True)
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        with gzip.open(f, "rb") as fh:  # stream the decompressed CSV
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                p.stdin.write(chunk)
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit(f"COPY failed for {s}.{t}")
    psql(db, "-f", str(folder / "schema_post.sql"))
    bad = []
    for (s, t), n in expected.items():
        out = subprocess.run(["psql", "-At", "-d", db, "-c", f'select count(*) from "{s}"."{t}"'],
                             check=True, capture_output=True, text=True).stdout.strip()
        if int(out) != n:
            bad.append(f"{s}.{t}: {out} != {n}")
    psql(db, "-c", "ANALYZE")
    print(f"[{db}] {len(expected)} tables loaded" + (f", MISMATCH: {bad}" if bad else ", row counts OK"))
    return not bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tars", nargs="*", type=Path)
    ap.add_argument("--dir", action="append", type=Path, default=[], help="unpacked database folder")
    ap.add_argument("--drop", action="store_true", help="drop an existing database of the same name first")
    a = ap.parse_args()
    folders = list(a.dir)
    for t in a.tars:
        with tarfile.open(t) as tf:
            tf.extractall(t.parent, filter="data")
            pkg = t.parent / Path(tf.getnames()[0]).parts[0]
        folders += [d for d in sorted(pkg.iterdir()) if (d / "row_counts.tsv").exists()]
    ok = all([load_db(f, a.drop) for f in folders])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
