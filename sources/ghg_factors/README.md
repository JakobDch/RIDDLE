# GHG emission factors (EPA + DEFRA) — reporting layer

Two widely used official emission factor registers for corporate accounting under the
GHG Protocol, as used for Scope 1/2/3 reporting (CSRD, SEC Climate Rule). The schema is
small and flat, in contrast to the chained LCI data in `../uslci/`.

## Contents

| Artefact | Content |
|---|---|
| source data | `epa_ghg_emission_factors_hub_2025.xlsx` (EPA GHG Emission Factors Hub 2025, January 2025; 12 tables: Stationary/Mobile Combustion, eGRID Scope 2 factors and grid gross loss (T&D losses), Steam and Heat, Business Travel, Commuting, Transport, Waste, GWPs; 1,220 emission factors + 27 grid gross loss values + 62 GWPs loaded) + `defra_ghg_conversion_factors_2026_flat_v1.2.xlsx` (UK DESNZ/DEFRA GHG conversion factors 2026, flat file version 1.2, republished 2026-07-31; 8,748 rows × 10 columns, flat-file format: ID/Scope/Level1-4/UOM/GHG/factor; 8,740 factors loaded). The flat file is used instead of the full set (xlsx): it is the publisher's machine-readable form and holds every factor of the full set; the full set's "Fuel properties" and "Conversions" sheets (calorific values, densities, unit conversions; no emission factors) are not loaded. Version details and checksums in ATTRIBUTION.md |
| ontology | ECFO (Emission Conversion Factor Ontology, CC BY 4.0) + `ecfo-ext.ttl`; served merged as `endpoints/ghg_factors/ghg_factors_all.ttl` |
| `mapping/` | `schema.sql` (3 tables), `load_ghg.py` (positional parser per EPA table), `verify_sparql.py`; R2RML in `endpoints/ghg_factors/ghg_factors.r2rml.ttl` |

## Modelling

The model reuses ECFO with a small extension; see [MODELING.md](MODELING.md).

## Notes

- The two registries have the same semantics but a different schema and a different
  category hierarchy (EPA: sheet-based; DEFRA: Level1-4 hierarchy), which supports
  schema-heterogeneous federation questions.
- Both are published annually, so versioning and temporal questions are possible.
- ECFO comes with a conversion factors KG and SPARQL endpoint of its own
  (https://w3id.org/ecfo), usable as an alignment reference.
