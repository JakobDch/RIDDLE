# Attribution

- Schema source: Open Contracting Partnership, open-contracting/standard, branch 1.2-dev
- Schema licence: Apache License 2.0 — evidence: https://raw.githubusercontent.com/open-contracting/standard/1.2-dev/LICENSE (checked 2026-07-27; there is NO master branch)
- Instance data: Dirección Nacional de Contrataciones Públicas (DNCP), Paraguay, OCDS publication 63 on the Open Contracting Data Registry (https://data.open-contracting.org/en/publication/63), 2026 year file as of 2026-07-29 (5,027 processes) — CC BY 4.0
- Other publishers (not loaded): licence per publisher (UK FTS/CF: OGL v3.0)
- Attribution used: "Contains public procurement data of the Dirección Nacional de Contrataciones Públicas (DNCP), Paraguay, published in OCDS via the Open Contracting Data Registry, licensed under CC BY 4.0. Restructured into relational tables and mapped to RDF."

## Personal data

Many suppliers in the Paraguayan data are natural persons, identified by name and RUC tax
number. The data has no field that separates them from companies.
- Not loaded: contact points (`contactPoint` name, e-mail, telephone). The loader does not read them.
- Not republished: street addresses. `load_ocds.py` sets `ocds_party.street_address` to NULL for every party, so `ocdsx:hasStreetAddress` carries no data.
- Kept: party names and RUC numbers. Awards cannot be told apart without them, and DNCP publishes them as part of the procurement record.
