# -*- coding: utf-8 -*-
"""Fetches the eurlex snapshot from the Cellar SPARQL endpoint.

Scope (see ../ATTRIBUTION.md):
  Seeds = the six CELEX numbers that occur as BT-01 "Procedure Legal Basis"
  (<cbc:RegulatoryDomain>) in the TED notices of ../ted:
    32014L0024, 32014L0025, 32014L0023, 32009L0081, 32007R1370, 32024R2509
  Universe U = seeds + every work they cite + every work that cites them
  (1 hop over cdm:work_cites_work). For all works in U the script fetches
  work-level metadata, the English expression title, EuroVoc subjects and
  16 typed legal relations (see REL_PROPS). Citations are kept inside U
  (induced subgraph); typed relations are not: every relation of a U work is
  kept whatever the other end, and a work outside U at the other end becomes
  an outside work (identifier, CELEX, resource type, English title only).
  In-edges from outside works are fetched for every type except based_on
  (30,269 edges from 24,217 works on 2026-11-04: everything adopted on the
  treaty articles in U).

Outputs (CSV, UTF-8, written next to this script):
  legal_act.csv        one row per non-case-law work in U
  case_law.csv         one row per CJEU court decision in U (has an ECLI)
  expression.csv       one English expression (title) per work, real Cellar IRI
  work_cites_work.csv  act -> act citations within U
  case_cites_act.csv   case-law -> act citations within U
  act_relation.csv     typed relations of U works (16 types, see REL_PROPS);
                       the other end may lie outside U
  outside_work.csv     works outside U at the other end of a typed relation
  act_eurovoc.csv      work -> EuroVoc concept IRI

Notes:
* CELEX literals in Cellar are typed ^^xsd:string; plain literals do not match.
* Subject IRIs are the ELI IRIs where they exist (cdm:resource_legal_eli),
  else the Cellar work IRI.
* Full texts are not fetched (third-party rights, Art. 2(2)(b) of Decision
  2011/833/EU); only metadata and the citation network.

Endpoint: https://publications.europa.eu/webapi/rdf/sparql
Snapshot dates are recorded in snapshot_info.txt.

  python fetch_cellar.py                   full snapshot (new universe)
  python fetch_cellar.py --relations-only  keep U and the other CSVs; refetch
                                           act_relation.csv + outside_work.csv
                                           for the works listed in
                                           legal_act.csv / case_law.csv
"""
import csv
import datetime
import io
import os
import sys
import time

import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EP = "https://publications.europa.eu/webapi/rdf/sparql"
HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = ["32014L0024", "32014L0025", "32014L0023",
         "32009L0081", "32007R1370", "32024R2509"]
LANG_ENG = "http://publications.europa.eu/resource/authority/language/ENG"

PFX = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

# CDM relation -> our rel_type code. Every CDM predicate
# cdm:resource_legal_<code>_resource_legal with at least one edge between two
# works of U (count on 2026-11-04). Not fetched: corrects, completes,
# incorporates, related_to, extends_validity_of, ... (no edge inside U).
REL_CODES = [
    # changes (eli:changes family)
    "amends", "repeals", "implicitly_repeals", "replaces", "derogates",
    "does_deletion_of", "does_insertion_of", "does_replacement_of",
    "does_repeal_of",
    # legal basis
    "based_on",
    # legislative procedure
    "adopts", "proposes_to_amend", "contains_ep_opinion_on",
    "contains_cor_opinion_on", "contains_eesc_opinion_on", "influences",
]
REL_PROPS = {
    f"http://publications.europa.eu/ontology/cdm#resource_legal_{c}_resource_legal": c
    for c in REL_CODES}
NO_IN_EDGES = {"based_on"}  # in-edges from outside U not fetched (see above)


def sparql(query, tries=6):
    """POST a SELECT query, JSON results, with backoff retry."""
    last = None
    for i in range(tries):
        try:
            r = requests.post(
                EP, data={"query": PFX + query,
                          "format": "application/sparql-results+json"},
                timeout=300)
            if r.status_code == 200:
                return r.json()["results"]["bindings"]
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except Exception as e:  # noqa: BLE001 — network retry
            last = repr(e)
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"SPARQL failed after {tries} tries: {last}")


def v(b, name):
    return b[name]["value"] if name in b else None


def batches(seq, n=150):
    seq = sorted(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def values_iri(works):
    return " ".join(f"<{w}>" for w in works)


def wcsv(name, header, rows):
    path = os.path.join(HERE, name)
    with io.open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(header)
        for r in sorted(rows, key=lambda r: tuple(x or "" for x in r)):
            wr.writerow(r)
    print(f"[OK] {name:22s} {len(rows):>7,} rows")


def fetch_relations(universe):
    """Typed relations with at least one end in U.

    Out-edges of U works for every type in REL_PROPS, whatever the target;
    in-edges from works outside U for every type except NO_IN_EDGES.
    Returns (set of (source, code, target) Cellar IRIs, set of outside works).
    """
    out_vals = " ".join(f"<{p}>" for p in REL_PROPS)
    in_vals = " ".join(f"<{p}>" for p, c in REL_PROPS.items()
                       if c not in NO_IN_EDGES)
    relations = set()
    for chunk in batches(universe, 100):
        for b in sparql(f"""SELECT DISTINCT ?w ?p ?o WHERE {{
                VALUES ?w {{ {values_iri(chunk)} }}
                VALUES ?p {{ {out_vals} }}
                ?w ?p ?o . }}"""):
            relations.add((v(b, "w"), REL_PROPS[v(b, "p")], v(b, "o")))
        for b in sparql(f"""SELECT DISTINCT ?s ?p ?w WHERE {{
                VALUES ?w {{ {values_iri(chunk)} }}
                VALUES ?p {{ {in_vals} }}
                ?s ?p ?w . }}"""):
            if v(b, "s") not in universe:  # inner edges come as out-edges
                relations.add((v(b, "s"), REL_PROPS[v(b, "p")], v(b, "w")))
    outside = {x for s, _, o in relations for x in (s, o)} - set(universe)
    n_in = sum(1 for s, _, o in relations if s in universe and o in universe)
    print(f"[OK] typed relations: {len(relations)} "
          f"({n_in} inside U, {len(relations) - n_in} with an outside end; "
          f"{len(outside)} outside works)")
    return relations, outside


def fetch_outside_meta(outside):
    """CELEX, ELI, resource type and English title of works outside U.

    Several values (rare): the smallest is kept, so that reruns are stable.
    """
    meta = {w: dict(celex=set(), eli=set(), types=set(), title=set())
            for w in outside}
    for chunk in batches(outside, 100):
        for b in sparql(f"""SELECT ?w ?celex ?eli ?type WHERE {{
                VALUES ?w {{ {values_iri(chunk)} }}
                OPTIONAL {{ ?w cdm:resource_legal_id_celex ?celex }}
                OPTIONAL {{ ?w cdm:resource_legal_eli ?eli }}
                OPTIONAL {{ ?w cdm:work_has_resource-type ?type }} }}"""):
            m = meta[v(b, "w")]
            for k, var in (("celex", "celex"), ("eli", "eli"),
                           ("types", "type")):
                if v(b, var):
                    m[k].add(v(b, var))
        for b in sparql(f"""SELECT ?w ?e ?t WHERE {{
                VALUES ?w {{ {values_iri(chunk)} }}
                ?e cdm:expression_belongs_to_work ?w ;
                   cdm:expression_uses_language <{LANG_ENG}> ;
                   cdm:expression_title ?t . }}"""):
            meta[v(b, "w")]["title"].add((v(b, "e"), v(b, "t")))
    multi = {k: sum(1 for m in meta.values() if len(m[k]) > 1)
             for k in ("celex", "eli", "types", "title")}
    print(f"[OK] outside works: {len(meta)}; "
          f"{sum(1 for m in meta.values() if m['celex'])} with CELEX, "
          f"{sum(1 for m in meta.values() if m['title'])} with EN title; "
          f"more than one value: {multi}")
    return {w: dict(celex=min(m["celex"]) if m["celex"] else None,
                    eli=min(m["eli"]) if m["eli"] else None,
                    type=(min(m["types"]).rsplit("/", 1)[-1]
                          if m["types"] else None),
                    title=min(m["title"]) if m["title"] else (None, None))
            for w, m in meta.items()}


def write_relations(relations, outside, canon_u):
    """act_relation.csv + outside_work.csv; subjects as in canon()."""
    ometa = fetch_outside_meta(outside)
    canon_o = {w: m["eli"] or w for w, m in ometa.items()}
    clash = set(canon_o.values()) & set(canon_u.values())
    assert not clash, f"outside IRIs clash with U: {sorted(clash)[:5]}"
    assert len(set(canon_o.values())) == len(canon_o), "outside IRI not unique"
    canon = {**canon_u, **canon_o}
    wcsv("act_relation.csv", ["source_iri", "rel_type", "target_iri"],
         {(canon[s], p, canon[o]) for s, p, o in relations})
    wcsv("outside_work.csv",
         ["work_iri", "cellar_iri", "eli_iri", "celex", "resource_type",
          "expr_iri", "title"],
         [(canon_o[w], w, m["eli"], m["celex"], m["type"], m["title"][0],
           m["title"][1]) for w, m in ometa.items()])


def relations_only():
    """Refetch the typed relations for the works of the existing snapshot."""
    t0 = time.time()
    canon_u = {}
    for name in ("legal_act.csv", "case_law.csv"):
        with io.open(os.path.join(HERE, name), encoding="utf-8",
                     newline="") as f:
            for r in csv.DictReader(f):
                canon_u[r["cellar_iri"]] = r["work_iri"]
    print(f"[OK] universe from the existing snapshot: {len(canon_u)} works")
    relations, outside = fetch_relations(set(canon_u))
    write_relations(relations, outside, canon_u)
    path = os.path.join(HERE, "snapshot_info.txt")
    with io.open(path, encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines()
                 if not ln.startswith("relations_snapshot_date:")]
    lines.insert(2, "relations_snapshot_date: "
                    f"{datetime.date.today().isoformat()}"
                    "  (act_relation.csv, outside_work.csv)")
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[DONE] {time.time() - t0:.0f}s")


def main():
    t0 = time.time()

    # 1. Seeds
    vals = " ".join(f'"{c}"^^xsd:string' for c in SEEDS)
    rows = sparql(f"""SELECT ?w ?celex WHERE {{
        VALUES ?celex {{ {vals} }}
        ?w cdm:resource_legal_id_celex ?celex . }}""")
    seed_iri = {v(b, "w"): v(b, "celex") for b in rows}
    assert len(seed_iri) == len(SEEDS), f"seed resolution incomplete: {seed_iri}"
    print(f"[OK] {len(seed_iri)} seeds resolved")

    # 2. 1-hop citation neighbourhood
    out_edges, in_edges = set(), set()
    for s in seed_iri:
        for b in sparql(f"SELECT ?o WHERE {{ <{s}> cdm:work_cites_work ?o }}"):
            out_edges.add((s, v(b, "o")))
        for b in sparql(f"SELECT ?s WHERE {{ ?s cdm:work_cites_work <{s}> }}"):
            in_edges.add((v(b, "s"), s))
    universe = set(seed_iri) | {o for _, o in out_edges} | {s for s, _ in in_edges}
    print(f"[OK] universe: {len(universe)} works "
          f"({len(out_edges)} out-, {len(in_edges)} in-edges at seeds)")

    # 3. Work metadata
    meta = {w: dict(celex=None, eli=None, types=set(), date=None,
                    in_force=None, ecli=None) for w in universe}
    for chunk in batches(universe):
        q = f"""SELECT ?w ?celex ?eli ?type ?date ?inforce ?ecli WHERE {{
            VALUES ?w {{ {values_iri(chunk)} }}
            OPTIONAL {{ ?w cdm:resource_legal_id_celex ?celex }}
            OPTIONAL {{ ?w cdm:resource_legal_eli ?eli }}
            OPTIONAL {{ ?w cdm:work_has_resource-type ?type }}
            OPTIONAL {{ ?w cdm:work_date_document ?date }}
            OPTIONAL {{ ?w cdm:resource_legal_in-force ?inforce }}
            OPTIONAL {{ ?w cdm:case-law_ecli ?ecli }} }}"""
        for b in sparql(q):
            m = meta[v(b, "w")]
            for k, var in (("celex", "celex"), ("eli", "eli"),
                           ("date", "date"), ("in_force", "inforce"),
                           ("ecli", "ecli")):
                if v(b, var) is not None and m[k] is None:
                    m[k] = v(b, var)
            if v(b, "type"):
                m["types"].add(v(b, "type"))
    n_celex = sum(1 for m in meta.values() if m["celex"])
    print(f"[OK] metadata: {n_celex}/{len(meta)} works with CELEX")

    # 4. English expression titles
    title = {}          # work -> (expr_iri, title)
    for chunk in batches(universe):
        q = f"""SELECT ?w ?e ?t WHERE {{
            VALUES ?w {{ {values_iri(chunk)} }}
            ?e cdm:expression_belongs_to_work ?w ;
               cdm:expression_uses_language <{LANG_ENG}> ;
               cdm:expression_title ?t . }}"""
        for b in sparql(q):
            title.setdefault(v(b, "w"), (v(b, "e"), v(b, "t")))
    print(f"[OK] titles: {len(title)}/{len(universe)} works with EN title")

    # 5. EuroVoc subjects
    eurovoc = set()
    for chunk in batches(universe):
        q = f"""SELECT ?w ?c WHERE {{
            VALUES ?w {{ {values_iri(chunk)} }}
            ?w cdm:work_is_about_concept_eurovoc ?c . }}"""
        for b in sparql(q):
            eurovoc.add((v(b, "w"), v(b, "c")))
    print(f"[OK] EuroVoc: {len(eurovoc)} work-concept pairs")

    # 6. Citation edges inside U (induced subgraph)
    cites = set(out_edges) | set(in_edges)
    for chunk in batches(universe):
        q = f"""SELECT ?w ?o WHERE {{
            VALUES ?w {{ {values_iri(chunk)} }}
            ?w cdm:work_cites_work ?o . }}"""
        for b in sparql(q):
            if v(b, "o") in meta:
                cites.add((v(b, "w"), v(b, "o")))
    cites = {(s, o) for s, o in cites if s in meta and o in meta}
    print(f"[OK] citations inside U: {len(cites)}")

    # 7. Typed legal relations of U (other end anywhere)
    relations, outside = fetch_relations(universe)

    # 8. Relationalise
    def is_case_law(w):
        # Court decisions carry an ECLI (JUDG/ORDER/OPIN_AG/OPIN_JUR).
        # CELEX sector 6 also contains OJ notices about cases (INFO_JUDICIAL,
        # TN) without ECLI; those are publications, not decisions, and stay
        # in legal_act. In the 2026-08-07 snapshot the ECLI test separates
        # exactly the four decision types.
        return bool(meta[w]["ecli"])

    def canon(w):
        """Subject IRI: ELI IRI if present, else Cellar IRI."""
        return meta[w]["eli"] or w

    acts = [w for w in meta if not is_case_law(w)]
    cases = [w for w in meta if is_case_law(w)]

    def first_type(w):
        t = sorted(meta[w]["types"])
        return t[0].rsplit("/", 1)[-1] if t else None

    wcsv("legal_act.csv",
         ["work_iri", "cellar_iri", "eli_iri", "celex", "resource_type",
          "date_document", "in_force", "is_seed"],
         [(canon(w), w, meta[w]["eli"], meta[w]["celex"], first_type(w),
           meta[w]["date"], meta[w]["in_force"],
           "true" if w in seed_iri else "false") for w in acts])

    wcsv("case_law.csv",
         ["work_iri", "cellar_iri", "celex", "ecli", "resource_type",
          "date_document"],
         [(canon(w), w, meta[w]["celex"], meta[w]["ecli"], first_type(w),
           meta[w]["date"]) for w in cases])

    wcsv("expression.csv",
         ["expr_iri", "work_iri", "lang", "title"],
         [(e, canon(w), "en", t) for w, (e, t) in title.items()])

    case_set = set(cases)
    wcsv("work_cites_work.csv", ["citing_iri", "cited_iri"],
         [(canon(s), canon(o)) for s, o in cites
          if s not in case_set and o not in case_set])
    wcsv("case_cites_act.csv", ["case_iri", "act_iri"],
         [(canon(s), canon(o)) for s, o in cites
          if s in case_set and o not in case_set])
    write_relations(relations, outside, {w: canon(w) for w in meta})
    wcsv("act_eurovoc.csv", ["work_iri", "eurovoc_iri"],
         [(canon(w), c) for w, c in eurovoc])

    with io.open(os.path.join(HERE, "snapshot_info.txt"), "w",
                 encoding="utf-8") as f:
        today = datetime.date.today().isoformat()
        f.write(f"endpoint: {EP}\n"
                f"snapshot_date: {today}\n"
                f"relations_snapshot_date: {today}\n"
                f"seeds: {', '.join(SEEDS)}\n"
                f"universe: {len(universe)} works\n")
    print(f"[DONE] {time.time() - t0:.0f}s")


if __name__ == "__main__":
    if "--relations-only" in sys.argv[1:]:
        relations_only()
    else:
        main()
