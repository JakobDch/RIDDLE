# -*- coding: utf-8 -*-
"""Verifies the MaStR VKG: SPARQL (English ontology) vs. SQL truth.

Environment: MASTR_EP (default http://127.0.0.1:18164/sparql), MASTR_PORT (default 55432),
MASTR_FULL=1 also checks every predicate mapped only once (slow on the full load)."""
import os, re, requests, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import psycopg2

EP = os.environ.get("MASTR_EP", "http://127.0.0.1:18164/sparql")
PG = dict(host="127.0.0.1", port=int(os.environ.get("MASTR_PORT", "55432")),
          dbname="mastr", user="riddle", password="riddle",
          options="-c statement_timeout=0")  # truth queries on the full load exceed a default statement timeout
PFX = """
PREFIX mastr: <https://marktstammdatenregister.de/ontology/>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
"""

def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=600)
    r.raise_for_status()
    return r.json()["results"]["bindings"]

def sql(q):
    c = psycopg2.connect(**PG); cur = c.cursor(); cur.execute(q)
    v = cur.fetchall(); cur.close(); c.close(); return v

ok = True
def check(label, sq, sqlq):
    global ok
    b = sparql(sq)
    a = int(b[0]["c"]["value"]) if b else 0
    e = sql(sqlq)[0][0]
    good = a == e
    ok &= good
    print(f"[{'OK ' if good else 'MISMATCH'}] {label:46s} SPARQL={a:>9,}  SQL={e:>9,}")

print("=" * 84)
print("MaStR STRUCTURAL VERIFICATION")
print("=" * 84)
check("Units total (all technologies)",
      "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:Unit }",
      """SELECT (SELECT COUNT(*) FROM mastr_wind)+(SELECT COUNT(*) FROM mastr_biomass)
              +(SELECT COUNT(*) FROM mastr_solar)
              +(SELECT COUNT(*) FROM mastr_combustion)+(SELECT COUNT(*) FROM mastr_gsgk)
              +(SELECT COUNT(*) FROM mastr_hydro)+(SELECT COUNT(*) FROM mastr_nuclear)
              +(SELECT COUNT(*) FROM mastr_storage)""")
check("  WindUnit", "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:WindUnit }",
      "SELECT COUNT(*) FROM mastr_wind")
check("  BiomassUnit", "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:BiomassUnit }",
      "SELECT COUNT(*) FROM mastr_biomass")
check("  CombustionUnit", "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:CombustionUnit }",
      "SELECT COUNT(*) FROM mastr_combustion")
check("  HydroUnit", "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:HydroUnit }",
      "SELECT COUNT(*) FROM mastr_hydro")
check("  NuclearUnit", "SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE { ?u a mastr:NuclearUnit }",
      "SELECT COUNT(*) FROM mastr_nuclear")
# MarketActor IRIs also arise as objects of operatedBy (rdfs:range MarketActor),
# including operator numbers without a record in the export, and hasMastrNumber is
# shared by 5 classes. The check therefore uses a property that only the
# market_actors table sets.
check("MarketActor (own records)",
      """SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
           ?a a mastr:MarketActor ; mastr:hasMarketFunction ?f }""",
      "SELECT COUNT(*) FROM mastr_market_actors WHERE marktfunktion IS NOT NULL")
check("operatedBy edges (unit -> operator)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?u mastr:operatedBy ?a }",
      """SELECT (SELECT COUNT(*) FROM mastr_wind WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_solar WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_biomass WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_combustion WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_gsgk WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_hydro WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_nuclear WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)
              +(SELECT COUNT(*) FROM mastr_storage WHERE anlagenbetreiber_mastr_nummer IS NOT NULL)""")
check("Permit", "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a mastr:Permit }",
      "SELECT COUNT(*) FROM mastr_permit")
check("Grid", "SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE { ?g a mastr:Grid }",
      "SELECT COUNT(*) FROM mastr_grids")
check("BalancingArea", "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a mastr:BalancingArea }",
      "SELECT COUNT(*) FROM mastr_balancing_area")
check("Wind units in Bayern",
      """SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE {
           ?u a mastr:WindUnit ; mastr:hasFederalState "Bayern" }""",
      "SELECT COUNT(*) FROM mastr_wind WHERE bundesland='Bayern'")

# Boolean columns
# Boolean source columns are BOOLEAN in SQL and xsd:boolean in the mapping.
check("Wind: shutdown restriction power limitation = true (boolean)",
      """SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE {
           ?u a mastr:WindUnit ; mastr:hasRestrictionShutdownPowerLimitation true }""",
      "SELECT COUNT(*) FROM mastr_wind WHERE auflage_abschaltung_leistungsbegrenzung")
check("Units connected to extra-high/high voltage (all techn.)",
      """SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE {
           ?u mastr:hasConnectionToExtraHighOrHighVoltage true }""",
      """SELECT SUM(n) FROM (
           SELECT COUNT(*) n FROM mastr_wind WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_biomass WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_combustion WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_gsgk WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_hydro WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_storage WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_solar WHERE anschluss_an_hoechst_oder_hoch_spannung
           UNION ALL SELECT COUNT(*) FROM mastr_nuclear WHERE anschluss_an_hoechst_oder_hoch_spannung) x""")
check("Citizen-energy wind units (boolean)",
      """SELECT (COUNT(DISTINCT ?u) AS ?c) WHERE {
           ?u a mastr:WindUnit ; mastr:hasCitizenEnergyCompany true }""",
      "SELECT COUNT(*) FROM mastr_wind WHERE buergerenergie")
check("Grids with connected customers (0.0/1.0 in the source)",
      """SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
           ?g a mastr:Grid ; mastr:hasCustomersConnected true }""",
      "SELECT COUNT(*) FROM mastr_grids WHERE kunden_angeschlossen")
check("Grid operator reassignments (changed_dso_assignment)",
      "SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE { ?r a mastr:GridOperatorReassignment }",
      "SELECT COUNT(*) FROM mastr_changed_dso_assignment")
check("  of which with grid connection point",
      """SELECT (COUNT(DISTINCT ?r) AS ?c) WHERE {
           ?r a mastr:GridOperatorReassignment ; mastr:hasGridConnectionPoint ?p }""",
      "SELECT COUNT(*) FROM mastr_changed_dso_assignment WHERE netzanschlusspunkt_mastr_nummer IS NOT NULL")
check("Market actor -> market role (performsMarketRole)",
      "SELECT (COUNT(*) AS ?c) WHERE { ?a mastr:performsMarketRole ?r }",
      "SELECT COUNT(*) FROM mastr_market_roles WHERE marktakteur_mastr_nummer IS NOT NULL")


# Generic checks derived from mapping and ontology.
# Class check: SQL truth = distinct IRIs over every source Ontop uses to type a
# class (maps of the class and its subclasses, objects of properties whose
# rdfs:range is the class, subjects of properties whose rdfs:domain is the class,
# both directions of owl:inverseOf). Predicate check: untyped COUNT(*) of
# ?s p ?o vs SQL distinct (s, o) over all maps of the predicate.
import rdflib
from rdflib.namespace import RDFS, OWL
HERE = os.path.dirname(os.path.abspath(__file__))
_m = rdflib.Graph().parse(os.path.join(HERE, "mastr.r2rml.ttl"))
_o = rdflib.Graph().parse(os.path.join(HERE, "..", "ontology", "mastr.ttl"))
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
NS = "https://marktstammdatenregister.de/ontology/"


def _supers(c):
    out, st = {c}, [c]
    while st:
        for y in _o.objects(st.pop(), RDFS.subClassOf):
            if isinstance(y, rdflib.URIRef) and y not in out:
                out.add(y); st.append(y)
    return out


def _inv(p):
    return set(_o.objects(p, OWL.inverseOf)) | set(_o.subjects(OWL.inverseOf, p))


def _dom(p):
    r = {d for d in _o.objects(p, RDFS.domain) if isinstance(d, rdflib.URIRef)}
    for q in _inv(p):
        r |= set(_o.objects(q, RDFS.range))
    return r


def _rng(p):
    r = set(_o.objects(p, RDFS.range))
    for q in _inv(p):
        r |= {d for d in _o.objects(q, RDFS.domain) if isinstance(d, rdflib.URIRef)}
    return r


def _expr(tpl):
    """R2RML template -> (SQL expression, NOT NULL condition)."""
    parts = re.split(r"\{(\w+)\}", str(tpl))
    sqlp, cols = [], []
    for i, x in enumerate(parts):
        if i % 2:
            sqlp.append(f"{x}::text"); cols.append(x)
        elif x:
            sqlp.append("'" + x.replace("'", "''") + "'")
    return " || ".join(sqlp), " AND ".join(f"{c} IS NOT NULL" for c in cols)


MAPS = []
for tm in _m.subjects(RR.logicalTable, None):
    lt = _m.value(tm, RR.logicalTable)
    src = _m.value(lt, RR.tableName)
    src = str(src) if src else "(" + str(_m.value(lt, RR.sqlQuery)) + ") q"
    sm = _m.value(tm, RR.subjectMap)
    poms = []
    for pom in _m.objects(tm, RR.predicateObjectMap):
        om = _m.value(pom, RR.objectMap)
        col, tpl = _m.value(om, RR.column), _m.value(om, RR.template)
        poms.append((_m.value(pom, RR.predicate), str(col) if col else None, tpl))
    MAPS.append((src, _m.value(sm, RR.template), set(_m.objects(sm, RR["class"])), poms))


def class_sql(c):
    """At most one subject branch per map (class or any domain-typed column) plus one
    branch per range-typed object template. (One branch per domain-typed property
    would give ~700 branches for mastr:Unit and exhaust memory.)"""
    parts = []
    for src, stpl, classes, poms in MAPS:
        se, sc = _expr(stpl)
        if any(c in _supers(k) for k in classes):
            parts.append(f"SELECT {se} AS i FROM {src} WHERE {sc}")
        else:
            conds = sorted({f"{col} IS NOT NULL" if col else _expr(tpl)[1]
                            for p, col, tpl in poms if any(c in _supers(d) for d in _dom(p))})
            if conds:
                parts.append(f"SELECT {se} FROM {src} WHERE {sc} AND ({' OR '.join(conds)})")
        for p, col, tpl in poms:
            if tpl is not None and any(c in _supers(r) for r in _rng(p) if isinstance(r, rdflib.URIRef)):
                oe, oc = _expr(tpl)
                parts.append(f"SELECT {oe} FROM {src} WHERE {sc} AND {oc}")
    return f"SELECT COUNT(*) FROM ({' UNION '.join(parts)}) x" if parts else "SELECT 0"


def pred_sql(p):
    parts = []
    for src, stpl, classes, poms in MAPS:
        se, sc = _expr(stpl)
        for q, col, tpl in poms:
            if q == p:
                if col:
                    parts.append(f"SELECT {se} AS s, {col}::text AS o FROM {src} WHERE {sc} AND {col} IS NOT NULL")
                else:
                    oe, oc = _expr(tpl)
                    parts.append(f"SELECT {se}, {oe} FROM {src} WHERE {sc} AND {oc}")
    return len(parts), f"SELECT COUNT(*) FROM ({' UNION '.join(parts)}) x"


print()
print("=" * 84)
print("GENERIC: every mastr class (SPARQL COUNT DISTINCT vs SQL distinct IRIs)")
print("=" * 84)
for c in sorted({k for _, _, ks, _ in MAPS for k in ks}
                | {x for x in _o.subjects(rdflib.RDF.type, OWL.Class)
                   if isinstance(x, rdflib.URIRef) and str(x).startswith(NS)}):
    check(c.replace(NS, "mastr:"),
          f"SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {{ ?x a <{c}> }}", class_sql(c))

print()
print("=" * 84)
print("GENERIC: predicates mapped more than once (untyped COUNT(*) vs SQL distinct (s,o))")
print("=" * 84)
_preds = sorted({p for _, _, _, poms in MAPS for p, _, _ in poms})
for p in _preds:
    n, q = pred_sql(p)
    if n > 1 or os.environ.get("MASTR_FULL") == "1":
        check(f"{p.replace(NS, 'mastr:')} ({n} maps)",
              f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s <{p}> ?o }}", q)

print()
print("=" * 84)
print("TYPED vs UNTYPED unit aggregates")
print("=" * 84)
UNIT_TABS = ["wind", "solar", "biomass", "combustion", "gsgk", "hydro", "storage", "nuclear"]
_u = " UNION ALL ".join(f"SELECT einheit_mastr_nummer, bruttoleistung FROM mastr_{t}" for t in UNIT_TABS)
for lbl, pat in [("typed", "?u a mastr:Unit ; mastr:hasGrossCapacity ?v"),
                 ("untyped", "?u mastr:hasGrossCapacity ?v")]:
    check(f"COUNT hasGrossCapacity ({lbl})", f"SELECT (COUNT(?v) AS ?c) WHERE {{ {pat} }}",
          f"SELECT COUNT(bruttoleistung) FROM ({_u}) x")
    b = sparql(f"SELECT (SUM(?v) AS ?c) WHERE {{ {pat} }}")
    a = round(float(b[0]["c"]["value"]), 3)
    e = round(float(sql(f"SELECT SUM(bruttoleistung) FROM ({_u}) x")[0][0]), 3)
    ok &= a == e
    print(f"[{'OK ' if a == e else 'MISMATCH'}] SUM hasGrossCapacity ({lbl})"
          f"{'':20s} SPARQL={a:,.3f}  SQL={e:,.3f}")
check("unit IRIs in two unit/deleted tables (must be 0)", "SELECT (0 AS ?c) WHERE {}",
      "SELECT COUNT(*) FROM (SELECT einheit_mastr_nummer FROM (" + " UNION ALL ".join(
          f"SELECT DISTINCT einheit_mastr_nummer FROM mastr_{t}" for t in UNIT_TABS + ["deleted_units"])
      + ") y GROUP BY 1 HAVING COUNT(*) > 1) x")

print()
print("=" * 84)
print("DOMAIN QUERY: largest wind units (English ontology)")
print("=" * 84)
q = """
SELECT ?name ?cap ?state ?hub WHERE {
  ?u a mastr:WindUnit ;
     mastr:hasGrossCapacity ?cap ;
     mastr:hasNameOfElectricityGenerationUnit ?name ;
     mastr:hasFederalState ?state .
  OPTIONAL { ?u mastr:hasHubHeight ?hub }
} ORDER BY DESC(?cap) LIMIT 6
"""
for r in sparql(q):
    hub = r.get("hub", {}).get("value", "-")
    print(f"   {r['name']['value'][:38]:40s} {float(r['cap']['value']):>10,.0f} kW  "
          f"{r['state']['value'][:16]:18s} hub height {hub}")

print()
print("=" * 84)
print("BRIDGE TO GLEIF: market actors with commercial register number")
print("=" * 84)
q2 = """
SELECT ?company ?regnr ?court WHERE {
  ?a a mastr:MarketActor ;
     mastr:hasCompanyName ?company ;
     mastr:hasRegisterNumber ?regnr ;
     mastr:hasRegisterCourt ?court .
  FILTER(STRSTARTS(?regnr, "HRB"))
} LIMIT 6
"""
rows = sparql(q2)
print(f"{len(rows)} hits (format identical to GLEIF ra_entity_id):")
for r in rows:
    print(f"   {r['company']['value'][:40]:42s} {r['regnr']['value']:14s} {r['court']['value'][:22]}")

print()
print("=" * 84)
print("MULTI-HOP: unit -> operator (ObjectProperty operatedBy)")
print("=" * 84)
# Some operator numbers have no record in the market_actors table ->
# aggregate over the actors present.
q3 = """
SELECT ?company (COUNT(?u) AS ?units) WHERE {
  ?u a mastr:WindUnit ; mastr:operatedBy ?actor .
  ?actor mastr:hasCompanyName ?company .
} GROUP BY ?company ORDER BY DESC(?units) LIMIT 6
"""
rows = sparql(q3)
if not rows:
    print("   (no hits)")
    ok = False
for r in rows:
    print(f"   {r['company']['value'][:48]:50s} {r['units']['value']:>4s} wind units")

print()
print("=" * 84)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES")
print("=" * 84)
