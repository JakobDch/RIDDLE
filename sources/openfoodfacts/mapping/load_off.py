# -*- coding: utf-8 -*-
"""Loads the filtered Open Food Facts subset, normalised, into Postgres."""
import json
import os
import sys

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "off_subset.jsonl")
DSN = dict(host="127.0.0.1", port=55432, dbname="openfoodfacts",
           user="riddle", password="riddle")

# Mapping of the Agribalyse phases to ORIONT LCStage individuals.
# ORIONT defines 7 stages (PEFCR + 2 of its own). Four fit directly; the two
# source phases transportation and distribution fall onto the same ORIONT stage
# (a granularity conflict, kept as is; see ../MODELING.md).
# `packaging` has no counterpart: in PEF packaging is not a life cycle phase but
# a material contribution across several phases. An eighth stage would break
# ORIONT's PEF conformity, so lc_stage stays NULL.
PHASE_TO_LCSTAGE = {
    "agriculture":    "Raw material acquisition",
    "processing":     "Manufacturing",
    "transportation": "Installation/distribution/retail",
    "distribution":   "Installation/distribution/retail",
    "consumption":    "Use",
    "packaging":      None,
}
# 'total' is an aggregate row over all phases, not a phase.
PHASES = list(PHASE_TO_LCSTAGE) + ["total"]

UNITS = {"co2": "kg CO2 eq/kg", "ef": "mPt/kg"}


def num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    # OFF occasionally contains extreme double values as placeholders
    if f != f or abs(f) > 1e30:
        return None
    return f


def txt(v):
    if v is None:
        return None
    # NUL bytes occur in the crowd-sourced free-text fields and
    # cannot be stored in Postgres.
    s = str(v).replace("\x00", "").strip()
    return s or None


def tag(v):
    """Like txt(), but for taxonomy tags: strip NUL, never None."""
    return str(v).replace("\x00", "").strip()


def slug(s):
    return str(s).replace("\x00", "").strip().lower().replace(" ", "-")[:250]


conn = psycopg2.connect(**DSN)
cur = conn.cursor()

# off_nutrient / off_nutrition / off_ecoscore_adjustment (schema.sql) are
# filled by load_nutrition.py and must be reloaded after this.
for t in ["off_nutrient", "off_nutrition", "off_ecoscore_adjustment",
          "off_agribalyse_link", "off_lcia_result", "off_ingredient",
          "off_allergen", "off_country", "off_origin", "off_label",
          "off_category", "off_packaging", "off_product_brand",
          "off_brand", "off_product"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read())
conn.commit()
print("[OK] Schema created")

products, brands, pbrands, packs = [], {}, set(), []
cats, labels, origins, countries, allergens, ingredients = set(), set(), set(), set(), set(), set()
lcia, agb_links = [], []

seen = set()
n = 0
with open(SRC, encoding="utf-8") as f:
    for line in f:
        n += 1
        p = json.loads(line)
        code = txt(p.get("code"))
        if not code or code in seen:
            continue
        seen.add(code)

        products.append((
            code, txt(p.get("product_name")), txt(p.get("lang")),
            txt(p.get("brands")), txt(p.get("quantity")),
            num(p.get("product_quantity")), txt(p.get("product_quantity_unit")),
            txt(p.get("ingredients_text")),
            int(p["ingredients_n"]) if str(p.get("ingredients_n", "")).isdigit() else None,
            txt(p.get("manufacturing_places")), txt(p.get("emb_codes")),
            txt(p.get("nutriscore_grade")),
            int(p["nova_group"]) if isinstance(p.get("nova_group"), int) else None,
            txt(p.get("ecoscore_grade")),
            int(p["ecoscore_score"]) if isinstance(p.get("ecoscore_score"), int) else None,
            p.get("last_modified_t") if isinstance(p.get("last_modified_t"), int) else None,
        ))

        for bt in (p.get("brands_tags") or []):
            bt = slug(bt)
            if not bt:
                continue
            brands.setdefault(bt, bt.replace("-", " "))
            pbrands.add((code, bt))

        for i, pk in enumerate(p.get("packagings") or []):
            if not isinstance(pk, dict):
                continue
            packs.append((
                code, i, txt(pk.get("material")), txt(pk.get("shape")),
                txt(pk.get("recycling")), num(pk.get("number_of_units")),
                num(pk.get("weight_measured")),
                num(pk.get("quantity_per_unit_value")),
                txt(pk.get("quantity_per_unit_unit")),
                pk.get("food_contact") if isinstance(pk.get("food_contact"), int) else None,
            ))

        for field, sink in (("categories_tags", cats), ("labels_tags", labels),
                            ("origins_tags", origins), ("countries_tags", countries),
                            ("ingredients_tags", ingredients)):
            for t in (p.get(field) or []):
                v = tag(t)
                if v:
                    sink.add((code, v))
        for t in (p.get("allergens_tags") or []):
            v = tag(t)
            if v:
                allergens.add((code, v, False))
        for t in (p.get("traces_tags") or []):
            v = tag(t)
            if v:
                allergens.add((code, v, True))

        ed = p.get("ecoscore_data") or {}
        ag = ed.get("agribalyse") or {}
        if ag.get("code"):
            exact = ag.get("agribalyse_food_code")
            agb_links.append((
                code, str(ag["code"]), not bool(exact),
                txt(ag.get("name_fr")), num(ag.get("dqr")),
            ))
            for ind in ("co2", "ef"):
                for ph in PHASES:
                    v = num(ag.get(f"{ind}_{ph}"))
                    if v is None:
                        continue
                    lcia.append((
                        code, ind, ph,
                        PHASE_TO_LCSTAGE.get(ph),  # None for packaging and total
                        v, UNITS[ind],
                    ))

print(f"[OK] {n:,} rows read, {len(products):,} products")

def ins(sqlq, rows, label):
    if not rows:
        print(f"  {label:26} 0")
        return
    execute_batch(cur, sqlq, list(rows), page_size=5000)
    conn.commit()
    print(f"  {label:26} {len(rows):,}")

ins("INSERT INTO off_product VALUES (" + ",".join(["%s"] * 16) + ")", products, "off_product")
ins("INSERT INTO off_brand VALUES (%s,%s)", list(brands.items()), "off_brand")
ins("INSERT INTO off_product_brand VALUES (%s,%s)", pbrands, "off_product_brand")
ins("INSERT INTO off_packaging VALUES (" + ",".join(["%s"] * 10) + ")", packs, "off_packaging")
ins("INSERT INTO off_category VALUES (%s,%s)", cats, "off_category")
ins("INSERT INTO off_label VALUES (%s,%s)", labels, "off_label")
ins("INSERT INTO off_origin VALUES (%s,%s)", origins, "off_origin")
ins("INSERT INTO off_country VALUES (%s,%s)", countries, "off_country")
ins("INSERT INTO off_allergen VALUES (%s,%s,%s)", allergens, "off_allergen")
ins("INSERT INTO off_ingredient VALUES (%s,%s)", ingredients, "off_ingredient")
ins("INSERT INTO off_lcia_result VALUES (%s,%s,%s,%s,%s,%s)", lcia, "off_lcia_result")
ins("INSERT INTO off_agribalyse_link VALUES (%s,%s,%s,%s,%s)", agb_links, "off_agribalyse_link")

cur.close()
conn.close()
print("[OK] done")
