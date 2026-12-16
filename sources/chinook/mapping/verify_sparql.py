# -*- coding: utf-8 -*-
"""Checks the chinook VKG against the SQL truth."""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18103/sparql"
DSN = dict(host="127.0.0.1", port=55432, dbname="chinook",
           user="riddle", password="riddle")
CH = "https://chinook.example.org/ontology#"
ORG = "http://www.w3.org/ns/org#"

conn = psycopg2.connect(**DSN)
cur = conn.cursor()
ok = fail = 0


def sparql(q):
    r = requests.post(EP, data={"query": q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=300)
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
    print(f"   [{'OK ' if good else 'FAIL'}] {label:40s} SPARQL {got:>8,}  SQL {exp:>8,}")


# 1. Classes
print("\n1) Class instances")
for cls, tbl in [("Artist", "artist"), ("Album", "album"), ("Track", "track"),
                 ("Genre", "genre"), ("MediaType", "media_type"),
                 ("Playlist", "playlist"), ("Employee", "employee"),
                 ("Customer", "customer"), ("Invoice", "invoice"),
                 ("InvoiceLine", "invoice_line")]:
    check(cls, scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{CH}{cls}> }}"),
          sql(f"SELECT COUNT(*) FROM {tbl}"))

# 2. Object Properties
print("\n2) Object property triples")
for prop, q in [
    ("hasArtist", "SELECT COUNT(*) FROM album WHERE artist_id IS NOT NULL"),
    ("hasAlbum", "SELECT COUNT(*) FROM track WHERE album_id IS NOT NULL"),
    ("hasGenre", "SELECT COUNT(*) FROM track WHERE genre_id IS NOT NULL"),
    ("hasCustomer", "SELECT COUNT(*) FROM invoice WHERE customer_id IS NOT NULL"),
    ("belongsToInvoice", "SELECT COUNT(*) FROM invoice_line WHERE invoice_id IS NOT NULL"),
    ("hasSupportRep", "SELECT COUNT(*) FROM customer WHERE support_rep_id IS NOT NULL"),
]:
    check(prop, scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CH}{prop}> ?o }}"), sql(q))

# hasTrack comes from two sources, invoice_line and playlist_track, and has no
# rdfs:domain (two domains would be a conjunction).
exp = sql("""SELECT (SELECT COUNT(*) FROM invoice_line WHERE track_id IS NOT NULL)
                  + (SELECT COUNT(*) FROM playlist_track)""")
check("hasTrack (invoice_line + playlist)",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CH}hasTrack> ?o }}"), exp)

# 3. The hierarchy
# reports_to is NULL for the General Manager; this gap makes the root
# findable (anti-join).
print("\n3) Hierarchy (employee.reports_to)")
check("reportsTo edges",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CH}reportsTo> ?o }}"),
      sql("SELECT COUNT(*) FROM employee WHERE reports_to IS NOT NULL"))

check("Root (without a superior)",
      scount(f"""SELECT (COUNT(*) AS ?n) WHERE {{
        ?e a <{CH}Employee> . FILTER NOT EXISTS {{ ?e <{CH}reportsTo> ?m }} }}"""),
      sql("SELECT COUNT(*) FROM employee WHERE reports_to IS NULL"))

# subPropertyOf org:reportsTo -> must appear there too via reasoning
check("org:reportsTo (inferred)",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{ORG}reportsTo> ?o }}"),
      sql("SELECT COUNT(*) FROM employee WHERE reports_to IS NOT NULL"))

# Ontop does not support property paths of arbitrary length:
#   ?e ch:reportsTo+ ?boss
# fails with OntopUnsupportedInputQueryException ("Unsupported arbitrary
# length path"), because the query would need recursive SQL, which the
# SPARQL->SQL translation does not produce. Transitive questions ("who
# reports indirectly to X?") are answered with a fixed depth; two levels
# suffice for three hierarchy levels.
got = scount(f"""SELECT (COUNT(DISTINCT ?e) AS ?n) WHERE {{
  ?e <{CH}reportsTo> ?m . ?m <{CH}reportsTo> ?boss .
  FILTER NOT EXISTS {{ ?boss <{CH}reportsTo> ?x }} }}""")
exp = sql("""SELECT COUNT(DISTINCT e.employee_id)
             FROM employee e
             JOIN employee m ON e.reports_to = m.employee_id
             JOIN employee b ON m.reports_to = b.employee_id
             WHERE b.reports_to IS NULL""")
check("two levels below the root", got, exp)

# 4. M:N
print("\n4) M:N (playlist_track)")
check("Playlists WITH tracks",
      scount(f"SELECT (COUNT(DISTINCT ?p) AS ?n) WHERE {{ ?p <{CH}hasTrack> ?t . ?p a <{CH}Playlist> }}"),
      sql("SELECT COUNT(DISTINCT playlist_id) FROM playlist_track"))

# 4 of the 18 playlists are empty
check("empty playlists",
      scount(f"""SELECT (COUNT(*) AS ?n) WHERE {{
        ?p a <{CH}Playlist> . FILTER NOT EXISTS {{ ?p <{CH}hasTrack> ?t }} }}"""),
      sql("""SELECT COUNT(*) FROM playlist p
             WHERE NOT EXISTS (SELECT 1 FROM playlist_track pt
                               WHERE pt.playlist_id = p.playlist_id)"""))

# 5. Datatype Properties
print("\n5) Datatype property triples")
check("hasComposer (often NULL)",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CH}hasComposer> ?o }}"),
      sql("SELECT COUNT(*) FROM track WHERE composer IS NOT NULL"))
check("hasMilliseconds",
      scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CH}hasMilliseconds> ?o }}"),
      sql("SELECT COUNT(*) FROM track WHERE milliseconds IS NOT NULL"))

# 6. Analytical
print("\n6) Analytical — revenue per country")
rows = sparql(f"""
SELECT ?c (ROUND(SUM(?t)*100) AS ?n) WHERE {{
  ?i a <{CH}Invoice> ; <{CH}hasCountry> ?c ; <{CH}hasTotal> ?t .
}} GROUP BY ?c ORDER BY DESC(?n) LIMIT 5""")
cur.execute("""SELECT billing_country, ROUND(SUM(total)*100)
               FROM invoice GROUP BY billing_country ORDER BY 2 DESC LIMIT 5""")
exp_c = {r[0]: int(r[1]) for r in cur.fetchall()}
for r in rows:
    check(f"Revenue*100 [{r['c']['value']}]", int(float(r["n"]["value"])),
          exp_c.get(r["c"]["value"], -1))

# 7. Multi-step join
print("\n7) Multi-step — customer -> invoice -> line -> track -> album -> artist")
got = scount(f"""SELECT (COUNT(DISTINCT ?a) AS ?n) WHERE {{
  ?inv a <{CH}Invoice> ; <{CH}hasCustomer> ?cust .
  ?line <{CH}belongsToInvoice> ?inv ; <{CH}hasTrack> ?tr .
  ?tr <{CH}hasAlbum> ?alb . ?alb <{CH}hasArtist> ?a . }}""")
exp = sql("""SELECT COUNT(DISTINCT al.artist_id)
             FROM invoice_line il
             JOIN track t ON t.track_id = il.track_id
             JOIN album al ON al.album_id = t.album_id""")
check("artists sold (5 joins)", got, exp)

print(f"\n{'='*66}\n  {ok} OK, {fail} FAIL\n{'='*66}")
cur.close()
conn.close()
sys.exit(1 if fail else 0)
