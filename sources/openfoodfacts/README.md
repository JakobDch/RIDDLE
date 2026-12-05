# Open Food Facts — Digital Product Passport (food products)

The only source in the benchmark with product passports at scale: consumer goods with GTIN,
composition, packaging material, certificates and environmental metrics. It covers the
digital product passport (DPP) at the product level, while `../catena_x/` covers it at the
supply chain level. The other food source, `../agribalyse/`, holds LCA factors, not products.

## Contents

| Artefact | Content |
|---|---|
| `data/` | Subset of 494,984 products out of 4,648,000 (10.6 %) of the 2026-07-29 dump, via `mapping/filter_off.py` (495,002 subset lines; 18 duplicate barcodes collapsed by the loader, first occurrence kept); the raw dump is not in the repo (see `data/DOWNLOAD.md`) |
| Ontology | `gs1Voc.ttl` (GS1 Web Vocabulary v1.18, Apache-2.0) + `off-ext.ttl` (7 object properties / 42 datatype properties) + ORIONT from `../_shared/oriont/`, merged into `../../endpoints/openfoodfacts/off_all.ttl` |
| `mapping/` | `schema.sql` (15 tables, 22.5 million rows), loaders (`load_off.py`; `extract_nutrition.py` + `load_nutrition.py` for the nutrition facts) + 2 verification scripts; mapping `../../endpoints/openfoodfacts/off.r2rml.ttl` (91 TriplesMaps) |
| Nutrition facts | From the dump revision of 2026-11-04 (product data from 2026-07-29): 36 nutrients per 100 g / 100 ml (GS1 `…PerNutrientBasis`) for 418,288 products, Eco-Score status and bonus/malus points for 494,750; 76,696 products without nutrient values (221 not in the newer dump, 76,475 without nutrition data there) |
| Endpoint | Ontop `:18130` |

All 149 structural checks (SPARQL against SQL, every class and every property including the
nutrition terms) and all 7 competency questions pass. Modelling decisions and verification
are described in [MODELING.md](MODELING.md).

## Ontology: GS1 and ORIONT

Ten candidates were examined (FoodOn, schema.org, AGROVOC, ONS,
GoodRelations, ECFO and others). The GS1 Web Vocabulary covers the product passport: GTIN,
brand, ingredients, allergens (210 codes), packaging (41 terms, 99 material codes) and
certificates (64 label codes). It is Apache-2.0, dereferenceable and maintained (version
used: `dct:modified 2026-06-01`). ORIONT covers the environmental impact, as specified in
`../_shared/oriont/MODELING.md`, the same vocabulary as in `../uslci/`, `../traci/` and
`../agribalyse/`.

The OFF-native RDF ontology is not used (namespace unresolvable since
~2019, 6 classes, no DPP fields); the reasoning is in `ATTRIBUTION.md`.

## Licence

ODbL 1.0, share-alike; the only copyleft source in the benchmark. Derived
databases (including the RDF produced here) must again be placed under ODbL and must be
declared separately in the Zenodo package. Details in `ATTRIBUTION.md`.

## Link to Agribalyse

In `ecoscore_data.agribalyse.code`, OFF itself supplies the Agribalyse `Code AGB`, so the link
to `../agribalyse/` needs no name matching.

Measured (`mapping/verify_agribalyse_join.py`): 98,519 products carry such a
reference, and 98.3 % of the 1,294 distinct codes resolve in `../agribalyse/`;
22 codes (799 products) do not resolve, because the two sources are maintained
independently. This is an anti-join case.

OFF distinguishes exact and proxy matches: with a proxy match, the product borrows the
footprint of a generic reference product. A single reference product supplies up to 10,683
products with the same value; 154 reference products assign, by proxy, the same footprint
to 4,713 differently named products. The question "what is the CO2 footprint of this
product?" therefore has two defensible readings that come from the data.

## Limitations

- A passport subset, not all of Open Food Facts: products
  with an Agribalyse match or structured packaging data, 494,984 of 4,648,000
  products (10.6 %) of the 2026-07-29 dump. Counts over this endpoint (products
  of a brand, products sold in a country) are counts within this subset.
- Two dump revisions: nutrition facts and Eco-Score status/adjustments come
  from the revision of 2026-11-04, everything else from 2026-07-29; for 1,745
  of 98,428 products with an Eco-Score in both revisions the score differs
  (`MODELING.md`).
- No company link: `brand_owner` is empty in the records examined;
  a join to `../gleif_l1/` would only be possible via brand names and would be
  unreliable, so the mapping has no such edge.
- The Eco-Score is derived, not measured: OFF computes it from
  Agribalyse plus surcharges, so it cannot serve as an
  independent reference against Agribalyse.
- Crowdsourced and patchy: origin and place of production are filled in for only
  a fraction of the products, which supports anti-join and coverage questions.
