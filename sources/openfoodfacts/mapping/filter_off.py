# -*- coding: utf-8 -*-
"""Filters the Open Food Facts JSONL full dump down to the DPP-relevant subset.

The full dump (12.5 GB gz) contains 4.6 million products, most of them
with nearly empty records. A product is kept if it has a barcode (GTIN) and at
least one of the two passport features: an Agribalyse match
(ecoscore_data.agribalyse.code, the LCA link) or a structured packaging statement
(packagings, the material information).

Output: off_subset.jsonl (not gzipped), only the required fields.
"""
import gzip
import json
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SRC = "off.jsonl.gz"
DST = "off_subset.jsonl"

# Fields kept; images, raw texts and history are not needed for the passport.
KEEP = [
    "code", "product_name", "brands", "brands_tags", "quantity",
    "product_quantity", "product_quantity_unit",
    "categories_tags", "labels_tags", "origins_tags",
    "manufacturing_places", "manufacturing_places_tags",
    "countries_tags", "emb_codes", "emb_codes_tags",
    "ingredients_text", "ingredients_tags", "ingredients_n",
    "allergens_tags", "traces_tags",
    "packagings", "packaging_recycling_tags",
    "nutriscore_grade", "nova_group",
    "ecoscore_grade", "ecoscore_score", "ecoscore_data",
    "nutriments", "lang", "last_modified_t",
]

# fields taken from ecoscore_data.agribalyse (the LCA payload)
AGB_KEEP = [
    "code", "agribalyse_food_code", "agribalyse_proxy_food_code",
    "name_fr", "name_en", "dqr",
    "co2_agriculture", "co2_processing", "co2_packaging",
    "co2_transportation", "co2_distribution", "co2_consumption",
    "co2_total", "ef_agriculture", "ef_processing", "ef_packaging",
    "ef_transportation", "ef_distribution", "ef_consumption", "ef_total",
]

n_in = 0
n_out = 0
n_agb = 0
n_pack = 0
n_both = 0

with gzip.open(SRC, "rt", encoding="utf-8", errors="replace") as fin, \
        open(DST, "w", encoding="utf-8") as fout:
    for line in fin:
        n_in += 1
        if n_in % 500000 == 0:
            print(f"  read {n_in:,} / kept {n_out:,}", flush=True)
        try:
            p = json.loads(line)
        except json.JSONDecodeError:
            continue

        code = (p.get("code") or "").strip()
        if not code:
            continue

        ed = p.get("ecoscore_data") or {}
        agb = ed.get("agribalyse") if isinstance(ed, dict) else None
        has_agb = bool(isinstance(agb, dict) and agb.get("code"))
        packs = p.get("packagings")
        has_pack = bool(isinstance(packs, list) and packs)

        if not (has_agb or has_pack):
            continue

        n_agb += has_agb
        n_pack += has_pack
        n_both += (has_agb and has_pack)

        out = {k: p[k] for k in KEEP if k in p and k != "ecoscore_data"}
        # boil ecoscore_data down to the Agribalyse payload + score
        slim = {}
        if isinstance(ed, dict):
            if isinstance(agb, dict):
                slim["agribalyse"] = {k: agb[k] for k in AGB_KEEP if k in agb}
            for k in ("grade", "score", "status"):
                if k in ed:
                    slim[k] = ed[k]
            adj = ed.get("adjustments")
            if isinstance(adj, dict):
                # only the key figures, not the 60 country matrices
                oi = adj.get("origins_of_ingredients") or {}
                pk = adj.get("packaging") or {}
                pr = adj.get("production_system") or {}
                slim["adj"] = {
                    "origins_value": oi.get("value"),
                    "origins_epi_score": oi.get("epi_score"),
                    "origins_transportation_score": oi.get("transportation_score"),
                    "packaging_value": pk.get("value"),
                    "packaging_score": pk.get("score"),
                    "production_value": pr.get("value"),
                }
        if slim:
            out["ecoscore_data"] = slim

        fout.write(json.dumps(out, ensure_ascii=False) + "\n")
        n_out += 1

print("=" * 70)
print(f"read              {n_in:,}")
print(f"kept              {n_out:,}")
print(f"  with Agribalyse {n_agb:,}")
print(f"  with packagings {n_pack:,}")
print(f"  with both       {n_both:,}")
print("=" * 70)
