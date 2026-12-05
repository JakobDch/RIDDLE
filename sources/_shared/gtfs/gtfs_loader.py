# -*- coding: utf-8 -*-
"""Shared GTFS loader for all feeds in the benchmark.

All feeds follow the same specification, but every transit authority uses a
different subset and fills it differently; one loader keeps differences in the
data apart from differences in loading code. The loader reads the CSV headers
and creates only the tables and columns a feed provides.
"""
import csv, io, os, sys, zipfile
import psycopg2
from psycopg2.extras import execute_batch

csv.field_size_limit(10_000_000)

# GTFS columns loaded as number or date; everything else stays TEXT, so the
# schema mirrors the source and only unambiguously typed fields are converted.
INT_COLS = {
    "stop_sequence", "shape_pt_sequence", "location_type", "route_type",
    "direction_id", "wheelchair_boarding", "wheelchair_accessible",
    "bikes_allowed", "pickup_type", "drop_off_type", "timepoint",
    "exception_type", "transfer_type", "min_transfer_time", "payment_method",
    "transfers", "transfer_duration", "headway_secs", "exact_times",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "max_delay", "vehicle_type",
}
# avg_passenger_count is fractional in HSL emissions.txt (1.5 for M-bus), so it
# is loaded as a number, not as an integer.
NUM_COLS = {
    "stop_lat", "stop_lon", "shape_pt_lat", "shape_pt_lon",
    "shape_dist_traveled", "price", "avg_co2_per_vehicle_per_km",
    "avg_passenger_count",
}
DATE_COLS = {"start_date", "end_date", "date", "feed_start_date", "feed_end_date"}

# Primary key per GTFS file. None = artificial counter (seq), because the
# file either has no natural key or contains duplicates in practice.
PK = {
    "agency": ["agency_id"],
    "stops": ["stop_id"],
    "routes": ["route_id"],
    "trips": ["trip_id"],
    "calendar": ["service_id"],
    "calendar_dates": ["service_id", "date"],
    "stop_times": ["trip_id", "stop_sequence"],
    "shapes": ["shape_id", "shape_pt_sequence"],
    "frequencies": ["trip_id", "start_time"],
    "fare_attributes": ["fare_id"],
    "areas": ["area_id"],
    "feed_info": None,
    "fare_rules": None,
    "transfers": None,
    "translations": None,
    "emissions": None,
    "stop_areas": None,
    "trips2": None,
    "levels": ["level_id"],
    "pathways": ["pathway_id"],
}


def sniff(z, member):
    """Reads the header + rows of a GTFS file."""
    d = z.read(member).decode("utf-8-sig", "replace")
    rdr = csv.reader(io.StringIO(d))
    header = next(rdr, [])
    return [h.strip() for h in header], rdr


def coltype(c):
    if c in NUM_COLS:
        return "DOUBLE PRECISION"
    if c in INT_COLS:
        return "INTEGER"
    if c in DATE_COLS:
        return "DATE"
    return "TEXT"


def conv(c, v):
    v = (v or "").strip()
    if v == "":
        return None
    try:
        if c in NUM_COLS:
            return float(v)
        if c in INT_COLS:
            return int(float(v))
        if c in DATE_COLS:
            return f"{v[0:4]}-{v[4:6]}-{v[6:8]}" if len(v) == 8 and v.isdigit() else v
    except ValueError:
        return None
    return v


def load_feed(zip_path, dsn, prefix="", only=None, skip=(), batch=5000):
    """Loads a GTFS zip into PostgreSQL. Returns {table: rows}."""
    z = zipfile.ZipFile(zip_path)
    members = sorted(m for m in z.namelist() if m.endswith(".txt"))
    conn = psycopg2.connect(**dsn)
    conn.autocommit = False
    cur = conn.cursor()
    counts = {}

    for m in members:
        base = os.path.basename(m)[:-4]
        if base in skip or (only and base not in only):
            continue
        header, rdr = sniff(z, m)
        if not header:
            continue
        table = prefix + base
        pk = PK.get(base, None)
        cols = list(header)
        needs_seq = pk is None or any(k not in cols for k in pk)

        defs = [f'"{c}" {coltype(c)}' for c in cols]
        if needs_seq:
            defs.append('"seq" BIGINT')
            key = '"seq"'
        else:
            key = ",".join(f'"{k}"' for k in pk)
        cur.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        cur.execute(f"CREATE TABLE {table} ({', '.join(defs)}, PRIMARY KEY ({key}))")

        insert_cols = cols + (["seq"] if needs_seq else [])
        # COPY instead of INSERT: stop_times has 11 million rows for HSL, and
        # one execute_batch statement of that size makes the server drop the
        # connection. COPY does not tolerate PK duplicates, so they are
        # removed beforehand.
        seen = set() if not needs_seq else None
        n, seq = 0, 0
        sio = io.StringIO()

        def esc(v):
            if v is None:
                return r"\N"
            s = str(v)
            return (s.replace("\\", "\\\\").replace("\t", "\\t")
                     .replace("\n", "\\n").replace("\r", "\\r"))

        for row in rdr:
            row = row + [""] * (len(cols) - len(row))
            t = [conv(c, row[i]) for i, c in enumerate(cols)]
            if needs_seq:
                seq += 1
                t.append(seq)
            else:
                k = tuple(t[cols.index(x)] for x in pk)
                if k in seen:
                    continue                       # PK duplicate in the source
                seen.add(k)
            sio.write("\t".join(esc(v) for v in t) + "\n")
            n += 1
            if n % 500_000 == 0:
                sio.seek(0)
                cur.copy_from(sio, table, columns=insert_cols, null=r"\N")
                sio = io.StringIO()
        sio.seek(0)
        cur.copy_from(sio, table, columns=insert_cols, null=r"\N")
        conn.commit()
        counts[table] = n
        print(f"[OK] {table:28s} {n:>10,}  ({len(cols)} columns)")

    conn.commit()
    cur.close()
    conn.close()
    return counts


def index(dsn, stmts):
    conn = psycopg2.connect(**dsn)
    cur = conn.cursor()
    for s in stmts:
        try:
            cur.execute(s)
        except Exception as e:                                  # noqa: BLE001
            print(f"[WARN] Index: {type(e).__name__}: {str(e)[:90]}")
            conn.rollback()
    conn.commit()
    cur.close()
    conn.close()
