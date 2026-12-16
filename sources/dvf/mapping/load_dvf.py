# -*- coding: utf-8 -*-
"""Loads DVF (geolocated) into PostgreSQL.

Usage:
    python3 load_dvf.py ~/dvf/full_2023.csv.gz ~/dvf/full_2024.csv.gz

1. Raw rows -> dvf_disposition via COPY (~7.3 million rows).
2. dvf_mutation is then derived in SQL from dvf_disposition. surface_terrain
   is summed over distinct parcels, not over rows, because the same parcel
   appears several times.
"""
import csv
import gzip
import io
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal

import psycopg2

# Default PostgreSQL port 55432; can be overridden via PGPORT.
PG = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
          port=int(os.environ.get("PGPORT", 55432)),
          dbname="dvf", user="riddle", password="riddle")
HERE = os.path.dirname(os.path.abspath(__file__))

# Columns of the raw file that are kept (original names).
COLS = ["id_mutation", "numero_disposition", "date_mutation", "nature_mutation",
        "valeur_fonciere", "code_postal", "code_commune", "nom_commune",
        "code_departement", "id_parcelle", "nombre_lots", "code_type_local",
        "type_local", "surface_reelle_bati", "nombre_pieces_principales",
        "code_nature_culture", "nature_culture", "surface_terrain",
        "longitude", "latitude"]

NATURE_EN = {
    "Vente": "Sale",
    "Vente en l'état futur d'achèvement": "Sale before completion (VEFA)",
    "Vente terrain à bâtir": "Sale of building land",
    "Echange": "Exchange",
    "Adjudication": "Auction",
    "Expropriation": "Expropriation",
}
# Further source columns -> dvf_disposition_detail
DETAIL = ["adresse_numero", "adresse_suffixe", "adresse_nom_voie", "adresse_code_voie",
          "ancien_code_commune", "ancien_nom_commune", "ancien_id_parcelle",
          "numero_volume", "code_nature_culture_speciale", "nature_culture_speciale"]

TYPE_LOCAL_EN = {
    "1": "House", "2": "Flat", "3": "Outbuilding",
    "4": "Industrial or commercial premises",
}


def connect():
    return psycopg2.connect(**PG)


def run_sql_file(cur, path):
    with open(path, encoding="utf-8") as f:
        cur.execute(f.read())


def clean(v):
    v = (v or "").strip()
    return (v.replace("\\", "").replace("\t", " ")
             .replace("\r", " ").replace("\n", " ")) or None


def _dec(v):
    v = clean(v)
    return Decimal(v) if v is not None else None


def unit_stats(rows):
    """Local units of a mutation. A local unit appears once per land-use row
    (nature_culture) of its parcel; per local-unit key the largest
    multiplicity across the land-use rows therefore counts, not the row count.
    Returns: (number of local units, sum of surface_reelle_bati)."""
    g = defaultdict(Counter)
    other = Decimal(0)
    for r in rows:
        if clean(r["code_type_local"]):
            key = (r["numero_disposition"], r["id_parcelle"], r["code_type_local"],
                   r["surface_reelle_bati"], r["nombre_pieces_principales"],
                   r["numero_volume"], tuple(r[f"lot{i}_numero"] for i in range(1, 6)))
            g[key][(r["code_nature_culture"], r["code_nature_culture_speciale"],
                    r["surface_terrain"])] += 1
        else:
            other += _dec(r["surface_reelle_bati"]) or 0
    n, area = 0, other
    for k, c in g.items():
        m = max(c.values())
        n += m
        a = _dec(k[3])
        if a is not None:
            area += a * m
    return n, area


LOT_COLS = ["ligne_id", "lot_seq", "id_parcelle", "lot_numero", "surface_carrez"]


def load_dispositions(cur, paths):
    """Streams the gz CSVs directly into COPY (no intermediate file).
    ligne_id is assigned explicitly (row number across all files); the side
    tables (address, volume, lots ...) hang off it. Along the way, local
    units and floor area per mutation are counted without the land-use row
    repetition (the rows of a mutation are contiguous in the source)."""
    total = 0
    units = {}

    def flush(buf, table, cols):
        buf.seek(0)
        cur.copy_from(buf, table, sep="\t", null="\\N", columns=cols)
        return io.StringIO()

    for p in paths:
        year = int(os.path.basename(p).split("_")[1][:4])
        print(f"  -> {os.path.basename(p)} (year {year})", flush=True)

        # TSV is written by hand, not with csv.writer: csv.writer would either
        # double the NULL marker \N to \\N (escapechar) or quote values, and
        # both break COPY. clean() strips tab, newline and backslash.
        buf, dbuf, lbuf = io.StringIO(), io.StringIO(), io.StringIO()
        n = 0
        cur_mut, cur_rows = None, []
        with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                total += 1
                n += 1
                lid = str(total)
                out = [lid] + [clean(row.get(c)) or "\\N" for c in COLS] + [str(year)]
                buf.write("\t".join(out) + "\n")
                det = [clean(row.get(c)) for c in DETAIL]
                if any(v is not None for v in det):
                    dbuf.write("\t".join([lid] + [v or "\\N" for v in det]) + "\n")
                par = clean(row.get("id_parcelle"))
                for k in range(1, 6):
                    ln = clean(row.get(f"lot{k}_numero"))
                    if ln and par:
                        sc = clean(row.get(f"lot{k}_surface_carrez")) or "\\N"
                        lbuf.write(f"{lid}\t{k}\t{par}\t{ln}\t{sc}\n")
                m = row["id_mutation"]
                if m != cur_mut:
                    if cur_mut is not None:
                        units[cur_mut] = unit_stats(cur_rows)
                    cur_mut, cur_rows = m, []
                cur_rows.append(row)
                if n % 500000 == 0:
                    buf = flush(buf, "dvf_disposition", ["ligne_id"] + COLS + ["annee"])
                    dbuf = flush(dbuf, "dvf_disposition_detail", ["ligne_id"] + DETAIL)
                    lbuf = flush(lbuf, "dvf_disposition_lot", LOT_COLS)
                    print(f"     {n:,} rows", flush=True)
        if cur_mut is not None:
            units[cur_mut] = unit_stats(cur_rows)
        flush(buf, "dvf_disposition", ["ligne_id"] + COLS + ["annee"])
        flush(dbuf, "dvf_disposition_detail", ["ligne_id"] + DETAIL)
        flush(lbuf, "dvf_disposition_lot", LOT_COLS)
        print(f"     {n:,} rows in total", flush=True)
    return total, units


def correct_units(cur, units):
    """Sets n_locaux / surface_reelle_bati_totale to the count per local unit."""
    cur.execute("CREATE TEMP TABLE _units (id_mutation text PRIMARY KEY, "
                "n integer, sb numeric(14,2))")
    buf = io.StringIO()
    for m, (n, a) in units.items():
        buf.write(f"{m}\t{n}\t{a}\n")
    buf.seek(0)
    cur.copy_from(buf, "_units", sep="\t")
    cur.execute("""UPDATE dvf_mutation m SET n_locaux = u.n, surface_reelle_bati_totale = u.sb
                   FROM _units u WHERE m.id_mutation = u.id_mutation
                     AND (m.n_locaux <> u.n OR m.surface_reelle_bati_totale <> u.sb)""")
    print(f"     {cur.rowcount:,} mutations with repeated local units corrected", flush=True)


def derive_mutations(cur):
    """Derives dvf_mutation. The price is taken as MIN; it is constant per
    mutation (0 mutations with >1 distinct value, checked in verify_sparql.py)."""
    print("  -> deriving dvf_mutation ...", flush=True)
    cur.execute("""
        INSERT INTO dvf_mutation (
            id_mutation, date_mutation, nature_mutation, valeur_fonciere,
            code_departement, code_commune, nom_commune, code_postal, annee,
            n_lignes, n_parcelles, n_locaux, n_communes,
            surface_terrain_totale, surface_reelle_bati_totale)
        SELECT
            d.id_mutation,
            MIN(d.date_mutation)                             AS date_mutation,
            MIN(d.nature_mutation)                           AS nature_mutation,
            MIN(d.valeur_fonciere)                           AS valeur_fonciere,
            MIN(d.code_departement)                          AS code_departement,
            MIN(d.code_commune)                              AS code_commune,
            MIN(d.nom_commune)                               AS nom_commune,
            MIN(d.code_postal)                               AS code_postal,
            MIN(d.annee)                                     AS annee,
            COUNT(*)                                         AS n_lignes,
            COUNT(DISTINCT d.id_parcelle)                    AS n_parcelles,
            -- provisionally rows with a local unit; correct_units() then counts local units
            COUNT(*) FILTER (WHERE d.code_type_local IS NOT NULL) AS n_locaux,
            COUNT(DISTINCT d.code_commune)                   AS n_communes,
            -- Areas ONLY over distinct parcels/local units, otherwise the
            -- repetition is summed as well (the same error as with the price).
            (SELECT COALESCE(SUM(s.surface_terrain), 0) FROM (
                 SELECT DISTINCT x.id_parcelle, x.surface_terrain
                 FROM dvf_disposition x
                 WHERE x.id_mutation = d.id_mutation
                   AND x.surface_terrain IS NOT NULL) s)   AS surface_terrain_totale,
            COALESCE(SUM(d.surface_reelle_bati), 0)          AS surface_reelle_bati_totale
        FROM dvf_disposition d
        GROUP BY d.id_mutation
    """)
    print(f"     {cur.rowcount:,} mutations", flush=True)


def load_codelists(cur, paths):
    print("  -> code lists ...", flush=True)
    cur.execute("SELECT DISTINCT nature_mutation FROM dvf_disposition "
                "WHERE nature_mutation IS NOT NULL")
    for (nm,) in cur.fetchall():
        cur.execute("INSERT INTO dvf_nature_mutation (nature_mutation, label_fr, "
                    "label_en) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (nm, nm, NATURE_EN.get(nm, nm)))
    cur.execute("SELECT DISTINCT code_type_local, type_local FROM dvf_disposition "
                "WHERE code_type_local IS NOT NULL")
    for code, lbl in cur.fetchall():
        cur.execute("INSERT INTO dvf_type_local (code_type_local, type_local, "
                    "label_en) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (code, lbl, TYPE_LOCAL_EN.get(code, lbl)))


def load_departements(cur):
    """Département -> NUTS3 from the bundled static table."""
    path = os.path.join(HERE, "..", "data", "departement_nuts3.csv")
    print("  -> département->NUTS3 ...", flush=True)
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cur.execute("""INSERT INTO dvf_departement
                (code_departement, nuts3_code, nuts3_name, nuts1_code)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                        (row["code_departement"], row["nuts3_code"],
                         row["nuts3_name"], row["nuts1_code"]))


def main():
    paths = sys.argv[1:]
    if not paths:
        sys.exit("usage: load_dvf.py full_2023.csv.gz [full_2024.csv.gz ...]")
    conn = connect()
    conn.autocommit = False
    cur = conn.cursor()

    print("[1/5] Schema ...", flush=True)
    run_sql_file(cur, os.path.join(HERE, "schema.sql"))
    conn.commit()

    print("[2/5] raw rows (dvf_disposition + side tables) ...", flush=True)
    n, units = load_dispositions(cur, paths)
    conn.commit()

    print("[3/5] deriving mutations ...", flush=True)
    derive_mutations(cur)
    correct_units(cur, units)
    conn.commit()

    print("[4/5] code lists + départements ...", flush=True)
    load_codelists(cur, paths)
    load_departements(cur)
    conn.commit()

    print("[5/5] ANALYZE ...", flush=True)
    conn.autocommit = True
    cur.execute("ANALYZE")

    for t in ("dvf_disposition", "dvf_disposition_detail", "dvf_disposition_lot",
              "dvf_mutation", "dvf_nature_mutation", "dvf_type_local", "dvf_departement"):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:24s} {cur.fetchone()[0]:>10,}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
