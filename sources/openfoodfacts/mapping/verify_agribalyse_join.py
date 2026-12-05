# -*- coding: utf-8 -*-
"""Checks the link openfoodfacts -> agribalyse against the source files.

The link is measured against ../../agribalyse/data/agribalyse_synthese.csv
(column 'Code AGB'; obtained as described in ../../agribalyse/data/DOWNLOAD.md),
in the same way as the offshore overlap in ../../_shared/offshore/. The output also
reports how much does not match, since incomplete joins are anti-join cases of the
benchmark.
"""
import csv
import os
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
AGB = os.path.normpath(os.path.join(
    HERE, "..", "..", "agribalyse", "data", "agribalyse_synthese.csv"))
PG = dict(host="127.0.0.1", port=55432, dbname="openfoodfacts",
          user="riddle", password="riddle")

# Agribalyse
agb = {}
with open(AGB, encoding="utf-8", errors="replace", newline="") as f:
    r = csv.DictReader(f)
    key = r.fieldnames[0]          # 'Code AGB'
    namecol = "Nom du Produit en Français"
    for row in r:
        c = (row.get(key) or "").strip()
        if c:
            agb[c] = (row.get(namecol) or "").strip()

print(f"agribalyse_synthese.csv : {len(agb):,} reference products")

# OFF
conn = psycopg2.connect(**PG)
cur = conn.cursor()
cur.execute("SELECT agb_code, COUNT(*), SUM(CASE WHEN is_proxy THEN 1 ELSE 0 END) "
            "FROM off_agribalyse_link GROUP BY agb_code")
rows = cur.fetchall()

cur.execute("SELECT COUNT(*) FROM off_agribalyse_link")
n_links = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM off_product")
n_prod = cur.fetchone()[0]

hit = [r for r in rows if r[0] in agb]
miss = [r for r in rows if r[0] not in agb]
prod_hit = sum(r[1] for r in hit)
prod_miss = sum(r[1] for r in miss)
proxy = sum(r[2] for r in rows)

print(f"off_product             : {n_prod:,}")
print(f"off_agribalyse_link     : {n_links:,} "
      f"({100.0 * n_links / n_prod:.1f} % of products)")
print()
print("=" * 84)
print("JOIN openfoodfacts.agb_code  ->  agribalyse.'Code AGB'")
print("=" * 84)
print(f"  distinct OFF codes            : {len(rows):,}")
print(f"    of which found in Agribalyse: {len(hit):,} "
      f"({100.0 * len(hit) / max(1, len(rows)):.1f} %)")
print(f"    of which NOT found          : {len(miss):,}")
print()
print(f"  products with resolvable ref. : {prod_hit:,} "
      f"({100.0 * prod_hit / max(1, n_links):.1f} %)")
print(f"  products with dead reference : {prod_miss:,}")
print()
print(f"  PROXY matches (value borrowed): {proxy:,} "
      f"({100.0 * proxy / max(1, n_links):.1f} %)")
print(f"  exact matches                 : {n_links - proxy:,}")

if miss:
    print("\n  Examples of unresolvable codes:")
    for c, n, _ in sorted(miss, key=lambda x: -x[1])[:5]:
        print(f"    {c:>10}  {n:>6,} products")

print("\n  Most used reference products (degree of collision):")
for c, n, p in sorted(hit, key=lambda x: -x[1])[:8]:
    print(f"    {c:>8}  {n:>7,} products  proxy={p:>7,}  {agb[c][:44]}")

# Different products with the same footprint
cur.execute("""
    SELECT l.agb_code, COUNT(DISTINCT p.product_name)
    FROM off_agribalyse_link l JOIN off_product p USING (code)
    WHERE l.is_proxy AND p.product_name IS NOT NULL
    GROUP BY l.agb_code HAVING COUNT(DISTINCT p.product_name) > 1
""")
coll = cur.fetchall()
print(f"\n  Reference products that via PROXY give >1 different real products")
print(f"  the same footprint: {len(coll):,}")
if coll:
    tot = sum(c[1] for c in coll)
    print(f"  affected distinct product names : {tot:,}")

cur.close()
conn.close()
