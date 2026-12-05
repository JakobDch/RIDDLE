# -*- coding: utf-8 -*-
"""Generates the ontology extension + R2RML for FIBEN from the DDL."""
import re, sys, os, collections, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from rdflib import Graph, OWL, RDF

B = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # sources/fiben
sql = open(os.path.join(B, "data", "FIBEN.sql"), encoding="utf-8", errors="replace").read()

# Parse the DDL
tables, fks = {}, []
for line in sql.split("\n"):
    line = line.strip()
    m = re.match(r"CREATE TABLE (\w+)\s*\((.*)\);?$", line, re.I)
    if m:
        name, body = m.group(1), m.group(2)
        parts, depth, cur = [], 0, ""
        for ch in body:
            if ch == "(": depth += 1
            if ch == ")": depth -= 1
            if ch == "," and depth == 0:
                parts.append(cur.strip()); cur = ""
            else:
                cur += ch
        if cur.strip():
            parts.append(cur.strip())
        cols, pk = [], None
        for p in parts:
            up = p.upper()
            if up.startswith("PRIMARY KEY"):
                pm = re.search(r"\((\w+)\)", p)
                if pm: pk = pm.group(1)
                continue
            if up.startswith(("FOREIGN KEY", "CONSTRAINT", "UNIQUE")):
                continue
            cm = re.match(r"(\w+)\s+(.+)$", p)
            if cm:
                cols.append((cm.group(1), cm.group(2).strip()))
        tables[name] = {"cols": cols, "pk": pk}
        continue
    m2 = re.match(r"ALTER TABLE (\w+).*?FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)",
                  line, re.I)
    if m2:
        fks.append((m2.group(1), m2.group(2), m2.group(3)))

# inline FKs
for line in sql.split("\n"):
    m = re.match(r"CREATE TABLE (\w+)\s*\((.*)\);?$", line.strip(), re.I)
    if m:
        for fm in re.finditer(r"FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)", m.group(2), re.I):
            fks.append((m.group(1), fm.group(1), fm.group(2)))

fk_by = collections.defaultdict(dict)
for t, c, ref in fks:
    fk_by[t][c] = ref
print(f"{len(tables)} tables, {len(fks)} FKs")

# XBRL concept tables (REVENUE, GOODWILL, ...): their primary key is a foreign
# key onto DISCLOSURE or ELEMENTOFFINANCIALSTATEMENT (table-per-subclass). A
# concept row describes the same fact as the parent row and carries only the
# concept name, so the concept tables type the parent IRI instead of minting
# their own.
XBRL_PARENTS = ("DISCLOSURE", "ELEMENTOFFINANCIALSTATEMENT")
concept_parent = {t: ref for t, c, ref in fks
                  if ref in XBRL_PARENTS and c == tables[t]["pk"]}
print(f"{len(concept_parent)} XBRL concept tables "
      f"({sum(1 for v in concept_parent.values() if v == 'DISCLOSURE')} -> DISCLOSURE)")

# FIBO index
fibo = Graph(); fibo.parse(os.environ["FIBO_TTL"], format="turtle")
def local(u):
    s = str(u)
    return (s.split("#")[-1] if "#" in s else s.rstrip("/").split("/")[-1])
cls_idx, prop_idx = {}, {}
for c in fibo.subjects(RDF.type, OWL.Class):
    cls_idx.setdefault(local(c).upper(), str(c))
for p in list(fibo.subjects(RDF.type, OWL.ObjectProperty)) + \
         list(fibo.subjects(RDF.type, OWL.DatatypeProperty)):
    prop_idx.setdefault(local(p).upper(), str(p))

FIBEN = "https://github.com/IBM/fiben-benchmark/ontology#"

def xsd_of(sqltype):
    t = sqltype.upper()
    if "BIGINT" in t or "INTEGER" in t or "SMALLINT" in t: return "xsd:integer"
    if "DOUBLE" in t or "DECIMAL" in t or "NUMERIC" in t or "FLOAT" in t: return "xsd:double"
    if "TIMESTAMP" in t: return "xsd:dateTime"
    if "DATE" in t: return "xsd:date"
    return "xsd:string"

def camel(s):
    return s[0].upper() + s[1:].lower() if s else s

# A FIBO term is directly usable only if FIBO declares it as a DatatypeProperty
# with a matching range. FIBO reifies a lot (names and dates are
# ObjectProperties pointing to objects of their own), whereas FIBEN stores
# literals; where FIBO prescribes a range such as xsd:anyURI, the mapping has
# to produce it. Otherwise Ontop aborts with MappingOntologyMismatchException.
from rdflib import RDFS as _RDFS
fibo_dp_range = {}
for p in fibo.subjects(RDF.type, OWL.DatatypeProperty):
    rngs = [str(o) for o in fibo.objects(p, _RDFS.range)]
    fibo_dp_range[local(p).upper()] = rngs
# Some FIBO names exist several times in different modules, partly as
# ObjectProperty and as DatatypeProperty (e.g. 'hasName' under Commons/
# Designators vs. elsewhere). Since prop_idx keeps only one URI per name, an
# ObjectProperty URI could be confused with a DatatypeProperty declaration,
# so such ambiguous names are excluded.
_op_local = {local(p).upper() for p in fibo.subjects(RDF.type, OWL.ObjectProperty)}
AMBIGUOUS = _op_local & set(fibo_dp_range)

def fibo_usable(colname, sqltype):
    """Is the FIBO term type-compatible and unambiguous for this column?"""
    u = colname.upper()
    if u in AMBIGUOUS:
        return False
    if u not in fibo_dp_range:
        return False                      # not a DatatypeProperty -> not usable
    rngs = fibo_dp_range[u]
    if not rngs:
        return True                       # no range declared -> free
    want = xsd_of(sqltype).replace("xsd:", "http://www.w3.org/2001/XMLSchema#")
    return want in rngs

def prop_name(col, sqltype="VARCHAR"):
    u = col.upper()
    if fibo_usable(col, sqltype):
        return None, prop_idx[u]          # use the FIBO term directly
    s = col.lower()
    if s.startswith("has"):
        return "has" + camel(col[3:]), None
    if s.startswith("is"):
        return "is" + camel(col[2:]), None
    return camel(col), None

# Ontology extension
o = []
w = o.append
w("@prefix owl:   <http://www.w3.org/2002/07/owl#> .")
w("@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .")
w("@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .")
w("@prefix skos:  <http://www.w3.org/2004/02/skos/core#> .")
w(f"@prefix fiben: <{FIBEN}> .")
w("")
w("# " + "=" * 74)
w("# FIBEN — FIBO Extension for SEC/XBRL disclosure data")
w("# " + "=" * 74)
w("# The FIBEN relational schema was derived from FIBO (Financial Industry")
w("# Business Ontology) and the Financial Report Ontology (FRO), which shows in")
w("# the column names: HASLEGALNAME, ISDOMICILEDIN, ISCLASSIFIEDBY are FIBO")
w("# properties written as SQL identifiers.")
w("#")
w("# Measured coverage of FIBO (prod quickstart, 2,717 classes / 1,004 properties):")
w("#   - 18 of 152 tables (12 %) correspond to a FIBO class")
w("#   - 40 of 68 non-key columns (59 %) correspond to a FIBO property")
w("#")
w("# The gap is systematic, not accidental: 124 of the 134 unmatched tables are XBRL")
w("# disclosure concepts (AccountsPayableAndAccruedLiabilities, DeferredTax...,")
w("# ShareBasedCompensation...), i.e. US-GAAP reporting line items. FIBO models")
w("# the financial world (corporations, contracts, securities, holdings); XBRL")
w("# models the reporting of it. They are complementary layers.")
w("#")
w("# Modelling:")
w("#   1. Reuse FIBO wherever a term exists (18 classes, 40 properties).")
w("#   2. Declare the 124 remaining disclosure concepts as subclasses of a single")
w("#      fiben:DisclosureConcept, so they stay queryable as a group.")
w("#   3. Add the XBRL metric properties (value, period, unit, ...), which FIBO")
w("#      does not have.")
w("# " + "=" * 74)
w("")
w(f"<{FIBEN.rstrip('#')}>")
w("    a owl:Ontology ;")
w('    rdfs:label "FIBEN Extension for FIBO"@en ;')
w('    rdfs:comment """Extends FIBO with the XBRL disclosure layer of the IBM')
w('FIBEN benchmark: US-GAAP reporting concepts and the metric properties needed')
w('to attach numeric values, periods and units to them."""@en .')
w("")

w("# " + "-" * 74)
w("# 1. Disclosure concepts (XBRL / US-GAAP reporting line items)")
w("# " + "-" * 74)
w("")
w("fiben:DisclosureConcept")
w("    a owl:Class ;")
w('    rdfs:label "Disclosure concept"@en ;')
w('    rdfs:comment """A US-GAAP reporting line item as used in XBRL filings')
w('(e.g. accounts payable, deferred tax assets). FIBO models the financial world;')
w('these model the REPORTING of it, which is why they have no FIBO counterpart."""@en .')
w("")

disclosure_tabs, fibo_tabs = [], []
for t in sorted(tables):
    if t.upper() in cls_idx:
        fibo_tabs.append(t)
    else:
        disclosure_tabs.append(t)

for t in disclosure_tabs:
    w(f"fiben:{t}")
    w("    a owl:Class ;")
    # Only the XBRL concept tables are reporting line items. The fact tables
    # (DISCLOSURE, ELEMENTOFFINANCIALSTATEMENT), the report tables and the
    # account/address tables are not; since the concept classes type the fact
    # IRIs, a common superclass would also put two class maps related by
    # rdfs:subClassOf on one subject, over which Ontop 5.4.0 miscounts aggregates.
    if t in concept_parent:
        w("    rdfs:subClassOf fiben:DisclosureConcept ;")
    w(f'    rdfs:label "{t}"@en ;')
    w(f'    skos:notation "{t}" .')
    w("")

w("# " + "-" * 74)
w("# 2. XBRL metric properties (not covered by FIBO)")
w("# " + "-" * 74)
w("")
seen_p = set()
prop_decls = {}
for t, info in tables.items():
    for c, ty in info["cols"]:
        if c == info["pk"]:
            continue
        if c in fk_by.get(t, {}):
            continue
        pn, fibo_uri = prop_name(c, ty)
        if fibo_uri:
            continue                      # FIBO term, do not redeclare
        if pn in seen_p:
            continue
        seen_p.add(pn)
        prop_decls[pn] = (c, xsd_of(ty))
for pn, (c, x) in sorted(prop_decls.items()):
    w(f"fiben:{pn}")
    w("    a owl:DatatypeProperty ;")
    w(f"    rdfs:range {x} ;")
    w(f'    rdfs:label "{pn}"@en ;')
    w(f'    skos:notation "{c}" ;')
    w(f'    rdfs:comment "Maps FIBEN column \'{c}\'."@en .')
    w("")

w("# " + "-" * 74)
w("# 3. Object properties from foreign keys")
w("# " + "-" * 74)
w("")
seen_op = set()
# A property name can be produced by FK columns that point to different tables
# (ISMANAGEDBY: CONTRACT -> CORPORATION, FINANCIALSERVICEACCOUNT -> PERSON).
# A single rdfs:range would then type the targets of the other column wrongly,
# so such properties get no range.
op_refs = collections.defaultdict(set)
for t, cols in fk_by.items():
    for c, ref in cols.items():
        op_refs[c.upper()].add(ref)
for t, cols in fk_by.items():
    for c, ref in cols.items():
        # as in the R2RML: FK columns always get an ObjectProperty of their
        # own, even if FIBO has a term of the same name.
        pn = prop_name(c)[0]
        if pn is None:
            s = c.lower()
            pn = ("has" + camel(c[3:])) if s.startswith("has") else \
                 (("is" + camel(c[2:])) if s.startswith("is") else camel(c))
        if pn in seen_op:
            continue
        seen_op.add(pn)
        rng = f"fiben:{ref}" if ref.upper() not in cls_idx else f"<{cls_idx[ref.upper()]}>"
        w(f"fiben:{pn}")
        w("    a owl:ObjectProperty ;")
        if len(op_refs[c.upper()]) == 1:
            w(f"    rdfs:range {rng} ;")
        w(f'    rdfs:label "{pn}"@en ;')
        w(f'    skos:notation "{c}" .')
        w("")

open(os.path.join(B, "ontology", "fiben-ext.ttl"), "w", encoding="utf-8").write("\n".join(o))
print(f"Ontology: {len(disclosure_tabs)} disclosure classes, "
      f"{len(prop_decls)} DataProps, {len(seen_op)} ObjProps")
print(f"  FIBO classes used directly: {len(fibo_tabs)}")

# R2RML
m = []
w = m.append
w("@prefix rr:    <http://www.w3.org/ns/r2rml#> .")
w("@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .")
w("@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .")
w(f"@prefix fiben: <{FIBEN}> .")
w("")
w("# " + "=" * 74)
w("# R2RML: FIBEN (IBM, SEC/XBRL) -> FIBO + fiben extension")
w("# " + "=" * 74)
w("# Source : data.zip (152 CSVs, 401 MB, all 11,668,125 rows) loaded per FIBEN.sql")
w("# Target : FIBO where a term exists, fiben: extension for the XBRL layer")
w("# Engine : Ontop (PostgreSQL)")
w("#")
w("# Generated from the DDL — 152 tables would be unmaintainable by hand.")
w("# IRI: https://github.com/IBM/fiben-benchmark/data/{table}/{pk}")
w("# " + "=" * 74)
w("")

DATA = "https://github.com/IBM/fiben-benchmark/data/"


def link_maps(t, pk, cls):
    """ELEMENTSOFFINANCIALREPORT(id, ISMEMBEROF) is the super-table of DISCLOSURE
    and ELEMENTOFFINANCIALSTATEMENT: its id is the fact id. The report link
    therefore sits on the fact IRI, so that every figure reaches its report and
    company. One TriplesMap per parent table (join), plus one for link rows whose
    element is in neither table (they keep their own IRI family). Disclosure and
    statement ids are disjoint (checked in verify_sparql.py), so each link row
    yields exactly one subject."""
    ref = fk_by[t]["ISMEMBEROF"]
    obj = f'{DATA}{ref.lower()}/{{ISMEMBEROF}}'
    parts = [(p, f"JOIN {p} p ON p.{tables[p]['pk']} = e.{pk}", p.lower())
             for p in XBRL_PARENTS]
    parts.append(("Unattached",
                  " ".join(f"LEFT JOIN {p} p{i} ON p{i}.{tables[p]['pk']} = e.{pk}"
                           for i, p in enumerate(XBRL_PARENTS)) + " WHERE "
                  + " AND ".join(f"p{i}.{tables[p]['pk']} IS NULL"
                                 for i, p in enumerate(XBRL_PARENTS)),
                  t.lower()))
    for suffix, join, subj in parts:
        name = suffix.title() if suffix != "Unattached" else suffix
        w(f"<#{t}{name}Map>")
        w('    rr:logicalTable [ rr:sqlQuery """')
        w(f"        SELECT e.{pk}, e.ISMEMBEROF FROM {t} e {join}")
        w('    """ ] ;')
        w("    rr:subjectMap [")
        w(f'        rr:template "{DATA}{subj}/{{{pk}}}" ;')
        w(f"        rr:class {cls}")
        w("    ] ;")
        w("    rr:predicateObjectMap [")
        w("        rr:predicate fiben:isMemberof ;")
        w(f'        rr:objectMap [ rr:template "{obj}" ]')
        w("    ] .")
        w("")


for t in sorted(tables):
    info = tables[t]
    pk = info["pk"]
    if not pk:
        continue
    cls = f"<{cls_idx[t.upper()]}>" if t.upper() in cls_idx else f"fiben:{t}"
    if t == "ELEMENTSOFFINANCIALREPORT":
        link_maps(t, pk, cls)
        continue
    # XBRL concept tables type the fact IRI of their parent table
    subj_tab = concept_parent.get(t, t).lower()
    w(f"<#{t}Map>")
    w(f'    rr:logicalTable [ rr:tableName "{t}" ] ;')
    w("    rr:subjectMap [")
    w(f'        rr:template "{DATA}{subj_tab}/{{{pk}}}" ;')
    w(f"        rr:class {cls}")
    w("    ] ;")
    for c, ty in info["cols"]:
        if c == pk:
            continue
        ref = fk_by.get(t, {}).get(c)
        if ref:
            # FK column -> always an ObjectProperty of its own; a FIBO DatatypeProperty
            # would be type-incorrect here (we produce an IRI, not a literal).
            pn = prop_name(c, ty)[0]
            if pn is None:                     # FIBO name -> build an own one
                s = c.lower()
                pn = ("has" + camel(c[3:])) if s.startswith("has") else \
                     (("is" + camel(c[2:])) if s.startswith("is") else camel(c))
            fibo_uri = None
        else:
            pn, fibo_uri = prop_name(c, ty)
        pred = f"<{fibo_uri}>" if fibo_uri else f"fiben:{pn}"
        w("    rr:predicateObjectMap [")
        w(f"        rr:predicate {pred} ;")
        if ref:
            w(f'        rr:objectMap [ rr:template "{DATA}{ref.lower()}/{{{c}}}" ]')
        else:
            w(f'        rr:objectMap [ rr:column "{c}" ; rr:datatype {xsd_of(ty)} ]')
        w("    ] ;")
    # Label
    lbl = next((c for c, _ in info["cols"] if c.upper() in ("HASNAME", "HASLEGALNAME")), None)
    if lbl:
        w("    rr:predicateObjectMap [")
        w("        rr:predicate rdfs:label ;")
        w(f'        rr:objectMap [ rr:column "{lbl}" ; rr:datatype xsd:string ]')
        w("    ] ;")
    for i in range(len(m) - 1, -1, -1):
        if m[i].endswith(" ;"):
            m[i] = m[i][:-2] + " ."
            break
    w("")

open(os.path.join(B, "mapping", "fiben.r2rml.ttl"), "w", encoding="utf-8").write("\n".join(m))
print(f"R2RML: {sum(1 for t in tables if tables[t]['pk'])} TriplesMaps")
json.dump({"tables": {t: tables[t]["pk"] for t in tables}, "fk": fks},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fiben_meta.json"), "w"), indent=1)
