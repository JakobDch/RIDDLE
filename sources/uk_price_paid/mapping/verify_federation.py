# -*- coding: utf-8 -*-
"""Alignment evidence: query dvf and uk_price_paid together.

Shows that two independently modelled registers can be evaluated together via
the shared vocabulary `realign:` (re-alignment.ttl), without either of the
two schemas being adapted.

Usage:  python3 verify_federation.py

Two endpoints, one question:
    "Transactions and price volume per NUTS region, across both countries"

The numbers cannot simply be added up (see realign:transactionPrice and the
README section "Price concepts compared"): different currency, different VAT
treatment, different unit of reference. The evidence shows that both registers
can be queried together, not that the amounts are comparable.
"""
import os
import sys

import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FR = os.environ.get("DVF_ENDPOINT", "http://127.0.0.1:18141/sparql")
UK = os.environ.get("UKPP_ENDPOINT", "http://127.0.0.1:18142/sparql")

PFX = """
PREFIX realign: <https://w3id.org/benchmark/real-estate-alignment#>
PREFIX skos:    <http://www.w3.org/2004/02/skos/core#>
"""

# The same query against both endpoints; it uses only terms of the
# alignment module (no dvf:, no ukpp:).
Q_REGION = PFX + """
SELECT ?nuts (COUNT(DISTINCT ?t) AS ?n) (SUM(?p) AS ?volume) ?jur WHERE {
    ?t realign:transactionPrice ?p ;
       realign:nutsRegion ?nuts ;
       realign:registerJurisdiction ?jur .
}
GROUP BY ?nuts ?jur
ORDER BY DESC(?n)
LIMIT 10
"""

Q_TOTAL = PFX + """
SELECT ?jur (COUNT(DISTINCT ?t) AS ?n) (COUNT(DISTINCT ?nuts) AS ?regions) WHERE {
    ?t realign:transactionPrice ?p ;
       realign:nutsRegion ?nuts ;
       realign:registerJurisdiction ?jur .
}
GROUP BY ?jur
"""

Q_CATEGORY = PFX + """
SELECT ?jur ?notation (COUNT(*) AS ?n) WHERE {
    ?t realign:hasCategory ?c ;
       realign:registerJurisdiction ?jur .
    ?c skos:notation ?notation .
}
GROUP BY ?jur ?notation
ORDER BY ?jur DESC(?n)
"""


def q(ep, query):
    r = requests.post(ep, data={"query": query},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def val(b, k, default=""):
    return b[k]["value"] if k in b else default


print("=" * 100)
print("ALIGNMENT EVIDENCE — dvf (FR) + uk_price_paid (EW) via realign:")
print("=" * 100)
print("Both queries name EXCLUSIVELY terms of the shared")
print("alignment module. No dvf: term, no ukpp: term.\n")

ok = True

# 1. Overall picture per jurisdiction
print("-" * 100)
print("1. Transactions with NUTS anchor per jurisdiction")
print("-" * 100)
totals = {}
for name, ep in (("dvf (FR)", FR), ("uk_price_paid (EW)", UK)):
    rows = q(ep, Q_TOTAL)
    for b in rows:
        jur, n, reg = val(b, "jur"), int(val(b, "n", 0)), int(val(b, "regions", 0))
        totals[jur] = n
        print(f"  {name:22s} jurisdiction={jur:3s}  "
              f"transactions={n:>10,}  NUTS regions={reg:>4}")
if len(totals) != 2:
    print("  !! ERROR: not both jurisdictions returned")
    ok = False

# 2. The federated question
print("\n" + "-" * 100)
print("2. Transactions per NUTS region — top 10 per source, ONE query")
print("-" * 100)
print(f"  {'NUTS':<10} {'Ctry':<5} {'Transactions':>14} {'Volume (local currency)':>28}")
print("  " + "-" * 60)
merged = []
for name, ep in (("FR", FR), ("EW", UK)):
    for b in q(ep, Q_REGION):
        nuts = val(b, "nuts").rsplit("/", 1)[-1]
        merged.append((nuts, val(b, "jur"), int(val(b, "n", 0)),
                       float(val(b, "volume", 0))))
merged.sort(key=lambda r: -r[2])
for nuts, jur, n, vol in merged[:14]:
    cur = "EUR" if jur == "FR" else "GBP"
    print(f"  {nuts:<10} {jur:<5} {n:>14,} {vol:>24,.0f} {cur}")

if not merged:
    print("  !! ERROR: no joint results")
    ok = False

# 3. The categories side by side (not mapped onto each other)
print("\n" + "-" * 100)
print("3. Transaction categories per jurisdiction (not mapped onto each other)")
print("-" * 100)
for name, ep in (("FR", FR), ("EW", UK)):
    for b in q(ep, Q_CATEGORY):
        print(f"  {val(b,'jur'):<4} {val(b,'notation'):<40} {int(val(b,'n',0)):>10,}")
print("""
  ^ FR names the LEGAL FORM of the transaction (Vente, VEFA, Echange, ...),
    EW the CIRCUMSTANCES of the sale (A = standard sale to a private individual,
    B = repossession/buy-to-let/non-private individual, only from Oct. 2013).
    Both code lists sit under realign:TransactionCategory, but are
    not congruent, so no mapping between them is defined.""")

print("\n" + "=" * 100)
print(f"RESULT: {'alignment demonstrated' if ok else 'FAILED'} — "
      f"both registers can be queried together via realign:.")
print("Note: the price volumes cannot be summed: EUR vs. GBP, different")
print("   VAT treatment, different unit of reference (FR mutation possibly")
print("   several properties, EW transaction exactly one). See realign:transactionPrice.")
print("=" * 100)
sys.exit(0 if ok else 1)
