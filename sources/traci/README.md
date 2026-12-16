# TRACI 2.2 — LCIA impact assessment method (EPA)

Characterisation factors of the US EPA (Tool for Reduction and Assessment of Chemicals and
other environmental Impacts), linked to the Federal Elementary Flow List (FEDEFL v1.3).
It forms the impact assessment layer above the inventory data in `../uslci/`.

## Contents
| Artefact | Content |
|---|---|
| source data | `traci22_fedefl13_jsonld.zip` (15.6 MB openLCA JSON-LD) — 10 impact categories with tens of thousands of characterisation factors (for "Human health non-cancer" alone: 23,001 impactFactors), read together with `olca-schema.json` |
| ontology (`endpoints/traci/traci_all.ttl`) | `oriont-lcia-ext.ttl` (ORIONT extension), merged with ORIONT for Ontop |
| `mapping/` | `schema.sql`, `load_traci.py`, `verify_sparql.py` (14 checks against SQL, all pass); R2RML in `endpoints/traci/traci.r2rml.ttl`; details in [MODELING.md](MODELING.md) |

## Modelling basis: ORIONT

The ontology and the R2RML mapping of this dataset follow
Baumanns/Deich/Meisen/Pomp, "Semantic Modeling of Life Cycle Assessment Data Using
Knowledge Graphs" (KG4S2026); the backbone is the ORIONT ontology with the
`oriont-ext:` extension.

The specification, including the deviations from the paper, is in
[../_shared/oriont/MODELING.md](../_shared/oriont/MODELING.md); that folder also holds
`oriont.owl` and `oriont_extension.ttl`. The main deviation is the FlowObject join via
FEDEFL UUIDs instead of via flow names (the paper's name-based join overcounts on these
data).

## Notes
- A simple but large relational schema: method/category/factor is a flat
  three-level hierarchy with high cardinality, in contrast to the deeply chained
  USLCI process data.
- FEDEFL flow UUIDs are identical to those in USLCI → native join between
  inventory (quantity of a flow) and impact (factor per flow).
- Further LCIA methods in the same CC0 repository: ReCiPe, ImpactWorld+, IPCC GWP AR4/5/6.
