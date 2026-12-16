# cordis — download sources and checksums

Everything here can be reproduced with `python fetch_cordis.py`
(`--offline` uses ZIPs already downloaded in `_raw/`).

## Bulk distributions (Publications Office, CC BY 4.0)

Projects and publications: retrieval date 2026-08-08, file status of the
source 2026-08-06 (monthly). Deliverables: retrieval date 2026-11-04
(`fetch_cordis.py --deliverables-only`), file status 2026-10-05
(HTTP Last-Modified 2026-10-08); restricted to the projects of the 2026-08-08
snapshot — all 63,280 rows qualify, 0 dropped.

| Distribution | URL | Bytes | SHA-256 |
|---|---|---:|---|
| Horizon Europe — projects | `https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip` | 36,672,015 | `f91d5b6d7f952a4eeb725f4917576ffba652b6b03739d2ba763fa67b5dee6d22` |
| Horizon Europe — publications | `https://cordis.europa.eu/data/cordis-HORIZONprojectPublications-csv.zip` | 13,132,080 | `9975432c6696df3692b34e0eb66bedcedfb5d94b1df1a406cb7721b2e0f0b8a9` |
| Horizon Europe — deliverables | `https://cordis.europa.eu/data/cordis-HORIZONprojectDeliverables-csv.zip` | 5,003,262 | `9df671102d585b83bf6118643c69c50c9776b175b550e7c12ae3f9af3092f2c1` |

Catalogue entry:
<https://data.europa.eu/data/datasets/cordis-eu-research-projects-under-horizon-europe-2021-2027>

## euroSciVoc concept IRIs

Not contained in the bulk files. The official concept IRIs are resolved via
`skos:notation` against the EURIO knowledge graph of the Publications
Office (1,078 concepts in the scheme, of which all 1,013 used in the data are
matched):

- Endpoint: `https://cordis.europa.eu/datalab/sparql`
- Scheme: `http://data.europa.eu/8mn/euroscivoc/40c0f173-baa3-48a3-9fe6-d6e8fb366a00`

## Ontology

- EURIO v2.4: `http://data.europa.eu/s66#` via content negotiation
  (`Accept: text/turtle`) → CELLAR distribution `EURIO.ttl`, used unmodified
  in the merged ontology `endpoints/cordis/cordis_all.ttl`.

## What is not used from the ZIP

| File | Reason |
|---|---|
| `project.csv` → column `objective` | beneficiary free text, excluded from the CC BY 4.0 release (see `../ATTRIBUTION.md`) |
| `projectDeliverables.csv` → column `description` | beneficiary free text (the consortium's description of its deliverable), same exclusion |
| deliverables ZIP → `documentation.zip` | field documentation only (`DET_fields_description.pdf`, source of the deliverable type codes in `../mapping/schema.sql`) |
| `policyPriorities.csv` | structurally confused sparse flag rows without stable semantics |
| `webItem.csv` | 831 B, effectively empty |
| `information.zip` | accompanying documentation only |

## Known source defects (handled in the fetch script)

| Defect | Extent | Treatment |
|---|---:|---|
| unescaped `";"` in free text → shifted columns | 193 rows `project.csv`, 1,146 `projectPublications.csv`, 27 `projectDeliverables.csv` | realigned head-from-the-left/tail-from-the-right |
| additionally doubled quotation marks | 1 project row, 2 publication rows | affected fields emptied, or row without a valid `projectID` discarded |
| EU decimal comma `2073781,25` | 4,507 project rows | normalised to a point |
| project IDs instead of DOIs in the field `doi` | 1,141 rows | only values with the prefix `10.` adopted |
| two NUTS codes/countries in one field | 17 and 2 rows respectively | raw value retained; only the first code used for the IRI |
