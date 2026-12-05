# -*- coding: utf-8 -*-
"""Loads the DWD extract from the ZIPs into Postgres.

Usage:  python3 load_dwd.py ~/dwd

Source format:
  * Every .txt in the ZIP is Latin-1.
  * The station list is fixed-width and is cut by column position (station
    names contain spaces, "Bad Salzuflen").
  * Missing value -999 (also -999.0) -> NULL in every numeric column.
  * historical/recent overlap: rows are inserted with ON CONFLICT DO NOTHING,
    historical first (quality-controlled), so recent cannot overwrite it.
  * Empty bis_datum -> NULL. Stations and devices always have an end in the
    source (active = creation date of the file); only location and operator
    periods stay open.
"""
import glob
import io
import os
import re
import sys
import zipfile
from datetime import datetime

import psycopg2
from psycopg2.extras import execute_values

# Default Postgres port 55432 on 127.0.0.1.
PG = dict(host="127.0.0.1", port=55432, dbname="dwd", user="riddle", password="riddle")

YEAR_FROM, YEAR_TO = 2020, 2024
TS_FROM = datetime(YEAR_FROM, 1, 1, 0)
TS_TO = datetime(YEAR_TO, 12, 31, 23)

# Bundesland -> NUTS-1. Checked against the live labels of data.europa.eu/nuts
# (all 16 match the DWD spelling 1:1).
NUTS1 = {
    "Baden-Württemberg":      ("DE1", "Baden-Wuerttemberg"),
    "Bayern":                 ("DE2", "Bavaria"),
    "Berlin":                 ("DE3", "Berlin"),
    "Brandenburg":            ("DE4", "Brandenburg"),
    "Bremen":                 ("DE5", "Bremen"),
    "Hamburg":                ("DE6", "Hamburg"),
    "Hessen":                 ("DE7", "Hesse"),
    "Mecklenburg-Vorpommern": ("DE8", "Mecklenburg-Western Pomerania"),
    "Niedersachsen":          ("DE9", "Lower Saxony"),
    "Nordrhein-Westfalen":    ("DEA", "North Rhine-Westphalia"),
    "Rheinland-Pfalz":        ("DEB", "Rhineland-Palatinate"),
    "Saarland":               ("DEC", "Saarland"),
    "Sachsen":                ("DED", "Saxony"),
    "Sachsen-Anhalt":         ("DEE", "Saxony-Anhalt"),
    "Schleswig-Holstein":     ("DEF", "Schleswig-Holstein"),
    "Thüringen":              ("DEG", "Thuringia"),
}

# QN_9 code list from DESCRIPTION_obsgermany_climate_hourly_air_temperature_en.pdf
QN_LEVELS = [
    (1,  "nur formale Pruefung", "only formal control"),
    (2,  "nach individuellen Kriterien geprueft",
         "controlled with individually defined criteria"),
    (3,  "automatische Pruefung und Korrektur", "automatic control and correction"),
    (5,  "historische, subjektive Verfahren", "historic, subjective procedures"),
    (7,  "zweite Pruefung, vor Korrektur", "second control done, before correction"),
    (8,  "Qualitaetspruefung ausserhalb ROUTINE", "quality control outside ROUTINE"),
    (9,  "nicht alle Parameter korrigiert", "not all parameters corrected"),
    (10, "Qualitaetspruefung beendet, alle Korrekturen abgeschlossen",
         "quality control finished, all corrections finished"),
]

# Observed properties incl. the reused foreign-vocabulary IRIs.
PARAMETERS = [
    ("TT_TU", "Lufttemperatur", "air temperature", "°C",
     "http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/224",
     "http://qudt.org/vocab/quantitykind/Temperature",
     "http://qudt.org/vocab/unit/DEG_C"),
    ("RF_TU", "relative Feuchte", "relative humidity", "%",
     "http://codes.wmo.int/wmdr/ObservedVariableAtmosphere/12249",
     "http://qudt.org/vocab/quantitykind/RelativeHumidity",
     "http://qudt.org/vocab/unit/PERCENT_RH"),
]

# device file suffix -> observed property
DEVICE_FILE_PARAM = {"Lufttemperatur": "TT_TU", "Rel_Feuchte": "RF_TU"}


def num(s):
    """DWD number -> float or None. -999 (also -999.0) is the missing value."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return None if v <= -999 else v


def date8(s):
    """'YYYYMMDD' -> date string; empty/invalid -> None."""
    s = (s or "").strip()
    if len(s) != 8 or not s.isdigit():
        return None
    try:
        return datetime.strptime(s, "%Y%m%d").date()
    except ValueError:
        return None


def read_txt(zf, name):
    """Latin-1 decoding (the source is not UTF-8)."""
    return zf.read(name).decode("latin-1", "replace")


def parse_stations(path):
    """Fixed-width station list. Cut by column position."""
    txt = open(path, "rb").read().decode("latin-1", "replace")
    rows = {}
    for ln in txt.splitlines()[2:]:
        if len(ln) < 60 or not ln[:5].strip().isdigit():
            continue
        sid = int(ln[0:5])
        rows[sid] = dict(
            stations_id=sid,
            von_datum=date8(ln[6:14]),
            bis_datum=date8(ln[15:23]),
            stationshoehe=num(ln[24:38]),
            geo_breite=num(ln[38:50]),
            geo_laenge=num(ln[50:60]),
            stationsname=ln[61:102].strip(),
            bundesland=ln[102:143].strip() if len(ln) > 102 else None,
            abgabe=ln[143:].strip() if len(ln) > 143 else None,
        )
    return rows


def parse_zip_metadata(zf, known):
    """Device, location and operator history of one station ZIP.

    Returns (z_dev, z_geo, z_op): devices keyed by (station, parameter),
    location and operator periods keyed by station. Each ZIP carries the
    complete history as of its creation date (see main()).
    """
    z_dev, z_geo, z_op = {}, {}, {}
    for name in zf.namelist():
        base = os.path.basename(name)

        # devices = sosa:Sensor
        m = re.match(r"Metadaten_Geraete_(\w+?)_(\d+)\.txt$", base)
        if m and m.group(1) in DEVICE_FILE_PARAM:
            param = DEVICE_FILE_PARAM[m.group(1)]
            for ln in read_txt(zf, name).splitlines()[1:]:
                f = ln.split(";")
                if len(f) < 10 or not f[0].strip().isdigit():
                    continue
                sid = int(f[0])
                if sid not in known:
                    continue
                von = date8(f[6])
                if von is None:
                    continue
                z_dev.setdefault((sid, param), []).append(
                    (sid, param, f[8].strip(), f[9].strip(),
                     num(f[5]), von, date8(f[7])))
            continue

        # location history
        if base.startswith("Metadaten_Geographie_"):
            for ln in read_txt(zf, name).splitlines()[1:]:
                f = ln.split(";")
                if len(f) < 7 or not f[0].strip().isdigit():
                    continue
                sid = int(f[0])
                von = date8(f[4])
                if sid not in known or von is None:
                    continue
                z_geo.setdefault(sid, []).append(
                    (sid, von, date8(f[5]), num(f[1]),
                     num(f[2]), num(f[3]), f[6].strip()))
            continue

        # operator history
        if base.startswith("Metadaten_Stationsname_Betreibername_"):
            sec = 0
            for ln in read_txt(zf, name).splitlines():
                if ln.startswith("Stations_ID"):
                    sec += 1
                    continue
                if sec != 2:                      # only the operator block
                    continue
                f = ln.split(";")
                if len(f) < 4 or not f[0].strip().isdigit():
                    continue
                sid = int(f[0])
                if sid not in known:
                    continue
                z_op.setdefault(sid, []).append(
                    (sid, f[1].strip(), date8(f[2]), date8(f[3])))
            continue
    return z_dev, z_geo, z_op


def main(root):
    conn = psycopg2.connect(**PG)
    conn.autocommit = False
    cur = conn.cursor()

    here = os.path.dirname(os.path.abspath(__file__))
    cur.execute(open(os.path.join(here, "schema.sql"), encoding="utf-8").read())
    print("[ok] schema.sql executed")

    # reference tables
    execute_values(cur,
        "INSERT INTO dwd_federal_state (bundesland, nuts1_code, name_en) VALUES %s",
        [(k, v[0], v[1]) for k, v in NUTS1.items()])
    execute_values(cur,
        "INSERT INTO dwd_quality_level (qn_code, beschreibung, label_en) VALUES %s",
        QN_LEVELS)
    execute_values(cur,
        "INSERT INTO dwd_parameter (parameter, beschreibung, label_en, einheit,"
        " wmo_variable, qudt_quantitykind, qudt_unit) VALUES %s", PARAMETERS)
    print(f"[ok] reference: {len(NUTS1)} federal states, {len(QN_LEVELS)} QN levels, "
          f"{len(PARAMETERS)} observed properties")

    # stations: merge historical + recent
    stations = {}
    for sub in ("historical", "recent"):
        p = os.path.join(root, f"stations_{sub}.txt")
        if os.path.exists(p):
            for sid, row in parse_stations(p).items():
                # recent is more up to date -> overrides historical
                if sid in stations and sub == "recent":
                    stations[sid].update({k: v for k, v in row.items() if v is not None})
                else:
                    stations.setdefault(sid, row)
    for r in stations.values():
        if r["bundesland"] not in NUTS1:
            r["bundesland"] = None
    execute_values(cur,
        "INSERT INTO dwd_station (stations_id, stationsname, bundesland, von_datum,"
        " bis_datum, stationshoehe, geo_breite, geo_laenge, abgabe) VALUES %s",
        [(r["stations_id"], r["stationsname"], r["bundesland"], r["von_datum"],
          r["bis_datum"], r["stationshoehe"], r["geo_breite"], r["geo_laenge"],
          r["abgabe"]) for r in stations.values()])
    conn.commit()
    print(f"[ok] dwd_station: {len(stations)} stations")

    known = set(stations)
    # Every ZIP carries the complete metadata history of its station as of the
    # file's creation date; historical and recent ZIPs of the same station are
    # two snapshots that differ. Unioning their rows would duplicate
    # location/operator periods and keep outdated device end dates, so one file
    # per station supplies them. The historical ZIP wins wherever a station has
    # one (same versioned publication as the observations); recent ZIPs only
    # fill stations without a historical ZIP. Same rule as
    # reload_metadata(prefer_historical=True).
    meta_by = {"historical": ({}, {}, {}), "recent": ({}, {}, {})}
    n_obs = 0

    # ZIPs: historical first (quality-controlled), then recent
    zips = sorted(glob.glob(os.path.join(root, "zips", "*.zip")),
                  key=lambda p: (0 if os.path.basename(p).startswith("historical") else 1,
                                 p))
    print(f"[info] {len(zips)} ZIPs")

    for i, zp in enumerate(zips, 1):
        quelle = "historical" if os.path.basename(zp).startswith("historical") else "recent"
        try:
            zf = zipfile.ZipFile(zp)
        except zipfile.BadZipFile:
            print(f"[warn] broken ZIP: {zp}")
            continue

        with zf:
            z_dev, z_geo, z_op = parse_zip_metadata(zf, known)
            for name in zf.namelist():
                base = os.path.basename(name)

                # measured values
                if base.startswith("produkt_tu_stunde_") and base.endswith(".txt"):
                    batch = []
                    for ln in read_txt(zf, name).splitlines()[1:]:
                        f = ln.split(";")
                        if len(f) < 5 or not f[0].strip().isdigit():
                            continue
                        sid = int(f[0])
                        if sid not in known:
                            continue
                        raw = f[1].strip()
                        if len(raw) != 10:
                            continue
                        try:
                            ts = datetime(int(raw[0:4]), int(raw[4:6]),
                                          int(raw[6:8]), int(raw[8:10]))
                        except ValueError:
                            continue
                        if not (TS_FROM <= ts <= TS_TO):   # time window
                            continue
                        qn = f[2].strip()
                        batch.append((sid, ts, int(qn) if qn.lstrip("-").isdigit()
                                      and int(qn) > 0 else None,
                                      num(f[3]), num(f[4]), quelle))
                    if batch:
                        # the PK catches the historical/recent duplicates.
                        execute_values(cur,
                            "INSERT INTO dwd_observation (stations_id, mess_datum,"
                            " qn_9, tt_tu, rf_tu, quelle) VALUES %s"
                            " ON CONFLICT (stations_id, mess_datum) DO NOTHING",
                            batch, page_size=5000)
                        n_obs += len(batch)

            # last file per station wins within each publication
            for d, z in zip(meta_by[quelle], (z_dev, z_geo, z_op)):
                d.update(z)

        if i % 100 == 0 or i == len(zips):
            conn.commit()
            print(f"  {i}/{len(zips)} ZIPs, {n_obs} observation rows offered")

    conn.commit()

    # historical overrides recent per station (key)
    devices_by, geos_by, opers_by = (
        {**rec, **hist} for rec, hist in zip(meta_by["recent"], meta_by["historical"]))

    # deduplicate and write metadata
    devices = [r for rows in devices_by.values() for r in rows]
    geos = [r for rows in geos_by.values() for r in rows]
    opers = [r for rows in opers_by.values() for r in rows]
    execute_values(cur,
        "INSERT INTO dwd_device (stations_id, parameter, geraetetyp, messverfahren,"
        " geberhoehe, von_datum, bis_datum) VALUES %s"
        " ON CONFLICT (stations_id, parameter, geraetetyp, von_datum) DO NOTHING",
        sorted(set(devices)), page_size=5000)
    execute_values(cur,
        "INSERT INTO dwd_station_geography (stations_id, von_datum, bis_datum,"
        " stationshoehe, geo_breite, geo_laenge, stationsname) VALUES %s",
        sorted(set(geos), key=lambda r: (r[0], r[1])), page_size=5000)
    execute_values(cur,
        "INSERT INTO dwd_station_operator (stations_id, betreibername, von_datum,"
        " bis_datum) VALUES %s",
        sorted(set(opers), key=lambda r: (r[0], r[2] or datetime(1900, 1, 1).date())),
        page_size=5000)
    conn.commit()

    for t in ("dwd_federal_state", "dwd_station", "dwd_station_geography",
              "dwd_station_operator", "dwd_parameter", "dwd_quality_level",
              "dwd_device", "dwd_observation"):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:24s} {cur.fetchone()[0]:>10,}")

    cur.execute("ANALYZE")
    conn.commit()
    cur.close()
    conn.close()
    print("[done]")


# Metadata-only reload
# Re-reads device, location and operator history from the ZIPs and replaces
# the three tables without touching dwd_observation (21.7 M rows) or
# dwd_station. Surrogate ids are kept for rows whose natural key survives, so
# the IRIs device/{id}, location/{id} and operator/{id} stay stable; rows that
# vanished are deleted, new rows get fresh ids.
META_TABLES = (
    # table, id column, columns (order of the parsed tuples), natural key
    ("dwd_device", "device_id",
     ("stations_id", "parameter", "geraetetyp", "messverfahren", "geberhoehe",
      "von_datum", "bis_datum"),
     ("stations_id", "parameter", "geraetetyp", "von_datum")),
    ("dwd_station_geography", "geography_id",
     ("stations_id", "von_datum", "bis_datum", "stationshoehe", "geo_breite",
      "geo_laenge", "stationsname"),
     ("stations_id", "von_datum")),
    ("dwd_station_operator", "operator_id",
     ("stations_id", "betreibername", "von_datum", "bis_datum"),
     ("stations_id", "von_datum")),
)


def _norm(v):
    """Comparable value: numbers rounded to the column scale (4 digits)."""
    if v is None or isinstance(v, (str, int)) and not isinstance(v, bool):
        return v
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return v


def _sort_key(row):
    """Natural order, None last (same order as sorted() in main())."""
    return tuple((True, 0) if v is None else (False, v) for v in row)


def collect_metadata(root, known, prefer_historical=True):
    """Metadata of all ZIPs; the last file per station wins. With
    prefer_historical (the default, same rule as main()) the
    historical ZIP wins wherever a station has one: its metadata come from the
    same versioned publication as the observations, and they can be fetched
    again (recent/ is replaced daily). Recent ZIPs then only fill stations
    without a historical ZIP. prefer_historical=False (--prefer-recent) lets
    the recent ZIP win instead."""
    devices_by, geos_by, opers_by = {}, {}, {}
    first = "recent" if prefer_historical else "historical"
    zips = sorted(glob.glob(os.path.join(root, "zips", "*.zip")),
                  key=lambda p: (0 if os.path.basename(p).startswith(first) else 1,
                                 p))
    print(f"[info] {len(zips)} ZIPs (metadata only)")
    for zp in zips:
        try:
            zf = zipfile.ZipFile(zp)
        except zipfile.BadZipFile:
            print(f"[warn] broken ZIP: {zp}")
            continue
        with zf:
            z_dev, z_geo, z_op = parse_zip_metadata(zf, known)
        devices_by.update(z_dev)
        geos_by.update(z_geo)
        opers_by.update(z_op)
    flat = lambda d: sorted({r for rows in d.values() for r in rows}, key=_sort_key)
    return flat(devices_by), flat(geos_by), flat(opers_by)


def replace_table(cur, table, idcol, cols, key, new_rows, diff_path=None):
    """Replace `table` by new_rows, keeping the id of the best-matching old
    row per natural key. Returns counts of the changes."""
    kidx = [cols.index(k) for k in key]
    if table == "dwd_device":                   # UNIQUE key: first row wins
        seen, rows = set(), []
        for r in new_rows:
            k = tuple(r[i] for i in kidx)
            if k in seen:
                print(f"[warn] {table}: second row for key {k} dropped: {r}")
                continue
            seen.add(k)
            rows.append(r)
        new_rows = rows
    dup = {}
    for r in new_rows:
        dup.setdefault(tuple(r[i] for i in kidx), []).append(r)
    n_dup = sum(1 for v in dup.values() if len(v) > 1)
    if n_dup:
        print(f"[warn] {table}: {n_dup} natural keys occur more than once in the new rows")

    cur.execute(f"SELECT {idcol}, {', '.join(cols)} FROM {table} ORDER BY {idcol}")
    old = {}
    for rec in cur.fetchall():
        old.setdefault(tuple(rec[1:][i] for i in kidx), []).append(rec)
    used = set()
    updates, inserts, same, log = [], [], 0, []
    for r in new_rows:
        cands = [o for o in old.get(tuple(r[i] for i in kidx), []) if o[0] not in used]
        if not cands:
            inserts.append(r)
            log.append(("insert", "", "", r))
            continue
        score = lambda o: sum(_norm(a) == _norm(b) for a, b in zip(o[1:], r))
        best = max(cands, key=lambda o: (score(o), -o[0]))
        used.add(best[0])
        if score(best) == len(cols):
            same += 1
        else:
            updates.append((best[0],) + tuple(r))
            log.append(("update", best[0], best[1:], r))
    deletes = [o for rows in old.values() for o in rows if o[0] not in used]
    log += [("delete", o[0], o[1:], "") for o in deletes]

    if deletes:
        cur.execute(f"DELETE FROM {table} WHERE {idcol} = ANY(%s)",
                    ([o[0] for o in deletes],))
    if updates:
        sets = ", ".join(f"{c} = v.{c}" for c in cols)
        execute_values(cur,
            f"UPDATE {table} t SET {sets} FROM (VALUES %s) AS v ({idcol}, {', '.join(cols)})"
            f" WHERE t.{idcol} = v.{idcol}", updates,
            template="(" + ", ".join(["%s"] + [f"%s::{t}" for t in _coltypes(cur, table, cols)]) + ")")
    if inserts:
        execute_values(cur,
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s", inserts, page_size=5000)
    if diff_path:
        import csv
        with open(diff_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["action", idcol, "old", "new"])
            for a, i, o, n in log:
                w.writerow([a, i, "|".join(map(str, o)) if o else "",
                            "|".join(map(str, n)) if n else ""])
    res = dict(new=len(new_rows), unchanged=same, updated=len(updates),
               inserted=len(inserts), deleted=len(deletes))
    print(f"  {table:24s} {res}")
    return res


def _coltypes(cur, table, cols):
    cur.execute("SELECT column_name, data_type FROM information_schema.columns"
                " WHERE table_name = %s", (table,))
    t = dict(cur.fetchall())
    return [t[c] for c in cols]


def reload_metadata(root, dry_run=False, prefer_historical=True):
    conn = psycopg2.connect(**PG)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute("SELECT stations_id FROM dwd_station")
    known = {r[0] for r in cur.fetchall()}
    devices, geos, opers = collect_metadata(root, known, prefer_historical)
    for (table, idcol, cols, key), rows in zip(META_TABLES, (devices, geos, opers)):
        replace_table(cur, table, idcol, cols, key, rows,
                      diff_path=os.path.join(root, f"diff_{table}.csv"))
    for table, *_ in META_TABLES:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        print(f"  {table:24s} {cur.fetchone()[0]:>10,}")
    if dry_run:
        conn.rollback()
        print("[dry-run] rolled back")
    else:
        conn.commit()
        cur.execute("ANALYZE dwd_device; ANALYZE dwd_station_geography;"
                    " ANALYZE dwd_station_operator")
        conn.commit()
        print("[done] metadata tables replaced")
    cur.close()
    conn.close()


if __name__ == "__main__":
    # python3 load_dwd.py ~/dwd                      full load (drops all tables)
    # python3 load_dwd.py --metadata-only [--prefer-recent] [--dry-run] ~/dwd
    #     device/location/operator history only; dwd_observation untouched.
    #     Both modes take the station metadata from the historical ZIP wherever
    #     a station has one (default; --prefer-historical is accepted and
    #     has no further effect). --prefer-recent lets the recent ZIP win.
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = args[0] if args else os.path.expanduser("~/dwd")
    if "--metadata-only" in sys.argv:
        reload_metadata(root, dry_run="--dry-run" in sys.argv,
                        prefer_historical="--prefer-recent" not in sys.argv)
    else:
        main(root)
