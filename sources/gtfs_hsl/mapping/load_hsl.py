# -*- coding: utf-8 -*-
"""Loads the HSL feed into PostgreSQL via the shared GTFS loader."""
import os, sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(BASE), "_shared", "gtfs"))
from gtfs_loader import load_feed, index                      # noqa: E402

DSN = dict(host="127.0.0.1", port=55432, dbname="gtfs_hsl",
           user="riddle", password="riddle")
ZIP = os.path.join(BASE, "data", "hsl_gtfs.zip")

# trips2 is an HSL peculiarity: the same row count as trips, but with
# block_id. Both are loaded: the redundancy is a property of the source
# and, as "two views of the same trip", an ambiguity case of its own.
SKIP = set()

IDX = [
    "CREATE INDEX ix_hsl_st_trip  ON stop_times (trip_id)",
    "CREATE INDEX ix_hsl_st_stop  ON stop_times (stop_id)",
    "CREATE INDEX ix_hsl_trips_rt ON trips (route_id)",
    "CREATE INDEX ix_hsl_tr_tbl   ON translations (table_name, field_name)",
    "CREATE INDEX ix_hsl_tr_lang  ON translations (language)",
    "CREATE INDEX ix_hsl_em_route ON emissions (route_id)",
    "CREATE INDEX ix_hsl_sa_stop  ON stop_areas (stop_id)",
    "CREATE INDEX ix_hsl_fr_fare  ON fare_rules (fare_id)",
]

if __name__ == "__main__":
    print("=" * 74)
    print("HSL Helsinki -> PostgreSQL 'gtfs_hsl'")
    print("=" * 74)
    c = load_feed(ZIP, DSN, skip=SKIP)
    index(DSN, IDX)
    print("-" * 74)
    print(f"{len(c)} tables, {sum(c.values()):,} rows")
