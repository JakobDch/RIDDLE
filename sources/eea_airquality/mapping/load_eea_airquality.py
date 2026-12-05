#!/usr/bin/env python3
"""
Loads the EEA Air Quality extract (DE, NO2/PM10/O3, 2022-2023, E1a) into
PostgreSQL.

Run in the folder that holds the raw data (~1.9 GB of Parquet):

    cd ~/eea_aq
    ./venv/bin/python load_eea_airquality.py

Expected directory layout:
    ~/eea_aq/PanEuropean_metadata.csv     station metadata (EU-wide, TSV)
    ~/eea_aq/parquet/*.parquet            1,843 files, DE/NO2+PM10+O3
    ~/eea_aq/eionet/aq_*.rdf              SKOS code lists

The Parquet files contain the entire history (2013-2024, 109.7 million rows).
The time filter YEARS is applied here, not at download; without it the table
would be 6x larger.
"""
import os
import re
import csv
import glob
import sys
import xml.etree.ElementTree as ET

import pandas as pd
import pyarrow.parquet as pq
import psycopg2
from psycopg2.extras import execute_batch

# Extract (documented identically in schema.sql)
COUNTRY = "DE"
YEARS = (2022, 2023)
POLLUTANTS = {8: "NO2", 5: "PM10", 7: "O3"}

BASE = os.path.expanduser("~/eea_aq")
META = os.path.join(BASE, "PanEuropean_metadata.csv")
PARQUET_DIR = os.path.join(BASE, "parquet")
EIONET_DIR = os.path.join(BASE, "eionet")

PGHOST = os.environ.get("PGHOST", "127.0.0.1")
PGPORT = int(os.environ.get("PGPORT", "55432"))
PGUSER = os.environ.get("PGUSER", "riddle")
PGPASS = os.environ.get("PGPASSWORD", "riddle")
PGDB = os.environ.get("PGDATABASE", "eea_airquality")

SKOS = "{http://www.w3.org/2004/02/skos/core#}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"

NA = {"", "nan", "NaN", "None", "-9999", "-999"}


def num(v):
    """Number or None. -9999/-999 are the missing-value codes of the source."""
    if v is None:
        return None
    s = str(v).strip()
    if s in NA:
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    # -9999 also occurs as a float (KerbDistance etc.)
    if f in (-9999.0, -999.0):
        return None
    return f


def txt(v):
    if v is None:
        return None
    s = str(v).strip()
    return None if s in NA else s


def connect():
    return psycopg2.connect(host=PGHOST, port=PGPORT, user=PGUSER,
                            password=PGPASS, dbname=PGDB)


# 1. Eionet SKOS code lists
def parse_skos(path, want_int_key=True):
    """Returns {key: (uri, notation, preflabel)}.

    The concept scheme itself (rdf:about ends in "/") is skipped.
    """
    out = {}
    root = ET.parse(path).getroot()
    for el in root.iter():
        if not el.tag.endswith("}Concept"):
            continue
        uri = el.get(RDF + "about")
        if not uri or uri.rstrip().endswith("/"):
            continue
        key = uri.rstrip("/").rsplit("/", 1)[-1]
        notation = None
        label = None
        for ch in el:
            if ch.tag == SKOS + "notation" and notation is None:
                notation = (ch.text or "").strip()
            elif ch.tag == SKOS + "prefLabel":
                # English / untagged labels only
                lang = ch.get("{http://www.w3.org/XML/1998/namespace}lang")
                if label is None or lang in (None, "en"):
                    if lang in (None, "en"):
                        label = (ch.text or "").strip()
        if want_int_key:
            try:
                key_i = int(key)
            except ValueError:
                continue
            out[key_i] = (uri, notation, label)
        else:
            out[key] = (uri, notation, label)
    return out


def load_vocabs(cur):
    poll = parse_skos(os.path.join(EIONET_DIR, "aq_pollutant.rdf"))
    val = parse_skos(os.path.join(EIONET_DIR, "aq_observationvalidity.rdf"))
    ver = parse_skos(os.path.join(EIONET_DIR, "aq_observationverification.rdf"))

    execute_batch(cur,
        "INSERT INTO aq_pollutant_vocab (pollutant_code,uri,notation,preflabel)"
        " VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        [(k, v[0], v[1], v[2]) for k, v in sorted(poll.items())])
    execute_batch(cur,
        "INSERT INTO aq_validity_vocab (validity_code,uri,preflabel)"
        " VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        [(k, v[0], v[2]) for k, v in sorted(val.items())])
    execute_batch(cur,
        "INSERT INTO aq_verification_vocab (verification_code,uri,preflabel)"
        " VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        [(k, v[0], v[2]) for k, v in sorted(ver.items())])
    # Timezone and aggregation process: string codes,
    # loaded in full. measurementequipment stays unloaded (column empty in DE).
    tz = parse_skos(os.path.join(EIONET_DIR, "aq_timezone.rdf"),
                    want_int_key=False)
    agg = parse_skos(os.path.join(EIONET_DIR, "aq_aggregationprocess.rdf"),
                     want_int_key=False)
    execute_batch(cur,
        "INSERT INTO aq_timezone_vocab (timezone_code,uri,notation,preflabel)"
        " VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        [(k, v[0], v[1], v[2]) for k, v in sorted(tz.items())])
    execute_batch(cur,
        "INSERT INTO aq_aggregationprocess_vocab (aggregation_code,uri,"
        "notation,preflabel) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        [(k, v[0], v[1], v[2]) for k, v in sorted(agg.items())])
    print(f"  vocab: pollutant={len(poll)} validity={len(val)} "
          f"verification={len(ver)} timezone={len(tz)} "
          f"aggregationprocess={len(agg)}")
    return poll


# 2. Stations / sampling points / processes
def load_metadata(cur):
    d = pd.read_csv(META, sep="\t", dtype=str, low_memory=False)
    d = d[d["Countrycode"] == COUNTRY].copy()
    print(f"  metadata: {len(d)} {COUNTRY} rows")

    # Stations: lossless deduplication (one value per station in all
    # station columns of the DE rows).
    st_cols = ["AirQualityStation", "AirQualityStationEoICode",
               "AirQualityStationNatCode", "Countrycode", "Namespace",
               "AirQualityNetwork", "Timezone", "Projection", "Longitude",
               "Latitude", "Altitude", "AirQualityStationType",
               "AirQualityStationArea"]
    st = d[st_cols].drop_duplicates(subset=["AirQualityStation"])
    rows = [(txt(r.AirQualityStation), txt(r.AirQualityStationEoICode),
             txt(r.AirQualityStationNatCode), txt(r.Countrycode),
             txt(r.Namespace), txt(r.AirQualityNetwork), txt(r.Timezone),
             txt(r.Projection), num(r.Longitude), num(r.Latitude),
             num(r.Altitude), txt(r.AirQualityStationType),
             txt(r.AirQualityStationArea))
            for r in st.itertuples()]
    execute_batch(cur,
        "INSERT INTO aq_station (airqualitystation,airqualitystationeoicode,"
        "airqualitystationnatcode,countrycode,namespace,airqualitynetwork,"
        "timezone,projection,longitude,latitude,altitude,"
        "airqualitystationtype,airqualitystationarea)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT DO NOTHING", rows, page_size=1000)
    print(f"  aq_station: {len(rows)}")

    # Sampling points
    # split pollutant_code off the Eionet URI (.../aq/pollutant/8 -> 8)
    def pcode(u):
        m = re.search(r"/pollutant/(\d+)\s*$", str(u or ""))
        return int(m.group(1)) if m else None

    # No leading underscore in the column name: pandas.itertuples renames
    # such columns to _1/_2 and attribute access breaks.
    d["pcode"] = d["AirPollutantCode"].map(pcode)

    # A (SamplingProces, SamplingPoint) pair can occur twice: once with
    # period/sample/inlet height and once as an empty stub row (60 pairs in
    # DE). The dated row wins (keeping the first row in file order would keep
    # the stub for 33 processes and lose their period); the insertion order
    # (= process_id) follows the first occurrence.
    d["pos"] = range(len(d))
    d["hasbegin"] = d["ObservationDateBegin"].notna()
    pref = (d.sort_values(["hasbegin", "pos"], ascending=[False, True])
             .drop_duplicates(subset=["SamplingProces", "SamplingPoint"]))
    first_pos = d.groupby(["SamplingProces", "SamplingPoint"])["pos"].min()
    pref = pref.assign(firstpos=[first_pos[(a, b)] for a, b in
                                 zip(pref.SamplingProces, pref.SamplingPoint)])

    # Sample, MeasurementType, EquivalenceDemonstrated, InletHeight and the
    # distances are attributes of the process row; they differ between the
    # processes of 96 DE sampling points. The sampling point carries the
    # values of its most recent process (latest ObservationDateBegin); every
    # process keeps its own values in aq_samplingprocess.
    sp = (pref.sort_values(["hasbegin", "ObservationDateBegin", "pos"],
                           ascending=[False, False, True])
              .drop_duplicates(subset=["SamplingPoint"]))
    rows = [(txt(r.SamplingPoint), txt(r.AirQualityStation), txt(r.Sample),
             txt(r.AirPollutantCode), r.pcode, txt(r.MeasurementType),
             txt(r.EquivalenceDemonstrated), num(r.InletHeight),
             num(r.BuildingDistance), num(r.KerbDistance))
            for r in sp.itertuples()]
    execute_batch(cur,
        "INSERT INTO aq_samplingpoint (samplingpoint,airqualitystation,sample,"
        "airpollutantcode,pollutant_code,measurementtype,"
        "equivalencedemonstrated,inletheight,buildingdistance,kerbdistance)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT DO NOTHING", rows, page_size=1000)
    print(f"  aq_samplingpoint: {len(rows)}")

    # Sampling processes (several per sampling point)
    pr = pref.sort_values("firstpos")
    rows = [(txt(r.SamplingProces), txt(r.SamplingPoint),
             txt(r.MeasurementEquipment), txt(r.ObservationDateBegin),
             txt(r.ObservationDateEnd), txt(r.Sample), txt(r.MeasurementType),
             txt(r.EquivalenceDemonstrated), num(r.InletHeight),
             num(r.BuildingDistance), num(r.KerbDistance))
            for r in pr.itertuples() if txt(r.SamplingProces)]
    execute_batch(cur,
        "INSERT INTO aq_samplingprocess (samplingproces,samplingpoint,"
        "measurementequipment,observationdatebegin,observationdateend,"
        "sample,measurementtype,equivalencedemonstrated,inletheight,"
        "buildingdistance,kerbdistance)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows, page_size=1000)
    print(f"  aq_samplingprocess: {len(rows)}")


# 3. Measurements
def load_observations(conn, cur):
    """Parquet -> COPY. Filtered per file so that memory use stays flat."""
    files = sorted(glob.glob(os.path.join(PARQUET_DIR, "*.parquet")))
    print(f"  parquet files: {len(files)}")

    # Known sampling points (for the FK check after loading)
    cur.execute("SELECT samplingpoint FROM aq_samplingpoint")
    known = {r[0] for r in cur.fetchall()}

    lo = pd.Timestamp(f"{min(YEARS)}-01-01")
    hi = pd.Timestamp(f"{max(YEARS)+1}-01-01")

    total = 0
    skipped_sp = set()
    buf = []
    import io

    def flush():
        nonlocal buf
        if not buf:
            return
        sio = io.StringIO()
        w = csv.writer(sio, delimiter="\t", quoting=csv.QUOTE_MINIMAL,
                       lineterminator="\n")
        for row in buf:
            w.writerow(["\\N" if x is None else x for x in row])
        sio.seek(0)
        cur.copy_from(sio, "aq_observation", sep="\t", null="\\N",
                      columns=("samplingpoint", "pollutant", "start_time",
                               "end_time", "value", "unit", "aggtype",
                               "validity", "verification", "resulttime",
                               "datacapture", "fkobservationlog"))
        buf = []

    for i, f in enumerate(files):
        try:
            t = pq.read_table(f)
        except Exception as e:                       # defective file: report
            print(f"    !! unreadable {os.path.basename(f)}: {e}")
            continue
        d = t.to_pandas()
        d = d[(d["Start"] >= lo) & (d["Start"] < hi)]
        if d.empty:
            continue

        # Samplingpoint in the Parquet is "DE/SPO.DE_..." — cut off the prefix
        # so that it matches the metadata key "SPO.DE_...".
        # Column name without leading underscore (itertuples, see above).
        d["sp"] = d["Samplingpoint"].astype(str).str.split("/").str[-1]

        for r in d.itertuples(index=False):
            sp = r.sp
            if sp not in known:
                skipped_sp.add(sp)
            buf.append((
                sp,
                int(r.Pollutant),
                r.Start.isoformat(sep=" "),
                r.End.isoformat(sep=" "),
                None if pd.isna(r.Value) else str(r.Value),
                txt(r.Unit),
                txt(r.AggType),
                int(r.Validity),
                int(r.Verification),
                None if pd.isna(r.ResultTime) else r.ResultTime.isoformat(sep=" "),
                None if pd.isna(r.DataCapture) else str(r.DataCapture),
                txt(r.FkObservationLog),
            ))
            total += 1

        if len(buf) >= 400_000:
            flush()
            conn.commit()
        if i % 200 == 0:
            print(f"    .. {i}/{len(files)} rows={total}", flush=True)

    flush()
    conn.commit()
    print(f"  aq_observation: {total}")
    if skipped_sp:
        print(f"  Note: {len(skipped_sp)} sampling points in parquet have no "
              f"metadata row (kept, FK not enforced)")
    return total, skipped_sp


def main():
    conn = connect()
    conn.autocommit = False
    cur = conn.cursor()

    print("== vocabularies ==")
    load_vocabs(cur)
    conn.commit()

    print("== metadata ==")
    load_metadata(cur)
    conn.commit()

    print("== observations ==")
    load_observations(conn, cur)

    # FK only after loading, and only if it holds.
    cur.execute("SELECT COUNT(*) FROM aq_observation o LEFT JOIN "
                "aq_samplingpoint s USING (samplingpoint) "
                "WHERE s.samplingpoint IS NULL")
    orphans = cur.fetchone()[0]
    if orphans == 0:
        cur.execute("ALTER TABLE aq_observation ADD CONSTRAINT fk_obs_sp "
                    "FOREIGN KEY (samplingpoint) "
                    "REFERENCES aq_samplingpoint(samplingpoint)")
        print("  FK aq_observation -> aq_samplingpoint: added")
    else:
        print(f"  Note: foreign key not added: {orphans} observation rows without a "
              f"metadata row (source defect, documented in README)")
    conn.commit()

    print("== analyze ==")
    conn.autocommit = True
    cur.execute("ANALYZE")

    for t in ("aq_station", "aq_samplingpoint", "aq_samplingprocess",
              "aq_observation", "aq_pollutant_vocab", "aq_validity_vocab",
              "aq_verification_vocab", "aq_timezone_vocab",
              "aq_aggregationprocess_vocab"):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:24s} {cur.fetchone()[0]:>12,}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
