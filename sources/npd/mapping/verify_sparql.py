# -*- coding: utf-8 -*-
"""Verifies the NPD VKG (npd-benchmark mapping + npdx: extension)
via SPARQL against the SQL truth. Endpoint :18150 (NPD_SPARQL), PostgreSQL
on 127.0.0.1 (NPD_PGPORT, default 55432)."""
import os
import sys
import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = os.environ.get("NPD_SPARQL", "http://127.0.0.1:18150/sparql")
PG = dict(host="127.0.0.1", port=int(os.environ.get("NPD_PGPORT", "55432")), dbname="npd", user="riddle", password="riddle")

PFX = """
PREFIX npdv: <http://sws.ifi.uio.no/vocab/npd-v2#>
PREFIX npdx: <https://w3id.org/benchmark/npd-ext#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"}, timeout=900)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    c.close()
    return v


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:56s} SPARQL={n_sp:7d}  SQL={n_sql:7d}")
    return ok


ok = True
print("=" * 92)
print("NPD — SPARQL (Ontop) against SQL")
print("=" * 92)
ok &= check("Fields",
            "SELECT (COUNT(DISTINCT ?f) AS ?c) WHERE { ?f a npdv:Field }",
            'SELECT COUNT(*) FROM "field"')
ok &= check("Exploration wellbores",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a npdv:ExplorationWellbore }",
            'SELECT COUNT(*) FROM "wellbore_exploration_all"')
ok &= check("Companies",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a npdv:Company }",
            'SELECT COUNT(*) FROM "company"')
print("-" * 92)
# --- npdx: extension -------------------------------------------------------
ok &= check("Companies with organisation number (Broennoeysund)",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a npdv:Company ; npdx:organisationNumberBrReg ?n }",
            'SELECT COUNT(*) FROM "company" WHERE "cmpOrgNumberBrReg" IS NOT NULL')
ok &= check("Field description sections",
            "SELECT (COUNT(DISTINCT ?d) AS ?c) WHERE { ?f a npdv:Field ; npdx:hasFieldDescription ?d . ?d npdx:descriptionText ?t }",
            'SELECT COUNT(*) FROM "field_description"')
ok &= check("Exploration wellbores with HC formation (level 1)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a npdv:ExplorationWellbore ; npdx:formationWithHcLevel1 ?f }",
            'SELECT COUNT(*) FROM "wellbore_exploration_all" WHERE "wlbFormationWithHc1" IS NOT NULL')
ok &= check("Wellbores with drilling operator group",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w npdx:drillingOperatorGroup ?g }",
            """SELECT COUNT(*) FROM (SELECT "wlbNpdidWellbore" FROM "wellbore_exploration_all" WHERE "wlbDrillingOperatorGroup" IS NOT NULL
               UNION SELECT "wlbNpdidWellbore" FROM "wellbore_development_all" WHERE "wlbDrillingOperatorGroup" IS NOT NULL) x""")
# --- Differences from the upstream mapping ----------------------------------
print("-" * 92)
ok &= check("SuspReenteredLaterWellbore (status SUSP.REENTERED LATER)",
            "SELECT (COUNT(DISTINCT ?w) AS ?c) WHERE { ?w a npdv:SuspReenteredLaterWellbore }",
            """SELECT COUNT(*) FROM "wellbore_exploration_all" WHERE "wlbStatus" = 'SUSP.REENTERED LATER'""")
ok &= check("dependsOnTask (untyped COUNT(*))",
            "SELECT (COUNT(*) AS ?c) WHERE { ?a npdv:dependsOnTask ?b }",
            'SELECT COUNT(*) FROM "licence_task" a JOIN "licence_task" b ON a."prlTaskRefID" = b."prlTaskID"')
# predicates on licence/{id}/task/{taskId}: one map each;
# untyped COUNT(*) must equal the non-null count of the one source column
TASK = "FILTER(CONTAINS(STR(?s), '/task/'))"
for label, pred, col in [("taskType (English)", "npdv:taskType", "prlTaskTypeEn"),
                         ("status on tasks (English)", "npdv:status", "prlTaskStatusEn"),
                         ("name on tasks (task name)", "npdv:name", "prlTaskName"),
                         ("taskTypeNorwegian", "npdx:taskTypeNorwegian", "prlTaskTypeNo"),
                         ("taskStatusNorwegian", "npdx:taskStatusNorwegian", "prlTaskStatusNo"),
                         ("taskWellboreName", "npdx:taskWellboreName", "wlbName")]:
    ok &= check(f"{label} (untyped COUNT(*))",
                f"SELECT (COUNT(*) AS ?c) WHERE {{ ?s {pred} ?o {TASK} }}",
                f'SELECT COUNT("{col}") FROM "licence_task"')
print("=" * 92)
print("RESULT:", "ALL CHECKS PASSED" if ok else "ERRORS — see MISMATCH above")
sys.exit(0 if ok else 1)
