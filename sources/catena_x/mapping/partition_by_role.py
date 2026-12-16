# -*- coding: utf-8 -*-
"""Splits the Catena-X dataset into four role-based endpoints.

In Catena-X every participant runs its own submodel server, Digital Twin
Registry and EDC control plane. A vehicle manufacturer knows its own bill of
materials (part X consists of supplier part Y); what is inside Y only the
supplier knows. With all 14 BPNs in one table behind one endpoint, the
federation would be visible (the bpnl column) but not structural. The four
role endpoints make it structural.

Role assignment, derived from the as-built graph. Per BPN, the number of
BPN-crossing edges (SingleLevelBomAsBuilt) coming in and going out:

  BPN         sources_from  supplies_to  root parts  -> role
  ...AVTH        140            0          2         OEM (buys only, end product)
  ...AYRE        275          120          3         module/system supplier
  ...B0Q0          0          270          0         raw material (supplies only)
  ...AXS3          0           35          0         raw material
  ...BJTL          0           10          0         components
  ...B5MJ/B2OM/   15/15        5/5         0         components (tier 2)
  ...CSGV/B3NX    10/10       10/10        0         components

"sources_from" = outgoing edges to third-party twins (I build something in),
"supplies_to"  = incoming edges from third-party twins (my part is built in).

Four tiers follow:
  1. oem        -- end product, sources only
  2. tier1      -- modules/systems, sources and supplies
  3. tier2      -- components, mostly supplying
  4. material   -- raw material/cells, supplies only

Limits of the derivation:
  * Five BPNs have no as-built edge at all -- BPNL00000003AZQP, BPNL00000003CML1,
    BPNL00000003CNKC, BPNL00000007OR16 and the literal string "null"; they occur
    only in the PartType file. They default to tier2; nothing in the graph
    places them there.
  * The test-data generator labels the BPNs itself (PartType file,
    VehicleBlueprint). Some labels differ from the graph-derived roles:
      AYRE = BPN_OEM_A        -> here tier1 (it also supplies the OEM AVTH)
      AZQP = BPN_OEM_C        -> here tier2 (default, no edges)
      AXS3 = BPN_SUB_TIER_B   -> here material (supplies only)
      B2OM = BPN_TIER_A, B5MJ = BPN_TIER_B, CSGV = BPN_TIER_C (also BPN_FARM_A)
                              -> here tier2
      OR16 = BPN_NATURAL_RUBBER -> here tier2 (default, no edges)
    Consistent: AVTH = BPN_OEM_B (oem), B0Q0 = BPN_N_TIER_A (material),
    B3NX = BPN_SUB_TIER_A and BJTL = BPN_SUB_TIER_C (tier2), CML1/CNKC =
    BPN_TRACEX_A/B (tier2, default). The graph-derived roles are kept.

Aspect tables (schema_aspects.sql): every aspect table carries catenax_id =
the twin that publishes the aspect and goes with that twin's owner, the same
rule as for the as-built BoM (edge with its parent = publisher) and the
as-built usage (edge with its child):
  * SingleLevelBomAsSpecified, SingleLevelBomAsPlanned: edge with its parent
    (the twin that publishes the bill of materials); the child may belong to
    another partition (only the IRI reference crosses the boundary).
  * SingleLevelUsageAsPlanned: edge with its child (publisher); the parent may
    belong to another partition.
  * all other aspects (passports, product descriptions, dimensions, material
    content, offers, return requests, planned sites, usage customers): with
    the twin they describe.

At the boundary: a BoM edge belongs to the participant that owns the parent
part; all 765 edges can be assigned this way. If an edge points to a
third-party twin, the owner endpoint gets only the edge (the catenaXId
reference), not the attributes of the child; name, manufacturer and sub-BoM
stay with the supplier. "Which cell supplier is in this vehicle" therefore
cannot be answered from a single endpoint.
"""
import os
import re
import sys

import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = dict(host="127.0.0.1", port=55432, dbname="catena_x",
           user="riddle", password="riddle")
ADMIN = dict(host="127.0.0.1", port=55432, dbname="postgres",
             user="riddle", password="riddle")

# Roles, derived from the graph measurement documented above (BPNs without
# as-built edges: default tier2, see docstring).
ROLES = {
    "oem": ["BPNL00000003AVTH"],
    "tier1": ["BPNL00000003AYRE"],
    # "null": a PartType twin in the source carries the literal string "null"
    # as BPNL (not SQL NULL). The twin has no edges and no aspects; it is
    # kept so that the partitioning stays lossless (536 + 1 = 537).
    "tier2": ["BPNL00000003CSGV", "BPNL00000003B3NX", "BPNL00000003B5MJ",
              "BPNL00000003B2OM", "BPNL00000000BJTL", "BPNL00000003CML1",
              "BPNL00000003CNKC", "BPNL00000003AZQP", "BPNL00000007OR16",
              "null"],
    "material": ["BPNL00000003B0Q0", "BPNL00000003AXS3"],
}

# Tables that hang on the twin -> move with the twin to its owner.
# SELECT * + positional INSERT: the column order of the source database must
# equal schema.sql.
TWIN_TABLES = [
    "cx_serial_part", "cx_batch", "cx_jis_part", "cx_part_as_specified",
    "cx_part_as_planned",   # part-type view (PartType file)
    "cx_local_identifier", "cx_manufacturing_site", "cx_part_classification",
]


def main():
    # Optional suffix for a dry run into separate databases
    # (catena_x_<role><suffix>), e.g. to compare a regeneration with the live
    # partitions without dropping databases that running endpoints hold open.
    suffix = sys.argv[1] if len(sys.argv) > 1 else ""
    admin = psycopg2.connect(**ADMIN)
    admin.autocommit = True
    acur = admin.cursor()

    src = psycopg2.connect(**SRC)
    scur = src.cursor()

    ddl = open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read()
    ddl_aspects = open(os.path.join(HERE, "schema_aspects.sql"), encoding="utf-8").read()
    twin_tables = TWIN_TABLES + re.findall(r"CREATE TABLE (\w+)", ddl_aspects)

    print("Roles (derived from the as-built graph, see docstring):")
    for role, bpns in ROLES.items():
        scur.execute("SELECT COUNT(*) FROM cx_twin WHERE bpnl = ANY(%s)", (bpns,))
        print(f"   {role:9s} {len(bpns):2d} BPN(s), {scur.fetchone()[0]:>4} twins")

    for role, bpns in ROLES.items():
        db = f"catena_x_{role}{suffix}"
        acur.execute(f'DROP DATABASE IF EXISTS "{db}"')
        acur.execute(f'CREATE DATABASE "{db}"')

        tgt = psycopg2.connect(host="127.0.0.1", port=55432, dbname=db,
                               user="riddle", password="riddle")
        tcur = tgt.cursor()
        # Remove foreign keys: across endpoint boundaries, references point
        # to twins held by another partition.
        tcur.execute(re.sub(r"\s*REFERENCES cx_twin \(catenax_id\)", "", ddl))
        tcur.execute(re.sub(r"\s*REFERENCES cx_twin \(catenax_id\)", "", ddl_aspects))
        tgt.commit()

        # own twins
        scur.execute("SELECT catenax_id, bpnl, source_file FROM cx_twin "
                     "WHERE bpnl = ANY(%s)", (bpns,))
        twins = scur.fetchall()
        execute_batch(tcur, "INSERT INTO cx_twin VALUES (%s,%s,%s)", twins, page_size=500)
        own = [t[0] for t in twins]

        # aspect tables of the own twins
        counts = {"cx_twin": len(twins)}
        for tbl in twin_tables:
            scur.execute(f"SELECT * FROM {tbl} WHERE catenax_id = ANY(%s)", (own,))
            rows = scur.fetchall()
            if rows:
                ph = ",".join(["%s"] * len(rows[0]))
                execute_batch(tcur, f"INSERT INTO {tbl} VALUES ({ph})", rows, page_size=500)
            counts[tbl] = len(rows)

        # BoM edges belong to the owner of the parent part.
        # The edge is kept completely -- including child_id, which may point
        # to a third-party twin. This is the IRI reference across the
        # boundary; the attributes of the child stay with the supplier.
        scur.execute("""SELECT e.* FROM cx_bom_edge e
                        JOIN cx_twin t ON t.catenax_id = e.parent_id
                        WHERE t.bpnl = ANY(%s)""", (bpns,))
        rows = scur.fetchall()
        if rows:
            execute_batch(tcur, "INSERT INTO cx_bom_edge VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows, page_size=500)
        counts["cx_bom_edge"] = len(rows)

        # usage edges belong to the owner of the child (viewpoint
        # "where is my part built in").
        scur.execute("""SELECT u.* FROM cx_usage_edge u
                        JOIN cx_twin t ON t.catenax_id = u.child_id
                        WHERE t.bpnl = ANY(%s)""", (bpns,))
        rows = scur.fetchall()
        if rows:
            execute_batch(tcur, "INSERT INTO cx_usage_edge VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows, page_size=500)
        counts["cx_usage_edge"] = len(rows)

        # participants: only the own ones plus those traded with
        tcur.execute("""
            INSERT INTO cx_business_partner (bpnl, twin_count, is_supplier, is_customer)
            SELECT b.bpnl,
                   (SELECT COUNT(*) FROM cx_twin t WHERE t.bpnl = b.bpnl),
                   EXISTS (SELECT 1 FROM cx_bom_edge e WHERE e.business_partner = b.bpnl),
                   EXISTS (SELECT 1 FROM cx_bom_edge e JOIN cx_twin t
                           ON t.catenax_id = e.parent_id WHERE t.bpnl = b.bpnl)
            FROM (SELECT DISTINCT bpnl FROM cx_twin WHERE bpnl IS NOT NULL
                  UNION SELECT DISTINCT business_partner FROM cx_bom_edge
                  WHERE business_partner IS NOT NULL
                  UNION SELECT DISTINCT business_partner FROM cx_bom_as_planned_edge
                  WHERE business_partner IS NOT NULL) b
        """)
        tgt.commit()
        tcur.execute("SELECT COUNT(*) FROM cx_business_partner")
        counts["cx_business_partner"] = tcur.fetchone()[0]

        # boundary statistics
        tcur.execute("""SELECT COUNT(*) FROM cx_bom_edge e
                        WHERE NOT EXISTS (SELECT 1 FROM cx_twin t
                                          WHERE t.catenax_id = e.child_id)""")
        dangling = tcur.fetchone()[0]

        tcur.execute("ANALYZE")
        tgt.commit()
        total = sum(counts.values())
        print(f"\n   [{role}] {db}: {total:,} rows")
        for t, c in sorted(counts.items()):
            if c:
                print(f"      {t:26s} {c:>6,}")
        print(f"      -> {dangling} edges point across the endpoint boundary")
        tcur.close()
        tgt.close()

    scur.close()
    src.close()
    acur.close()
    admin.close()
    print("\n[OK] partitioning finished")


if __name__ == "__main__":
    main()
