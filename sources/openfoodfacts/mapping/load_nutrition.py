# -*- coding: utf-8 -*-
"""Load nutrition facts and Eco-Score adjustments for the existing products.

Input is the output of extract_nutrition.py (one JSON line per barcode of
off_product that is found in the 2026-11-04 dump revision). Only the three
nutrition tables are (re)created; the twelve tables of the 2026-07-29 load are
not touched.

  off_nutrient              one row per (product, nutrient): value per 100 g
                            or 100 ml (off_nutrition.basis)
  off_nutrition             one row per product with nutrient values or a
                            "no nutrition facts on the package" flag: source
                            schema, basis (100g | 100ml), preparation
  off_ecoscore_adjustment   one row per product with an Eco-Score block:
                            status and bonus/malus points

Open Food Facts keeps nutrition facts in two schemas (2026): the current
`nutrition.aggregated_set` (basis, preparation, per value unit/source/modifier)
and the legacy `nutriments` (`<key>_100g`). A record has one or the other; the
current one is used when present.

Usage:
    python load_nutrition.py <extract.jsonl> [--dry-run]
"""
import io
import json
import os
import sys
from collections import Counter

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC = sys.argv[1]
DRY = "--dry-run" in sys.argv
BASE = os.path.dirname(os.path.abspath(__file__))
DSN = dict(host="127.0.0.1", port=55432, dbname="openfoodfacts",
           user="riddle", password="riddle")

# Nutrients loaded. Rule: every nutrient key that has a label value in at least
# 1 % of the 455,511 products with any nutrition value (both schemas, measured
# on the dump revision of 2026-11-04, see ../MODELING.md), except values Open Food Facts
# computes itself instead of taking them from the label:
#   nova-group (loaded already as offext:hasNovaGroup), nutrition-score-fr
#   (Nutri-Score points), fruits-vegetables-*-estimate-from-ingredients and
#   every value with source 'estimate' in the current schema.
# 'energy' (kJ) is OFF's generic energy field; it is loaded only for products
# that have neither energy-kj nor energy-kcal, so a product never carries the
# same kJ figure twice.
#   key -> unit of the legacy `<key>_100g` value (OFF normalises to gram)
# The current schema gives the unit per value; it is loaded as given.
G = "g"
NUTRIENTS = {
    "energy-kj": "kJ", "energy-kcal": "kcal", "energy": "kJ",
    "fat": G, "saturated-fat": G, "trans-fat": G, "monounsaturated-fat": G,
    "polyunsaturated-fat": G, "cholesterol": G,
    "carbohydrates": G, "sugars": G, "added-sugars": G, "starch": G,
    "fiber": G, "proteins": G, "salt": G, "sodium": G,
    "alcohol": "% vol",
    "calcium": G, "iron": G, "potassium": G, "magnesium": G, "phosphorus": G,
    "zinc": G, "manganese": G, "copper": G, "selenium": G,
    "vitamin-a": G, "vitamin-c": G, "vitamin-d": G, "vitamin-e": G,
    "vitamin-k": G, "vitamin-pp": G, "choline": G, "caffeine": G,
    "fruits-vegetables-nuts": "%",
}
# UN/ECE Recommendation 20 unit codes (gs1:unitCode)
UNIT_CODE = {"g": "GRM", "mg": "MGM", "µg": "MC", "kJ": "KJO", "kcal": "E14",
             "%": "P1", "% vol": "VP"}


def num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or abs(f) > 1e30:
        return None
    if f != 0 and abs(f) < 1e-30:
        # float residues such as 3.27e-49 (computed values); below the range of
        # PostgreSQL REAL / xsd:float, and 0 at any printed precision
        TINY[0] += 1
        return 0.0
    return f


def txt(v):
    if v is None:
        return None
    s = str(v).replace("\x00", "").strip()
    return s or None


def copy_rows(cur, table, cols, rows):
    buf = io.StringIO()
    for r in rows:
        buf.write("\t".join("\\N" if v is None else
                            str(v).replace("\\", "\\\\").replace("\t", " ")
                            .replace("\n", " ").replace("\r", " ")
                            for v in r) + "\n")
    buf.seek(0)
    cur.copy_expert(f"COPY {table} ({', '.join(cols)}) FROM STDIN", buf)


TINY = [0]
TRUE = (True, "on", 1, "1", "true")

nutrients, nutrition, eco, eco_src = [], [], [], []
n_lines = 0
skipped = Counter()
units = Counter()
basis_skip = Counter()
energy_only = 0
for line in open(SRC, encoding="utf-8"):
    n_lines += 1
    p = json.loads(line)
    code = p["code"]
    vals = {}             # nutrient -> (value, unit, modifier)
    basis = prep = schema = None
    no_facts = None
    nset = p.get("nutrition") or {}
    agg = nset.get("aggregated_set") if isinstance(nset, dict) else None
    if isinstance(agg, dict) and agg.get("nutrients"):
        schema = "nutrition"
        basis, prep = txt(agg.get("per")), txt(agg.get("preparation"))
        if basis not in ("100g", "100ml"):
            basis_skip[basis] += 1          # e.g. '1kg': not per 100 g / 100 ml
        else:
            for k, v in agg["nutrients"].items():
                if not isinstance(v, dict) or v.get("source") == "estimate":
                    continue
                if k not in NUTRIENTS:
                    skipped[k] += 1
                    continue
                x = num(v.get("value"))
                if x is None:
                    continue
                vals[k] = (x, txt(v.get("unit")) or NUTRIENTS[k], txt(v.get("modifier")))
    else:
        nut = p.get("nutriments") or {}
        if any(k.endswith("_100g") for k in nut):
            schema = "nutriments"
            basis = "100ml" if p.get("nutrition_data_per") == "100ml" else "100g"
            prep = "as_sold"
            for k, raw in nut.items():
                if not k.endswith("_100g"):
                    continue
                key = k[:-5]
                if key not in NUTRIENTS:
                    skipped[key] += 1
                    continue
                x = num(raw)
                if x is not None:
                    vals[key] = (x, NUTRIENTS[key], None)
    if isinstance(nset, dict) and nset.get("no_nutrition_data_on_packaging") in TRUE:
        no_facts = True
    if p.get("no_nutrition_data") in TRUE:
        no_facts = True
    if "energy" in vals:
        if "energy-kj" in vals or "energy-kcal" in vals:
            del vals["energy"]
        else:
            energy_only += 1
    for k, (x, u, m) in vals.items():
        units[(k, u)] += 1
        nutrients.append((code, k, x, u, UNIT_CODE.get(u), m))
    if vals or no_facts:
        nutrition.append((code, basis if vals else None, prep if vals else None,
                          no_facts, schema if vals else None))
    e = p.get("eco")
    if e:
        eco_src.append(p.get("eco_source"))
        eco.append((
            code, txt(e.get("status")),
            num(e.get("origins_value")), num(e.get("origins_epi_value")),
            num(e.get("origins_transportation_value")),
            num(e.get("packaging_value")), num(e.get("production_system_value")),
            num(e.get("threatened_species_value")),
        ))

print(f"[OK] {n_lines:,} products from the newer dump")
print(f"  off_nutrient             {len(nutrients):,}")
print(f"  products with >=1 value  {len(set(r[0] for r in nutrients)):,}")
print(f"  of these schema 'nutrition' / 'nutriments': "
      f"{sum(1 for r in nutrition if r[4] == 'nutrition'):,} / "
      f"{sum(1 for r in nutrition if r[4] == 'nutriments'):,}")
print(f"  no nutrition facts on package: {sum(1 for r in nutrition if r[3]):,}")
print(f"  'energy' kept (no kJ/kcal key) {energy_only:,}; basis skipped {dict(basis_skip)}")
print(f"  values below 1e-30 set to 0: {TINY[0]:,}")
print(f"  off_nutrition            {len(nutrition):,}")
print(f"  off_ecoscore_adjustment  {len(eco):,}  (Eco-Score block from: {dict(Counter(eco_src))})")
print("  units:", sorted(units.items()))
print("  units without UN/ECE code:", sorted(set(u for (k, u) in units if u not in UNIT_CODE)))
print("  not loaded (keys, values):", skipped.most_common(25))
if DRY:
    sys.exit(0)

conn = psycopg2.connect(**DSN)
cur = conn.cursor()
cur.execute("DROP TABLE IF EXISTS off_nutrient; DROP TABLE IF EXISTS off_nutrition; "
            "DROP TABLE IF EXISTS off_ecoscore_adjustment;")
# the CREATE statements are the ones in schema.sql (nutrition section)
schema_sql = open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read()
cur.execute(schema_sql.split("-- @@NUTRITION-BEGIN@@")[1].split("-- @@NUTRITION-END@@")[0])
copy_rows(cur, "off_nutrient",
          ["code", "nutrient", "value", "unit", "unit_code", "modifier"], nutrients)
copy_rows(cur, "off_nutrition",
          ["code", "basis", "preparation", "no_nutrition_facts"], [r[:4] for r in nutrition])
copy_rows(cur, "off_ecoscore_adjustment",
          ["code", "status", "origins_value", "origins_epi_value",
           "origins_transportation_value", "packaging_value",
           "production_system_value", "threatened_species_value"], eco)
conn.commit()
for t in ("off_nutrient", "off_nutrition", "off_ecoscore_adjustment"):
    cur.execute(f"ANALYZE {t}")
    cur.execute(f"SELECT COUNT(*) FROM {t}")
    print(f"  {t:26} {cur.fetchone()[0]:,}")
conn.commit()
cur.close()
conn.close()
print("[OK] done")
