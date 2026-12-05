# -*- coding: utf-8 -*-
"""Verifies the eurlex VKG via SPARQL against the SQL ground truth.

Endpoint: eurlex-ontop on 127.0.0.1:18131; PostgreSQL on 127.0.0.1:55432.

Inference expectations (ELI + extension, OWL 2 QL):
  - elix:CaseLaw ⊑ eli:LegalResource  -> LegalResource counts both tables
  - elix:implicitly_repeals ⊑ eli:repeals -> repeals counts both rel_types
  - union domains of ELI (not OWL 2 QL) are discarded by Ontop, so domains
    type no resources.
"""
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "http://127.0.0.1:18131/sparql"
PG = dict(host="127.0.0.1", port=55432, dbname="eurlex",
          user="riddle", password="riddle")

PFX = """
PREFIX eli:  <http://data.europa.eu/eli/ontology#>
PREFIX elix: <http://data.europa.eu/eli/ontology-ext#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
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


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:58s} "
          f"SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 94)
print("eurlex — STRUCTURE VERIFICATION  (SPARQL via Ontop vs. SQL ground truth)")
print("=" * 94)
ok = True

# 1-3: classes (incl. subclass inference of the extension)
ok &= check("LegalResources in total (acts + decisions, inference)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a eli:LegalResource }",
            "SELECT (SELECT COUNT(*) FROM legal_act)"
            " + (SELECT COUNT(*) FROM case_law)")
ok &= check("CJEU decisions (elix:CaseLaw)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a elix:CaseLaw }",
            "SELECT COUNT(*) FROM case_law")
ok &= check("English expressions",
            "SELECT (COUNT(DISTINCT ?e) AS ?c) WHERE { ?e a eli:LegalExpression }",
            "SELECT COUNT(*) FROM expression")

# 4-6: citation network + typed relations
print("-" * 94)
ok &= check("Citations in total (eli:cites, act->act + judgment->act)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eli:cites ?o }",
            "SELECT (SELECT COUNT(*) FROM work_cites_work)"
            " + (SELECT COUNT(*) FROM case_cites_act)")
ok &= check("Repeals (eli:repeals; implicit ones inferred via subproperty)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eli:repeals ?o }",
            "SELECT COUNT(DISTINCT (source_iri, target_iri)) FROM act_relation"
            " WHERE rel_type IN ('repeals','implicitly_repeals')")
ok &= check("Amendments (eli:amends)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eli:amends ?o }",
            "SELECT COUNT(*) FROM act_relation WHERE rel_type='amends'")

# 7-8: EuroVoc
print("-" * 94)
ok &= check("EuroVoc subject indexings (eli:is_about)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w eli:is_about ?con }",
            "SELECT COUNT(*) FROM act_eurovoc")
ok &= check("  distinct EuroVoc concepts (anchor to eu_vocabularies)",
            "SELECT (COUNT(DISTINCT ?con) AS ?c) WHERE { ?w eli:is_about ?con }",
            "SELECT COUNT(DISTINCT eurovoc_iri) FROM act_eurovoc")

# 9-10: identifiers
print("-" * 94)
ok &= check("ECLI identifiers (elix:ecli)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w elix:ecli ?e }",
            "SELECT COUNT(*) FROM case_law WHERE ecli IS NOT NULL")
ok &= check("CELEX identifiers (eli:id_local, three tables)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w eli:id_local ?x }",
            "SELECT (SELECT COUNT(*) FROM legal_act WHERE celex IS NOT NULL)"
            " + (SELECT COUNT(*) FROM case_law WHERE celex IS NOT NULL)"
            " + (SELECT COUNT(*) FROM outside_work WHERE celex IS NOT NULL)")

# 11: in-force status (object IRIs of the ELI individuals)
ok &= check("Acts in force (eli:in_force InForce-inForce)",
            """SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE {
                 ?w eli:in_force <http://data.europa.eu/eli/ontology#InForce-inForce> }""",
            "SELECT COUNT(*) FROM legal_act WHERE in_force = TRUE")

# 12: sample title (value equality, not just count equality)
print("-" * 94)
SEED = "http://data.europa.eu/eli/dir/2014/24/oj"
sp = sparql(f"""SELECT ?t WHERE {{
    <{SEED}> eli:is_realized_by ?e . ?e eli:title ?t }}""")
t_sp = sp[0]["t"]["value"] if sp else None
lang = sp[0]["t"].get("xml:lang") if sp else None
t_sql = sql("""SELECT e.title FROM expression e
               WHERE e.work_iri = %s""" % f"'{SEED}'")[0][0]
tok = (t_sp == t_sql) and lang == "en"
print(f"[{'OK ' if tok else 'MISMATCH'}] "
      f"{'Title Dir. 2014/24/EU (value + @en tag via expression)':58s} "
      f"'{(t_sp or '')[:40]}...'")
ok &= tok

# 13: seed date (typed literal)
sp = sparql(f"SELECT ?d WHERE {{ <{SEED}> eli:date_document ?d }}")
d_sp = sp[0]["d"]["value"] if sp else None
d_sql = str(sql(f"SELECT date_document FROM legal_act WHERE work_iri='{SEED}'")[0][0])
dok = d_sp == d_sql
print(f"[{'OK ' if dok else 'MISMATCH'}] {'Date Dir. 2014/24/EU (xsd:date)':58s} "
      f"SPARQL={d_sp}  SQL={d_sql}")
ok &= dok

# 14: join/aggregate — most-cited legal act
print("-" * 94)
sp = sparql("""SELECT ?o (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s eli:cites ?o }
               GROUP BY ?o ORDER BY DESC(?c) LIMIT 1""")
top_sp, n_sp = sp[0]["o"]["value"], int(sp[0]["c"]["value"])
top_sql, n_sql = sql("""SELECT cited, COUNT(*) FROM (
                          SELECT citing_iri AS citing, cited_iri AS cited
                            FROM work_cites_work
                          UNION
                          SELECT case_iri, act_iri FROM case_cites_act) u
                        GROUP BY cited ORDER BY 2 DESC, 1 LIMIT 1""")[0]
jok = top_sp == top_sql and n_sp == n_sql
print(f"[{'OK ' if jok else 'MISMATCH'}] {'Most-cited act (join+aggregate)':58s} "
      f"{top_sp.rsplit('/eli/', 1)[-1]} ({n_sp} vs SQL {n_sql})")
ok &= jok

# 15: federation chain TED->eurlex: seed resolvable via CELEX
sp = sparql("""SELECT ?w WHERE { ?w eli:id_local "32014L0024"^^xsd:string }""")
f_sp = sp[0]["w"]["value"] if sp else None
fok = f_sp == SEED
print(f"[{'OK ' if fok else 'MISMATCH'}] "
      f"{'CELEX 32014L0024 (TED legal_basis) -> ELI IRI':58s} {f_sp}")
ok &= fok

# 16-17: Cellar IRI of ELI-identified acts
ok &= check("Acts with Cellar IRI (elix:cellarIri)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w elix:cellarIri ?x }",
            "SELECT COUNT(*) FROM legal_act WHERE cellar_iri <> work_iri")
sp = sparql("""SELECT ?x WHERE { <http://data.europa.eu/eli/dir/2014/24/oj> elix:cellarIri ?x }""")
c_sql = sql("SELECT cellar_iri FROM legal_act WHERE work_iri = 'http://data.europa.eu/eli/dir/2014/24/oj'")[0][0]
cok = bool(sp) and sp[0]["x"]["value"] == c_sql
print(f"[{'OK ' if cok else 'MISMATCH'}] {'Cellar IRI of Directive 2014/24/EU':58s} {c_sql}")
ok &= cok

# 18-: typed relations, outside works
print("-" * 94)
CHANGES = ("('amends','repeals','implicitly_repeals','replaces','derogates',"
           "'does_deletion_of','does_insertion_of','does_replacement_of',"
           "'does_repeal_of')")
ok &= check("Outside works (elix:ReferencedLegalResource)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a elix:ReferencedLegalResource }",
            "SELECT COUNT(*) FROM outside_work")
ok &= check("  no outside work typed eli:LegalResource",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w a elix:ReferencedLegalResource , eli:LegalResource }",
            "SELECT 0")
ok &= check("  no outside work with eli:type_document",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w a elix:ReferencedLegalResource ; eli:type_document ?t }",
            "SELECT 0")
ok &= check("Expressions of outside works (eli:title)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?w a elix:ReferencedLegalResource ; eli:is_realized_by/eli:title ?t }",
            "SELECT COUNT(*) FROM outside_work WHERE expr_iri IS NOT NULL")
for prop, code in (("eli:amends", "'amends'"), ("eli:based_on", "'based_on'"),
                   ("elix:implicitly_repeals", "'implicitly_repeals'"),
                   ("elix:replaces", "'replaces'"), ("elix:derogates", "'derogates'"),
                   ("elix:does_deletion_of", "'does_deletion_of'"),
                   ("elix:does_insertion_of", "'does_insertion_of'"),
                   ("elix:does_replacement_of", "'does_replacement_of'"),
                   ("elix:does_repeal_of", "'does_repeal_of'"),
                   ("elix:adopts", "'adopts'"),
                   ("elix:proposes_to_amend", "'proposes_to_amend'"),
                   ("elix:contains_ep_opinion_on", "'contains_ep_opinion_on'"),
                   ("elix:contains_cor_opinion_on", "'contains_cor_opinion_on'"),
                   ("elix:contains_eesc_opinion_on", "'contains_eesc_opinion_on'"),
                   ("elix:influences", "'influences'")):
    ok &= check(f"{prop}",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {prop} ?o }}",
                f"SELECT COUNT(*) FROM act_relation WHERE rel_type = {code}")
ok &= check("eli:changes (9 subproperties; pairs, set semantics)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s eli:changes ?o }",
            "SELECT COUNT(DISTINCT (source_iri, target_iri)) FROM act_relation"
            f" WHERE rel_type IN {CHANGES}")
ok &= check("eli:repealed_by (inverse, directives of the extract)",
            """SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {
                 ?s eli:type_document <http://publications.europa.eu/resource/authority/resource-type/DIR> ;
                    eli:repealed_by ?x }""",
            "SELECT COUNT(DISTINCT a.work_iri) FROM legal_act a JOIN act_relation r"
            " ON r.target_iri = a.work_iri AND r.rel_type IN ('repeals','implicitly_repeals')"
            " WHERE a.resource_type = 'DIR'")
D24 = "http://data.europa.eu/eli/dir/2014/24/oj"
for prop, codes in (("eli:amends", "('amends')"),
                    ("eli:repeals", "('repeals','implicitly_repeals')"),
                    ("eli:changes", CHANGES)):
    ok &= check(f"  Directive 2014/24 {prop}",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ <{D24}> {prop} ?o }}",
                "SELECT COUNT(DISTINCT target_iri) FROM act_relation"
                f" WHERE source_iri = '{D24}' AND rel_type IN {codes}")

# Predicates given by more than one TriplesMap (or by subproperties):
# untyped COUNT(*) against the SQL rows (Ontop can miscount such predicates).
print("-" * 94)
MULTI = (
    ("eli:id_local", "SELECT (SELECT COUNT(*) FROM legal_act WHERE celex IS NOT NULL)"
     " + (SELECT COUNT(*) FROM case_law WHERE celex IS NOT NULL)"
     " + (SELECT COUNT(*) FROM outside_work WHERE celex IS NOT NULL)"),
    ("eli:date_document", "SELECT (SELECT COUNT(*) FROM legal_act WHERE date_document IS NOT NULL)"
     " + (SELECT COUNT(*) FROM case_law WHERE date_document IS NOT NULL)"),
    ("eli:type_document", "SELECT (SELECT COUNT(*) FROM legal_act WHERE resource_type IS NOT NULL)"
     " + (SELECT COUNT(*) FROM case_law WHERE resource_type IS NOT NULL)"),
    ("eli:is_realized_by", "SELECT (SELECT COUNT(*) FROM expression)"
     " + (SELECT COUNT(*) FROM outside_work WHERE expr_iri IS NOT NULL)"),
    ("eli:title", "SELECT (SELECT COUNT(*) FROM expression WHERE title IS NOT NULL)"
     " + (SELECT COUNT(*) FROM outside_work WHERE title IS NOT NULL)"),
    ("eli:language", "SELECT (SELECT COUNT(*) FROM expression)"
     " + (SELECT COUNT(*) FROM outside_work WHERE expr_iri IS NOT NULL)"),
    ("eli:cites", "SELECT (SELECT COUNT(*) FROM work_cites_work)"
     " + (SELECT COUNT(*) FROM case_cites_act)"),
)
for prop, q in MULTI:
    ok &= check(f"untyped COUNT(*) {prop}",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {prop} ?o }}", q)
# typed vs untyped on eli:LegalResource (elix:CaseLaw subclass shares the
# subject column name work_iri with legal_act)
for prop, col in (("eli:date_document", "date_document"),
                  ("eli:type_document", "resource_type"),
                  ("eli:id_local", "celex")):
    ok &= check(f"typed eli:LegalResource ; {prop}",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s a eli:LegalResource ; {prop} ?o }}",
                f"SELECT (SELECT COUNT(*) FROM legal_act WHERE {col} IS NOT NULL)"
                f" + (SELECT COUNT(*) FROM case_law WHERE {col} IS NOT NULL)")

# eli:Work is inferred from the domain of eli:is_realized_by on outside works
# and from eli:LegalResource on the works of the extract
ok &= check("typed eli:Work ; eli:is_realized_by",
            "SELECT (COUNT(*) AS ?c) WHERE { ?s a eli:Work ; eli:is_realized_by ?e }",
            "SELECT (SELECT COUNT(*) FROM expression)"
            " + (SELECT COUNT(*) FROM outside_work WHERE expr_iri IS NOT NULL)")

print("=" * 94)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
