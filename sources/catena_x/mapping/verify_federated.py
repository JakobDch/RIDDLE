# -*- coding: utf-8 -*-
"""Checks the role-based federation of Catena-X.

Unlike verify_sparql.py (one endpoint, everything visible), this script checks
that the split into four endpoints enforces the data space semantics:

  * every endpoint sees only its own twins,
  * BoM edges across company boundaries exist only as an IRI reference,
  * the battery chain cannot be answered from a single endpoint,
  * the partitioning is lossless.

Ontop does not support `SERVICE`
    OntopUnsupportedInputQueryException: Unsupported SPARQL operator: Service
so federated queries cannot be formulated inside the endpoint. The results are
combined by the client (as here) or by a federation layer in front (RDF4J
Federation, Comunica, FedX).
"""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CX = "https://catenax.example.org/ontology/ext#"
EP = {"oem": 18110, "tier1": 18111, "tier2": 18112, "material": 18113}
DB = {r: f"catena_x_{r}" for r in EP}

ok = fail = 0


def q(port, query):
    r = requests.post(f"http://127.0.0.1:{port}/sparql", data={"query": query},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=300)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def qset(port, query, var):
    return {b[var]["value"] for b in q(port, query)}


def qcount(port, query):
    b = q(port, query)
    return int(b[0]["n"]["value"]) if b else 0


def sql(db, query):
    conn = psycopg2.connect(host="127.0.0.1", port=55432, dbname=db,
                            user="riddle", password="riddle")
    cur = conn.cursor()
    cur.execute(query)
    v = cur.fetchone()[0]
    cur.close()
    conn.close()
    return v


def check(label, got, exp):
    global ok, fail
    good = got == exp
    ok, fail = (ok + 1, fail) if good else (ok, fail + 1)
    print(f"   [{'OK ' if good else 'FAIL'}] {label:46s} {got:>7,}  expected {exp:>7,}")


# 1. Isolation
print("\n1) Every endpoint sees only its own twins")
for role, port in EP.items():
    got = qcount(port, f"SELECT (COUNT(DISTINCT ?t) AS ?n) WHERE {{ "
                       f"?t a <{CX}DigitalTwin> ; <{CX}bpnl> ?b }}")
    check(f"{role}: own twins", got, sql(DB[role], "SELECT COUNT(*) FROM cx_twin"))

# 2. Losslessness
print("\n2) Partitioning is lossless")
for tbl, total in [("cx_twin", 537), ("cx_bom_edge", 765), ("cx_usage_edge", 489),
                   ("cx_serial_part", 465), ("cx_local_identifier", 1049)]:
    s = sum(sql(DB[r], f"SELECT COUNT(*) FROM {tbl}") for r in EP)
    check(f"Sum {tbl}", s, total)

# 3. Boundary references
# An edge points across the boundary; the attributes of the child stay with
# the supplier.
print("\n3) Edges across the endpoint boundary (IRI only, no attributes)")
for role in ["oem", "tier1", "tier2", "material"]:
    exp = sql(DB[role], """SELECT COUNT(*) FROM cx_bom_edge e
                           WHERE NOT EXISTS (SELECT 1 FROM cx_twin t
                                             WHERE t.catenax_id = e.child_id)""")
    got = qcount(EP[role], f"""SELECT (COUNT(*) AS ?n) WHERE {{
        ?e a <{CX}BomEdge> ; <{CX}hasChild> ?c .
        FILTER NOT EXISTS {{ ?c <{CX}bpnl> ?b }} }}""")
    check(f"{role}: edges to third parties", got, exp)

# 4. A question that needs two endpoints
print("\n4) Battery chain — not answerable from ONE endpoint")

kids = qset(18110, f"SELECT ?c WHERE {{ ?e a <{CX}BomEdge> ; <{CX}hasChild> ?c }}", "c")
local = qset(18110, f"SELECT ?t WHERE {{ ?t <{CX}nameAtManufacturer> ?n }}", "t")
cells = qset(18111, f"SELECT ?t WHERE {{ ?t <{CX}nameAtManufacturer> 'ZB ZELLE' }}", "t")

print(f"   oem knows {len(kids)} child IRIs, of which {len(kids & local)} resolvable locally")
print(f"   -> {len(kids - local)} point across the boundary")
print(f"   tier1 holds {len(cells)} ZB-ZELLE twins")

# expectation from SQL: OEM edges to children that belong to tier1 and are ZB ZELLE
exp = sql("catena_x", """
    SELECT COUNT(DISTINCT e.child_id)
    FROM cx_bom_edge e
    JOIN cx_twin p  ON p.catenax_id = e.parent_id
    JOIN cx_twin c  ON c.catenax_id = e.child_id
    JOIN cx_serial_part s ON s.catenax_id = c.catenax_id
    WHERE p.bpnl = 'BPNL00000003AVTH'
      AND c.bpnl = 'BPNL00000003AYRE'
      AND s.name_at_manufacturer = 'ZB ZELLE'""")
check("Cells under OEM parts (2 endpoints)", len(kids & cells), exp)

# cross-check: the same join only at the OEM endpoint -> must return 0
got = qcount(18110, f"""SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {{
    ?e a <{CX}BomEdge> ; <{CX}hasChild> ?c .
    ?c <{CX}nameAtManufacturer> 'ZB ZELLE' . }}""")
check("same question only at OEM (must be 0)", got, 0)

# 5. Supply relationship stays visible
# The supplier's BPN is on the edge, so the OEM knows from whom it buys,
# even without seeing the supplier's data.
print("\n5) Supplier stays recognisable even without its data")
got = qcount(18110, f"""SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{
    ?e a <{CX}BomEdge> ; <{CX}suppliedBy> ?s . }}""")
exp = sql(DB["oem"], "SELECT COUNT(DISTINCT business_partner) FROM cx_bom_edge "
                     "WHERE business_partner IS NOT NULL")
check("oem: known suppliers", got, exp)

print(f"\n{'='*72}\n  {ok} OK, {fail} FAIL\n{'='*72}")
sys.exit(1 if fail else 0)
