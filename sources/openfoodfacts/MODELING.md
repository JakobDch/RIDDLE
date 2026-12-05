# Open Food Facts — Modelling (Ontology + R2RML)

Verified against Ontop: all 149 structural checks pass and all 7 competency questions return results.
Endpoint `:18130`.

## Design: two external vocabularies

The dataset carries two different things: a product passport
and an environmental balance. Each has an established vocabulary, and neither covers
both, so both vocabularies are used instead of an own ontology:

| Layer | Vocabulary | Licence | State |
|---|---|---|---|
| Product passport | GS1 Web Vocabulary v1.18 | Apache-2.0 | `dct:modified 2026-06-01`, dereferenceable |
| Environmental impact | ORIONT (+ `oriont-ext`) | ORIENTING project | as in `../uslci/`, `../traci/`, `../agribalyse/` |
| Gaps | `off-ext.ttl` | — | 7 object properties, 42 datatype properties |

Examined and not used: FoodOn (45,109 classes, but no concept for
GTIN or brand; it classifies generic, unbranded foodstuffs),
schema.org (too coarse), AGROVOC/ONS/ECFO (wrong subject matter).

### The OFF-native ontology is not used

Open Food Facts itself supplies an RDF export (642 MB, updated daily)
against `http://data.lirmm.fr/ontologies/food#`. It is not used, for three reasons:

- The namespace has not resolved for years. Since 2019-11-04, LOV has recorded
  "The ontology is not available in the LIRMM server"; the host accepts no
  connections (checked 2026-07-29).
- OFF itself calls the export "an experiment, not actively maintained
  anymore".
- The ontology has 6 classes / 51 properties, almost exclusively nutritional values, with no
  packaging, no labels, no origin, no brand. The export is therefore
  poorer than the raw data.

A VKG against a dead namespace IRI would not be publishable.

## Three modelling decisions

### 1. OFF tags remain literals; they are not emitted as GS1 codes

GS1 maintains code lists: 99 packaging materials, 210 allergens, 64
label accreditations. Open Food Facts uses its own, crowdsourced taxonomies
(`en:pet-1-polyethylene-terephthalate`, `en:organic`).

Emitting an OFF tag as a `gs1:PackagingMaterialTypeCode` would be a false
claim of conformity: the code lists are not congruent, and no
alignment has been verified. The tags are therefore attached as literals to
`offext:has*Tag`, while the GS1 structure (Product → PackagingDetails →
PackagingMaterialDetails) is adopted in full. An alignment could replace the
literals without changing the structure.

### 2. The packaging phase receives no invented life-cycle stage

ORIONT defines seven `LCStage` individuals (PEFCR + two of its own). The
comparison with the six Agribalyse phases that OFF supplies:

| OFF/Agribalyse | ORIONT `LCStage` | |
|---|---|---|
| `co2_agriculture` | `Raw material acquisition` | one to one |
| `co2_processing` | `Manufacturing` | one to one |
| `co2_transportation` | `Installation/distribution/retail` | collapses |
| `co2_distribution` | `Installation/distribution/retail` | collapses |
| `co2_consumption` | `Use` | one to one |
| `co2_packaging` | — | no correspondence |

Transport and distribution fall onto the same ORIONT stage. This
granularity conflict is kept: the question "how high
is the distribution share?" has two defensible readings (the
`distribution` value alone or the sum of the two). Both source values remain
distinguishable via `offext:hasSourcePhase`.

In PEF, packaging is not a life-cycle phase but a material contribution
across several phases. Inventing an eighth stage would break ORIONT's
PEF conformity. The value is retained as an `oriont:LCIAResult`,
only without `hasLCStage`.

### 3. Exact and proxy match are distinguished

OFF carries two fields: `agribalyse_food_code` (an exact hit) and
`agribalyse_proxy_food_code` (a borrowed value of a generic
reference product). Observed: sesame crackers and Nutella biscuits both carry
`24000, Biscuit sec, sans précision`, i.e. the same footprint for entirely
different products.

`offext:isProxyMatch` records the distinction. The question "how high is the
CO2 footprint of this product?" is therefore ambiguous because of the data: the
assigned value, or the finding that no value of its own exists for this product.

## Two corrections applied to GS1 v1.18

Both are interventions in an external vocabulary. They are applied in the
merged ontology served by the endpoint (`endpoints/openfoodfacts/off_all.ttl`); the GS1 source file is not
edited.

### 1. The same multiple-`rdfs:domain` problem as in ORIONT

ORIONT declares several `rdfs:domain`s for six properties, which OWL reads
conjunctively. GS1 v1.18 has the same defect in 19 further properties, among
them `gs1:gtin` (`schema:Product` AND `gs1:Product`).

Without correction, every product with a GTIN would also be inferred as a
`schema:Product`. The merge step that rewrites multiple domains into an
`owl:unionOf` for the ORIONT datasets (`uslci`, `traci`, `agribalyse`) applies to
GS1 as well; 25 properties are corrected (6 ORIONT + 19 GS1).

### 2. 96 properties with contradictory typing

Without this correction Ontop refuses to start, rather than merely drawing wrong
inferences:

```
java.lang.RuntimeException: DataProperty not found:
    https://ref.gs1.org/voc/relatedVideo
```

Cause: GS1 declares 81 `owl:ObjectProperty` with an xsd range
(`gs1:relatedVideo` → `xsd:anyURI`; likewise `packagingDate`, `harvestDate`,
`sellByDate`, `bestBeforeDate` → `xsd:date`) and 13 `owl:DatatypeProperty` with
a class range (`gs1:exactDiscountAmount` → `gs1:PriceSpecification`).
OWLAPI reads the range axiom according to the range but finds the property
registered under the other type, and aborts.

The merge step aligns the type with the range (the range is the more specific,
checkable statement); 96 properties are corrected. None of them is used by the
OFF mapping; the correction is required only so that the ontology loads.

The same correction is needed whenever GS1 is used with Ontop.

## A subset instead of the full dump

The full dump has 4,648,000 products, the greater part of them nearly empty.
Inclusion criterion (`mapping/filter_off.py`): barcode present and
(Agribalyse match or structured packaging information).

| | |
|---|--:|
| read | 4,648,000 |
| retained by the filter (subset lines) | 495,002 |
| of these with an Agribalyse match | 98,522 |
| of these with `packagings` | 408,829 |
| of these with both | 12,349 |
| loaded products (distinct barcodes) | 494,984 (10.6 %) |

The filter writes 495,002 lines; 18 barcodes occur twice in them. The loader
(`load_off.py`, `seen` set) collapses duplicate barcodes and keeps the first
occurrence, so 494,984 products are loaded; 3 Agribalyse links are dropped
with the duplicates (98,522 → 98,519). Whether the 18 were identical records
cannot be checked from the published data (neither the dump nor the subset file is
part of the repository). All other
figures in this document refer to the 494,984 loaded products.

In short: Open Food Facts products with an Agribalyse match or
structured packaging data — 494,984 of 4,648,000 products (10.6 %) of the
2026-07-29 dump. Counts over this endpoint (products of a brand, products sold
in a country, …) are counts within this subset, not within Open Food Facts.

The two passport characteristics barely overlap: only 2.5 % of the included products
carry both an environmental balance and structured packaging information.

## Schema

12 tables from the 2026-07-29 dump (plus 3 nutrition tables from the
2026-11-04 dump revision, see below), a faithful flattening of the JSONL. Every multi-valued OFF field
(`*_tags`, `packagings[]`) becomes a table of its own, not a repeating group,
because Ontop produces self-join explosions on denormalised collections
(as observed with `../catena_x/`).

| Table | Rows |
|---|--:|
| `off_product` | 494,984 |
| `off_brand` | 100,986 |
| `off_product_brand` | 527,643 |
| `off_packaging` | 568,577 |
| `off_category` | 3,103,799 |
| `off_label` | 997,317 |
| `off_origin` | 149,090 |
| `off_country` | 595,812 |
| `off_allergen` | 770,106 |
| `off_ingredient` | 8,509,658 |
| `off_lcia_result` | 1,379,266 |
| `off_agribalyse_link` | 98,519 |
| *subtotal (2026-07-29 dump)* | *17,295,757* |
| `off_nutrient` | 4,261,763 |
| `off_nutrition` | 436,830 |
| `off_ecoscore_adjustment` | 494,750 |
| total (15 tables) | 22,489,100 |

Column widths are measured. `nutriscore_grade` carries not only letters
but also `not-applicable` (14 characters) and `a-plus`; the longest
category tag has 1,277 characters, the longest recycling instruction 709.
This is why the tag columns are `TEXT` and the composite keys
run over `md5(tag)` instead of over the tag itself (PostgreSQL B-tree limit).
In addition, the crowdsourced free texts contain NUL bytes that Postgres
cannot store; `load_off.py` removes them.

## Link to `../agribalyse/`

The join key is supplied by the source: in
`ecoscore_data.agribalyse.code`, OFF carries the Agribalyse `Code AGB` verbatim.
Measured with `mapping/verify_agribalyse_join.py` against the Agribalyse synthesis
table `agribalyse_synthese.csv` (2,451 distinct reference products; see
`../agribalyse/data/DOWNLOAD.md`).

| | |
|---|--:|
| Products with an Agribalyse reference | 98,519 (19.9 %) |
| distinct OFF codes | 1,294 |
| of these resolvable in Agribalyse | 1,272 (98.3 %) |
| Products with a resolvable reference | 97,720 (99.2 %) |
| Products with a dead reference | 799 |
| PROXY matches | 6,029 (6.1 %) |
| exact matches | 92,490 |

The 22 unresolvable codes (799 products) are an
anti-join case: OFF refers to Agribalyse entries that do not exist in the
included revision of the independently maintained Agribalyse data.

A single reference product supplies up to
10,683 products with the same footprint (`12001 Camembert, sans
précision`; `24000 Biscuit sec, sans précision` has 10,267). 154
reference products assign, by proxy, the same value to 4,713 differently
named products.

## Verification

`mapping/verify_sparql.py`, each question once in SPARQL via Ontop and once
in SQL against Postgres.

All 149 structural checks pass and all 7 competency questions return results.
The script checks every class (`COUNT(DISTINCT ?s)`) and
every property (untyped `COUNT(*)` against SQL distinct pairs, which covers the
predicates produced by more than one map: `rdfs:label` 585,133 from three maps,
`offext:hasNutrientMeasurement` 4,261,763 through its 29 GS1 sub-properties).

In 47,971 cases OFF carries the same allergen tag for the same product
simultaneously as "contained" and as "traces". The declared allergen is
`.../product/{code}/allergen/{tag}` and the trace statement
`.../product/{code}/trace/{tag}`, so each node carries exactly one value of
`offext:isTraceAllergen`; the duplication is visible as one product with two
allergen nodes for the same tag.

Selected competency questions (all answered live):

| CQ | Content | Result |
|---|---|---|
| CQ1 | Passport: GTIN + material + recycling route | 5 examples |
| CQ2 | CO2 per ORIONT life-cycle stage | 8 rows |
| CQ3 | ambiguous: footprint with a proxy match | 5 examples |
| CQ4 | anti-join: packaging without a material specification | 93,125 |
| CQ5 | Organic certificate and origin specification | 22,517 products |
| CQ6 | ambiguous: packaging CO2 without a life-cycle stage | 5 examples |
| CQ7 | Degree of collision per reference product | up to 10,683 |


## Mapping details

- Language tags. `gs1:productName` and `gs1:ingredientStatement` are stored by
  OFF in the main language of the record (`lang`: 44 % French, 28 % English, 13 %
  German in a 5 % sample). They carry the record's language tag for the 17
  languages with at least 0.1 % of the products; the remaining records (other
  languages, `xx` = unspecified) carry the text untagged. `rdfs:label` is untagged.
- Product and packaging attributes: `offext:hasProductLanguage`,
  `offext:hasBrandStatement` (brands in their original spelling; the `gs1:Brand`
  names are lower-cased tag slugs), `offext:hasNetContentValue` /
  `hasNetContentUnit`, `offext:hasIngredientCount`, `offext:lastModified`
  (`xsd:dateTime`, UTC); per packaging component `offext:hasQuantityPerUnitValue`
  / `Unit` and `offext:isFoodContact`.
- Allergen nodes are split into declared and trace statements (see above).
- Not loaded from the 2026-07-29 dump (the filter keeps them, the loader
  drops them): `packaging_recycling_tags`, `manufacturing_places_tags`,
  `emb_codes_tags` (tag forms of two loaded text fields), and from the
  Agribalyse block `name_en`, `agribalyse_food_code` /
  `agribalyse_proxy_food_code` (only the proxy flag derived from them is
  loaded). The nutrition facts and the Eco-Score status/adjustments come from
  the 2026-11-04 dump revision (see "Nutrition facts and Eco-Score adjustments"
  below).
- Every loaded column is mapped (`off_lcia_result.lc_stage` via the
  `oriont:Activity`).
- Pitfalls for queries: OFF `*_tags` lists are hierarchy-expanded (a product tagged
  `en:dark-chocolates` is also tagged `en:chocolates`, `en:cocoa-and-its-products`
  …), so counting products per category or label counts ancestors too;
  `offext:hasSourcePhase 'total'` is the sum of the other phases, so summing
  all LCIA results of a product double counts; brand names are slugs
  (`xx:lindt`), the display form is in `offext:hasBrandStatement`.

## Nutrition facts and Eco-Score adjustments

Nutrition facts are from the dump revision of 2026-11-04, all other product
data from 2026-07-29. The product set is unchanged: values were loaded only
for the 494,984 barcodes already in `off_product`.

| Dump revision used for these values | |
|---|---|
| file | `openfoodfacts-products.jsonl.gz` (S3 `openfoodfacts-ds`, version id `6strlld_YWpuHyO1OqjJPZ9McS5blJFP`) |
| Last-Modified | 2026-11-04 05:29:09 GMT |
| size | 13,372,910,521 B |
| sha256 (gz) | `3e60ffdf799da20f6b102f24d148b97d19e500991fb270df575faf7a7879b0e6` |
| lines / bad JSON | 4,893,640 / 0 |

Path: `mapping/extract_nutrition.py` streams the gzip (nothing unzipped is
written) and keeps, per existing barcode, the nutrition block and the Eco-Score
block; `mapping/load_nutrition.py` loads three tables.

Coverage of the 494,984 products: 494,763 found in the newer dump
(221 not found; 36 further lines repeat a found barcode, first kept).
418,288 products (84.5 %) have nutrient values; 76,696 have none (221 not
in the newer dump, 76,475 found without a loadable value: no nutrition data,
only values OFF estimates from the ingredients, or 18 records whose basis is
not 100 g / 100 ml). 18,690 products carry the flag "no nutrition table on the
package" (148 of them nevertheless have values).

Two source schemas. In 2026 Open Food Facts holds nutrition facts in a
current schema (`nutrition.aggregated_set`: basis, preparation state, and per
nutrient value, unit, source and modifier) and in the legacy `nutriments`
(`<key>_100g`, normalised to gram / kJ / kcal). A record has one or the other:
327,358 loaded products come from the current schema, 90,930 from the legacy
one. Values with source `estimate` (computed by OFF from the ingredient list)
are not loaded.

Nutrients loaded (36 keys; rule: present with a label value in at least
1 % of the 455,511 products that have any nutrition value; OFF-computed values
excluded: `nova-group` (already `offext:hasNovaGroup`), `nutrition-score-fr`,
`fruits-vegetables-*-estimate-from-ingredients`):

| GS1 property (`gs1:…PerNutrientBasis`) | OFF key | rows |
|---|---|--:|
| energy | energy-kcal / energy-kj / energy | 404,662 / 330,934 / 7 |
| fat, saturatedFat, transFat | fat, saturated-fat, trans-fat | 406,208 / 390,664 / 47,669 |
| monounsaturatedFat, polyunsaturatedFat, cholesterol | … | 13,908 / 13,904 / 48,095 |
| carbohydrates, sugars, starch, fibre | carbohydrates, sugars, starch, fiber | 405,773 / 395,894 / 7,745 / 248,323 |
| protein, salt, sodium | proteins, salt, sodium | 405,854 / 390,108 / 390,109 |
| calcium, iron, potassium, magnesium, phosphorus | … | 58,614 / 52,909 / 24,010 / 11,794 / 9,897 |
| zinc, manganese, copper, selenium | … | 9,173 / 6,979 / 6,832 / 6,756 |
| vitaminA, vitaminC, vitaminD, vitaminE, vitaminK | vitamin-a … vitamin-k | 38,350 / 40,161 / 11,237 / 10,276 / 5,764 |
| niacin | vitamin-pp | 5,844 |
| — (`offext:hasNutrientMeasurement` only) | alcohol, added-sugars, fruits-vegetables-nuts, choline, caffeine | 25,434 / 16,437 / 8,058 / 7,247 / 6,134 |

Not loaded (below 1 %): vitamins B1/B2/B6/B12/B9, folates, pantothenic acid,
biotin, cocoa, polyols, iodine, chloride, fluoride, lactose and ~30 rarer keys.
The generic `energy` (kJ) is loaded only where a product has neither
`energy-kj` nor `energy-kcal` (7 products), so no product carries the same kJ
figure twice.

Model. One `gs1:NutritionMeasurementType` per product and nutrient
(`.../product/{code}/nutrient/{key}`) with `gs1:value` (`xsd:float`, value per
100 g or 100 ml), `gs1:unitCode` (UN/ECE Rec. 20: `GRM` g, `KJO` kJ, `E14` kcal,
`P1` %, `VP` % vol), `offext:hasNutrientKey` and `offext:hasValueModifier`
(`~` 192,942, `<` 30,725, `>` 95, `≤` 7, `≥` 1). The product links to it with
the GS1 property for that nutrient; nutrients without a GS1 property use
`offext:hasNutrientMeasurement`, which `off-ext.ttl` declares as super-property
of the 29 GS1 properties used (an alignment axiom on GS1 terms; no GS1 term is
otherwise changed), so `?p offext:hasNutrientMeasurement ?n` reaches every
value. Per product: `offext:hasNutritionBasis` (`100g` 371,017 / `100ml`
47,271), `offext:hasNutritionPreparationState` (`as_sold` 414,867 /
`prepared` 3,421), `offext:hasNoNutritionLabel` (18,690). Legacy records are
given basis `100g` (OFF uses `_100g` also for per-volume labels unless
`nutrition_data_per` says `100ml`). 9 float residues below 1e-30 (outside the
REAL range) were stored as 0.

Eco-Score adjustments. OFF renamed the Eco-Score to "Green-Score" in 2025;
the block is `environmental_score_data` (389,321 products) or, for records not
recomputed since, `ecoscore_data` (105,429). 494,750 products get
`offext:hasEcoscoreStatus` (`known` 345,387 / `unknown` 149,363) and the
bonus/malus points `offext:hasEcoscoreOriginsAdjustment` (= EPI part
`offext:hasEcoscoreOriginsEPIAdjustment` + transport part
`offext:hasEcoscoreTransportAdjustment`; the country-independent `world` entry
of OFF's per-country tables), `offext:hasEcoscorePackagingAdjustment`,
`offext:hasEcoscoreProductionSystemAdjustment` and
`offext:hasEcoscoreThreatenedSpeciesAdjustment` (29,202 products). The
intermediate 0–100 scores of the adjustments are not loaded. Note on revisions:
`offext:hasEcoscoreValue` / `Grade` are from 2026-07-29, the status and
adjustments from 2026-11-04; of the 98,428 products with a score in both
revisions, 96,683 have the same score and 1,745 a different one, so the
adjustments do not always add up to the loaded score.

| Table | Rows |
|---|--:|
| `off_nutrient` | 4,261,763 |
| `off_nutrition` | 436,830 |
| `off_ecoscore_adjustment` | 494,750 |

## Modelling notes kept outside the ontology

The following remarks document modelling rationale and data-quality caveats. The ontology carries neutral definitions instead, because these notes must not be visible to a system under evaluation. Subject IRIs are given in full.

- `https://world.openfoodfacts.org/oriont-off-ext#hasCategory` (`off-ext.ttl`): Category from the Open Food Facts category taxonomy. Not gs1:categoryCode, because the OFF taxonomy is crowdsourced and does not align with GPC.
