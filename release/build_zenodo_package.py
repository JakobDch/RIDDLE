#!/usr/bin/env python3
"""Assemble the two Zenodo records (raw tables / materialised KGs) from the exports.

Runs on the host of the PostgreSQL server (see --pg). Inputs:
  --export  directory with raw/<db>/ (database exports) and kg/<graph>/ (materialised graphs)
  --repo    repository root (reads sources/<dataset>/ATTRIBUTION.md and release/manifest.tsv)
  --licences directory with spdx/<ID>.txt and upstream/<file>
Output: --out/raw/*.tar + README.md + ... and --out/kg/*.nt.gz + README.md + ...
Each raw package holds, per database: schema_pre.sql, tables/*.csv.gz, schema_post.sql,
row_counts.tsv; plus ATTRIBUTION*.md and LICENSES/ of its dataset.
"""
import argparse, csv, hashlib, json, os, shutil, subprocess, tarfile, zipfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--export", required=True, type=Path)
ap.add_argument("--repo", required=True, type=Path)
ap.add_argument("--licences", required=True, type=Path)
ap.add_argument("--out", required=True, type=Path)
ap.add_argument("--pg", default="docker exec -i riddle-pg")
ap.add_argument("--pg-user", default="riddle")
ap.add_argument("--only", nargs="*", help="build only these packages (test run)")
ap.add_argument("--raw-only", action="store_true", help="skip the KG record")
ap.add_argument("--kg-only", action="store_true", help="keep existing raw tars (already uploaded), rebuild only the KG record")
a = ap.parse_args()
a.export, a.repo, a.licences, a.out = (p.resolve() for p in (a.export, a.repo, a.licences, a.out))

PD_US = """Public domain (United States Government work)

Works prepared by an officer or employee of the United States Government as part
of that person's official duties are not subject to copyright protection in the
United States (17 U.S.C. § 105). The data of this dataset were published by a
U.S. federal agency. No licence is required for reuse; the source citation given
in ATTRIBUTION.md is a courtesy requested by the agency.
"""
LICENCE_FILES = {"CRTM-LDA": "upstream/gtfs.CRTM_LDA_licencia-de-uso_2026-11-18.html"}

rows = list(csv.DictReader(open(a.repo / "release/manifest.tsv", encoding="utf-8"), delimiter="\t"))
if a.only:
    rows = [r for r in rows if r["dataset"].split()[0] in a.only or r["databases"].split()[0] in a.only]
raw_out, kg_out = a.out / "raw", a.out / "kg"
for d in (raw_out, kg_out):
    d.mkdir(parents=True, exist_ok=True)
stage = a.out / "_stage"
shutil.rmtree(stage, ignore_errors=True)

def licence_files(ids, notices, dest: Path, extra=()):
    dest.mkdir(parents=True, exist_ok=True)
    for lid in ids:
        if lid == "PD-US-Gov":
            (dest / "PD-US-Gov.txt").write_text(PD_US, encoding="utf-8")
        elif lid in LICENCE_FILES:
            src = a.licences / LICENCE_FILES[lid]
            shutil.copy(src, dest / f"{lid}{src.suffix}")
        else:
            src = a.licences / "spdx" / f"{lid}.txt"
            if not src.exists():
                raise SystemExit(f"missing licence text {src}")
            shutil.copy(src, dest / f"{lid}.txt")
    for n in notices:
        shutil.copy(a.licences / "upstream" / n, dest / n)
    for p in extra:
        shutil.copy(p, dest / p.name)

def pg_dump(db, section, path):
    cmd = f"{a.pg} pg_dump -U {a.pg_user} -d {db} --schema-only --no-owner --no-privileges --section={section}"
    with open(path, "wb") as f:
        subprocess.run(cmd, shell=True, check=True, stdout=f)

EXTRA = {  # licence evidence kept in the repo folders
    "agribalyse": ["agribalyse/Licence_Ouverte_v2.0_Etalab.pdf", "agribalyse/agribalyse_core_open_licence_2026.pdf"],
    "agribalyse_lci": ["agribalyse/Licence_Ouverte_v2.0_Etalab.pdf", "agribalyse/agribalyse_core_open_licence_2026.pdf"],
    "epa_tri": ["epa_tri/data/CAMD_EIA_LICENSE.txt"],
}

manifest_out = []
for r in rows:
    datasets, dbs, graphs = r["dataset"].split(), r["databases"].split(), r["kg_graphs"].split()
    lic, notices = r["licences"].split(), (r["upstream_notices"] or "").split()
    pkg = datasets[0] if len(datasets) == 1 else dbs[0]
    p = stage / pkg
    p.mkdir(parents=True)
    extra = [a.repo / "sources" / e for ds in datasets for e in EXTRA.get(ds, [])]
    licence_files(lic, notices, p / "LICENSES", extra)
    for ds in datasets:
        name = "ATTRIBUTION.md" if len(datasets) == 1 else f"ATTRIBUTION_{ds}.md"
        shutil.copy(a.repo / "sources" / ds / "ATTRIBUTION.md", p / name)
    n_tables = n_rows = 0
    for db in dbs:
        src = a.export / "raw" / db
        if not (src / ".done").exists():
            raise SystemExit(f"export of {db} incomplete")
        if not a.kg_only:
            d = p / db
            d.mkdir()
            pg_dump(db, "pre-data", d / "schema_pre.sql")
            pg_dump(db, "post-data", d / "schema_post.sql")
            os.symlink(src / "tables", d / "tables")
            shutil.copy(src / "row_counts.tsv", d / "row_counts.tsv")
        for line in open(src / "row_counts.tsv", encoding="utf-8"):
            n_tables += 1
            n_rows += int(line.rstrip("\n").split("\t")[2])
    tar_path = raw_out / f"{pkg}.tar"
    if a.kg_only:
        if not tar_path.exists():
            raise SystemExit(f"--kg-only but {tar_path} missing")
    else:
        with tarfile.open(tar_path, "w", dereference=True) as t:
            t.add(p, arcname=pkg)
    for g in ([] if a.raw_only else graphs):
        gsrc = a.export / "kg" / g
        if not (gsrc / ".done").exists():
            raise SystemExit(f"KG {g} incomplete")
        dst = kg_out / f"{g}.nt.gz"
        dst.unlink(missing_ok=True)
        os.link(gsrc / f"{g}.nt.gz", dst)  # hard link: no second copy on disk
    tsv = lambda g: a.export / "kg" / g / "triples.tsv"
    triples = {g: int(open(tsv(g)).read().split("\t")[1]) if tsv(g).exists() else None for g in graphs}
    manifest_out.append({"package": pkg, "datasets": datasets, "databases": dbs, "licences": lic,
                         "tables": n_tables, "rows": n_rows, "graphs": triples,
                         "tar_bytes": tar_path.stat().st_size})
    print(f"{pkg:16s} tables={n_tables:4d} rows={n_rows:>12,} graphs={triples}", flush=True)

# shared licence folder for both records
alllic = stage / "LICENSES"
ids = sorted({l for r in rows for l in r["licences"].split()})
licence_files(ids, sorted({n for r in rows for n in (r["upstream_notices"] or "").split()}), alllic,
              sorted({a.repo / "sources" / e for v in EXTRA.values() for e in v}))
for d in (raw_out, kg_out):
    with zipfile.ZipFile(d / "LICENSES.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(alllic.iterdir()):
            z.write(f, f"LICENSES/{f.name}")
    # attribution texts of all datasets also in the KG record
with zipfile.ZipFile(kg_out / "ATTRIBUTION.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for r in rows:
        for ds in r["dataset"].split():
            z.write(a.repo / "sources" / ds / "ATTRIBUTION.md", f"ATTRIBUTION/{ds}.md")
json.dump(manifest_out, open(a.out / "manifest.json", "w", encoding="utf-8"), indent=1)
shutil.copy(a.out / "manifest.json", raw_out / "manifest.json")
shutil.copy(a.out / "manifest.json", kg_out / "manifest.json")

for d in (raw_out, kg_out):
    lines = []
    for f in sorted(d.iterdir()):
        if f.name in ("SHA256SUMS.txt", "README.md"):
            continue
        h = hashlib.sha256()
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 24), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {f.name}")
    (d / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(d, len(lines), "files,", round(sum(f.stat().st_size for f in d.iterdir()) / 1e9, 2), "GB")
shutil.rmtree(stage)
