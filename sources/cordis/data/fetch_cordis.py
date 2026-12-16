# -*- coding: utf-8 -*-
"""Fetches the CORDIS Horizon Europe bulk and stores the cleaned CSVs in data/.

Source: https://cordis.europa.eu/data/  (Publications Office, CC BY 4.0 —
see ../ATTRIBUTION.md). Two ZIPs:

  cordis-HORIZONprojects-csv.zip             project, organization, euroSciVoc,
                                             legalBasis, webLink, topics, ...
  cordis-HORIZONprojectPublications-csv.zip  projectPublications

Processing:

1. Licence filter. The CORDIS legal notice excludes "materials provided by
   beneficiaries receiving EU funding" from the CC BY 4.0 grant. The column
   `objective` (project abstract) is such beneficiary free text and is
   dropped on write; it is neither in the CSVs nor in the RDF. Short
   structured fields (title, acronym, keywords) are kept, so project.csv
   shrinks from 54 MB to ~5 MB.

2. Number format. Amounts come as "2073781,25" (decimal comma) and are
   normalised to a decimal point so that PG NUMERIC reads them.

3. DOIs. In projectPublications the column `doi` partly holds bare project
   IDs instead of DOIs (1141 rows). Only values with the prefix "10." are
   kept, the rest becomes NULL, to avoid broken https://doi.org/ IRIs.

4. euroSciVoc hierarchy. The code "/23/53/373" is a materialised path; from
   it (a) the concept list incl. all ancestors and (b) the broader edges are
   derived. The official concept IRIs
   (http://data.europa.eu/8mn/euroscivoc/<uuid>) are resolved via
   skos:notation from the official EURIO endpoint and written to
   euroscivoc_concept.csv, so the VKG mints no concept IRIs of its own.

5. Deliverables. Third ZIP
   cordis-HORIZONprojectDeliverables-csv.zip -> deliverable.csv.gz.
   The column `description` is beneficiary free text (short description of
   the deliverable, supplied by the consortium) and is dropped on write, like
   `objective`. The file has no title column (the DET field documentation
   lists `id` and `title`, the CSV does not carry them). Kept:
   deliverableType, url, projectID, projectAcronym, contentUpdateDate, rcn,
   collection. Only deliverables whose project is in the loaded project
   snapshot are written (the deliverables file is newer than the project
   snapshot of 2026-08-08).

Usage:   python fetch_cordis.py            (downloads afresh and writes data/*.csv)
         python fetch_cordis.py --offline  (uses ZIPs already downloaded)
         python fetch_cordis.py --deliverables-only
                  (fetches only the deliverables ZIP; project ids from the
                   existing data/project.csv[.gz]; the benchmark snapshot
                   combines the 2026-08-08 project/publication files with the
                   deliverables fetched 2026-11-04 in this way)
"""
import argparse
import csv
import datetime
import gzip
import hashlib
import io
import json
import os
import sys
import urllib.parse
import urllib.request
import zipfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10 ** 9)

HERE = os.path.dirname(os.path.abspath(__file__))
ZIPS = {
    "projects": "https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip",
    "publications":
        "https://cordis.europa.eu/data/cordis-HORIZONprojectPublications-csv.zip",
    "deliverables":
        "https://cordis.europa.eu/data/cordis-HORIZONprojectDeliverables-csv.zip",
}
# Official EURIO knowledge graph of the Publications Office (Virtuoso).
EURIO_SPARQL = "https://cordis.europa.eu/datalab/sparql"
EUROSCIVOC_SCHEME = ("http://data.europa.eu/8mn/euroscivoc/"
                     "40c0f173-baa3-48a3-9fe6-d6e8fb366a00")

# Beneficiary free texts are not kept (licence exception, see module docstring).
# project.objective and projectDeliverables.description; the writer column
# lists below do not contain either column.
DROP_COLUMNS = {"objective", "description"}

DELIVERABLE_COLS = ["rcn", "projectID", "projectAcronym", "deliverableType",
                    "url", "contentUpdateDate", "collection"]


def _num(v):
    """EU decimal comma -> point. '2073781,25' -> '2073781.25'."""
    v = (v or "").strip()
    if not v:
        return ""
    return v.replace(".", "").replace(",", ".") if "," in v else v


def _doi(v):
    """Real DOIs only; CORDIS partly writes project IDs into the column."""
    v = (v or "").strip().lower()
    return v if v.startswith("10.") and "/" in v else ""


def download(offline, keys=None):
    raw = os.path.join(HERE, "_raw")
    os.makedirs(raw, exist_ok=True)
    paths = {}
    for key, url in ZIPS.items():
        if keys and key not in keys:
            continue
        p = os.path.join(raw, url.rsplit("/", 1)[-1])
        if not offline or not os.path.exists(p):
            print(f"[..] downloading {url}")
            urllib.request.urlretrieve(url, p)
        h = hashlib.sha256(io.open(p, "rb").read()).hexdigest()
        print(f"[OK] {os.path.basename(p)}  {os.path.getsize(p):,} B  sha256={h}")
        paths[key] = (p, h)
    return paths


def read_zip_csv(zip_path, name, ragged_at=None):
    """Reads a CSV from the ZIP, repairing shifted rows on the way.

    Source defect (measured on the snapshot): the field count is not right in
    every row.
      project.csv              193 of 23,451 rows have too many fields
      projectPublications.csv  1,148 of 86,803, of which 1,125 have too few
    The cause is a free-text field (objective or authors) that contains the
    character sequence  ";"  unescaped, so the parser splits it (too many
    fields), or the field is missing from the row (too few). Everything after
    the free text is shifted: a timestamp lands in `rcn` and the grant DOI in
    `Human-validated`.

    Repair: the fields before the free text are correct counted from the left,
    the fields after it correct counted from the right. The head is taken from
    the left and the tail from the right; what remains in between is the free
    text (empty if there are too few fields). For this dataset this loses
    nothing, because the free text is dropped anyway (licence exception, see
    module docstring).

    ragged_at = name of the free-text column at which the source breaks.
    """
    with zipfile.ZipFile(zip_path) as z:
        with z.open(name) as f:
            text = io.TextIOWrapper(f, encoding="utf-8", newline="")
            rd = csv.reader(text, delimiter=";")
            header = next(rd)
            n, out, fixed = len(header), [], 0
            idx = header.index(ragged_at) if ragged_at in header else None
            for row in rd:
                if len(row) != n and idx is not None:
                    tail = n - idx - 1
                    if len(row) >= tail + idx:      # head + tail fit
                        row = (row[:idx]
                               + [";".join(row[idx:len(row) - tail])]
                               + row[len(row) - tail:])
                        fixed += 1
                out.append(dict(zip(header, row)))
    if fixed:
        print(f"[!!] {name}: {fixed} shifted rows realigned over '{ragged_at}' "
              f"(source defect: unescaped '\";\"')")
    return out


def drop_misaligned(rows, name, checks):
    """Empties fields in rows that are still implausible after realignment.

    A few rows (1 in project.csv, 2 in projectPublications.csv) additionally
    carry doubled quotation marks in the free text and cannot be aligned
    unambiguously with the head/tail rule. Only the affected fields are set to
    '' there (the record keeps id/title/amounts), and the count is reported.

    checks = {column: predicate that a valid value must satisfy}
    """
    hit = 0
    for r in rows:
        bad = [c for c, ok in checks.items()
               if (r.get(c) or "").strip() and not ok((r[c] or "").strip())]
        if bad:
            hit += 1
            for c in bad:
                r[c] = ""
    if hit:
        print(f"[!!] {name}: {hit} row(s) remained implausible after alignment "
              f"-> affected fields emptied (not guessed)")
    return rows


def write_csv(name, fieldnames, rows):
    p = os.path.join(HERE, name)
    opener = ((lambda: gzip.open(p, "wt", encoding="utf-8", newline=""))
              if name.endswith(".gz")
              else (lambda: io.open(p, "w", encoding="utf-8", newline="")))
    with opener() as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[OK] {name:28s} {len(rows):>7,} rows")
    return len(rows)


def euroscivoc_iris(notations):
    """Notation -> official concept IRI, fetched from the EURIO KG."""
    out, off = {}, 0
    while True:
        q = ("PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
             "SELECT ?c ?n WHERE { ?c skos:inScheme <%s> ; skos:notation ?n } "
             "ORDER BY ?c LIMIT 1000 OFFSET %d" % (EUROSCIVOC_SCHEME, off))
        req = urllib.request.Request(
            EURIO_SPARQL + "?query=" + urllib.parse.quote(q),
            headers={"Accept": "application/sparql-results+json"})
        b = json.load(urllib.request.urlopen(req, timeout=300))
        b = b["results"]["bindings"]
        for x in b:
            out[x["n"]["value"]] = x["c"]["value"]
        if len(b) < 1000:
            break
        off += 1000
    missing = [n for n in notations if n not in out]
    print(f"[OK] euroSciVoc IRIs from the EURIO KG: {len(out)} "
          f"(missing for our codes: {len(missing)})")
    return out


def deliverables(zip_path, project_ids):
    """projectDeliverables.csv -> deliverable.csv.gz (without `description`).

    Source defect as in project/publications: 27 of 63,280 rows (file dated
    2026-10-05) have too many fields because `description` contains an
    unescaped ";". `description` is field 2 -> head (deliverableType) from
    the left, tail (6 fields) from the right. The column is dropped anyway;
    the kept fields are aligned afterwards.

    Only deliverables whose projectID is in the project snapshot
    (project_ids) are kept; in the file fetched 2026-11-04 all 63,280 qualify,
    0 dropped.
    """
    rows = read_zip_csv(zip_path, "projectDeliverables.csv",
                        ragged_at="description")
    drop_misaligned(rows, "projectDeliverables.csv", {
        "rcn": str.isdigit,
        "url": lambda v: v.startswith("http"),
        "contentUpdateDate": lambda v: len(v) == 19 and v[4] == "-",
    })
    n = len(rows)
    rows = [r for r in rows if (r["projectID"] or "").strip() in project_ids
            and (r["rcn"] or "").strip()]
    print(f"[OK] projectDeliverables.csv: {n:,} rows, {n - len(rows):,} "
          f"dropped (project not in snapshot or no rcn)")
    return write_csv("deliverable.csv.gz", DELIVERABLE_COLS, rows), n - len(rows)


def project_ids_from_disk():
    p = os.path.join(HERE, "project.csv")
    f = (gzip.open(p + ".gz", "rt", encoding="utf-8", newline="")
         if os.path.exists(p + ".gz") else io.open(p, encoding="utf-8", newline=""))
    with f:
        return {r["id"].strip() for r in csv.DictReader(f)}


def write_snapshot(paths, note_deliv=None, keep_existing=False):
    """snapshot_info.txt; one fetch date per distribution.

    keep_existing=True: the existing blocks (projects, publications) stay
    unchanged, only the newly fetched ones are replaced/appended.
    """
    p = os.path.join(HERE, "snapshot_info.txt")
    blocks, order = {}, []
    if keep_existing and os.path.exists(p):
        # A global line "fetched: <date>" applies to all blocks;
        # it is written into every block that is kept.
        glob, cur = "", None
        for line in io.open(p, encoding="utf-8").read().splitlines():
            if line.startswith("fetched:"):
                glob = line.split(":", 1)[1].strip()
            elif line.strip() in ZIPS and not line.startswith(" "):
                cur = line.strip()
                order.append(cur)
                blocks[cur] = ["  fetched %s" % glob] if glob else []
            elif cur and line.startswith("  "):
                blocks[cur].append(line)
            else:
                cur = None
    today = datetime.date.today().isoformat()
    for k, (zp, h) in paths.items():
        if k not in order:
            order.append(k)
        blocks[k] = ["  fetched %s" % today, "  url    %s" % ZIPS[k],
                     "  sha256 %s" % h, "  bytes  %d" % os.path.getsize(zp)]
        if k == "deliverables" and note_deliv:
            blocks[k].append("  note   %s" % note_deliv)
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("CORDIS Horizon Europe bulk snapshot\n")
        for k in order:
            f.write(k + "\n" + "\n".join(blocks[k]) + "\n")
        f.write("\nobjective (project.csv) and description (projectDeliverables.csv)\n"
                "dropped: beneficiary material, excluded from the CC BY 4.0 reuse\n"
                "grant.\n")
    print("[OK] snapshot_info.txt")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--deliverables-only", action="store_true")
    args = ap.parse_args()

    if args.deliverables_only:
        paths = download(args.offline, keys={"deliverables"})
        n, dropped = deliverables(paths["deliverables"][0], project_ids_from_disk())
        write_snapshot(paths, keep_existing=True,
                       note_deliv="%d rows written, %d dropped (project not in "
                                  "snapshot)" % (n, dropped))
        return

    paths = download(args.offline)
    zp, zpub = paths["projects"][0], paths["publications"][0]

    # project
    pr = read_zip_csv(zp, "project.csv", ragged_at="objective")
    for r in pr:
        for c in ("totalCost", "ecMaxContribution"):
            r[c] = _num(r[c])
    drop_misaligned(pr, "project.csv", {
        "rcn": str.isdigit,
        "grantDoi": lambda v: v.startswith("10.3030/"),
        "legalBasis": lambda v: len(v) <= 20,
    })
    write_csv("project.csv",
              ["id", "acronym", "status", "title", "startDate", "endDate",
               "totalCost", "ecMaxContribution", "ecSignatureDate",
               "frameworkProgramme", "masterCall", "subCall", "fundingScheme",
               "legalBasis", "topics", "grantDoi", "rcn", "keywords"], pr)

    # organization
    org = read_zip_csv(zp, "organization.csv")
    for r in org:
        for c in ("ecContribution", "netEcContribution", "totalCost"):
            r[c] = _num(r[c])
        lat, _, lon = (r.get("geolocation") or "").partition(",")
        r["latitude"], r["longitude"] = lat.strip(), lon.strip()
    write_csv("organization.csv",
              ["projectID", "organisationID", "vatNumber", "name", "shortName",
               "SME", "activityType", "street", "postCode", "city", "country",
               "nutsCode", "latitude", "longitude", "organizationURL", "rcn",
               "order", "role", "ecContribution", "netEcContribution",
               "totalCost", "endOfParticipation", "active"], org)

    # euroSciVoc: assignment + concepts + hierarchy
    esv = read_zip_csv(zp, "euroSciVoc.csv")
    write_csv("project_euroscivoc.csv", ["projectID", "euroSciVocCode"], esv)

    titles, parents = {}, {}
    for r in esv:
        code = r["euroSciVocCode"].rstrip("/")
        segs, names = code.split("/")[1:], r["euroSciVocPath"].strip("/").split("/")
        for i in range(len(segs)):
            c = "/" + "/".join(segs[:i + 1])
            if i < len(names):
                titles.setdefault(c, names[i])
            parents[c] = "/" + "/".join(segs[:i]) if i else ""
    iri = euroscivoc_iris({c.rsplit("/", 1)[-1] for c in titles})
    concepts = [{"euroSciVocCode": c,
                 "notation": c.rsplit("/", 1)[-1],
                 "title": titles[c],
                 "broaderCode": parents[c],
                 "depth": c.count("/"),
                 "conceptIri": iri.get(c.rsplit("/", 1)[-1], "")}
                for c in sorted(titles)]
    write_csv("euroscivoc_concept.csv",
              ["euroSciVocCode", "notation", "title", "broaderCode", "depth",
               "conceptIri"], concepts)

    # legalBasis / topics
    write_csv("legal_basis.csv", ["projectID", "legalBasis", "title",
                                  "uniqueProgrammePart"],
              read_zip_csv(zp, "legalBasis.csv"))
    write_csv("topic.csv", ["projectID", "topic", "title"],
              read_zip_csv(zp, "topics.csv"))

    # webLink
    wl = read_zip_csv(zp, "webLink.csv")
    write_csv("web_link.csv",
              ["projectID", "id", "physUrl", "type", "source",
               "availableLanguages", "status"], wl)

    # publications
    pub = read_zip_csv(zpub, "projectPublications.csv", ragged_at="authors")
    # Rows that cannot be realigned: the projectID there is not a project
    # (e.g. 'Project publication'). Without a valid foreign key the
    # publication cannot be assigned to a project, so the row is dropped.
    n_pub = len(pub)
    pub = [r for r in pub if (r["projectID"] or "").strip().isdigit()]
    if len(pub) < n_pub:
        print(f"[!!] projectPublications.csv: {n_pub - len(pub)} row(s) without "
              f"valid projectID dropped (source defect, not assignable)")
    for r in pub:
        r["doi"] = _doi(r["doi"])
    drop_misaligned(pub, "projectPublications.csv", {
        "publishedYear": str.isdigit,
        "rcn": str.isdigit,
    })
    write_csv("project_publication.csv",
              ["id", "projectID", "title", "isPublishedAs", "authors",
               "journalTitle", "journalNumber", "publishedPages",
               "publishedYear", "publisher", "issn", "isbn", "doi", "rcn"], pub)

    # deliverables
    n, dropped = deliverables(paths["deliverables"][0],
                              {(r["id"] or "").strip() for r in pr})

    # Provenance
    write_snapshot(paths, note_deliv="%d rows written, %d dropped (project not "
                                     "in snapshot)" % (n, dropped))


if __name__ == "__main__":
    main()
