# -*- coding: utf-8 -*-
"""Measures the operator overlap between npd, nsta and bsee.

The three offshore datasets share no key; the only link is the group
(corporate) name. A plain token match overestimates the overlap (49 % instead
of 36 %) with false hits such as

    NATIONAL GRID PLC        <-> BRITISH NATIONAL OIL CORPORATION   ("national")
    APACHE CORPORATION       <-> LUKOIL Overseas North Shelf AS     ("shelf")
    Century Offshore Management <-> DOF Management AS               ("management")

so names are matched against a hand-curated list of group brands. The overlap
supports federated questions such as "Which groups operate on both sides of
the median line?", the non-overlap supports anti-join questions.

Usage:  python operator_overlap.py
"""
import json, os, re, sys, zipfile, csv, io

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
DS = os.path.abspath(os.path.join(HERE, "..", ".."))

# Group brands, maintained by hand: an automatic derivation would produce the
# false hits listed above.
BRANDS = """
equinor statoil shell bp exxonmobil esso mobil chevron texaco conocophillips
conoco phillips total totalenergies elf eni agip wintershall repsol lundin
aker maersk dong centrica spirit talisman marathon murphy hess apache anadarko
devon chrysaor harbour neptune dana premier tullow cairn capricorn serica
enquest ithaca noble occidental petrobras cnooc cnr suncor idemitsu inpex
gdf engie rwe omv pgnig lotos bayerngas vng dno faroe edison svenska concedo
petoro woodside bhp santos ineos perenco taqa oranje nassau dyas kufpec sasol
ashland monsanto mesa oryx placid tricentrol burlington amerada amoco arco
richfield unocal kerr mcgee vaalco fieldwood talos byron llog ridgewood
hilcorp walter stone cox arena spirit
""".split()


def brands(name):
    t = " " + re.sub(r"[^a-z0-9]+", " ", str(name).lower()) + " "
    return {b for b in BRANDS if f" {b} " in t or b in t.replace(" ", "")}


def npd_companies():
    """Company names from the frozen npd dump (INSERT-based, 2013)."""
    z = zipfile.ZipFile(os.path.join(DS, "npd", "data.zip"))
    d = z.read("data/npd.psql").decode("utf8", "replace")
    m = re.search(r'INSERT INTO "company" VALUES (.*?)(?=INSERT INTO|\Z)', d, re.S)
    return sorted(set(re.findall(r"\('([^']*)'", m.group(1)))) if m else []


def nsta_groups():
    """Corporate groups from the NSTA layers (SUBOPGRP)."""
    p = os.path.join(DS, "nsta", "data", "wellbore_tophole_wgs84.json")
    j = json.load(open(p, encoding="utf-8"))
    return sorted({r["SUBOPGRP"] for r in j["rows"]
                   if r.get("SUBOPGRP") and r["SUBOPGRP"] != "No Data Available"})


def bsee_companies():
    """Company names from the BSEE boreholes."""
    z = zipfile.ZipFile(os.path.join(DS, "bsee", "data", "borehole.zip"))
    d = z.read("BoreholeRawData/mv_boreholes_all.txt").decode("latin1")
    return sorted({r["COMPANY_NAME"] for r in csv.DictReader(io.StringIO(d))
                   if r.get("COMPANY_NAME")})


def overlap(a, b, la, lb):
    A = {x: brands(x) for x in a}
    B = {y: brands(y) for y in b}
    pairs = []
    for x, bx in A.items():
        if not bx:
            continue
        hits = sorted({y for y, by in B.items() if by & bx})
        if hits:
            pairs.append((x, sorted(bx), hits))
    pct = len(pairs) / len(a) * 100 if a else 0.0
    print(f"\n{la} -> {lb}:  {len(pairs)}/{len(a)} = {pct:.0f} %")
    return pairs


if __name__ == "__main__":
    npd, nsta, bsee = npd_companies(), nsta_groups(), bsee_companies()
    print("=" * 78)
    print("OPERATOR OVERLAP  npd (2013) / nsta (UK) / bsee (US)")
    print("=" * 78)
    print(f"npd  companies       : {len(npd)}")
    print(f"nsta corporate groups: {len(nsta)}")
    print(f"bsee companies       : {len(bsee)}")

    p_nsta_npd = overlap(nsta, npd, "nsta", "npd")
    p_nsta_bsee = overlap(nsta, bsee, "nsta", "bsee")
    p_bsee_npd = overlap(bsee, npd, "bsee", "npd")

    in_npd = {x for x, _, _ in p_nsta_npd}
    in_bsee = {x for x, _, _ in p_nsta_bsee}
    tri = sorted(in_npd & in_bsee)
    print("\n" + "-" * 78)
    print(f"Present in ALL THREE sources: {len(tri)} groups")
    for t in tri:
        print("   ", t)
    print("-" * 78)
    print("Note: the matching is name-based and therefore error-prone.")
