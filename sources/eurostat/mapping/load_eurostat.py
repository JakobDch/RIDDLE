# -*- coding: utf-8 -*-
"""Loads the five Eurostat bulk TSVs into PostgreSQL (long format).

TSV bulk format (SDMX ``format=TSV``):
  - Column 1 carries all dimensions comma-separated, the header ends in
    ``\\TIME_PERIOD`` (e.g. ``freq,siec,unit,geo\\TIME_PERIOD``) -> split.
  - Every further column is a time period; cells are ``VALUE [FLAGS]``
    (e.g. ``221.25 b``) or ``:`` (missing), also ``: c`` (missing + flag).
  - Flags are kept separate from the value: ``obs_value`` NUMERIC,
    ``obs_flag`` TEXT. Pure ``:`` cells are skipped;
    ``: f`` cells (flag without value) end up with obs_value NULL in SQL and
    are filtered out in the R2RML mapping.

Licence filter (see ATTRIBUTION.md): geo is filtered to EU27 + EFTA + official
candidate countries; according to the Eurostat copyright notice, data of
other countries may only be reused non-commercially. In addition, every
geo code must occur in the NUTS code list of eu_vocabularies
(data/nuts_codes.txt), so that http://data.europa.eu/nuts/code/{geo} resolves.
Excluded geo codes are counted and printed.
"""
import gzip
import os
import sys
from decimal import Decimal, InvalidOperation

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DSN = dict(host="127.0.0.1", port=55432, dbname="eurostat",
           user="riddle", password="riddle")

# Licence allowlist: EU27 + EFTA + official candidate countries (status 2026),
# without the edge cases GE/MD (candidates, but not in the
# NUTS classification) and XK (only a potential candidate). The UK
# is neither EU nor EFTA nor a candidate -> excluded. EU/EA/EFTA aggregates
# (EU27_2020, EA20, ...) are not NUTS concepts -> excluded;
# EU totals remain answerable by aggregating over the countries.
ALLOWED = {
    # EU27
    "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR",
    "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO",
    "SE", "SI", "SK",
    # EFTA
    "CH", "IS", "LI", "NO",
    # official candidate countries
    "AL", "BA", "ME", "MK", "RS", "TR", "UA",
}

CUBES = ["nrg_inf_epc", "nrg_cb_pem", "demo_r_pjanaggr3",
         "nama_10r_2gdp", "hlth_rs_physreg"]


def nuts_codes():
    path = os.path.join(BASE, "data", "nuts_codes.txt")
    with open(path, encoding="utf-8") as f:
        return {ln.strip() for ln in f
                if ln.strip() and not ln.startswith("#")}


def parse_cell(cell):
    """-> (value|None, flags|None, is_empty)"""
    toks = cell.split()
    if not toks:
        return None, None, True
    val, flags = toks[0], "".join(toks[1:]) or None
    if val == ":":
        return None, flags, flags is None
    try:
        return Decimal(val), flags, False
    except InvalidOperation:
        # value unreadable -> treat like missing with flag, but report it
        print(f"[WARN] unreadable value {cell!r}")
        return None, flags, False


def load_cube(cur, cube, nuts, stats):
    path = os.path.join(BASE, "data", f"{cube}.tsv.gz")
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header = f.readline().rstrip("\n").split("\t")
        dim_head, backslash, _ = header[0].partition("\\")
        assert backslash and _.strip() == "TIME_PERIOD", header[0]
        dims = dim_head.split(",")
        periods = [h.strip() for h in header[1:]]
        geo_i = dims.index("geo")

        cols = [d.lower() for d in dims] + ["time_period", "obs_value", "obs_flag"]
        ins = (f"INSERT INTO {cube} ({','.join(cols)}) VALUES "
               f"({','.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING")
        rows = []
        for line in f:
            fields = line.rstrip("\n").split("\t")
            dvals = fields[0].split(",")
            geo = dvals[geo_i]
            if geo[:2] not in ALLOWED:
                stats.setdefault(("lizenz", geo), 0)
                stats[("lizenz", geo)] += 1
                continue
            if geo not in nuts:
                stats.setdefault(("nuts", geo), 0)
                stats[("nuts", geo)] += 1
                continue
            for period, cell in zip(periods, fields[1:]):
                val, flags, empty = parse_cell(cell)
                if empty:
                    continue
                rows.append(tuple(dvals) + (period, val, flags))
        execute_batch(cur, ins, rows, page_size=5000)
    n_val = sum(1 for r in rows if r[-2] is not None)
    print(f"[OK] {cube:18s} {len(rows):>9,} rows "
          f"({n_val:,} with value, {len(rows) - n_val:,} flag only)")
    return len(rows)


def main():
    nuts = nuts_codes()
    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    for t in CUBES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] schema created")

    stats, total = {}, 0
    for cube in CUBES:
        total += load_cube(cur, cube, nuts, stats)
    conn.commit()

    print("-" * 72)
    print(f"{'TOTAL':18s} {total:>9,} rows in {len(CUBES)} tables")
    if stats:
        print("\nExcluded geo codes (TSV rows, BEFORE unpivoting the time columns):")
        by_reason = {}
        for (reason, geo), n in sorted(stats.items()):
            by_reason.setdefault(reason, []).append(f"{geo}({n})")
        for reason, items in by_reason.items():
            label = ("licence gate (not EU/EFTA/candidate, or aggregate)"
                     if reason == "lizenz" else
                     "not in NUTS code list (eu_vocabularies)")
            print(f"  {label}:")
            # group by country prefix
            agg = {}
            for it in items:
                geo = it.split("(")[0]
                agg.setdefault(geo[:2] if len(geo) > 2 else geo, 0)
                agg[geo[:2] if len(geo) > 2 else geo] += int(it.split("(")[1][:-1])
            print("    " + " ".join(f"{g}:{n}" for g, n in sorted(agg.items())))
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
