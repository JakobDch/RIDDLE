# -*- coding: utf-8 -*-
"""Loads the Entur feed into PostgreSQL via the shared GTFS loader."""
import csv, io, os, sys, zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(BASE), "_shared", "gtfs"))
from gtfs_loader import load_feed, index, coltype, conv, PK   # noqa: E402

DSN = dict(host="127.0.0.1", port=55432, dbname="gtfs_entur",
           user="riddle", password="riddle")
ZIP = os.path.join(BASE, "data", "entur_gtfs.zip")

# The slim zip contains no shapes (removed at fetch time; pure geometry).
SKIP = {"shapes"}

# Full build (the deployed endpoint):
#   python mapping/load_entur.py --with-shapes --zip <full feed zip> [--port N]
# loads all other tables of the given zip through the shared loader and then
# shapes.txt (~36 M rows) streamed, with the shared loader's column types,
# value conversion and primary key. The shared loader reads a whole file into
# memory and keeps a key set for de-duplication; for shapes that needs > 13 GB
# RAM. Here PostgreSQL enforces the primary key (shape_id, shape_pt_sequence):
# a duplicate aborts the load instead of being dropped.
# Without the flag the loader reads the slim zip and skips shapes.
WITH_SHAPES = "--with-shapes" in sys.argv
if "--zip" in sys.argv:
    ZIP = sys.argv[sys.argv.index("--zip") + 1]
if "--port" in sys.argv:
    DSN["port"] = int(sys.argv[sys.argv.index("--port") + 1])

IDX = [
    "CREATE INDEX ix_ent_st_trip  ON stop_times (trip_id)",
    "CREATE INDEX ix_ent_st_stop  ON stop_times (stop_id)",
    "CREATE INDEX ix_ent_trips_rt ON trips (route_id)",
    "CREATE INDEX ix_ent_rt_ag    ON routes (agency_id)",
    "CREATE INDEX ix_ent_stops_pa ON stops (parent_station)",
    "CREATE INDEX ix_ent_cd_svc   ON calendar_dates (service_id)",
]
if WITH_SHAPES:
    IDX.append("CREATE INDEX ix_ent_trips_sh ON trips (shape_id)")

NUL = "\\N"


def _esc(v):
    if v is None:
        return NUL
    s = str(v)
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def load_shapes_streamed(zip_path, dsn, chunk=500_000):
    """shapes.txt -> table shapes, streamed (constant memory)."""
    import psycopg2
    z = zipfile.ZipFile(zip_path)
    member = next(m for m in z.namelist() if os.path.basename(m) == "shapes.txt")
    conn = psycopg2.connect(**dsn)
    cur = conn.cursor()
    n = 0
    with z.open(member) as raw:
        rdr = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
        cols = [h.strip() for h in next(rdr)]
        defs = [f'"{c}" {coltype(c)}' for c in cols]
        key = ",".join(f'"{k}"' for k in PK["shapes"])
        cur.execute("DROP TABLE IF EXISTS shapes CASCADE")
        cur.execute(f"CREATE TABLE shapes ({', '.join(defs)}, PRIMARY KEY ({key}))")
        sio = io.StringIO()
        for row in rdr:
            row = row + [""] * (len(cols) - len(row))
            sio.write("\t".join(_esc(conv(c, row[i])) for i, c in enumerate(cols)) + "\n")
            n += 1
            if n % chunk == 0:
                sio.seek(0)
                cur.copy_from(sio, "shapes", columns=cols, null=NUL)
                sio = io.StringIO()
        sio.seek(0)
        cur.copy_from(sio, "shapes", columns=cols, null=NUL)
    conn.commit()
    cur.close()
    conn.close()
    print(f"[OK] {'shapes':28s} {n:>10,}  ({len(cols)} columns, streamed)")
    return n


if __name__ == "__main__":
    print("=" * 74)
    print("Entur Norway -> PostgreSQL 'gtfs_entur'")
    print("=" * 74)
    c = load_feed(ZIP, DSN, skip=SKIP)
    if WITH_SHAPES:
        c["shapes"] = load_shapes_streamed(ZIP, DSN)
    index(DSN, IDX)
    print("-" * 74)
    print(f"{len(c)} tables, {sum(c.values()):,} rows")
