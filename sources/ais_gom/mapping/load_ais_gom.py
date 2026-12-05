#!/usr/bin/env python3
"""
load_ais_gom.py -- Load the filtered MarineCadastre AIS extract into PostgreSQL.

Expects the per-day outputs of data/fetch_filter_ais.py:
    AIS_2023_01_DD.pos.csv.gz     filtered position reports
    AIS_2023_01_DD.vessel.csv.gz  per-day static vessel attributes

Builds four tables (see schema.sql):
    ais_vessel_type  codelist (ITU-R M.1371)
    ais_vessel       master data, DISTINCT over MMSI; name, IMO, call sign, type,
                     cargo and transceiver class by majority vote; length, width
                     and draft = the last non-zero value seen (day files in
                     date order)
    ais_position     position reports, 5-minute grid
    ais_trajectory   per-vessel per-day aggregate

PostGIS is not available in the database backend, so geometry is carried as
lat/lon doubles plus a materialised WKT string column.

Usage:
    python3 load_ais_gom.py --dsn "dbname=ais_gom user=riddle password=riddle host=127.0.0.1 port=55432"
"""
import argparse
import collections
import csv
import glob
import gzip
import io
import os
import sys
import time

import psycopg2

# ITU-R M.1371 "Ship and cargo type" -- the codes present in the GoM extract
# plus the complete 60-89 range. Kept in sync with
# endpoints/ais_gom/vessel_type.ttl.
SPECIAL = {
    30: ("Fishing", "Fishing", "Fishing"),
    31: ("Towing", "Tug and towing", "TugTowing"),
    32: ("Towing, length > 200 m or breadth > 25 m", "Tug and towing", "TugTowing"),
    33: ("Dredging or underwater operations", "Special operations", "SpecialOperations"),
    34: ("Diving operations", "Special operations", "SpecialOperations"),
    35: ("Military operations", "Special operations", "SpecialOperations"),
    50: ("Pilot vessel", "Special operations", "SpecialOperations"),
    51: ("Search and rescue vessel", "Special operations", "SpecialOperations"),
    52: ("Tug", "Tug and towing", "TugTowing"),
    53: ("Port tender", "Special operations", "SpecialOperations"),
    55: ("Law enforcement vessel", "Special operations", "SpecialOperations"),
}
DECADE = {60: ("Passenger", "Passenger", "Passenger"),
          70: ("Cargo", "Cargo", "Cargo"),
          80: ("Tanker", "Tanker", "Tanker")}
SUFFIX = {0: "all ships of this type", 1: "hazardous category A",
          2: "hazardous category B", 3: "hazardous category C",
          4: "hazardous category D", 5: "reserved", 6: "reserved",
          7: "reserved", 8: "reserved", 9: "no additional information"}


def build_codelist():
    rows = []
    for code, (label, grp, slug) in sorted(SPECIAL.items()):
        rows.append((code, label, grp, slug))
    for base, (stem, grp, slug) in sorted(DECADE.items()):
        for d in range(10):
            rows.append((base + d, "%s, %s" % (stem, SUFFIX[d]), grp, slug))
    return rows


NA_SOG, NA_COG, NA_HDG = 102.3, 360.0, 511.0


def fnum(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load(dsn, indir, batch):
    conn = psycopg2.connect(dsn)
    conn.autocommit = False
    cur = conn.cursor()

    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "schema.sql"), encoding="utf-8") as fh:
        cur.execute(fh.read())
    conn.commit()
    sys.stderr.write("[schema] created\n")

    # 1. codelist
    codes = build_codelist()
    cur.executemany("INSERT INTO ais_vessel_type VALUES (%s,%s,%s,%s)", codes)
    conn.commit()
    valid_types = {c[0] for c in codes}
    sys.stderr.write("[types ] %d rows\n" % len(codes))

    # 2. vessels: majority vote across the per-day static dumps
    # A vessel may report different names/types on different days; the most
    # frequent non-empty value is taken, and type_variants records how many
    # distinct types it claimed.
    vname = collections.defaultdict(collections.Counter)
    vimo = collections.defaultdict(collections.Counter)
    vcall = collections.defaultdict(collections.Counter)
    vtype = collections.defaultdict(collections.Counter)
    vnum = collections.defaultdict(dict)          # mmsi -> {len,wid,dra}
    vcargo = collections.defaultdict(collections.Counter)
    vtc = collections.defaultdict(collections.Counter)
    vobs = collections.Counter()

    for f in sorted(glob.glob(os.path.join(indir, "*.vessel.csv.gz"))):
        with gzip.open(f, "rt") as fh:
            for r in csv.DictReader(fh):
                m = r["mmsi"]
                if r["vessel_name"]:
                    vname[m][r["vessel_name"]] += 1
                if r["imo"] and r["imo"] not in ("IMO0000000", "0"):
                    vimo[m][r["imo"]] += 1
                if r["call_sign"]:
                    vcall[m][r["call_sign"]] += 1
                if r["vessel_type"]:
                    vtype[m][int(r["vessel_type"])] += 1
                for k, col in (("length", "length"), ("width", "width"), ("draft", "draft")):
                    v = fnum(r[col])
                    if v is not None and v > 0:
                        vnum[m][k] = v
                if r["cargo"]:
                    vcargo[m][r["cargo"]] += 1
                if r["transceiver_class"]:
                    vtc[m][r["transceiver_class"]] += 1
                vobs[m] += int(r["n_obs"])

    def top(counter_map, m):
        c = counter_map.get(m)
        return c.most_common(1)[0][0] if c else None

    vrows = []
    for m in sorted(vobs):
        vt = top(vtype, m)
        if vt not in valid_types:
            vt = None
        d = vnum.get(m, {})
        vrows.append((m, top(vname, m), top(vimo, m), top(vcall, m), vt,
                      d.get("length"), d.get("width"), d.get("draft"),
                      top(vcargo, m), top(vtc, m), vobs[m],
                      len(vtype.get(m, ())) or 1))
    cur.executemany(
        "INSERT INTO ais_vessel (mmsi,vessel_name,imo,call_sign,vessel_type,"
        "length,width,draft,cargo,transceiver_class,n_obs,type_variants) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", vrows)
    conn.commit()
    sys.stderr.write("[vessel] %d rows\n" % len(vrows))
    known = {v[0] for v in vrows}

    # 3. positions: COPY, streamed
    t0 = time.time()
    rid = 0
    n_pos = 0
    traj = {}       # (mmsi, date) -> aggregate accumulator

    for f in sorted(glob.glob(os.path.join(indir, "*.pos.csv.gz"))):
        buf = io.StringIO()
        w = csv.writer(buf, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        n_file = 0
        with gzip.open(f, "rt") as fh:
            for r in csv.DictReader(fh):
                m = r["mmsi"]
                if m not in known:
                    continue
                lat = float(r["lat"]); lon = float(r["lon"])
                sog = fnum(r["sog"]); cog = fnum(r["cog"]); hdg = fnum(r["heading"])
                # AIS sentinel values are not measurements -> store as NULL
                if sog is not None and sog >= NA_SOG:
                    sog = None
                if cog is not None and cog >= NA_COG:
                    cog = None
                if hdg is not None and hdg >= NA_HDG:
                    hdg = None
                ts = r["base_date_time"]
                day = ts[:10]
                vt = r["vessel_type"]
                rid += 1
                w.writerow([rid, m, ts.replace("T", " "), "%.5f" % lat, "%.5f" % lon,
                            "" if sog is None else sog,
                            "" if cog is None else cog,
                            "" if hdg is None else hdg,
                            r["status"], vt, day,
                            "POINT(%.5f %.5f)" % (lon, lat)])
                n_file += 1

                k = (m, day)
                a = traj.get(k)
                if a is None:
                    # [start, end, n, maxsog, sumsog, nsog, nstat, minlat, maxlat, minlon, maxlon]
                    traj[k] = [ts, ts, 1,
                               sog if sog is not None else -1.0,
                               sog or 0.0, 1 if sog is not None else 0,
                               1 if (sog is not None and sog < 0.5) else 0,
                               lat, lat, lon, lon]
                else:
                    if ts < a[0]:
                        a[0] = ts
                    if ts > a[1]:
                        a[1] = ts
                    a[2] += 1
                    if sog is not None:
                        if sog > a[3]:
                            a[3] = sog
                        a[4] += sog
                        a[5] += 1
                        if sog < 0.5:
                            a[6] += 1
                    if lat < a[7]:
                        a[7] = lat
                    if lat > a[8]:
                        a[8] = lat
                    if lon < a[9]:
                        a[9] = lon
                    if lon > a[10]:
                        a[10] = lon

        buf.seek(0)
        cur.copy_from(buf, "ais_position", sep="\t", null="",
                      columns=("report_id", "mmsi", "base_date_time", "lat", "lon",
                               "sog", "cog", "heading", "status", "vessel_type",
                               "report_date", "wkt"))
        conn.commit()
        n_pos += n_file
        sys.stderr.write("[pos   ] %s -> %d (total %d)\n"
                         % (os.path.basename(f), n_file, n_pos))

    # 4. trajectories
    trows = []
    for (m, day), a in traj.items():
        trows.append((
            "%s_%s" % (m, day.replace("-", "")), m, day,
            a[0].replace("T", " "), a[1].replace("T", " "), a[2],
            a[3] if a[3] >= 0 else None,
            (a[4] / a[5]) if a[5] else None,
            (a[6] / a[2]) if a[2] else None,
            a[7], a[8], a[9], a[10]))
    for i in range(0, len(trows), batch):
        cur.executemany(
            "INSERT INTO ais_trajectory (traj_id,mmsi,traj_date,start_time,end_time,"
            "report_count,max_sog,avg_sog,stationary_share,min_lat,max_lat,min_lon,max_lon) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", trows[i:i + batch])
        conn.commit()
    sys.stderr.write("[traj  ] %d rows\n" % len(trows))

    # 5. first_seen / last_seen on the vessel table
    cur.execute("""
        UPDATE ais_vessel v
           SET first_seen = s.mn, last_seen = s.mx
          FROM (SELECT mmsi, MIN(base_date_time) mn, MAX(base_date_time) mx
                  FROM ais_position GROUP BY mmsi) s
         WHERE s.mmsi = v.mmsi""")
    conn.commit()

    cur.execute("ANALYZE ais_position"); cur.execute("ANALYZE ais_vessel")
    cur.execute("ANALYZE ais_trajectory"); cur.execute("ANALYZE ais_vessel_type")
    conn.commit()

    for t in ("ais_vessel_type", "ais_vessel", "ais_position", "ais_trajectory"):
        cur.execute("SELECT count(*) FROM " + t)
        sys.stderr.write("[final ] %-18s %d\n" % (t, cur.fetchone()[0]))
    sys.stderr.write("[done  ] %.1f s\n" % (time.time() - t0))
    cur.close(); conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--indir", default=os.path.expanduser("~/ais"))
    ap.add_argument("--batch", type=int, default=20000)
    a = ap.parse_args()
    load(a.dsn, a.indir, a.batch)


if __name__ == "__main__":
    main()
