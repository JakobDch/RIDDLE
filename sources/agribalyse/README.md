# Agribalyse (ADEME) — agricultural and food life-cycle assessment (LCA)

The French reference life-cycle assessment database for food: 2,451 products with 20
indicators (the 16 impact categories of the EU Environmental Footprint method, the EF
single score and 3 climate-change sub-indicators) plus the data quality rating (DQR).

Release: AGRIBALYSE v3.2, open CSV layer on data.ademe.fr (Synthèse and Détail par
ingrédient updated 2025-02-27, Détail par étape 2025-09-05). The download slugs
read `agribalyse-31-*`; the content is v3.2. It is a European federation party alongside `../uslci/`: the same domain,
a different schema and a different language (French columns).

## Contents
| Artefact | Content |
|---|---|
| Data | all three open distributions (licence field `lov2` per dataset): `agribalyse_synthese.csv` (2,451 records × 32 columns), `agribalyse_detail_par_etape.csv` (2,451 × 131, indicators per life-cycle stage), `agribalyse_detail_par_ingredient.csv` (6,161 × 24). The files contain blank trailing lines (14,956 / 14,963 / 8,882 physical lines); the loader skips them, nothing else is dropped. Download: [data/DOWNLOAD.md](data/DOWNLOAD.md) |
| Ontology | `oriont-agri-ext.ttl` (ORIONT extension), merged with ORIONT for Ontop (`../../endpoints/agribalyse/agribalyse_all.ttl`) |
| Mapping | `../../endpoints/agribalyse/agribalyse.r2rml.ttl`; `mapping/load_agribalyse.py`, `mapping/verify_sparql.py` (15/15 checks against SQL); details in [MODELING.md](MODELING.md) |

## Modelling specification: ORIONT

The ontology and the R2RML mapping of this dataset follow
Baumanns/Deich/Meisen/Pomp, "Semantic Modeling of Life Cycle Assessment Data Using
Knowledge Graphs" (KG4S2026); the backbone is the ORIONT ontology with the
`oriont-ext:` extension. The specification, including the deviations from the paper, is in
[../_shared/oriont/MODELING.md](../_shared/oriont/MODELING.md), next to `oriont.owl` and
`oriont_extension.ttl`. The main deviation is the FlowObject join via FEDEFL UUIDs instead
of flow names (the paper's name-based join overcounts on these data).

## Notes
- Licence: what is open (Etalab LO 2.0) is the CSV/LCIA layer and
  the "Agribalyse 3.2 Core" variant. The full LCI process variant (SimaPro/openLCA
  export) contains ecoinvent processes and requires an ecoinvent licence; it is not used.
- Process inventories (LCI) are not part of this source. This dataset covers the open
  LCIA/CSV layer completely. The process inventories of the Core variant (inputs,
  emissions and resources per process) form the separate source `../agribalyse_lci/`.
- Column names and product designations are French, so NL questions need label mapping
  (the same situation as with `../mastr/`, where it is German).
- The structure is relational: product × life-cycle stage × ingredient × impact
  category. `Code AGB` / `Code CIQUAL` are the product keys across all three files;
  `LCI Name` is the process name. The 131 columns in "par étape" are a wide
  cross product (20 indicators × 6 stages = 120, plus 11 descriptive and DQR columns);
  the loader unpivots them into (product, stage, category, value).
