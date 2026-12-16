# -*- coding: utf-8 -*-
"""Loads the Catena-X IRS test data into Postgres.

Source: CX_Testdata_v1.7.0_PartInstance-reduced.json (494 twins / 9 BPNs)
        CX_Testdata_v.1.7.0_PartType.json            (43 twins / 13 BPNs)
from eclipse-tractusx/item-relationship-service, Apache-2.0.

The JSON structure is:
    { "policies": {...},
      "https://catenax.io/schema/TestDataContainer/1.0.0": [
          { "catenaXId": "urn:uuid:...", "bpnl": "BPNL...",
            "urn:samm:io.catenax.serial_part:3.0.0#SerialPart": [ {...} ],
            "urn:samm:...#SingleLevelBomAsBuilt": [ {...} ], ... } ] }

A twin carries a list of payloads per aspect (in practice almost always
exactly one). The nested samm collections are normalised into tables of their
own -- see the header of schema.sql.

This module loads seven aspects (SerialPart, Batch, JustInSequencePart,
PartAsSpecified, PartAsPlanned, SingleLevelBomAsBuilt, SingleLevelUsageAsBuilt)
and then calls build_aspects.load() for the remaining 16 aspect types of the
two files (schema_aspects.sql).
"""
import json
import os
import re
import sys

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
DSN = dict(host="127.0.0.1", port=55432, dbname="catena_x",
           user="riddle", password="riddle")

CONTAINER = "https://catenax.io/schema/TestDataContainer/1.0.0"

FILES = [
    ("CX_Testdata_v1.7.0_PartInstance-reduced.json", "PartInstance"),
    ("CX_Testdata_v.1.7.0_PartType.json", "PartType"),
]


def aspect(twin, name):
    """Returns the first payload of aspect <name>, or None."""
    for k, v in twin.items():
        if k.endswith("#" + name) and isinstance(v, list) and v:
            return v[0]
    return None


def ts(v):
    """Cleans ISO timestamps; empty strings -> None."""
    if not v or not isinstance(v, str):
        return None
    return v.strip() or None


def txt(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def parse():
    """Reads both source files; returns a dict table -> list of row tuples
    (column order as in schema.sql)."""
    twins, serial, locid, sites, partclass = [], [], [], [], []
    bom, usage, batch, jis, pas, pap = [], [], [], [], [], []

    for fname, tag in FILES:
        path = os.path.join(DATA, fname)
        if not os.path.exists(path):
            print(f"   [SKIP] {fname} missing")
            continue
        doc = json.load(open(path, encoding="utf-8"))
        for tw in doc.get(CONTAINER, []):
            cid = tw.get("catenaXId")
            if not cid:
                continue
            twins.append((cid, tw.get("bpnl"), tag))

            # SerialPart / Batch / JustInSequencePart: same basic structure
            for name, sink in (("SerialPart", serial), ("Batch", batch),
                               ("JustInSequencePart", jis)):
                p = aspect(tw, name)
                if not p:
                    continue
                mi = p.get("manufacturingInformation") or {}
                pti = p.get("partTypeInformation") or {}
                row = [cid, ts(mi.get("date")), txt(mi.get("country")),
                       txt(pti.get("manufacturerPartId")),
                       txt(pti.get("customerPartId")),
                       txt(pti.get("nameAtManufacturer"))]
                if name == "SerialPart":
                    # SerialPart additionally has itemVersion and nameAtCustomer
                    sink.append((cid, txt(p.get("itemVersion")),
                                 ts(mi.get("date")), txt(mi.get("country")),
                                 txt(pti.get("manufacturerPartId")),
                                 txt(pti.get("customerPartId")),
                                 txt(pti.get("nameAtManufacturer")),
                                 txt(pti.get("nameAtCustomer"))))
                elif name == "Batch":
                    # Batch also carries itemVersion
                    sink.append(tuple(row) + (txt(pti.get("nameAtCustomer")),
                                              txt(p.get("itemVersion"))))
                else:
                    # JustInSequencePart also carries nameAtCustomer
                    sink.append(tuple(row) + (txt(pti.get("nameAtCustomer")),))

                # localIdentifiers (samm-c:Set) -- also batchId/jisNumber
                for li in p.get("localIdentifiers") or []:
                    k = txt(li.get("key"))
                    if k:
                        locid.append((cid, k, txt(li.get("value"))))
                # manufacturingInformation.sites (samm-c:Set)
                for st in mi.get("sites") or []:
                    sid = txt(st.get("catenaXsiteId"))
                    if sid:
                        sites.append((cid, sid, txt(st.get("function"))))
                # partTypeInformation.partClassification (samm-c:Set)
                for pc in pti.get("partClassification") or []:
                    partclass.append((cid, txt(pc.get("classificationStandard")),
                                      txt(pc.get("classificationID")),
                                      txt(pc.get("classificationDescription"))))

            # PartAsSpecified: own structure (owner view, see schema.sql)
            p = aspect(tw, "PartAsSpecified")
            if p:
                pti = p.get("partTypeInformation") or {}
                vp = p.get("validityPeriod") or {}
                # partClassification: one {"key": "<own BPNL>:PartFamily",
                # "value": ...} entry per twin in the test data
                fam = [txt(c.get("value")) for c in pti.get("partClassification") or []
                       if str(c.get("key", "")).endswith(":PartFamily")]
                pas.append((cid, txt(pti.get("ownerPartId")),
                            txt(pti.get("partVersion")),
                            txt(pti.get("itemCategory")),
                            txt(pti.get("nameAtOwner")),
                            txt(pti.get("partDescription")),
                            ts(vp.get("validFrom")), ts(vp.get("validTo")),
                            fam[0] if fam else None))

            # PartAsPlanned: part-type view (PartType file)
            p = aspect(tw, "PartAsPlanned")
            if p:
                pti = p.get("partTypeInformation") or {}
                pap.append((cid, txt(pti.get("manufacturerPartId")),
                            txt(pti.get("nameAtManufacturer")),
                            txt(pti.get("classification"))))

            # bill of materials: the federation edge
            p = aspect(tw, "SingleLevelBomAsBuilt")
            if p:
                for ci in p.get("childItems") or []:
                    child = txt(ci.get("catenaXId"))
                    if not child:
                        continue
                    q = ci.get("quantity") or {}
                    bom.append((cid, child, q.get("value"), txt(q.get("unit")),
                                ci.get("hasAlternatives"),
                                txt(ci.get("businessPartner")),
                                ts(ci.get("createdOn")),
                                ts(ci.get("lastModifiedOn"))))

            # reverse direction
            p = aspect(tw, "SingleLevelUsageAsBuilt")
            if p:
                for pi in p.get("parentItems") or []:
                    parent = txt(pi.get("catenaXId"))
                    if not parent:
                        continue
                    q = pi.get("quantity") or {}
                    usage.append((cid, parent, q.get("value"), txt(q.get("unit")),
                                  txt(pi.get("businessPartner")),
                                  ts(pi.get("createdOn")),
                                  ts(pi.get("lastModifiedOn")),
                                  pi.get("isOnlyPotentialParent")))

    return dict(cx_twin=twins, cx_serial_part=serial, cx_batch=batch,
                cx_jis_part=jis, cx_part_as_specified=pas,
                cx_part_as_planned=pap, cx_local_identifier=locid,
                cx_manufacturing_site=sites, cx_part_classification=partclass,
                cx_bom_edge=bom, cx_usage_edge=usage)


def main():
    rows = parse()
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()

    ddl = open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read()
    for t in reversed(re.findall(r"CREATE TABLE (\w+)", ddl)):
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(ddl)
    conn.commit()
    print("[OK] schema created")

    def ins(sql, rows, dedup_on=None):
        """Inserts; optionally deduplicates on the key first."""
        if dedup_on is not None:
            seen, out = set(), []
            for r in rows:
                k = tuple(r[i] for i in dedup_on)
                if k not in seen:
                    seen.add(k)
                    out.append(r)
            rows = out
        if rows:
            execute_batch(cur, sql, rows, 1000)
        return len(rows)

    n = {}
    n["cx_twin"] = ins("INSERT INTO cx_twin VALUES (%s,%s,%s)", rows["cx_twin"], (0,))
    n["cx_serial_part"] = ins(
        "INSERT INTO cx_serial_part VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows["cx_serial_part"], (0,))
    n["cx_batch"] = ins(
        "INSERT INTO cx_batch VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows["cx_batch"], (0,))
    n["cx_jis_part"] = ins(
        "INSERT INTO cx_jis_part VALUES (%s,%s,%s,%s,%s,%s,%s)", rows["cx_jis_part"], (0,))
    n["cx_part_as_specified"] = ins(
        "INSERT INTO cx_part_as_specified VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        rows["cx_part_as_specified"], (0,))
    n["cx_part_as_planned"] = ins(
        "INSERT INTO cx_part_as_planned VALUES (%s,%s,%s,%s)",
        rows["cx_part_as_planned"], (0,))
    n["cx_local_identifier"] = ins(
        "INSERT INTO cx_local_identifier VALUES (%s,%s,%s)", rows["cx_local_identifier"], (0, 1))
    n["cx_manufacturing_site"] = ins(
        "INSERT INTO cx_manufacturing_site VALUES (%s,%s,%s)", rows["cx_manufacturing_site"], (0, 1))
    n["cx_part_classification"] = ins(
        "INSERT INTO cx_part_classification VALUES (%s,%s,%s,%s)",
        rows["cx_part_classification"])
    n["cx_bom_edge"] = ins(
        "INSERT INTO cx_bom_edge VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows["cx_bom_edge"], (0, 1))
    n["cx_usage_edge"] = ins(
        "INSERT INTO cx_usage_edge VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows["cx_usage_edge"], (0, 1))
    conn.commit()

    # Remaining 16 aspect types + two collections of the aspects above:
    # generic loader, see build_aspects.py.
    import build_aspects
    n.update(build_aspects.load(cur))
    conn.commit()


    # derive participants from the BPNs that occur (no master data in the source)
    cur.execute("""
        INSERT INTO cx_business_partner (bpnl, twin_count, is_supplier, is_customer)
        SELECT b.bpnl,
               (SELECT COUNT(*) FROM cx_twin t WHERE t.bpnl = b.bpnl),
               EXISTS (SELECT 1 FROM cx_bom_edge e WHERE e.business_partner = b.bpnl),
               EXISTS (SELECT 1 FROM cx_bom_edge e JOIN cx_twin t
                       ON t.catenax_id = e.parent_id WHERE t.bpnl = b.bpnl)
        FROM (SELECT DISTINCT bpnl FROM cx_twin WHERE bpnl IS NOT NULL
              UNION SELECT DISTINCT business_partner FROM cx_bom_edge
              WHERE business_partner IS NOT NULL
              -- also partners named only on as-planned BoM lines
              -- (BPNL50096894aNXY); isSupplier/isCustomer stay as-built
              UNION SELECT DISTINCT business_partner FROM cx_bom_as_planned_edge
              WHERE business_partner IS NOT NULL) b
    """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM cx_business_partner")
    n["cx_business_partner"] = cur.fetchone()[0]

    total = 0
    for t, c in sorted(n.items()):
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        real = cur.fetchone()[0]
        total += real
        print(f"   {t:26s} {real:>7,}")
    print(f"\n[OK] total {total:,} rows")

    cur.execute("ANALYZE")
    conn.commit()
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
