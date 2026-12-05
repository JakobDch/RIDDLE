# -*- coding: utf-8 -*-
"""Checks the Catena-X VKG against the SQL truth.

    python verify_sparql.py          # targeted checks 1-9 + generic section 10
                                     # on CX_SPARQL / CX_DB (default catena_x)
    python verify_sparql.py --all    # section 10 on all five endpoints
                                     # (catena_x, cx_material, cx_oem, cx_tier1,
                                     # cx_tier2)

Section 10 derives its expectations
from the R2RML mapping and the ontology: every class (incl. rdfs:subClassOf,
rdfs:domain and rdfs:range inference) and every property, SQL vs SPARQL
exact; for every predicate on a subject template that several TriplesMaps
share, additionally untyped COUNT(*) vs the row count of a plain SELECT.
"""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import os
EP = os.environ.get("CX_SPARQL", "http://127.0.0.1:18114/sparql")
DSN_DB = os.environ.get("CX_DB", "catena_x")
DSN = dict(host="127.0.0.1", port=55432, dbname=DSN_DB,
           user="riddle", password="riddle")
CX = "https://catenax.example.org/ontology/ext#"

ok = fail = 0
cur = None


def targeted():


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
        print(f"   [{'OK ' if good else 'FAIL'}] {label:44s} SPARQL {got:>7,}  SQL {exp:>7,}")


    # 1. Classes
    print("\n1) Class instances")
    # DigitalTwin: the object templates of the edges also produce twin IRIs.
    # In the data, 5 BoM and 3 usage edges refer to catenaXIds that have no
    # twin record of their own (dangling references, 8 of 1,254 = 0.6 %); in a
    # data space a participant does not fully know the twins of its suppliers.
    # The expectation is therefore the union of all IRIs that occur, not just
    # the rows of cx_twin.
    check("DigitalTwin",
          scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{CX}DigitalTwin> }}"),
          sql("""SELECT COUNT(*) FROM (
                   SELECT catenax_id AS i FROM cx_twin
                   UNION SELECT parent_id FROM cx_bom_edge
                   UNION SELECT child_id  FROM cx_bom_edge
                   UNION SELECT parent_id FROM cx_usage_edge
                   UNION SELECT child_id  FROM cx_usage_edge) t"""))

    for cls, tbl in [("BusinessPartner", "cx_business_partner"),
                     ("SerialPart", "cx_serial_part"), ("Batch", "cx_batch"),
                     ("JustInSequencePart", "cx_jis_part"),
                     ("PartAsSpecified", "cx_part_as_specified"),
                     ("BomEdge", "cx_bom_edge"), ("UsageEdge", "cx_usage_edge"),
                     ("LocalIdentifier", "cx_local_identifier"),
                     ("ManufacturingSite", "cx_manufacturing_site")]:
        check(cls, scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{CX}{cls}> }}"),
              sql(f"SELECT COUNT(*) FROM {tbl}"))

    # cx:Part is a pure inference class; SerialPart/Batch are subclasses.
    # JustInSequencePart is a resource of its own (jis/id/...), not a
    # subclass of cx:Part.
    print("\n2) Subclass inference (cx:Part)")
    check("Part (inferred)",
          scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{CX}Part> }}"),
          sql("""SELECT COUNT(*) FROM (
                   SELECT catenax_id FROM cx_serial_part
                   UNION SELECT catenax_id FROM cx_batch) t"""))

    # 3. Federation
    # Edges that cross BPN boundaries.
    print("\n3) Federation (BPN boundaries)")
    check("BoM edges in total",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?e a <{CX}BomEdge> }}"),
          sql("SELECT COUNT(*) FROM cx_bom_edge"))

    got = scount(f"""SELECT (COUNT(*) AS ?n) WHERE {{
      ?e a <{CX}BomEdge> ; <{CX}hasParent> ?p ; <{CX}hasChild> ?c .
      ?p <{CX}bpnl> ?pb . ?c <{CX}bpnl> ?cb .
      FILTER(?pb != ?cb) }}""")
    exp = sql("""SELECT COUNT(*) FROM cx_bom_edge e
                 JOIN cx_twin p ON p.catenax_id = e.parent_id
                 JOIN cx_twin c ON c.catenax_id = e.child_id
                 WHERE p.bpnl <> c.bpnl""")
    check("Edges ACROSS BPN boundaries", got, exp)

    # supply relationships as a graph, possible because the BPN is a resource
    got = scount(f"""SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{
      ?e a <{CX}BomEdge> ; <{CX}suppliedBy> ?s . }}""")
    exp = sql("SELECT COUNT(DISTINCT business_partner) FROM cx_bom_edge WHERE business_partner IS NOT NULL")
    check("distinct suppliers", got, exp)

    check("Twins per participant (ownedBy)",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?t <{CX}ownedBy> ?p }}"),
          sql("SELECT COUNT(*) FROM cx_twin WHERE bpnl IS NOT NULL"))

    # 4. Collections from SAMM
    print("\n4) SAMM collections (normalised)")
    check("hasLocalIdentifier",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?t <{CX}hasLocalIdentifier> ?i }}"),
          sql("SELECT COUNT(*) FROM cx_local_identifier"))
    check("hasManufacturingSite",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?t <{CX}hasManufacturingSite> ?s }}"),
          sql("SELECT COUNT(*) FROM cx_manufacturing_site"))
    check("hasPartClassification",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?t <{CX}hasPartClassification> ?c }}"),
          sql("SELECT COUNT(*) FROM cx_part_classification"))

    # localIdentifiers also carries batchId / jisNumber, the business IDs
    rows = sparql(f"""SELECT ?k (COUNT(*) AS ?n) WHERE {{
      ?i a <{CX}LocalIdentifier> ; <{CX}identifierKey> ?k . }} GROUP BY ?k ORDER BY ?k""")
    cur.execute("SELECT id_key, COUNT(*) FROM cx_local_identifier GROUP BY id_key ORDER BY id_key")
    exp_k = {r[0]: r[1] for r in cur.fetchall()}
    for r in rows:
        check(f"  key [{r['k']['value']}]", int(r["n"]["value"]),
              exp_k.get(r["k"]["value"], -1))

    # 5. Datatype Properties
    print("\n5) Datatype properties")
    # The JIS payload is a resource of its own (jis/id/...), so no twin IRI
    # receives the same predicate from SerialPart and JIS rows with different
    # values; Ontop's untyped COUNT then equals the row sum. When the same
    # predicate reaches one subject from several TriplesMaps, Ontop's untyped
    # COUNT(*) can deviate from the result set. Section 10 checks this for
    # every predicate of the mapping.
    check("manufacturerPartId (untyped COUNT)",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CX}manufacturerPartId> ?o }}"),
          sql("""SELECT (SELECT COUNT(manufacturer_part_id) FROM cx_serial_part)
                      + (SELECT COUNT(manufacturer_part_id) FROM cx_batch)
                      + (SELECT COUNT(manufacturer_part_id) FROM cx_jis_part)
                      + (SELECT COUNT(manufacturer_part_id) FROM cx_part_as_planned)
                      + (SELECT COUNT(serialization_registration_manufacturer_part_id)
                         FROM cx_dpp)"""))
    # SerialPart, Batch and PartAsPlanned share the twin IRI and map the same
    # predicates; this is only safe while no twin carries two of them.
    check("twins with two of SerialPart/Batch/PartAsPlanned (0)",
          0, sql("""SELECT COUNT(*) FROM (
                      SELECT catenax_id FROM cx_serial_part
                      INTERSECT SELECT catenax_id FROM cx_batch) a""")
             + sql("""SELECT COUNT(*) FROM (SELECT catenax_id FROM cx_serial_part
                      INTERSECT SELECT catenax_id FROM cx_part_as_planned) a""")
             + sql("""SELECT COUNT(*) FROM (SELECT catenax_id FROM cx_batch
                      INTERSECT SELECT catenax_id FROM cx_part_as_planned) a"""))

    # 6. Analytical
    print("\n6) Analytical — twins per participant")
    rows = sparql(f"""SELECT ?b (COUNT(DISTINCT ?t) AS ?n) WHERE {{
      ?t a <{CX}DigitalTwin> ; <{CX}bpnl> ?b . }} GROUP BY ?b ORDER BY DESC(?n) LIMIT 5""")
    cur.execute("""SELECT bpnl, COUNT(*) FROM cx_twin WHERE bpnl IS NOT NULL
                   GROUP BY bpnl ORDER BY 2 DESC LIMIT 5""")
    exp_b = {r[0]: r[1] for r in cur.fetchall()}
    for r in rows:
        check(f"  {r['b']['value']}", int(r["n"]["value"]), exp_b.get(r["b"]["value"], -1))

    # 7. The supply chain query
    # Two levels unfolded explicitly: Ontop cannot evaluate paths of arbitrary
    # length (see ../chinook). "Which upstream suppliers are in my part" is the
    # typical supply chain query.
    print("\n7) Supply chain (two levels, unfolded explicitly)")
    got = scount(f"""SELECT (COUNT(DISTINCT ?enkel) AS ?n) WHERE {{
      ?e1 a <{CX}BomEdge> ; <{CX}hasParent> ?top ; <{CX}hasChild> ?kind .
      ?e2 a <{CX}BomEdge> ; <{CX}hasParent> ?kind ; <{CX}hasChild> ?enkel . }}""")
    exp = sql("""SELECT COUNT(DISTINCT e2.child_id)
                 FROM cx_bom_edge e1 JOIN cx_bom_edge e2 ON e2.parent_id = e1.child_id""")
    check("Parts two levels deep", got, exp)

    # consistency BoM vs. usage: the source keeps both directions independently
    print("\n8) Consistency BoM <-> usage")
    got = scount(f"""SELECT (COUNT(*) AS ?n) WHERE {{
      ?u a <{CX}UsageEdge> ; <{CX}hasChild> ?c ; <{CX}hasParent> ?p .
      FILTER NOT EXISTS {{ ?b a <{CX}BomEdge> ; <{CX}hasParent> ?p ; <{CX}hasChild> ?c }} }}""")
    exp = sql("""SELECT COUNT(*) FROM cx_usage_edge u
                 WHERE NOT EXISTS (SELECT 1 FROM cx_bom_edge b
                                   WHERE b.parent_id = u.parent_id AND b.child_id = u.child_id)""")
    check("Usage edges without BoM counterpart", got, exp)

    # 9. Further aspects and properties
    print("\n9) Further aspects and properties")
    check("PartAsPlanned",
          scount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{CX}PartAsPlanned> }}"),
          sql("SELECT COUNT(*) FROM cx_part_as_planned"))
    check("PartAsPlanned nameAtManufacturer",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{CX}PartAsPlanned> ; <{CX}nameAtManufacturer> ?o }}"),
          sql("SELECT COUNT(*) FROM cx_part_as_planned WHERE name_at_manufacturer IS NOT NULL"))
    check("Batch itemVersion",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{CX}Batch> ; <{CX}itemVersion> ?o }}"),
          sql("SELECT COUNT(*) FROM cx_batch WHERE item_version IS NOT NULL"))
    check("JIS nameAtCustomer",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{CX}JustInSequencePart> ; <{CX}nameAtCustomer> ?o }}"),
          sql("SELECT COUNT(*) FROM cx_jis_part WHERE name_at_customer IS NOT NULL"))
    check("partFamily",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CX}partFamily> ?o }}"),
          sql("SELECT COUNT(*) FROM cx_part_as_specified WHERE part_family IS NOT NULL"))
    check("partFamily 'ZB ZELLE'",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{CX}partFamily> \"ZB ZELLE\" }}"),
          sql("SELECT COUNT(*) FROM cx_part_as_specified WHERE part_family = 'ZB ZELLE'"))
    check("UsageEdge createdOn",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?e a <{CX}UsageEdge> ; <{CX}createdOn> ?d }}"),
          sql("SELECT COUNT(*) FROM cx_usage_edge WHERE created_on IS NOT NULL"))
    check("UsageEdge lastModifiedOn",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?e a <{CX}UsageEdge> ; <{CX}lastModifiedOn> ?d }}"),
          sql("SELECT COUNT(*) FROM cx_usage_edge WHERE last_modified_on IS NOT NULL"))
    check("Batch inferred as Part via itemVersion domain (no SerialPart leak)",
          scount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{CX}Batch> . ?s a <{CX}SerialPart> }}"),
          sql("SELECT COUNT(*) FROM cx_batch b JOIN cx_serial_part s USING (catenax_id)"))
    check("BoM lines whose supplier is not the child's owner",
          scount(f"""SELECT (COUNT(*) AS ?n) WHERE {{
      ?e a <{CX}BomEdge> ; <{CX}hasChild> ?c ; <{CX}suppliedBy> ?s .
      ?c <{CX}ownedBy> ?o . FILTER(?s != ?o) }}"""),
          sql("""SELECT COUNT(*) FROM cx_bom_edge e JOIN cx_twin c ON c.catenax_id = e.child_id
                 WHERE e.business_partner <> c.bpnl"""))


# 10. Generic: every class and every predicate
def generic(ep, db):
    """SQL vs SPARQL for every class / predicate; expectations from the R2RML
    mapping and the ontology (subClassOf, domain and range inference)."""
    import re as _re
    from rdflib import Graph, Namespace, RDF, RDFS, OWL
    RR = Namespace("http://www.w3.org/ns/r2rml#")
    here = os.path.dirname(os.path.abspath(__file__))
    m = Graph()
    m.parse(os.path.join(here, "catena_x.r2rml.ttl"), format="turtle")
    o = Graph()
    for f in ("catenax-owl.ttl", "catenax-ext.ttl"):
        o.parse(os.path.join(here, "..", "ontology", f), format="turtle")
    gcon = psycopg2.connect(host="127.0.0.1", port=55432, dbname=db,
                            user="riddle", password="riddle")
    gcur = gcon.cursor()

    def gsql(q):
        gcur.execute(q)
        return gcur.fetchone()[0]

    def gsparql(q):
        # retry: a dropped JDBC connection surfaces as HTTP 500 once and is
        # gone on the next request
        import time as _t
        for attempt in range(3):
            try:
                r = requests.post(ep, data={"query": q},
                                  headers={"Accept": "application/sparql-results+json"},
                                  timeout=300)
                r.raise_for_status()
                return r.json()["results"]["bindings"]
            except requests.RequestException:
                if attempt == 2:
                    raise
                _t.sleep(10)

    def gcount(q):
        return int(gsparql(q)[0]["n"]["value"])

    def expr(t):
        parts, pos = [], 0
        for mm in _re.finditer(r"\{(\w+)\}", t):
            if t[pos:mm.start()]:
                parts.append("'" + t[pos:mm.start()] + "'")
            parts.append(f"t.{mm.group(1)}::text")
            pos = mm.end()
        if t[pos:]:
            parts.append("'" + t[pos:] + "'")
        return " || ".join(parts)

    maps = []
    for tm in m.subjects(RR.logicalTable, None):
        lt = m.value(tm, RR.logicalTable)
        tn, sq = m.value(lt, RR.tableName), m.value(lt, RR.sqlQuery)
        src = str(tn) if tn is not None else f"({sq})"
        sm = m.value(tm, RR.subjectMap)
        st = str(m.value(sm, RR.template))
        poms = []
        for pom in m.objects(tm, RR.predicateObjectMap):
            om = m.value(pom, RR.objectMap)
            c, tp = m.value(om, RR.column), m.value(om, RR.template)
            poms.append((str(m.value(pom, RR.predicate)),
                         f"t.{c}::text" if c is not None else expr(str(tp)),
                         str(tp) if tp is not None else None))
        maps.append(dict(id=str(tm).split("#")[-1], src=src, st=st, s=expr(st),
                         cls=[str(x) for x in m.objects(sm, RR["class"])], poms=poms))

    sub = {}
    for a, b in o.subject_objects(RDFS.subClassOf):
        sub.setdefault(str(a), set()).add(str(b))

    def supers(c):
        out, todo = {c}, [c]
        while todo:
            for b in sub.get(todo.pop(), ()):
                if b not in out:
                    out.add(b)
                    todo.append(b)
        return out

    dom = {str(p): str(c) for p, c in o.subject_objects(RDFS.domain)}
    rng = {str(p): str(c) for p, c in o.subject_objects(RDFS.range)
           if (c, RDF.type, OWL.Class) in o}

    contrib = {}          # class -> SQL selects producing its member IRIs
    for mp in maps:
        for c in mp["cls"]:
            for sc in supers(c):
                contrib.setdefault(sc, []).append(f"SELECT {mp['s']} AS i FROM {mp['src']} t")
        for p, oexpr, otmpl in mp["poms"]:
            if p in dom:
                for sc in supers(dom[p]):
                    contrib.setdefault(sc, []).append(
                        f"SELECT {mp['s']} AS i FROM {mp['src']} t WHERE {oexpr} IS NOT NULL")
            if p in rng and otmpl:
                for sc in supers(rng[p]):
                    contrib.setdefault(sc, []).append(
                        f"SELECT {oexpr} AS i FROM {mp['src']} t")
    classes = sorted({str(c) for c in o.subjects(RDF.type, OWL.Class)} | set(contrib))
    n_ok = n_fail = 0
    fails = []

    def chk(label, got, exp):
        nonlocal n_ok, n_fail
        if got == exp:
            n_ok += 1
        else:
            n_fail += 1
            fails.append(f"{label}: SPARQL {got} SQL {exp}")

    for c in classes:
        exp = gsql(f"SELECT COUNT(DISTINCT i) FROM ({' UNION ALL '.join(contrib[c])}) u "
                   f"WHERE i IS NOT NULL") if c in contrib else 0
        got = gcount(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a <{c}> }}")
        chk("class " + c.rsplit("/", 1)[-1], got, exp)

    preds = {}
    for mp in maps:
        for p, oexpr, _ in mp["poms"]:
            preds.setdefault(p, []).append((mp, oexpr))
    declared = {str(p) for t in (OWL.DatatypeProperty, OWL.ObjectProperty)
                for p in o.subjects(RDF.type, t)}
    allp = sorted(set(preds) | declared)
    for p in allp:
        parts = [f"SELECT {mp['s']} AS s, {oe} AS o FROM {mp['src']} t"
                 for mp, oe in preds.get(p, [])]
        exp = gsql(f"SELECT COUNT(DISTINCT (s, o)) FROM ({' UNION ALL '.join(parts)}) u "
                   f"WHERE s IS NOT NULL AND o IS NOT NULL") if parts else 0
        got = gcount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o }}")
        chk("property " + p.rsplit("#", 1)[-1].rsplit("/", 1)[-1], got, exp)

    # every predicate on a subject template that several TriplesMaps share:
    # untyped COUNT(*) must equal the rows of a plain SELECT (Ontop's aggregate
    # can deviate when one predicate reaches a subject from several maps)
    by_t = {}
    for mp in maps:
        by_t.setdefault(mp["st"], []).append(mp)
    n_shared = 0
    for st, ms in by_t.items():
        if len(ms) < 2:
            continue
        for p in sorted({q for mp in ms for q, _, _ in mp["poms"]}):
            n_shared += 1
            got = gcount(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s <{p}> ?o }}")
            rows = len(gsparql(f"SELECT ?s ?o WHERE {{ ?s <{p}> ?o }}"))
            chk("shared template, COUNT(*) = plain rows: " + p.rsplit("#", 1)[-1], got, rows)
    gcur.close()
    gcon.close()
    print(f"   {ep} ({db}): {len(classes)} classes, {len(allp)} properties, "
          f"{n_shared} shared-template predicate checks -> {n_ok} OK, {n_fail} FAIL")
    for f in fails:
        print("      FAIL", f)
    return n_ok, n_fail


ENDPOINTS = [("http://127.0.0.1:18114/sparql", "catena_x"),
             ("http://127.0.0.1:18113/sparql", "catena_x_material"),
             ("http://127.0.0.1:18110/sparql", "catena_x_oem"),
             ("http://127.0.0.1:18111/sparql", "catena_x_tier1"),
             ("http://127.0.0.1:18112/sparql", "catena_x_tier2")]

if __name__ == "__main__":
    if "--all" in sys.argv:
        print("\n10) Generic SQL vs SPARQL, all five endpoints")
        tot_f = 0
        for ep_, db_ in ENDPOINTS:
            tot_f += generic(ep_, db_)[1]
        sys.exit(1 if tot_f else 0)
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()
    targeted()
    print("\n10) Generic SQL vs SPARQL")
    g_ok, g_fail = generic(EP, DSN_DB)
    ok += g_ok
    fail += g_fail
    print(f"\n{'=' * 72}\n  {ok} OK, {fail} FAIL\n{'=' * 72}")
    cur.close()
    conn.close()
    sys.exit(1 if fail else 0)
