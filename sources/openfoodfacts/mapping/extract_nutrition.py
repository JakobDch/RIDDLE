# -*- coding: utf-8 -*-
"""Extract nutrition facts and Eco-Score adjustments for the products already loaded.

The product set of the endpoint is the one of the 2026-07-29 dump (494,984
barcodes in off_product). This script streams the 2026-11-04 dump revision and
keeps, for exactly those barcodes:

  * the nutrition facts in both schemas Open Food Facts uses in 2026:
      - `nutrition.aggregated_set` (current schema; records edited since the
        2026 schema migration): basis (`per`), preparation and per nutrient
        value, unit, source (packaging / estimate / ...) and modifier,
        plus `nutrition.no_nutrition_data_on_packaging`;
      - legacy `nutriments`: every key ending in `_100g` (normalised value per
        100 g / 100 ml) and the matching `<nutrient>_unit`;
    in the 2026-11-04 dump a record has one or the other,
  * `nutrition_data_per`, `nutrition_data_prepared_per`, `no_nutrition_data`,
  * the Eco-Score status and adjustments. Open Food Facts renamed the
    Eco-Score to "Green-Score" in 2025: the block is `environmental_score_data`
    in current dumps and `ecoscore_data` in records not recomputed since. The
    first is preferred, the second used as fallback; the source key is kept.

The dump is read as gzip stream; nothing unzipped is written to disk.

Usage:
    python -I extract_nutrition.py <dump.jsonl.gz> <codes.txt> <out.jsonl> <stats.json>

codes.txt: one barcode per line (SELECT code FROM off_product).
"""
import gzip
import hashlib
import json
import sys
from collections import Counter

try:
    import orjson
    loads = orjson.loads
except ImportError:  # pragma: no cover
    loads = json.loads

SRC, CODES, DST, STATS = sys.argv[1:5]

codes = set(l.strip() for l in open(CODES, encoding="utf-8") if l.strip())
print(f"barcodes to look up: {len(codes):,}", flush=True)


def adj_block(d):
    """Eco-Score status + bonus/malus figures (country-independent 'world' entry
    where the source gives a per-country matrix)."""
    if not isinstance(d, dict):
        return None
    a = d.get("adjustments") if isinstance(d.get("adjustments"), dict) else {}
    oi = a.get("origins_of_ingredients") if isinstance(a.get("origins_of_ingredients"), dict) else {}
    pk = a.get("packaging") if isinstance(a.get("packaging"), dict) else {}
    pr = a.get("production_system") if isinstance(a.get("production_system"), dict) else {}
    ts = a.get("threatened_species") if isinstance(a.get("threatened_species"), dict) else {}

    def world(m):
        return m.get("world") if isinstance(m, dict) else None

    return {
        "status": d.get("status"),
        "origins_epi_value": oi.get("epi_value"),
        "origins_epi_score": oi.get("epi_score"),
        "origins_transportation_value": world(oi.get("transportation_values")),
        "origins_transportation_score": world(oi.get("transportation_scores")),
        "origins_value": world(oi.get("values")),
        "packaging_value": pk.get("value"),
        "packaging_score": pk.get("score"),
        "production_system_value": pr.get("value"),
        "threatened_species_value": ts.get("value"),
        "score": d.get("score"),
    }


n_in = n_bad = n_found = n_dup = 0
seen = set()
key_n = Counter()          # products (found) with a numeric value per *_100g key
unit_n = Counter()         # (nutrient, label unit)
basis_n = Counter()
eco_src = Counter()
eco_status = Counter()
with_nutr = 0
with_agg = 0
schema_n = Counter()
agg_n = Counter()           # (nutrient, source) in nutrition.aggregated_set
agg_basis = Counter()

sha = hashlib.sha256()


class HashingReader:
    def __init__(self, f):
        self.f = f

    def read(self, n=-1):
        b = self.f.read(n)
        sha.update(b)
        return b

    def readinto(self, buf):  # pragma: no cover
        b = self.read(len(buf))
        buf[:len(b)] = b
        return len(b)


raw = open(SRC, "rb")
gz = gzip.GzipFile(fileobj=HashingReader(raw))
with open(DST, "w", encoding="utf-8") as fout:
    for line in gz:
        n_in += 1
        if n_in % 250000 == 0:
            print(f"  read {n_in:,} / found {n_found:,}", flush=True)
        try:
            p = loads(line)
        except Exception:  # noqa: BLE001
            n_bad += 1
            continue
        code = str(p.get("code") or "").replace("\x00", "").strip()
        if code not in codes:
            continue
        if code in seen:
            n_dup += 1
            continue
        seen.add(code)
        n_found += 1

        nut = p.get("nutriments") if isinstance(p.get("nutriments"), dict) else {}
        keep = {}
        for k, v in nut.items():
            if k.endswith("_100g") and isinstance(v, (int, float)) and not isinstance(v, bool):
                keep[k] = v
        for k in list(keep):
            base = k[:-5]
            u = nut.get(base + "_unit")
            if isinstance(u, str):
                keep[base + "_unit"] = u
                unit_n[(base, u)] += 1
            key_n[base] += 1
        if any(k.endswith("_100g") for k in keep):
            with_nutr += 1

        nset = None
        nn = p.get("nutrition")
        if isinstance(nn, dict):
            a = nn.get("aggregated_set")
            nset = {"aggregated_set": a if isinstance(a, dict) else None,
                    "no_nutrition_data_on_packaging": nn.get("no_nutrition_data_on_packaging")}
            if isinstance(a, dict):
                schema_n["nutrition"] += 1
                for k, v in (a.get("nutrients") or {}).items():
                    if isinstance(v, dict):
                        agg_n[(k, v.get("source"))] += 1
                if a.get("nutrients"):
                    with_agg += 1
                agg_basis[(a.get("per"), a.get("preparation"))] += 1

        eco = None
        src = None
        for key in ("environmental_score_data", "ecoscore_data"):
            if isinstance(p.get(key), dict):
                eco = adj_block(p[key])
                src = key
                break
        eco_src[src] += 1
        if eco:
            eco_status[eco.get("status")] += 1

        out = {
            "code": code,
            "nutriments": keep,
            "nutrition": nset,
            "nutrition_data_per": p.get("nutrition_data_per"),
            "nutrition_data_prepared_per": p.get("nutrition_data_prepared_per"),
            "no_nutrition_data": p.get("no_nutrition_data"),
            "eco_source": src,
            "eco": eco,
            "ecoscore_score_top": p.get("environmental_score_score", p.get("ecoscore_score")),
            "last_modified_t": p.get("last_modified_t"),
        }
        basis_n[(out["nutrition_data_per"], out["no_nutrition_data"])] += 1
        fout.write(json.dumps(out, ensure_ascii=False) + "\n")

# read any trailing bytes so the checksum covers the whole file
while True:
    b = raw.read(1 << 20)
    if not b:
        break
    sha.update(b)
raw.close()

stats = {
    "lines": n_in, "bad_json": n_bad, "found": n_found,
    "duplicate_lines_for_found_codes": n_dup,
    "not_found": len(codes) - n_found,
    "found_with_any_100g_value": with_nutr,
    "found_with_aggregated_nutrients": with_agg,
    "aggregated_set_basis": {f"{a}|{b}": c for (a, b), c in agg_basis.most_common()},
    "aggregated_nutrients": {f"{a}|{b}": c for (a, b), c in agg_n.most_common()},
    "sha256_gz": sha.hexdigest(),
    "key_products": dict(key_n.most_common()),
    "units": {f"{a}|{b}": c for (a, b), c in unit_n.most_common()},
    "basis": {f"{a}|{b}": c for (a, b), c in basis_n.most_common()},
    "eco_source": {str(k): v for k, v in eco_src.items()},
    "eco_status": {str(k): v for k, v in eco_status.items()},
}
json.dump(stats, open(STATS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in stats.items() if not isinstance(v, dict)}, indent=1))
