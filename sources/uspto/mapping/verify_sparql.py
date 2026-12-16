# -*- coding: utf-8 -*-
"""Verifies the uspto VKG via SPARQL against the SQL ground truth.

Endpoint: USPTO_SPARQL (default http://127.0.0.1:18147/sparql);
PostgreSQL: 127.0.0.1:USPTO_PG_PORT (default 55432).

Checks (18 + 6 CPC titles + 6 personal data + 8 locations/names
+ 3 scheme IRI checks
+ 9 citation checks only with USPTO_CITATIONS=1): counts, datatypes, hierarchy resolution, aggregates,
slice boundaries and a sample against the TSV source (not against the DB,
which would only check the loader against itself).

Reused vocabularies bring their own instances: w3c-org.ttl itself declares
org: instances, so every count is restricted to the IRI space of this dataset
(https://data.uspto.gov/resource/).
"""
import gzip
import io
import os
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("USPTO_SPARQL", "http://127.0.0.1:18147/sparql")
PG = dict(host="127.0.0.1", port=int(os.environ.get("USPTO_PG_PORT", "55432")),
          dbname="uspto",
          user="riddle", password="riddle")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PFX = """
PREFIX pv:   <https://data.uspto.gov/ontology/patentsview#>
PREFIX org:  <http://www.w3.org/ns/org#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX dct:  <http://purl.org/dc/terms/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
PREFIX geo:  <http://www.w3.org/2003/01/geo/wgs84_pos#>
"""

_n = [0, 0]
_out = []


def emit(s=""):
    print(s)
    _out.append(s)


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=1800)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


def one(rows, var="c"):
    if not rows:
        return None
    return rows[0][var]["value"]


def check(label, got, want):
    ok = str(got) == str(want)
    _n[0 if ok else 1] += 1
    emit(f"[{'OK ' if ok else 'FAIL'}] {label}")
    emit(f"        SPARQL={got}   SQL/source={want}")
    return ok


def main():
    emit("=" * 74)
    emit("uspto — SPARQL (Ontop 5.4.0, :18147) vs. SQL (PostgreSQL 'uspto')")
    emit("=" * 74)
    emit()

    # 1. Patents
    check("1. Patents in total (pv:Patent)",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?s a pv:Patent }")),
          sql("SELECT count(*) FROM patent")[0][0])

    # 2. Assignee organisations
    # Only the IRI space of this dataset: w3c-org brings its own instances.
    check("2. Assignee organisations (pv:Assignee, distinct)",
          one(sparql("""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                          ?s a pv:Assignee .
                          FILTER(STRSTARTS(STR(?s),
                                 "https://data.uspto.gov/resource/assignee/")) }""")),
          sql("""SELECT count(DISTINCT assignee_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual = false""")[0][0])

    # 3. Natural persons
    check("3. Assignees as natural persons (pv:IndividualAssignee)",
          one(sparql("SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a pv:IndividualAssignee }")),
          sql("""SELECT count(DISTINCT assignee_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual = true""")[0][0])

    # 4. Patent -> assignee edges
    # RDF set semantics: the same pair several times is one triple -> SQL DISTINCT.
    check("4. Edges patent -> assignee (pv:assignee, distinct)",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?p pv:assignee ?a }")),
          sql("""SELECT count(*) FROM (SELECT DISTINCT patent_id, assignee_id
                 FROM assignee WHERE assignee_id IS NOT NULL) x""")[0][0])

    # 5. CPC concepts
    check("5. CPC concepts (skos:Concept in the uspto space)",
          one(sparql("""SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                          ?s a skos:Concept .
                          FILTER(STRSTARTS(STR(?s),
                                 "https://data.uspto.gov/resource/cpc/")) }""")),
          sql("SELECT count(*) FROM cpc_concept")[0][0])

    # 6. skos:broader edges
    check("6. CPC hierarchy edges (skos:broader)",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?a skos:broader ?b }")),
          sql("SELECT count(*) FROM cpc_concept WHERE broader_code IS NOT NULL")[0][0])

    # 7. Roots
    check("7. CPC roots (skos:topConceptOf) = 9 sections",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?s skos:topConceptOf ?x }")),
          sql("SELECT count(*) FROM cpc_concept WHERE broader_code IS NULL")[0][0])

    # 8. Hierarchy resolution
    # Ontop 5.4.0 rejects arbitrary-length paths:
    #   "?x skos:broader+ <...H01M>"
    #   -> OntopUnsupportedInputQueryException: Unsupported arbitrary length path
    # The recursive descent cannot be translated to SQL, so hierarchy traversal
    # is written with explicit depth (UNION over the levels); this covers the
    # same set as the recursive SQL closure.
    check("8. Hierarchy resolution: concepts under H01M (spelled-out depth)",
          one(sparql("""SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {
                          { ?x skos:broader <https://data.uspto.gov/resource/cpc/H01M> }
                          UNION
                          { ?x skos:broader/skos:broader
                               <https://data.uspto.gov/resource/cpc/H01M> }
                          UNION
                          { ?x skos:broader/skos:broader/skos:broader
                               <https://data.uspto.gov/resource/cpc/H01M> } }""")),
          # Recursive closure, the general form (in the slice it coincides
          # with one level: H01M has 1,094 groups and no intermediate level,
          # because CPC places groups directly under the subclass).
          sql("""WITH RECURSIVE d AS (
                     SELECT cpc_code FROM cpc_concept WHERE broader_code = 'H01M'
                   UNION ALL
                     SELECT c.cpc_code FROM cpc_concept c
                     JOIN d ON c.broader_code = d.cpc_code)
                 SELECT count(*) FROM d""")[0][0])

    # 9. Path over the full tree depth up to the section
    # CPC has exactly four levels (section -> class -> subclass -> group), so
    # the path from the group to the section is exactly 3 edges long and the
    # traversal can be written out without loss.
    check("9. Groups that reach section H via 3 broader edges",
          one(sparql("""SELECT (COUNT(DISTINCT ?g) AS ?c) WHERE {
                          ?g skos:broader/skos:broader/skos:broader
                             <https://data.uspto.gov/resource/cpc/H> .
                          ?g pv:cpcLevel "group"^^xsd:string }""")),
          sql("""SELECT count(*) FROM cpc_concept
                 WHERE cpc_level = 'group' AND left(cpc_code, 1) = 'H'""")[0][0])

    # 10. Slice boundary
    # The defining property of the dataset: every patent carries
    # H01M or B60L. Counted via the direct subclass edge.
    check("10. Slice boundary: patents with H01M OR B60L = all patents",
          one(sparql("""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                          ?p a pv:Patent ; pv:cpc ?x .
                          FILTER(?x IN (<https://data.uspto.gov/resource/cpc/H01M>,
                                        <https://data.uspto.gov/resource/cpc/B60L>)) }""")),
          sql("""SELECT count(DISTINCT patent_id) FROM patent_cpc
                 WHERE cpc_subclass IN ('H01M','B60L')""")[0][0])

    # 11. Reified CPC assignments
    check("11. CPC assignments (pv:CPCAssignment)",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?s a pv:CPCAssignment }")),
          sql("SELECT count(*) FROM patent_cpc WHERE cpc_group IS NOT NULL")[0][0])

    # 12. Assignee type distribution
    # Compares the whole distribution, not just one number.
    got = {(r["t"]["value"], r["c"]["value"]) for r in sparql(
        """SELECT ?t (COUNT(DISTINCT ?a) AS ?c) WHERE {
             ?a a pv:Assignee ; org:classification ?ty .
             ?ty skos:notation ?t . } GROUP BY ?t""")}
    want = {(t, str(c)) for t, c in sql(
        """SELECT assignee_type, count(DISTINCT assignee_id) FROM assignee
           WHERE assignee_type IS NOT NULL AND assignee_id IS NOT NULL
             AND is_individual = false
           GROUP BY assignee_type""")}
    check("12. Assignee type distribution (whole distribution)",
          sorted(got), sorted(want))

    # 13. Top-assignee aggregate
    # Aggregate over template IRIs (the expensive case): top 5 by patent count.
    got = [(r["n"]["value"], r["c"]["value"]) for r in sparql(
        """SELECT ?n (COUNT(DISTINCT ?p) AS ?c) WHERE {
             ?p pv:assignee ?a . ?a pv:assigneeName ?n .
           } GROUP BY ?n ORDER BY DESC(?c) ?n LIMIT 5""")]
    want = [(n, str(c)) for n, c in sql(
        """SELECT a.assignee_label, count(DISTINCT a.patent_id) AS c
           FROM assignee a WHERE a.assignee_id IS NOT NULL
             AND a.is_individual = false
           GROUP BY a.assignee_label ORDER BY c DESC, a.assignee_label LIMIT 5""")]
    check("13. Top 5 assignees by patent count (aggregate)", got, want)

    # 14. Date datatype
    # xsd:date must really arrive as a date: SPARQL comparison with a
    # literal filter, not with a string.
    check("14. Date datatype: patents with grantDate >= 2020-01-01",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                          ?p pv:grantDate ?d .
                          FILTER(?d >= "2020-01-01"^^xsd:date) }""")),
          sql("SELECT count(*) FROM patent WHERE patent_date >= DATE '2020-01-01'")[0][0])

    dt = sparql("""SELECT ?d WHERE { ?p pv:grantDate ?d } LIMIT 1""")
    check("14b. grantDate carries datatype xsd:date",
          dt[0]["d"].get("datatype"),
          "http://www.w3.org/2001/XMLSchema#date")

    # 15. Numeric datatype
    check("15. numClaims comparable as xsd:integer (> 20)",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                          ?p pv:numClaims ?n . FILTER(?n > 20) }""")),
          sql("SELECT count(*) FROM patent WHERE num_claims > 20")[0][0])

    # 16. Sample against the TSV source
    # Against data/*.csv.gz, not against the DB; otherwise the test only checks
    # the loader against itself.
    emit()
    emit("--- 16. Sample: one concrete patent against the source file ---")
    sample = None
    with gzip.open(os.path.join(BASE, "data", "patent.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        import csv as _csv
        for row in _csv.DictReader(f):
            if row["patent_id"] == "10000001":
                sample = row
                break
        if sample is None:      # fallback: first row of the file
            f.seek(0)
            sample = next(_csv.DictReader(f))
    pid = sample["patent_id"]
    emit(f"        Patent {pid} from data/patent.csv.gz")
    rows = sparql(f"""SELECT ?t ?d ?k WHERE {{
        <https://data.uspto.gov/resource/patent/{pid}> dct:title ?t ;
            pv:grantDate ?d ; pv:wipoKind ?k . }}""")
    check("16a. Title == source", rows[0]["t"]["value"], sample["patent_title"])
    check("16b. Grant date == source", rows[0]["d"]["value"], sample["patent_date"])
    check("16c. WIPO kind == source", rows[0]["k"]["value"], sample["wipo_kind"])

    # CPC codes of the same patent against the source file
    with gzip.open(os.path.join(BASE, "data", "patent_cpc.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        import csv as _csv
        src_codes = sorted({r["cpc_group"] for r in _csv.DictReader(f)
                            if r["patent_id"] == pid and r["cpc_group"]})
    got_codes = sorted({r["n"]["value"] for r in sparql(f"""
        SELECT ?n WHERE {{
          <https://data.uspto.gov/resource/patent/{pid}> pv:cpc ?c .
          ?c skos:notation ?n ; pv:cpcLevel "group"^^xsd:string . }}""")})
    check("16d. CPC groups of the patent == source", got_codes, src_codes)

    # 17. Assignees of the same patent against the source
    with gzip.open(os.path.join(BASE, "data", "assignee.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        import csv as _csv
        # Only organisations carry a name in the graph (personal
        # data): natural persons have no pv:assigneeName.
        src_a = sorted({r["organization"] for r in _csv.DictReader(f)
                        if r["patent_id"] == pid and r["organization"]})
    got_a = sorted({r["n"]["value"] for r in sparql(f"""
        SELECT ?n WHERE {{
          <https://data.uspto.gov/resource/patent/{pid}> pv:assignee ?a .
          ?a pv:assigneeName ?n . }}""")})
    check("17. Assignees of the patent == source", got_a, src_a)

    # 18. Name overlap with cordis
    # Pure name matching (case + punctuation), without resolving the legal
    # form -> conservative lower bound.
    emit()
    emit("--- 18. Federation anchor (measured): assignee names vs. cordis ---")
    try:
        import re

        def strict(s):
            s = (s or "").upper()
            s = re.sub(r"[^A-Z0-9]", " ", s)
            return " ".join(s.split())

        names = {strict(r["n"]["value"]) for r in sparql("""
            SELECT DISTINCT ?n WHERE { ?a a pv:Assignee ; pv:assigneeName ?n }""")}
        names = {n for n in names if len(n) > 3}
        cdsn = psycopg2.connect(host="127.0.0.1", port=55432, dbname="cordis",
                                user="riddle", password="riddle")
        cc = cdsn.cursor()
        cc.execute("SELECT DISTINCT name FROM organization WHERE name IS NOT NULL")
        cnames = {strict(n) for (n,) in cc.fetchall()}
        cnames = {n for n in cnames if len(n) > 3}
        cdsn.close()
        ov = names & cnames
        _n[0] += 1
        emit(f"[OK ] 18. cordis overlap measured over SPARQL names")
        emit(f"        {len(ov)} of {len(names)} assignee names "
             f"({100.0 * len(ov) / max(len(names), 1):.2f} %) occur verbatim "
             f"in cordis.organization")
        emit(f"        Examples: {', '.join(sorted(ov)[:5])}")
    except Exception as e:                                # pragma: no cover
        _n[1] += 1
        emit(f"[FAIL] 18. cordis overlap: {e}")

    # 19-24. CPC titles (CPC Title List 2026.08)
    emit()
    emit("--- 19-24. CPC titles ---")
    check("19. CPC concepts with a title label (@en) = cpc_title rows",
          one(sparql("""SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE {
                          ?k skos:prefLabel ?l .
                          FILTER(STRSTARTS(STR(?k), "https://data.uspto.gov/resource/cpc/"))
                          FILTER(LANG(?l) = "en") }""")),
          sql("""SELECT count(*) FROM cpc_title t
                 JOIN cpc_concept c ON c.cpc_code = t.cpc_code""")[0][0])
    check("20. CPC concepts with the code as label (no title in the list)",
          one(sparql("""SELECT (COUNT(DISTINCT ?k) AS ?c) WHERE {
                          ?k skos:prefLabel ?l ; skos:notation ?n .
                          FILTER(STRSTARTS(STR(?k), "https://data.uspto.gov/resource/cpc/"))
                          FILTER(LANG(?l) = "" && STR(?l) = STR(?n)) }""")),
          sql("""SELECT count(*) FROM cpc_concept c WHERE NOT EXISTS
                 (SELECT 1 FROM cpc_title t WHERE t.cpc_code = c.cpc_code)""")[0][0])
    check("21. skos:prefLabel triples on CPC concepts = concepts (exactly one each)",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                          ?k skos:prefLabel ?l .
                          FILTER(STRSTARTS(STR(?k), "https://data.uspto.gov/resource/cpc/")) }""")),
          sql("SELECT count(*) FROM cpc_concept")[0][0])
    check("22. rdfs:label triples on CPC concepts = concepts",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                          ?k rdfs:label ?l .
                          FILTER(STRSTARTS(STR(?k), "https://data.uspto.gov/resource/cpc/")) }""")),
          sql("SELECT count(*) FROM cpc_concept")[0][0])
    # Sample against the filtered title file (not against the DB).
    with gzip.open(os.path.join(BASE, "data", "cpc_title.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        import csv as _csv
        src_t = {r["cpc_code"]: r["cpc_title"] for r in _csv.DictReader(f)
                 if r["cpc_code"] in ("H01M", "H01M8/00", "B60L53/00")}
    for i, code in enumerate(("H01M", "H01M8/00", "B60L53/00")):
        # R2RML percent-encodes '/' in template values (H01M8/00 -> H01M8%2F00)
        iri = "https://data.uspto.gov/resource/cpc/" + code.replace("/", "%2F")
        got = one(sparql(f"""SELECT ?c WHERE {{ <{iri}> skos:prefLabel ?c }}"""))
        check(f"23{'abc'[i]}. Title of {code} == CPC Title List", got, src_t[code])
    check("24. Notation unchanged: H01M8/00 skos:notation",
          one(sparql("""SELECT ?c WHERE {
              <https://data.uspto.gov/resource/cpc/H01M8%2F00> skos:notation ?c }""")),
          "H01M8/00")

    # 25-30. Personal data: no names of individual assignees
    emit()
    emit("--- 25-30. Personal data (individual assignees) ---")
    check("25. Individual assignees with any name/label predicate = 0",
          one(sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                          ?a a pv:IndividualAssignee .
                          VALUES ?p { pv:assigneeName foaf:name skos:prefLabel rdfs:label }
                          ?a ?p ?n . }""")), 0)
    check("26. DB: individual rows with name_first/name_last/assignee_label = 0",
          sql("""SELECT count(*) FROM assignee WHERE is_individual
                 AND (name_first IS NOT NULL OR name_last IS NOT NULL
                      OR assignee_label IS NOT NULL)""")[0][0], 0)
    check("27. Individual assignees still carry pv:assigneeId",
          one(sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                          ?a a pv:IndividualAssignee ; pv:assigneeId ?i . }""")),
          sql("""SELECT count(DISTINCT assignee_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual""")[0][0])
    check("28. foaf:Person in the uspto IRI space = individual assignees",
          one(sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a a foaf:Person .
                          FILTER(STRSTARTS(STR(?a),
                                 "https://data.uspto.gov/resource/assignee/")) }""")),
          sql("""SELECT count(DISTINCT assignee_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual""")[0][0])
    check("29. pv:assigneeName triples (untyped COUNT(*)) = organisations",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?a pv:assigneeName ?n }")),
          sql("""SELECT count(DISTINCT assignee_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual = false""")[0][0])
    check("30. Patents with an individual assignee",
          one(sparql("""SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE {
                          ?p a pv:Patent ; pv:assignee ?a .
                          ?a a pv:IndividualAssignee . }""")),
          sql("""SELECT count(DISTINCT patent_id) FROM assignee
                 WHERE assignee_id IS NOT NULL AND is_individual""")[0][0])

    # 31-38. Assignee locations + person names
    emit()
    emit("--- 31-38. Assignee locations, person names ---")
    check("31. pv:Location = location rows (organisation locations only)",
          one(sparql("SELECT (COUNT(DISTINCT ?l) AS ?c) WHERE { ?l a pv:Location }")),
          sql("SELECT count(*) FROM location")[0][0])
    check("32. pv:assigneeLocation untyped COUNT(*) = distinct org-location pairs",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?a pv:assigneeLocation ?l }")),
          sql("""SELECT count(*) FROM (SELECT DISTINCT a.assignee_id, a.location_id
                 FROM assignee a JOIN location l ON l.location_id = a.location_id
                 WHERE a.assignee_id IS NOT NULL AND a.is_individual = false) x""")[0][0])
    check("33. Organisations with at least one location",
          one(sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                          ?a a pv:Assignee ; pv:assigneeLocation ?l }""")),
          sql("""SELECT count(DISTINCT a.assignee_id) FROM assignee a
                 JOIN location l ON l.location_id = a.location_id
                 WHERE a.assignee_id IS NOT NULL AND a.is_individual = false""")[0][0])
    check("34. Individual assignees with a location = 0 (personal data)",
          one(sparql("""SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE {
                          ?a a pv:IndividualAssignee ; pv:assigneeLocation ?l }""")), 0)
    check("35. pv:city / pv:stateCode / pv:county / geo:lat triples = non-null values",
          [one(sparql(f"SELECT (COUNT(*) AS ?c) WHERE {{ ?l {pr} ?v }}"))
           for pr in ("pv:city", "pv:stateCode", "pv:county", "geo:lat")],
          [str(x) for x in sql("""SELECT count(disambig_city), count(disambig_state),
                                         count(county), count(latitude) FROM location""")[0]])
    check("36. Locations per country code (whole distribution)",
          sorted((b["k"]["value"], int(b["c"]["value"])) for b in sparql(
              """SELECT ?k (COUNT(?l) AS ?c) WHERE { ?l pv:countryCode ?k }
                 GROUP BY ?k""")),
          sorted(sql("""SELECT disambig_country, count(*)::int FROM location
                        GROUP BY disambig_country""")))
    # Sample against the source extracts (assignee.csv.gz + location.csv.gz),
    # not against the DB: the (city, country) set of Toyota's locations.
    import csv as _csv
    tid = sql("""SELECT assignee_id FROM assignee
                 WHERE assignee_label = 'TOYOTA JIDOSHA KABUSHIKI KAISHA' LIMIT 1""")[0][0]
    with gzip.open(os.path.join(BASE, "data", "assignee.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        tl = {r["location_id"] for r in _csv.DictReader(f)
              if r["assignee_id"] == tid and r["location_id"]}
    with gzip.open(os.path.join(BASE, "data", "location.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        src_loc = sorted({(r["disambig_city"], r["disambig_country"])
                          for r in _csv.DictReader(f) if r["location_id"] in tl})
    got_loc = sorted({(b.get("ci", {}).get("value", ""), b["co"]["value"]) for b in sparql(
        f"""SELECT ?ci ?co WHERE {{
              <https://data.uspto.gov/resource/assignee/{tid}> pv:assigneeLocation ?l .
              ?l pv:countryCode ?co . OPTIONAL {{ ?l pv:city ?ci }} }}""")})
    check("37. Toyota's locations (city, country) == source extract", got_loc, src_loc)
    check("38. DB: assignee rows with name_first/name_last (any row) = 0",
          sql("""SELECT count(*) FROM assignee
                 WHERE name_first IS NOT NULL OR name_last IS NOT NULL""")[0][0], 0)
    # Scheme IRI: pv:CPCScheme of the ontology
    check("39. skos:inScheme pv:CPCScheme = CPC concepts",
          one(sparql("""SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {
                 ?x skos:inScheme pv:CPCScheme }""")),
          sql("SELECT count(*) FROM cpc_concept")[0][0])
    check("40. skos:topConceptOf pv:CPCScheme = sections (no broader code)",
          one(sparql("""SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE {
                 ?x skos:topConceptOf pv:CPCScheme }""")),
          sql("SELECT count(*) FROM cpc_concept WHERE broader_code IS NULL")[0][0])
    check("41. Old scheme IRI .../resource/cpc-scheme unused = 0",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE {
                 { ?x skos:inScheme <https://data.uspto.gov/resource/cpc-scheme> }
                 UNION { ?x skos:topConceptOf <https://data.uspto.gov/resource/cpc-scheme> } }""")),
          0)

    if os.environ.get("USPTO_CITATIONS") == "1":
        citation_checks()

    # Summary
    emit()
    emit("=" * 74)
    emit(f"RESULT: {_n[0]} passed, {_n[1]} failed "
         f"({_n[0]}/{_n[0] + _n[1]})")
    emit("=" * 74)
    emit()
    if os.environ.get("USPTO_CITATIONS") != "1":
        emit("NOTE: citation checks C1-C9 skipped (the deployed endpoint "
             "carries the citation maps: run with USPTO_CITATIONS=1).")

    with io.open(os.path.join(BASE, "mapping", "VERIFICATION_OUTPUT.txt"), "w",
                 encoding="utf-8") as f:
        f.write("\n".join(_out) + "\n")

    return 0 if _n[1] == 0 else 1


def citation_checks():
    """C1-C9: citation appendix (mapping/uspto_citation.r2rml.ttl)."""
    emit()
    emit("--- C1-C9. Citation graph ---")
    check("C1. pv:Citation = patent_citation rows",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?x a pv:Citation }")),
          sql("SELECT count(*) FROM patent_citation")[0][0])
    n_pairs = sql("""SELECT count(*) FROM (SELECT DISTINCT patent_id, citation_patent_id
                     FROM patent_citation) x""")[0][0]
    check("C2. pv:cites untyped COUNT(*) = distinct (citing, cited) pairs",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?a pv:cites ?b }")), n_pairs)
    check("C3. pv:citedBy (owl:inverseOf, not mapped) COUNT(*) = pv:cites",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?b pv:citedBy ?a }")), n_pairs)
    check("C4. pv:hasCitation (inverse) = pv:citationOf = rows",
          [one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?p pv:hasCitation ?x }")),
           one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?x pv:citationOf ?p }"))],
          [str(sql("SELECT count(*) FROM patent_citation")[0][0])] * 2)
    check("C5. pv:Patent unchanged = slice (cited stubs carry no type)",
          one(sparql("SELECT (COUNT(*) AS ?c) WHERE { ?p a pv:Patent }")),
          sql("SELECT count(*) FROM patent")[0][0])
    check("C6. Citing patents in the slice",
          one(sparql("SELECT (COUNT(DISTINCT ?a) AS ?c) WHERE { ?a pv:cites ?b }")),
          sql("SELECT count(DISTINCT patent_id) FROM patent_citation")[0][0])
    check("C7. Citation edges inside the slice (cited patent typed pv:Patent)",
          one(sparql("""SELECT (COUNT(*) AS ?c) WHERE { ?a pv:cites ?b .
                          ?b a pv:Patent }""")),
          sql("""SELECT count(*) FROM (SELECT DISTINCT c.patent_id, c.citation_patent_id
                 FROM patent_citation c JOIN patent p
                 ON p.patent_id = c.citation_patent_id) x""")[0][0])
    check("C8. Citation categories (whole distribution)",
          sorted((b["k"]["value"], int(b["c"]["value"])) for b in sparql(
              """SELECT ?k (COUNT(?x) AS ?c) WHERE { ?x pv:citationCategory ?k }
                 GROUP BY ?k""")),
          sorted(sql("""SELECT citation_category, count(*)::int FROM patent_citation
                        WHERE citation_category IS NOT NULL GROUP BY 1""")))
    # sample against the filtered source extract (not the DB)
    pid = sql("""SELECT patent_id FROM patent_citation GROUP BY 1
                 ORDER BY count(*) DESC, 1 LIMIT 1""")[0][0]
    import csv as _csv
    with gzip.open(os.path.join(BASE, "data", "patent_citation.csv.gz"), "rt",
                   encoding="utf-8", newline="") as f:
        src = sorted({r["citation_patent_id"] for r in _csv.DictReader(f)
                      if r["patent_id"] == pid})
    got = sorted({b["b"]["value"].rsplit("/", 1)[1] for b in sparql(
        f"SELECT ?b WHERE {{ <https://data.uspto.gov/resource/patent/{pid}> pv:cites ?b }}")})
    check(f"C9. Patents cited by {pid} == source extract ({len(src)})", got, src)


if __name__ == "__main__":
    sys.exit(main())
