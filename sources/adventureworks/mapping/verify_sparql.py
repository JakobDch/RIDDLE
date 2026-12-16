# -*- coding: utf-8 -*-
"""Checks the AdventureWorks VKG: every SPARQL count against the SQL truth."""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18101/sparql"
DSN = dict(host="127.0.0.1", port=55432, dbname="adventureworks",
           user="riddle", password="riddle")
AW = "https://adventureworks.example.org/ontology#"
ORG = "http://www.w3.org/ns/org#"

conn = psycopg2.connect(**DSN)
cur = conn.cursor()
ok = fail = 0


def sparql(q):
    r = requests.post(EP, data={"query": q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=600)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def scount(q):
    b = sparql(q)
    return int(b[0]["n"]["value"]) if b else 0


def sql(q):
    cur.execute(q)
    return cur.fetchone()[0]


def check(label, got, exp):
    global ok, fail
    good = got == exp
    ok, fail = (ok + 1, fail) if good else (ok, fail + 1)
    print(f"   [{'OK ' if good else 'FAIL'}] {label:42s} SPARQL {got:>9,}  SQL {exp:>9,}")


# 1. Classes
print("\n1) Class instances")
CLASSES = [
    ("BusinessEntity", "person.businessentity"),
    ("Person", "person.person"),
    ("Employee", "humanresources.employee"),
    ("Vendor", "purchasing.vendor"),
    ("Store", "sales.store"),
    ("Customer", "sales.customer"),
    ("Product", "production.product"),
    ("ProductCategory", "production.productcategory"),
    ("ProductSubcategory", "production.productsubcategory"),
    ("ProductModel", "production.productmodel"),
    ("BillOfMaterialsEntry", "production.billofmaterials"),
    ("WorkOrder", "production.workorder"),
    ("WorkOrderRouting", "production.workorderrouting"),
    ("SalesOrder", "sales.salesorderheader"),
    ("SalesOrderLine", "sales.salesorderdetail"),
    ("PurchaseOrder", "purchasing.purchaseorderheader"),
    ("PurchaseOrderLine", "purchasing.purchaseorderdetail"),
    ("SalesPerson", "sales.salesperson"),
    ("SalesTerritory", "sales.salesterritory"),
    ("Address", "person.address"),
    ("TransactionHistoryEntry", "production.transactionhistory"),
    ("ProductInventory", "production.productinventory"),
]
for cls, tbl in CLASSES:
    got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{AW}{cls}> }}")
    check(cls, got, sql(f"SELECT COUNT(*) FROM {tbl}"))

# 2. Inheritance
# person + vendor + store = businessentity (adds up exactly in the data);
# this count depends on reasoning over rdfs:subClassOf.
print("\n2) Inheritance (reasoning over rdfs:subClassOf)")
got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{AW}BusinessEntity> }}")
exp = sql("SELECT COUNT(*) FROM person.businessentity")
check("BusinessEntity incl. subclasses", got, exp)

# SalesPerson is Employee is Person is BusinessEntity
got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{AW}Person> }}")
exp = sql("SELECT COUNT(*) FROM person.person")
check("Person incl. Employee/SalesPerson", got, exp)

# aw:Department is rdfs:subClassOf org:OrganizationalUnit (inferred)
got = scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{ORG}OrganizationalUnit> }}")
exp = sql("SELECT COUNT(*) FROM humanresources.department")
check("org:OrganizationalUnit (inferred)", got, exp)

# 3. Object Properties
print("\n3) Object property triples")
OBJ = [
    ("belongsToOrder", "SELECT COUNT(*) FROM sales.salesorderdetail WHERE salesorderid IS NOT NULL"),
    ("belongsToPurchaseOrder",
     "SELECT COUNT(*) FROM purchasing.purchaseorderdetail WHERE purchaseorderid IS NOT NULL"),
    ("belongsToWorkOrder",
     "SELECT COUNT(*) FROM production.workorderrouting WHERE workorderid IS NOT NULL"),
    ("hasSubcategory",
     "SELECT COUNT(*) FROM production.product WHERE productsubcategoryid IS NOT NULL"),
    ("hasComponent",
     "SELECT COUNT(*) FROM production.billofmaterials WHERE componentid IS NOT NULL"),
]
for prop, q in OBJ:
    got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{AW}{prop}> ?o }}")
    check(prop, got, sql(q))

# hasAssembly is NULL at the top bill-of-materials level
got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{AW}hasAssembly> ?o }}")
exp = sql("SELECT COUNT(*) FROM production.billofmaterials WHERE productassemblyid IS NOT NULL")
check("hasAssembly (NULL at the root)", got, exp)

# a customer is a person or a store, hence no rdfs:domain
got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{AW}hasPerson> ?o }}")
check("hasPerson (Customer->Person)", got,
      sql("SELECT COUNT(*) FROM sales.customer WHERE personid IS NOT NULL"))
got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{AW}hasStore> ?o }}")
check("hasStore (Customer->Store)", got,
      sql("SELECT COUNT(*) FROM sales.customer WHERE storeid IS NOT NULL"))

# 4. Datatype Properties
print("\n4) Datatype property triples")
DAT = [
    ("isOnlineOrder", "SELECT COUNT(*) FROM sales.salesorderheader WHERE onlineorderflag IS NOT NULL"),
    # hasListPrice occurs in two tables (current price on the product,
    # historical prices in productlistpricehistory), so the expectation is
    # the sum.
    ("hasListPrice",
     """SELECT (SELECT COUNT(*) FROM production.product WHERE listprice IS NOT NULL)
             + (SELECT COUNT(*) FROM production.productlistpricehistory
                WHERE listprice IS NOT NULL)"""),
    ("hasColor", "SELECT COUNT(*) FROM production.product WHERE color IS NOT NULL"),
    ("hasBOMLevel", "SELECT COUNT(*) FROM production.billofmaterials WHERE bomlevel IS NOT NULL"),
    ("hasJobTitle", "SELECT COUNT(*) FROM humanresources.employee WHERE jobtitle IS NOT NULL"),
]
for prop, q in DAT:
    got = scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{AW}{prop}> ?o }}")
    check(prop, got, sql(q))

# 5. Recursive bill of materials
# No third-party vocabulary models this; 4 levels deep.
print("\n5) Recursive bill of materials")
rows = sparql(f"""
SELECT ?lvl (COUNT(*) AS ?n) WHERE {{
  ?b a <{AW}BillOfMaterialsEntry> ; <{AW}hasBOMLevel> ?lvl .
}} GROUP BY ?lvl ORDER BY ?lvl
""")
cur.execute("""SELECT bomlevel, COUNT(*) FROM production.billofmaterials
               GROUP BY bomlevel ORDER BY bomlevel""")
exp_lvl = {str(r[0]): r[1] for r in cur.fetchall()}
for r in rows:
    lvl = r["lvl"]["value"]
    check(f"BOM level {lvl}", int(r["n"]["value"]), exp_lvl.get(lvl, -1))

# 6. Analytical query
print("\n6) Analytical query — revenue per sales territory")
rows = sparql(f"""
SELECT ?g (ROUND(SUM(?t)) AS ?n) WHERE {{
  ?o a <{AW}SalesOrder> ; <{AW}hasTerritory> ?terr ; <{AW}hasTotalDue> ?t .
  ?terr <{AW}hasTerritoryGroup> ?g .
}} GROUP BY ?g ORDER BY ?g
""")
cur.execute("""SELECT t."group", ROUND(SUM(h.totaldue))
               FROM sales.salesorderheader h
               JOIN sales.salesterritory t ON t.territoryid = h.territoryid
               GROUP BY t."group" ORDER BY t."group\"""")
exp_g = {r[0]: int(r[1]) for r in cur.fetchall()}
for r in rows:
    check(f"Revenue [{r['g']['value']}]", int(float(r["n"]["value"])),
          exp_g.get(r["g"]["value"], -1))

# 7. Cross-schema join
# The join that crosses the federation parties: sales -> production -> purchasing
print("\n7) Cross-schema (sales -> production -> purchasing)")
got = scount(f"""
SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {{
  ?line a <{AW}SalesOrderLine> ; <{AW}hasProduct> ?p .
  ?pv   a <{AW}ProductVendor> ;  <{AW}hasProduct> ?p .
}}""")
exp = sql("""SELECT COUNT(DISTINCT d.productid)
             FROM sales.salesorderdetail d
             JOIN purchasing.productvendor pv ON pv.productid = d.productid""")
check("products both sold AND purchased", got, exp)

print(f"\n{'='*70}\n  {ok} OK, {fail} FAIL\n{'='*70}")
cur.close()
conn.close()
sys.exit(1 if fail else 0)
