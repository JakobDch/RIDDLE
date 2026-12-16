# ORIONT modelling for the LCA datasets

Reference: Baumanns, Deich, Meisen, Pomp, "Semantic Modeling of Life Cycle Assessment Data
Using Knowledge Graphs" (KG4S2026, ESWC), supplemental material:
https://github.com/LaraBaumanns/KG4S_Paper

Applies to: `../../uslci/`, `../../traci/`, `../../agribalyse/`, `../../agribalyse_lci/`, `../../openfoodfacts/`

## 1. Files

| File | Contents |
|---|---|
| `oriont.owl` | ORIONT ontology from the paper repository (RDF/XML, 749 triples) |
| `oriont_extension.ttl` | `oriont-ext:`, 8 datatype properties, all with domain and range |

Namespaces:
- Terms: `https://orienting.eu/oriont#`, prefix `oriont:`
- Extension: `https://orienting.eu/oriont-ext#`, prefix `oriont-ext:` (the running text of the
  paper says `orient-ext:`)
- Instances: `https://orienting.eu/data/...`

The ontology IRI is not dereferenceable (404); the ontology is included locally.

## 2. The modelling pattern

The relational target schema follows the schema of the paper:
```sql
-- LCI side
flows(activity, flow, flow_type, flow_direction, kategorie, measure, unit)
-- LCIA side
characterisation_factors(elementary_flow, ef_categories, cf, cf_unit)
```

Class and property mapping:

| ORIONT | Source (USLCI/TRACI JSON-LD) |
|---|---|
| `oriont:Activity` | `processes/*.json` → `name`, `category` |
| `oriont:ProductFlow` / `ElementaryFlow` / `WasteFlow` | `exchanges[].flow.flowType` = `PRODUCT_FLOW` / `ELEMENTARY_FLOW` / `WASTE_FLOW` (the same three-way split) |
| `oriont:isInputOf` / `isOutputOf` | `exchanges[].isInput` (boolean) |
| `oriont:FlowObject` | `exchanges[].flow.@id` (FEDEFL UUID) |
| `oriont:CF` | TRACI `impactFactors[]` |
| `oriont:ImpactCategoryIndicator` | TRACI `lcia_categories/*.json` (10 categories) |
| `oriont-ext:hasMeasureValue` / `hasMeasureUnit` | `exchanges[].amount` / `unit.name` |
| `oriont-ext:hasCFValue` | `impactFactors[].value` |
| `oriont-ext:hasCategoryPath` | `flow.category` (path with `/`) |

The flow type is derived from a column instead of using three TriplesMaps:
```turtle
rr:predicateObjectMap [
    rr:predicate rdf:type ;
    rr:objectMap [ rr:template "https://orienting.eu/oriont#{flow_type}" ]
] .
```
This requires the column to contain exactly `ProductFlow`/`WasteFlow`/`ElementaryFlow`, so the
USLCI values are rewritten in the logicalTable SQL.

Static instances (ImpactCategory, IndicatorName, IndicatorUnit) use
`rr:subjectMap [ rr:constant <...> ]` with `rr:sqlQuery "SELECT 1 AS dummy ... LIMIT 1"`.

## 3. Deviations from the paper

The following points follow from the benchmark data. They are adaptations to these data, not a
criticism of the paper, whose data differ.

### 3.1 FlowObject join via UUIDs instead of flow names

The paper builds the FlowObject IRI from the flow name (`.../data/flowobj/{flow}`) and matches
LCI and LCIA by exact string comparison. In the accompanying KG, 7 of 133 LCI FlowObjects
match; CQ3 aggregates over 6 pairs.

On the benchmark data a name join overcounts: 775 USLCI flow names point to multiple UUIDs
(e.g. "Nitrous oxide" in 5 environmental compartments, "Water" in 17). For Global Warming, a
name join yields 114 instead of 90 hits.

The mappings therefore build the FlowObject IRI from the FEDEFL UUID:
```turtle
rr:template "https://orienting.eu/data/flowobj/{flow_uuid}"
```
USLCI and TRACI share 1,337 of these UUIDs, 49 % of the USLCI elementary flows. The category
channel of the paper is not needed for matching; `hasEFCategorisation` remains as a
descriptive property.

### 3.2 `hasEFCategorisation` and `hasFlowClassification` by flow type

The paper's mapping sets both properties for every flow from the same column, which violates
the declared domains (`hasEFCategorisation` domain `ElementaryFlow`; `hasFlowClassification`
domain `OtherFlow`/`ProductFlow`/`WasteFlow`). The benchmark mappings set them in separate
TriplesMaps (or via `WHERE flow_type = ...`).

### 3.3 The materialised `.nt` graph of the paper is not the reference

In `rdf/lca_knowledge_graph.nt` of the paper repository, all 162 flows carry the types
ProductFlow, WasteFlow, ElementaryFlow and OtherFlow at the same time, so the type distinction
is lost. The file does not originate from the accompanying R2RML mapping. The pattern
`a oriont:ElementaryFlow` therefore does not filter there, and the published CQ3 figure
(2.108 kg CO₂-eq) cannot be reproduced one-to-one via the VKG path. The reference is the
mapping, not the graph.

### 3.4 Further points

- `isExchangeOf` (mentioned in the paper) does not exist in the ontology and is not used.
- `hasReferenceFlow` has `rdfs:range ElementaryFlow`, but in the data points to `FlowObject`.
  Ontop applies the range: the endpoint of `traci`, which holds no flow instances, returns its
  159,525 flow objects as `oriont:ElementaryFlow` as well.
- `hasCFUnitLabel` has domain `CFUnit` (not `CF`).
- `hasActivityName` is defined but not used in the paper's mapping; the benchmark mappings use
  it (Activity needs more than `rdfs:label`).
- The repository ontology has 48 classes and 46 object properties, not the 93/92 stated in the
  paper (`92 = 2×46` suggests double counting). The repository file and the original
  ORIENTING file (D3.1 Annex A, orienting.eu) are semantically identical after encoding
  normalisation.
- The original ORIONT contains 71 IRIs with literal spaces (`#Climate change`), which are
  invalid and cannot be serialised in Turtle. The repository copy encodes them as `%20`.
- In the merged per-dataset ontologies (`<ds>_all.ttl`), `oriont:hasLocation` does not carry
  the four conjunctive domains of the original: with them, `?x a oriont:Agent` on `uslci`
  returns 1,140 instead of 80. `endpoints/<ds>/<ds>_all.ttl` carries a single `owl:unionOf`
  domain instead; it is not a plain concatenation of the source files.

## 4. Competency questions

The three CQs of the paper are reproduced on the benchmark data:
- CQ1/CQ2: input and output flows of an activity with quantity, unit and category.
- CQ3: aggregated climate change impact, `SUM(?flowValue * ?cfValue) GROUP BY ?activity`,
  joined via FlowObject.

On USLCI and TRACI, CQ3 yields 4.26 kg CO₂-eq for "Single-ply white polyester reinforced PVC
roofing membrane" for the main contributions (CO₂ with CF 1, methane with CF 25). 964 of 1,425
USLCI processes have at least one climate-relevant output.

Additional CQs use the partial coverage of the data:
- CQ4 (anti-join): for which elementary flows is a characterisation factor missing? (1,403 of
  the 2,740 cases; a question about the completeness of the balance.)
- CQ5 (method alignment): comparison of TRACI and EF impact categories (`agribalyse` has no
  UUID join and serves as an alignment case).
- CQ6 (registry discrepancy): DEFRA and EPA factor for the same fuel (no identifier join is
  possible, so semantic alignment is required).

## 5. Licence

ORIONT carries no licence statement. Neither `oriont.owl` (no `dcterms:license`, no
`dc:rights`) nor the paper repository (`## License` → `[Add your license here]`) states one.
Deliverable D3.1 is classified as "PU (Public)", which is an EU dissemination level, not a
copyright licence. ORIONT is therefore not declared as CC BY here; it is included with the permission of its
publishers (see `ATTRIBUTION.md`). ORIONT builds on BONSAI/BONT
(Ghose et al. 2021, doi:10.1111/jiec.13220).
