# Agribalyse — Modelling (Ontology + R2RML)

## Role: the alignment case

Agribalyse is not joined to `../uslci` or `../traci` by identifier. It
uses the EF 3.0 method instead of TRACI, French labels, CIQUAL/AGB product codes, and
reports aggregated product results rather than unit-process inventories. Answering
"compare the climate impact across the two databases" therefore requires semantic
alignment, not a key join.

10 of the 20 EF categories have a TRACI counterpart, and of those only four share the
same unit:

| EF 3.0 (Agribalyse) | Unit | TRACI 2.2 | |
|---|---|---|---|
| Climate change | kg CO2 eq | Global warming | same unit |
| Eutrophication, freshwater / marine | kg P eq / kg N eq | Eutrophication (Freshwater/Marine) | same unit |
| Ozone depletion | kg CFC-11 eq | Ozone depletion | same unit |
| Acidification | mol H+ eq | Acidification | kg SO2 eq |
| Ecotoxicity, freshwater | CTUe | Freshwater ecotoxicity | CTUeco |
| Particulate matter | disease incidence | Human health – particulate matter | PM 2.5 eq |
| Photochemical ozone formation | kg NMVOC eq | Smog formation | kg O3 eq |
| Human toxicity, cancer / non-cancer | CTUh | Human health – cancer / non-cancer | CTUcancer / CTUnoncancer |

Ten EF categories have no TRACI counterpart (water use, land use, ionising radiation,
resource use, the three climate-change sub-indicators, the aggregated single score).

The one soft anchor is `lci_name`, which is English in the source and names the
underlying inventory process. It is not used as a join key (see "Unjoined by design").

## Ontology: ORIONT + agri extension

ORIONT constructs reused unchanged: `Activity`, `ImpactCategory`,
`ImpactCategoryIndicator`, `IndicatorUnit`, `LCIAResult`, `LCStage`, `Method`,
`hasLCStage`, `hasLCIAResult`, `assessesImpactCategory`, plus
`oriont-ext:hasActivityName`.

`oriont:LCStage` is one of the ORIONT constructs that the KG4S2026 instantiation does
not exercise. Agribalyse has six stages from
agriculture to consumption.

Own extension (`oriont-agri-ext.ttl`, 4 classes / 20 properties):

| Gap | Added |
|---|---|
| A characterised result carrying a value, a category and a stage | `CharacterisedResult ⊑ LCIAResult`, `hasResultValue`, `resultOf`, `forImpactCategory`, `forLifeCycleStage` |
| Food product identity | `FoodProduct ⊑ Activity`, `hasAgbCode`, `hasCiqualCode`, `hasFoodGroup`, `hasLciName`, … |
| Data quality rating | `hasDataQualityRating` (DQR 1–5) |
| Recipe composition | `Ingredient`, `hasIngredient` |

`CharacterisedResult` is the substantive addition: the paper notes that ORIONT's
`LCIAResult` is "only weakly embedded": it carries no numeric value and no link to the
category it belongs to, both of which a results database needs.

## Schema: unpivoting

The wide source tables are a cross product: 20 indicators × 6 life cycle stages
produce 120 of the 131 columns (the rest are descriptive and DQR columns). Kept as they
are, they would require about 100 near-identical ontology properties. They are therefore unpivoted into long form `(product, category, stage, value)`,
which also makes the data structurally comparable to `../uslci` and `../traci`.

| Table | Rows |
|---|---|
| `agb_product_stage_impact` | 294,120 (unpivoted from 131 columns) |
| `agb_ingredient_impact` | 104,737 |
| `agb_product_impact` | 49,020 |
| `agb_ingredient` | 6,161 |
| `agb_product` | 2,451 |

## Verification against Ontop 5.4.0

15/15 checks passed (`mapping/verify_sparql.py`, endpoint `:18171`). The most
climate-intensive products are all lamb dishes (52.4–52.5 kg CO₂ eq), and aggregated over
stages, agriculture dominates (11,271 kg CO₂ eq) ahead of packaging (1,115) and
transport (936).

### Modelling decisions and data properties

1. `hasLciName` has no `rdfs:domain`. Both products and ingredients carry an LCI name.
   With `rdfs:domain FoodProduct`, OWL's conjunctive reading would make every ingredient a
   `FoodProduct` (8,612 instead of 2,451). The same applies to `oriont:hasLocation`.
2. ORIONT ships seven predefined `LCStage` individuals (Design-R&D, Manufacturing,
   End-of-life, …), so a plain count returns 13 instead of the 6 Agribalyse stages (the
   same pattern as the predefined `AccountingStandard` individuals in `gleif_l2`). The
   individuals belong to the published ORIONT ontology, which is not altered; questions
   counting stages must restrict to the data namespace
   `https://agribalyse.ademe.fr/data/lcstage/`.
3. Results exist at three levels (product total, product×stage, ingredient), all typed
   `CharacterisedResult`. Distinguishing them requires the presence or absence of
   `resultOf` / `forLifeCycleStage` / `resultOfIngredient`, not the class.
4. `Code AGB` is not a clean primary key across distributions: the stage file writes
   the codes 1–6 zero-padded (`0001` …); the synthesis and ingredient files use `1` ….
   The loader maps the padded codes onto the product codes.
5. Totals and parts coexist. `climate_change` is the sum of its three sub-indicators
   (`climate_change_biogenic`, `_fossil`, `_luluc`), and the product total is the sum of
   the six stage results; summing all results of a product counts the same impact
   several times. `ef_single_score` is a weighted aggregate of all categories.
6. Header normalisation. Some source headers contain a non-breaking space before the
   colon (`santé humaine : substances …`) or a double space (`Eutrophisation marine  - …`).
   The loader normalises whitespace in headers so that every impact category is matched,
   including *Human toxicity, cancer*, *Human toxicity, non-cancer* and
   *Eutrophication, marine*.

## Mapping scope

- Data quality. The stage file carries the data quality rating at full precision and
  its four criteria (P, TiR, GR, TeR), loaded as `dqr_global`, `dqr_p`, `dqr_tir`,
  `dqr_gr`, `dqr_ter` and mapped as `agriext:hasDqrPrecision`,
  `hasDqrTimeRepresentativeness`, `hasDqrGeographicalRepresentativeness`,
  `hasDqrTechnologicalRepresentativeness`.
- Ingredient results link to their ingredient via `agriext:resultOfIngredient`.
- `agriext:isAirFreighted` is `xsd:boolean`.
- Not mapped: `agb_product.score_unique_ef` and `agb_ingredient.score_unique_ef`
  (copies of the `ef_single_score` result), `dqr_global` (the two-decimal DQR of the
  synthesis file is `agriext:hasDataQualityRating`). The ingredient file's product columns
  (CIQUAL code, name, groups, LCI name) repeat the product and are not loaded.
- `code saison` stays a code (0/1/2); Agribalyse publishes no meaning for it in the
  distributed files.
- The merged ontology applies the multi-domain correction for ORIONT properties with
  several `rdfs:domain`s (read conjunctively), see
  [../_shared/oriont/MODELING.md](../_shared/oriont/MODELING.md).

## Unjoined by design

The `lci_name` anchor is English and names the inventory process, so a string match to
`../uslci` processes would work in places. It is not turned into a mapping, so that this
dataset remains the *alignment* case.

## Reproduction

```bash
python load_agribalyse.py    # unpivots the 131-column table
python verify_sparql.py      # the alignment comparison needs TRACI on :18170
```

The merged ontology served by the endpoint is `endpoints/agribalyse/agribalyse_all.ttl`.


## Modelling rationale behind ontology definitions

- `https://orienting.eu/oriont-agri-ext#hasLciName`: name of the underlying life cycle
  inventory process. Unlike the other Agribalyse labels this one is English in the
  source, which makes it the most promising anchor for aligning products with `../uslci`.
  Declared without rdfs:domain: both FoodProduct and Ingredient carry an LCI name, and in
  OWL two domains are read as a conjunction, which would make every ingredient a
  FoodProduct as well (8,612 instead of 2,451). The same applies to oriont:hasLocation,
  see `../uslci/MODELING.md`.
