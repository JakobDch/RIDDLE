# -*- coding: utf-8 -*-
"""Loads Agribalyse, unpivoted, into Postgres."""
import csv, sys, os, re, unicodedata
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(50_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # sources/agribalyse
D = os.path.join(BASE, "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="agribalyse",
           user="riddle", password="riddle")

# EF impact categories: FR column -> (slug, EN name, unit)
# The 16 EF 3.0 categories plus the three climate change sub-indicators and the
# aggregated score. English names and units according to EF 3.0 (JRC).
CATS = {
    "Score unique EF":                    ("ef_single_score", "EF single score", "mPt"),
    "Changement climatique":              ("climate_change", "Climate change", "kg CO2 eq"),
    "Appauvrissement de la couche d'ozone": ("ozone_depletion", "Ozone depletion", "kg CFC-11 eq"),
    "Rayonnements ionisants":             ("ionising_radiation", "Ionising radiation", "kBq U-235 eq"),
    "Formation photochimique d'ozone":    ("photochemical_ozone_formation", "Photochemical ozone formation", "kg NMVOC eq"),
    "Particules fines":                   ("particulate_matter", "Particulate matter", "disease incidence"),
    "Effets toxicologiques sur la santé humaine : substances non-cancérogènes":
        ("human_toxicity_noncancer", "Human toxicity, non-cancer", "CTUh"),
    "Effets toxicologiques sur la santé humaine : substances cancérogènes":
        ("human_toxicity_cancer", "Human toxicity, cancer", "CTUh"),
    "Acidification terrestre et eaux douces":
        ("acidification", "Acidification", "mol H+ eq"),
    "Eutrophisation eaux douces":         ("eutrophication_freshwater", "Eutrophication, freshwater", "kg P eq"),
    "Eutrophisation marine":              ("eutrophication_marine", "Eutrophication, marine", "kg N eq"),
    "Eutrophisation terrestre":           ("eutrophication_terrestrial", "Eutrophication, terrestrial", "mol N eq"),
    "Écotoxicité pour écosystèmes aquatiques d'eau douce":
        ("ecotoxicity_freshwater", "Ecotoxicity, freshwater", "CTUe"),
    "Utilisation du sol":                 ("land_use", "Land use", "dimensionless"),
    "Épuisement des ressources eau":      ("water_use", "Water use", "m3 depriv."),
    "Épuisement des ressources énergétiques":
        ("resource_use_fossils", "Resource use, fossils", "MJ"),
    "Épuisement des ressources minéraux":
        ("resource_use_minerals", "Resource use, minerals and metals", "kg Sb eq"),
    "Changement climatique - émissions biogéniques":
        ("climate_change_biogenic", "Climate change, biogenic", "kg CO2 eq"),
    "Changement climatique - émissions fossiles":
        ("climate_change_fossil", "Climate change, fossil", "kg CO2 eq"),
    "Changement climatique - émissions liées au changement d'affectation des sols":
        ("climate_change_luluc", "Climate change, land use and land use change", "kg CO2 eq"),
}

# Life cycle stages (suffix of the column names in detail_par_etape)
STAGES = {
    "Agriculture":                    ("agriculture", "Agriculture", "Agriculture"),
    "Transformation":                 ("processing", "Transformation", "Processing"),
    "Emballage":                      ("packaging", "Emballage", "Packaging"),
    "Transport":                      ("transport", "Transport", "Transport"),
    "Supermarché et distribution":    ("retail", "Supermarché et distribution", "Retail and distribution"),
    "Consommation":                   ("consumption", "Consommation", "Consumption"),
}

def num(v):
    v = (v or "").strip().replace(",", ".")
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None

def hnorm(h):
    """Header key: the source uses non-breaking spaces before ':' and double
    spaces ('Eutrophisation marine  - ...'); without normalisation these headers
    do not match CATS and three categories would be skipped."""
    return " ".join(h.replace(" ", " ").split())


CATS = {hnorm(k): v for k, v in CATS.items()}


def nz(v):
    v = (v or "").strip()
    return v if v else None

conn = psycopg2.connect(**DSN); cur = conn.cursor()
for t in ["agb_ingredient_impact", "agb_ingredient", "agb_product_stage_impact",
          "agb_product_impact", "agb_stage", "agb_impact_category", "agb_product"]:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
conn.commit()
print("[OK] Schema created")

execute_batch(cur, "INSERT INTO agb_impact_category VALUES (%s,%s,%s,%s)",
              [(s, fr, en, u) for fr, (s, en, u) in CATS.items()], 50)
execute_batch(cur, "INSERT INTO agb_stage VALUES (%s,%s,%s)",
              [(s, fr, en) for fr, (s, _, en) in
               {k: (v[0], v[1], v[2]) for k, v in STAGES.items()}.items()], 20)
conn.commit()
print(f"[OK] categories={len(CATS)}  stages={len(STAGES)}")

# synthese
with open(os.path.join(D, "agribalyse_synthese.csv"), encoding="utf-8-sig", newline="") as f:
    r = csv.reader(f); hdr = next(r); rows = list(r)
idx = {hnorm(h): i for i, h in enumerate(hdr)}

def col(row, name, default=None):
    i = idx.get(name)
    return row[i] if i is not None and i < len(row) else default

prods, impacts = [], []
seen = set()
for row in rows:
    code = nz(col(row, "Code AGB"))
    if not code or code in seen:
        continue
    seen.add(code)
    prods.append((code, nz(col(row, "Code CIQUAL")), nz(col(row, "Groupe d'aliment")),
                  nz(col(row, "Sous-groupe d'aliment")),
                  nz(col(row, "Nom du Produit en Français")), nz(col(row, "LCI Name")),
                  nz(col(row, "code saison")), nz(col(row, "code avion")),
                  nz(col(row, "Livraison")), nz(col(row, "Approche emballage")),
                  nz(col(row, "Préparation")), num(col(row, "DQR")),
                  num(col(row, "Score unique EF"))))
    for fr, (slug, _, _) in CATS.items():
        i = idx.get(fr)
        if i is None or i >= len(row):
            continue
        v = num(row[i])
        if v is not None:
            impacts.append((code, slug, v))

execute_batch(cur, "INSERT INTO agb_product VALUES (" + ",".join(["%s"]*13) + ")",
              prods, 1000)
execute_batch(cur, "INSERT INTO agb_product_impact VALUES (%s,%s,%s)", impacts, 2000)
conn.commit()
print(f"[OK] products={len(prods):,}  product_impacts={len(impacts):,}")

# detail par etape (unpivot)
with open(os.path.join(D, "agribalyse_detail_par_etape.csv"),
          encoding="utf-8-sig", newline="") as f:
    r = csv.reader(f); hdr2 = next(r); rows2 = list(r)
idx2 = {hnorm(h): i for i, h in enumerate(hdr2)}

stage_rows = []
dqr_rows = []
seen2 = set()
for row in rows2:
    i = idx2.get("Code AGB")
    code = nz(row[i]) if i is not None and i < len(row) else None
    if not code:
        continue
    # The stage file writes the codes 1-6 zero-padded ('0001'); the synthesis
    # file, the ingredient file and Open Food Facts use '1'.
    if code not in seen and code.lstrip("0") in seen:
        code = code.lstrip("0")
    j = idx2.get("DQR - Global")
    if j is not None and j < len(row):
        dqr_rows.append((num(row[j]), num(row[idx2["DQR - P"]]), num(row[idx2["DQR - TiR"]]),
                         num(row[idx2["DQR - GR"]]), num(row[idx2["DQR - TeR"]]), code))
    for fr_cat, (slug, _, _) in CATS.items():
        for fr_stage, (sslug, _, _) in STAGES.items():
            hname = f"{fr_cat} - {fr_stage}"
            j = idx2.get(hname)
            if j is None or j >= len(row):
                continue
            v = num(row[j])
            if v is None:
                continue
            k = (code, slug, sslug)
            if k in seen2:
                continue
            seen2.add(k)
            stage_rows.append((code, slug, sslug, v))

execute_batch(cur, "INSERT INTO agb_product_stage_impact VALUES (%s,%s,%s,%s)",
              stage_rows, 5000)
conn.commit()
print(f"[OK] stage_impacts={len(stage_rows):,} (unpivoted from {len(hdr2)} columns)")

# DQR components (stage file only): global DQR at full precision and its four
# criteria P (precision), TiR (time), GR (geography), TeR (technology).
execute_batch(cur, """UPDATE agb_product SET dqr_global = %s, dqr_p = %s, dqr_tir = %s,
                      dqr_gr = %s, dqr_ter = %s WHERE code_agb = %s""", dqr_rows, 1000)
conn.commit()
print(f"[OK] dqr components={len(dqr_rows):,}")

# detail par ingredient
with open(os.path.join(D, "agribalyse_detail_par_ingredient.csv"),
          encoding="utf-8-sig", newline="") as f:
    r = csv.reader(f); hdr3 = next(r); rows3 = list(r)
idx3 = {hnorm(h): i for i, h in enumerate(hdr3)}

def col3(row, *names):
    for n in names:
        i = idx3.get(n)
        if i is not None and i < len(row):
            return row[i]
    return None

ings, ing_imp = [], []
counter = {}
for row in rows3:
    code = nz(col3(row, "Ciqual  AGB", "Code AGB", "Ciqual AGB"))
    if not code:
        continue
    counter[code] = counter.get(code, 0) + 1
    seq = counter[code]
    ings.append((code, seq, nz(col3(row, "Ingredients")),
                 nz(col3(row, "LCI Name")), num(col3(row, "Score unique EF"))))
    for fr, (slug, _, _) in CATS.items():
        i = idx3.get(fr)
        if i is None or i >= len(row):
            continue
        v = num(row[i])
        if v is not None:
            ing_imp.append((code, seq, slug, v))

execute_batch(cur, "INSERT INTO agb_ingredient VALUES (%s,%s,%s,%s,%s)", ings, 2000)
execute_batch(cur, "INSERT INTO agb_ingredient_impact VALUES (%s,%s,%s,%s)", ing_imp, 5000)
conn.commit()
print(f"[OK] ingredients={len(ings):,}  ingredient_impacts={len(ing_imp):,}")

cur.execute("ANALYZE"); conn.commit()
cur.close(); conn.close()
print("[OK] done")
