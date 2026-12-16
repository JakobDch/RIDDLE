# CMS Medicare — attribution & license

- Source: Centers for Medicare & Medicaid Services (CMS), `data.cms.gov`.
  Datasets: *Hospital All Owners*, *Hospital Enrollments*,
  *Hospital Change of Ownership*, *Hospital Change of Ownership – Owner
  Information* (one PECOS release, extract 2026-07-17, fetched 2026-07-29),
  *Medicare Inpatient Hospitals – by Provider* (all data years 2013–2024,
  fetched 2026-11-04).
- License: **`https://www.usa.gov/government-works`** → US federal
  government work, public domain. Verified 2026-07-29 against the DCAT
  catalogue `https://data.cms.gov/data.json` (then 158 datasets, all with this
  licence) and again 2026-11-04 (3,504 release entries; every distribution
  carries this licence).
- Attribution (courtesy): "Contains data from the Centers for Medicare &
  Medicaid Services."
- Redistributable on Zenodo without restriction.

## Privacy note

All figures are aggregated (per provider and data year) or concern
organisations. CMS suppresses cells with fewer than 11 cases, so there is
no patient-level data.

The source owner tables contain natural persons: first, middle and last
names of individual owners (`owner_type = 'I'`). The agency publishes them on
purpose, for transparency. They are not republished here: `load_cms.py`
sets the three name columns to NULL for every individual owner in
`cms_owner` and `cms_chow_owner` (124,584 + 19,822 rows). Their owner ID,
role, share and flags are kept, so ownership structures still work. For
individual owners `cms:ownerName` is therefore absent. Organisations keep
their names. The same rule applies to natural persons in `uspto`.

## Rebuild from the original source

```bash
python data/fetch_cms.py     # -> data/cms_*.csv.gz  (16 files, 11.4 MB, 219,271 rows)
python mapping/load_cms.py   # -> PostgreSQL 'cms'
```

The fetcher resolves download URLs through the catalogue, not from fixed
paths: the real URLs embed a release date and a UUID
(`.../2026-07/b35ffb60-.../Hospital_All_Owners_...`) and change with every
release. The dataset *titles* are stable. The catalogue lists every release
as its own entry ("<title> : <date>"); the fetcher picks
the PECOS release by the extract date in the file name (`PECOS_RELEASE =
"2026.07.17"`, so a re-run reproduces the loaded state) and every data year
of the inpatient series.

## Ontology

The ontology (`endpoints/cms/cms_all.ttl`) aligns `cms:Hospital` to
`syn:Organization` (from `synthea`). `cms:InpatientProviderSummary` is
deliberately not mapped to `syn:Claim`: a claim is a single case, this is
the sum over all cases of a provider. That level difference is the reason the
dataset is part of the benchmark.
