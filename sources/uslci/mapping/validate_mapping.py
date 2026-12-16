# -*- coding: utf-8 -*-
"""Static consistency check for uslci: R2RML <-> ontologies <-> schema.sql.

  * every term used in the mapping is declared in the merged ontologies
  * every referenced column / table exists
  * every rr:column has an rr:datatype that matches the SQL column type
  * no (subject template, predicate) pair is produced by two triples maps
"""
import collections
import os
import re
import sys

from rdflib import Graph, Namespace, OWL, RDF, URIRef

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
DS = os.path.normpath(os.path.join(HERE, ".."))
SH = os.path.normpath(os.path.join(DS, "..", "_shared", "oriont"))
MAP = os.path.join(HERE, "uslci.r2rml.ttl")
SQL = os.path.join(HERE, "schema.sql")
RR = Namespace("http://www.w3.org/ns/r2rml#")
XSD = "http://www.w3.org/2001/XMLSchema#"
ok = True

g = Graph()
g.parse(MAP, format="turtle")
tms = set(g.subjects(RR.logicalTable, None))
print(f"[OK] R2RML parses: {len(g)} triples, {len(tms)} triples maps")

ont = Graph()
for p in [os.path.join(SH, "oriont.owl"), os.path.join(SH, "oriont_extension.ttl"),
          os.path.join(DS, "ontology", "oriont-lci-ext.ttl")]:
    ont.parse(p)
declared = set()
for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty):
    declared |= set(ont.subjects(RDF.type, t))
BUILTIN = {RDF.type, URIRef("http://www.w3.org/2000/01/rdf-schema#label")}

# Schema
sql = open(SQL, encoding="utf-8").read()
coltype = {}
for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", sql, re.S):
    cols = {}
    for line in m.group(2).split("\n"):
        line = line.split("--")[0].strip().rstrip(",")
        mm = re.match(r"(\w+)\s+([A-Z]+)", line)
        if mm and mm.group(1).upper() not in ("PRIMARY", "FOREIGN", "UNIQUE"):
            cols[mm.group(1)] = mm.group(2)
    coltype[m.group(1)] = cols
XSD_OF = {"VARCHAR": "string", "TEXT": "string", "BOOLEAN": "boolean",
          "DOUBLE": "double", "TIMESTAMPTZ": "dateTime", "INTEGER": "integer",
          "BIGINT": "integer", "NUMERIC": "decimal"}

# alias types inside rr:sqlQuery (CAST ... AS NUMERIC) AS alias / x.col AS alias
def query_types(q):
    t = {}
    for m in re.finditer(r"CAST\([\w.]+ AS (\w+)\) AS (\w+)", q, re.I):
        t[m.group(2)] = m.group(1).upper()
    for m in re.finditer(r"\b(\w+)\.(\w+) AS (\w+)", q, re.I):
        for cols in coltype.values():
            if m.group(2) in cols:
                t.setdefault(m.group(3), cols[m.group(2)])
    for m in re.finditer(r"\bAS (\w+)", q):
        t.setdefault(m.group(1), "VARCHAR")   # CASE ... END AS x
    return t

pairs = collections.defaultdict(list)
for tm in tms:
    lt = g.value(tm, RR.logicalTable)
    table = g.value(lt, RR.tableName)
    query = g.value(lt, RR.sqlQuery)
    if table is not None:
        if str(table) not in coltype:
            print("   !!! unknown table", table); ok = False
        types = dict(coltype.get(str(table), {}))
    else:
        types = {}
        for c in coltype.values():
            types.update(c)
        types.update(query_types(str(query)))
    sm = g.value(tm, RR.subjectMap)
    stmpl = str(g.value(sm, RR.template))
    for cls in g.objects(sm, RR["class"]):
        if cls not in declared:
            print("   !!! undeclared class", cls); ok = False
    for col in re.findall(r"\{(\w+)\}", stmpl):
        if col not in types:
            print(f"   !!! {tm}: unknown subject column {col}"); ok = False
    for pom in g.objects(tm, RR.predicateObjectMap):
        p = g.value(pom, RR.predicate)
        if p not in declared and p not in BUILTIN:
            print("   !!! undeclared predicate", p); ok = False
        pairs[(stmpl, p)].append(str(tm).split("#")[-1])
        om = g.value(pom, RR.objectMap)
        col = g.value(om, RR.column)
        if col is not None:
            dt = g.value(om, RR.datatype)
            st = types.get(str(col))
            if st is None:
                print(f"   !!! {tm}: unknown column {col}"); ok = False
            elif dt is None or str(dt) != XSD + XSD_OF[st]:
                print(f"   !!! {str(tm).split('#')[-1]}.{col}: SQL {st} vs {dt}"); ok = False
        tm_o = g.value(om, RR.template)
        if tm_o is not None:
            for c in re.findall(r"\{(\w+)\}", str(tm_o)):
                if c not in types:
                    print(f"   !!! {tm}: unknown object column {c}"); ok = False

dups = {k: v for k, v in pairs.items() if len(v) > 1}
print(f"[{'OK' if not dups else '!!'}] (subject template, predicate) produced by >1 map: {len(dups)}")
for (s, p), v in dups.items():
    print("   !!!", s, p, v); ok = False
print("RESULT:", "consistent" if ok else "PROBLEMS")
