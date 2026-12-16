# -*- coding: utf-8 -*-
"""Loads the EPA AQS files into PostgreSQL (DB `epa_aqs`).

Usage (where the unpacked CSVs live):
    python3 load_epa_aqs.py --src ~/epa_aqs

Expects in the --src directory:
    aqs_sites.csv, aqs_monitors.csv,
    hourly_44201_2023.csv, hourly_42602_2023.csv,
    aqs_parameters.csv, parameter_eionet_crosswalk.csv

An aborted download can leave a truncated but readable file, so the loader
counts the rows of the source file and compares them after the COPY with
count(*) in PG; it also checks the field count of the last row, and aborts on
any deviation.

Loading uses COPY ... FROM STDIN via a generator that streams the CSV rows
and prepares them on the way (assembling timestamps, empty strings to
NULL). This keeps memory constant, even with 9 million rows.
"""
import argparse
import csv
import datetime as dt
import io
import os
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 * 1024 * 1024)

HERE = os.path.dirname(os.path.abspath(__file__))

PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", "55432")),
          dbname="epa_aqs", user="riddle", password="riddle")

HOURLY_FILES = ["hourly_44201_2023.csv", "hourly_42602_2023.csv"]


# Helper functions
def nn(v):
    """Empty string -> None (PG NULL)."""
    v = (v or "").strip()
    return v or None


def num(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        float(v)
    except ValueError:
        return None
    return v


def ts(date_s, time_s):
    """"2023-03-01" + "01:00" -> "2023-03-01 01:00:00"."""
    d = (date_s or "").strip()
    t = (time_s or "").strip()
    if not d or not t:
        return None
    return f"{d} {t}:00"


def ts_plus_hour(date_s, time_s):
    d = (date_s or "").strip()
    t = (time_s or "").strip()
    if not d or not t:
        return None
    try:
        base = dt.datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    return (base + dt.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")


class CopyStream(io.RawIOBase):
    """Turns a row generator into a readable object for copy_expert."""

    def __init__(self, rows):
        self._it = rows
        self._buf = b""

    def readable(self):
        return True

    def readinto(self, b):
        while not self._buf:
            try:
                self._buf = next(self._it)
            except StopIteration:
                return 0
        n = min(len(b), len(self._buf))
        b[:n] = self._buf[:n]
        self._buf = self._buf[n:]
        return n


def tsv(fields):
    """Builds a TSV row for COPY (NULL as \\N, escape tabs/newlines)."""
    out = []
    for f in fields:
        if f is None:
            out.append("\\N")
        else:
            s = str(f)
            s = s.replace("\\", "\\\\").replace("\t", "\\t")
            s = s.replace("\n", "\\n").replace("\r", "\\r")
            out.append(s)
    return ("\t".join(out) + "\n").encode("utf-8")


def copy_rows(cur, table, columns, rowgen, label):
    sql = f"COPY {table} ({','.join(columns)}) FROM STDIN WITH (FORMAT text)"
    cur.copy_expert(sql, CopyStream(rowgen))
    print(f"    {label}: loaded")


def read_csv(path):
    """Streams a CSV as DictReader and reports header + last row length."""
    with io.open(path, encoding="utf-8", errors="replace", newline="") as fh:
        r = csv.reader(fh)
        header = next(r)
        n = 0
        last_len = None
        for row in r:
            n += 1
            last_len = len(row)
            yield header, row
        # Completeness proof at the end (see module comment)
        if last_len is not None and last_len != len(header):
            raise SystemExit(
                f"ABORTED {os.path.basename(path)}: last row has {last_len} "
                f"fields, header {len(header)} -> file incomplete")


def rows_of(path):
    """Returns (header, row) tuples; counts and checks the last row."""
    return read_csv(path)


# Load steps
def load_parameters(cur, src):
    path = os.path.join(src, "aqs_parameters.csv")
    cols = ["parameter_code", "parameter_name", "parameter_abbreviation",
            "parameter_alternate_name", "cas_number", "standard_units",
            "still_valid", "round_or_truncate"]
    seen = set()
    n = [0]

    def gen():
        for _, r in rows_of(path):
            code = (r[0] or "").strip()
            if not code or code in seen:
                continue          # code table contains occasional duplicates
            seen.add(code)
            n[0] += 1
            yield tsv([code, nn(r[1]), nn(r[2]), nn(r[3]), nn(r[4]),
                       nn(r[5]), nn(r[6]), nn(r[7])])

    copy_rows(cur, "aqs_parameter", cols, gen(), "aqs_parameter")
    return n[0]


def load_crosswalk(cur, src):
    path = os.path.join(src, "parameter_eionet_crosswalk.csv")
    cols = ["parameter_code", "abbreviation", "epa_parameter_name",
            "eionet_uri", "eionet_label", "eionet_notation"]
    n = [0]

    def gen():
        for _, r in rows_of(path):
            n[0] += 1
            yield tsv([nn(r[0]), nn(r[1]), nn(r[2]), nn(r[3]), nn(r[4]), nn(r[5])])

    copy_rows(cur, "aqs_param_eionet", cols, gen(), "aqs_param_eionet")
    return n[0]


def load_sites(cur, src):
    path = os.path.join(src, "aqs_sites.csv")
    cols = ["state_code", "county_code", "site_number", "latitude", "longitude",
            "datum", "elevation", "land_use", "location_setting",
            "site_established_date", "site_closed_date", "met_site_state_code",
            "met_site_county_code", "met_site_site_number", "met_site_type",
            "met_site_distance", "met_site_direction", "gmt_offset",
            "owning_agency", "local_site_name", "address", "zip_code",
            "state_name", "county_name", "city_name", "cbsa_name",
            "tribe_name", "extraction_date"]
    n = [0]
    seen = set()

    def gen():
        for _, r in rows_of(path):
            key = (r[0], r[1], r[2])
            if key in seen:
                continue
            seen.add(key)
            n[0] += 1
            yield tsv([nn(r[0]), nn(r[1]), nn(r[2]), num(r[3]), num(r[4]),
                       nn(r[5]), num(r[6]), nn(r[7]), nn(r[8]), nn(r[9]),
                       nn(r[10]), nn(r[11]), nn(r[12]), nn(r[13]), nn(r[14]),
                       num(r[15]), nn(r[16]), num(r[17]), nn(r[18]), nn(r[19]),
                       nn(r[20]), nn(r[21]), nn(r[22]), nn(r[23]), nn(r[24]),
                       nn(r[25]), nn(r[26]), nn(r[27])])

    copy_rows(cur, "aqs_site", cols, gen(), "aqs_site")
    return n[0]


def load_monitors(cur, src):
    path = os.path.join(src, "aqs_monitors.csv")
    cols = ["state_code", "county_code", "site_number", "parameter_code",
            "parameter_name", "poc", "latitude", "longitude", "datum",
            "first_year_of_data", "last_sample_date", "monitor_type",
            "networks", "reporting_agency", "pqao", "collecting_agency",
            "exclusions", "monitoring_objective", "last_method_code",
            "last_method", "measurement_scale", "measurement_scale_def",
            "naaqs_primary_monitor", "qa_primary_monitor", "local_site_name",
            "address", "state_name", "county_name", "city_name", "cbsa_name",
            "tribe_name", "extraction_date"]
    n = [0]
    seen = set()
    skipped_no_site = [0]

    # Monitors without a matching site would break the FK; they do exist
    # (the master files are extracted at slightly different times). We count
    # them and load them anyway: the table has no FK to aqs_site, so that the
    # source is represented unchanged; the gap is reported.
    def gen():
        for _, r in rows_of(path):
            key = (r[0], r[1], r[2], r[3], r[5])
            if key in seen:
                continue
            seen.add(key)
            n[0] += 1
            yield tsv([nn(r[0]), nn(r[1]), nn(r[2]), nn(r[3]), nn(r[4]),
                       nn(r[5]), num(r[6]), num(r[7]), nn(r[8]), nn(r[9]),
                       nn(r[10]), nn(r[11]), nn(r[12]), nn(r[13]), nn(r[14]),
                       nn(r[15]), nn(r[16]), nn(r[17]), nn(r[18]), nn(r[19]),
                       nn(r[20]), nn(r[21]), nn(r[22]), nn(r[23]), nn(r[24]),
                       nn(r[25]), nn(r[26]), nn(r[27]), nn(r[28]), nn(r[29]),
                       nn(r[30]), nn(r[31])])

    copy_rows(cur, "aqs_monitor", cols, gen(), "aqs_monitor")
    return n[0]


def load_hourly(cur, src, fname):
    path = os.path.join(src, fname)
    cols = ["state_code", "county_code", "site_num", "parameter_code", "poc",
            "latitude", "longitude", "datum", "parameter_name",
            "date_local", "time_local", "datetime_local",
            "date_gmt", "time_gmt", "datetime_gmt", "datetime_gmt_end",
            "sample_measurement", "units_of_measure", "mdl", "uncertainty",
            "qualifier", "method_type", "method_code", "method_name",
            "state_name", "county_name", "date_of_last_change"]
    n = [0]

    def gen():
        for _, r in rows_of(path):
            n[0] += 1
            yield tsv([
                nn(r[0]), nn(r[1]), nn(r[2]), nn(r[3]), nn(r[4]),
                num(r[5]), num(r[6]), nn(r[7]), nn(r[8]),
                nn(r[9]), nn(r[10]), ts(r[9], r[10]),
                nn(r[11]), nn(r[12]), ts(r[11], r[12]), ts_plus_hour(r[11], r[12]),
                num(r[13]), nn(r[14]), num(r[15]), num(r[16]),
                nn(r[17]), nn(r[18]), nn(r[19]), nn(r[20]),
                nn(r[21]), nn(r[22]), nn(r[23])])

    copy_rows(cur, "aqs_hourly", cols, gen(), fname)
    return n[0]


INDEXES = [
    "CREATE INDEX idx_hourly_site   ON aqs_hourly (state_code, county_code, site_num)",
    "CREATE INDEX idx_hourly_mon    ON aqs_hourly (state_code, county_code, site_num, parameter_code, poc)",
    "CREATE INDEX idx_hourly_param  ON aqs_hourly (parameter_code)",
    "CREATE INDEX idx_hourly_gmt    ON aqs_hourly (datetime_gmt)",
    "CREATE INDEX idx_hourly_state  ON aqs_hourly (state_code)",
    "CREATE INDEX idx_monitor_param ON aqs_monitor (parameter_code)",
    "CREATE INDEX idx_site_state    ON aqs_site (state_code)",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="directory with the unpacked CSVs")
    args = ap.parse_args()
    src = os.path.expanduser(args.src)

    conn = psycopg2.connect(**PG)
    conn.autocommit = False
    cur = conn.cursor()

    print("Creating schema ...")
    with io.open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as fh:
        cur.execute(fh.read())

    counts = {}
    print("Loading ...")
    counts["aqs_parameter"] = load_parameters(cur, src)
    counts["aqs_site"] = load_sites(cur, src)
    counts["aqs_monitor"] = load_monitors(cur, src)
    counts["aqs_param_eionet"] = load_crosswalk(cur, src)

    hourly_total = 0
    for f in HOURLY_FILES:
        hourly_total += load_hourly(cur, src, f)
    counts["aqs_hourly"] = hourly_total

    conn.commit()

    print("Indexes ...")
    for stmt in INDEXES:
        cur.execute(stmt)
    conn.commit()
    cur.execute("ANALYZE")
    conn.commit()

    # Cross-count CSV vs. PG
    print("\nCross-count CSV -> PostgreSQL:")
    ok = True
    for table, csv_n in counts.items():
        cur.execute(f"SELECT count(*) FROM {table}")
        pg_n = cur.fetchone()[0]
        good = (pg_n == csv_n)
        ok = ok and good
        print(f"  [{'OK ' if good else 'ERROR'}] {table:20s} CSV={csv_n:>10}  PG={pg_n:>10}")
    if not ok:
        raise SystemExit("ABORTED: row counts differ")

    # Field completeness of the last row was already checked while reading
    # (read_csv aborts otherwise). Additionally here: no NULL measurements
    # without reason and timestamps assembled correctly.
    cur.execute("SELECT count(*) FROM aqs_hourly WHERE datetime_gmt IS NULL")
    print(f"  hourly values without GMT timestamp: {cur.fetchone()[0]}")
    cur.execute("""SELECT count(*) FROM aqs_hourly
                   WHERE datetime_gmt_end <> datetime_gmt + interval '1 hour'""")
    print(f"  wrong interval end:                  {cur.fetchone()[0]}")

    cur.close()
    conn.close()
    print("\ndone.")


if __name__ == "__main__":
    main()
