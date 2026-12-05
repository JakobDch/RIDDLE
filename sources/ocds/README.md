# OCDS — Open Contracting Data Standard (Release Schema 1.2-dev)

Standardised target schema for procurement data: 31 object types / 242 fields
(counted programmatically in the schema, 2026-07-27). In the benchmark it serves as a harmonisation schema, with
instance data from a publisher with an open licence.

## Scope of the instance data
DNCP Paraguay (Dirección Nacional de Contrataciones Públicas, OCDS publication 63 on the
Open Contracting Data Registry, CC BY 4.0), 2026 year file as of 2026-07-29: 5,027
processes, releases 2026-01-02 – 2026-06-18 (≈ 2 % of the publisher's 246,686 tenders
2011–2026). The whole year file at that date is loaded, not a sample.

Loaded: processes (tender, planning budget), parties and roles, lots, items with
classifications, awards with suppliers and lots, contracts (13,387), payments under contracts
(132,923 transactions), bids (2,797 in 451 processes, with tenderers and lots).
Not loaded (procedural detail out of scope): auctions, complaints, related processes,
documents, milestones, amendments, `tender.tenderers` (tenderer role is in the party roles,
bid tenderers in the bids), enquiry/contract/other periods, budget allocation records
(`financialProgress`, purchase orders). 27,302 contract-list entries that carry only a budget
code are not typed as contracts. Details: [MODELING.md](MODELING.md).

## Contents
| Artefact | Content |
|---|---|
| `data/` | `fetch_ocds.py` downloads the 2026 year file to `paraguay_sample.jsonl.gz` (see above). Publisher licences in `data/DOWNLOAD.md` |
| Ontology | `epo-ocds-ext.ttl` on top of ePO (the ontology of `../ted`); merged into `../../endpoints/ocds/ocds_all.ttl` |
| `mapping/` | `schema.sql`, `load_ocds.py`, `verify_sparql.py`; mapping `../../endpoints/ocds/ocds.r2rml.ttl`; all 141 Ontop checks pass (`verify_sparql.py`, endpoint `:18126`), see [MODELING.md](MODELING.md) |

## Notes
- Apache 2.0 applies only to the standard/schema, not to publisher data; the Paraguay DNCP data are CC BY 4.0 (open publishers and their licences in DOWNLOAD.md).
- Deeply nested JSON; the OCP's flatten-tool exists as a normalisation aid.
