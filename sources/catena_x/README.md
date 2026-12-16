# Catena-X — IRS test data on Eclipse Tractus-X SAMM aspect models

Automotive supply-chain data space: digital twins of vehicles, batteries,
modules, cells and materials, described by the Catena-X SAMM aspect models and
linked by bills of materials across 14 business partners. One endpoint holds
everything (`catena_x`); four role endpoints split the same data along company
boundaries (`cx_oem`, `cx_tier1`, `cx_tier2`, `cx_material`).

## Source

- Data: Eclipse Tractus-X IRS test data v1.7.0 (reduced set as published in
  the IRS repository); the share of the full Test Data Generator package is
  unknown because that package is not retrievable. Files `CX_Testdata_v1.7.0_PartInstance-reduced.json` (494 twins)
  and `CX_Testdata_v.1.7.0_PartType.json` (43 twins) from
  `eclipse-tractusx/item-relationship-service`, `local/testing/testdata/`.
- Schema: SAMM aspect models from `eclipse-tractusx/sldt-semantic-models`
  (CC BY 4.0); the model versions used are listed in `ATTRIBUTION.md`.
- Licences and attribution: `ATTRIBUTION.md`.

## Contents

| Artefact | Description |
|---|---|
| data | the two IRS test-data files (6.1 MB + 0.5 MB), loaded completely: 537 twins, all 23 aspect types |
| `mapping/` | `load_catena_x.py` + `build_aspects.py` → PostgreSQL DB `catena_x`, 73 tables, 15,678 rows; `partition_by_role.py` → DBs `catena_x_{oem,tier1,tier2,material}`; `samm_to_owl.py` + `resolve_deps.py` translate the SAMM models to OWL |
| R2RML | `../../endpoints/catena_x/catena_x.r2rml.ttl` (one mapping for all five endpoints) |
| ontology | `../../endpoints/catena_x/catena_x_all.ttl`: the extension ontology (the classes and properties the mapping uses; aspect vocabulary from the SAMM models) merged with the mechanical SAMM→OWL translation of seven aspect models |
| verification | `mapping/verify_sparql.py` (targeted checks + every class and property SQL vs SPARQL; `--all` for the five endpoints), `mapping/verify_federated.py` |

Endpoints (Ontop 5.4.0): `catena_x` :18114, `cx_oem` :18110, `cx_tier1` :18111,
`cx_tier2` :18112, `cx_material` :18113; all five are FedX members.

Modelling, partitioning rules and known data defects: `MODELING.md`,
`DATA_QUALITY.md`.
