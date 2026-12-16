# TRACI 2.2 — Modelling (Ontology + R2RML)

Verified against Ontop 5.4.0.

## ORIONT covers the factor data, with four gaps

TRACI is the impact assessment (LCIA) layer above the inventory in `../uslci`.
ORIONT covers this layer well: `CF`, `CFUnit`, `ImpactCategory`,
`ImpactCategoryIndicator`, `ImpactCategoryName`, `IndicatorUnit`, `Method`,
`hasReferenceFlow`, `quantifiesImpactIndicator`, `assessesImpactCategory` and
`hasImpactCategoryName` are all present and are reused unchanged, together with
`oriont-ext:hasCFValue` / `hasCFUnitLabel` from the KG4S2026 paper.

Only four things are missing for a factor database; they are added in
`oriont-lcia-ext.ttl` (11 properties, no new classes; merged into
`endpoints/traci/traci_all.ttl`):

| Gap | Added |
|---|---|
| Method metadata and method → category edge | `hasMethodVersion`, `hasMethodDescription`, `definesImpactCategory` |
| Direction of an impact category (INPUT for resources, OUTPUT for emissions) | `hasDirection` |
| Regionalised factors (TRACI has 107,870 of them) | `hasValidLocation` |
| Raw compartment path and reference unit as literals | `hasCompartmentPath`, `hasReferenceUnitLabel`, `hasFactorUnitLabel` |

No new classes are needed, unlike on the inventory side,
where `oriont-lci-ext` adds 5 classes and 50 properties.

## Join with USLCI

`FlowObject` IRIs use the same template as `../uslci`:

```
https://www.lcacommons.gov/data/flowobject/{flow_id}
```

`EFCategorisation` likewise shares the `lcacommons.gov` namespace. In a federated
setup both datasets contribute to the same FlowObject instances, so the join needs
no mapping table. `gleif_l1` ↔ `gleif_l2` join the same way.

## Schema

5 tables, flattened from the JSON-LD:

| Table | Rows |
|---|---|
| `lcia_factor` | 308,569 |
| `lcia_location` | 242 |
| `lcia_category` | 10 |
| `lcia_method` / `lcia_source` | 1 / 1 |

Structurally this is a flat three-level hierarchy (method → category → factor) with
high cardinality, in contrast to the deeply chained USLCI process data.

## Verification against Ontop 5.4.0

All 14 structural checks pass (endpoint `:18170`):

| Check | SPARQL | SQL |
|---|---|---|
| Characterisation factors | 308,569 | 308,569 |
| FlowObjects | 159,525 | 159,525 |
| Impact categories / indicators | 10 / 10 | 10 / 10 |
| CFs for "Global warming" | 1,530 | 1,530 |
| Regionalised factors | 107,870 | 107,870 |
| Compartments (EFCategorisation) | 51 | 51 |

Cross-source join across two separate Ontop endpoints (TRACI on :18170,
USLCI on :18169), following the paper's CQ3 pattern but with the UUID join:

```
Single-ply white polyester reinforced PVC roofing membrane
   Carbon dioxide   2.5662  x CF   1 = 2.5662
   Methane          0.00307 x CF  25 = 0.0767
   Nitrous oxide    0.00024 x CF 298 = 0.0723
   ...48 flows with a climate factor
   TOTAL: 4.204459 kg CO2 eq
```

### Properties of the data

1. Many factors are regionalised: 107,870 of 308,569 carry a location. A naive query
   over all CFs for one flow therefore returns several values. A reference answer either
   filters on `location_id IS NULL` (the global factor) or states the region explicitly.
   This is a source of ambiguity in the data.
2. The impact categories are very unevenly sized: freshwater ecotoxicity has
   129,120 factors, particulate matter 136 (a factor of ~950). Relevant when sampling
   questions: uniform sampling over categories would over-represent ecotoxicity.
3. `refUnit` is only populated on the category files, not in the method's embedded
   category list. Reading the method alone yields `refUnit=None` for all ten
   categories; the loader takes it from the category files.
4. Not every process has climate-relevant flows. The USLCI process "soybeans, at
   farm" has only three outputs, none with a climate factor, so its climate impact via
   the join is zero. Agricultural unit processes often carry no combustion emissions;
   the join test uses a process with combustion emissions.
5. ORIONT ships its own category and unit individuals. `oriont:ImpactCategoryName`
   counts 68 on the endpoint (10 TRACI categories from the data + 58 ORIONT individuals
   such as "Access to material, immaterial resources and cultural heritage"), and
   `oriont:IndicatorUnit` 24 (10 + 14, e.g. `oriont#CTUe`). The individuals belong to
   the published ORIONT ontology, which is used unaltered (as for agribalyse). Questions that count categories or units
   must restrict to the data namespaces `https://www.epa.gov/traci/data/categoryname/`
   and `https://www.epa.gov/traci/data/indicatorunit/`.

## Mapping coverage

- Loader: all 308,569 factors, 10 categories, 242 locations and the
  source load row for row (checked against the zip).
- Mapped columns beyond the core: location code, name, category (country or US
  state), latitude and longitude; the source of the method (`lciaext:Source` with
  citation and year, linked by `lciaext:hasSource`); last change of method and
  categories; category version.
- Unmapped: `lcia_category.category` (always the method name
  `TRACI 2.2`), `lcia_factor.flow_property_id/_name` (always `Mass`; the unit `kg` is
  mapped), `lcia_source.text_reference`/`url` and `lcia_location.description` (empty).
- Never loaded from the source: category `source` reference (the same source as
  the method), location `geometry`, `version` and `lastChange` of locations and of
  the source.
- Regionalised eutrophication factors: both eutrophication categories
  carry 107,870 factors with a location (191 countries, 51 US states) and 519
  location-free (global average) factors; every flow with a global factor also has
  regional ones. "The eutrophication factor of flow X" therefore has one value per
  region plus the global one; filtering on `lciaext:hasValidLocation` is needed.

## Compartment of a factor

Every factor states the environmental compartment of its flow twice: as text
(`lciaext:hasCompartmentPath`) and as a category node (`lciaext:hasCompartment`). The
category nodes carry the IRIs of the elementary flow categorisations of `../uslci`, so a
query can restrict factors and flows to the same compartment. `oriont:hasEFCategorisation`
is not used on factors: ORIONT declares it for elementary flows, and with it the endpoint
would return every factor as an `oriont:ElementaryFlow`. For matching flows across the two
sources the FlowObject IRI suffices, since the UUID already encodes the compartment.

## Reproduction

```bash
python load_traci.py
python verify_sparql.py     # requires the USLCI endpoint on :18169 for the join test
```

The merged ontology served by the endpoint is `endpoints/traci/traci_all.ttl`.


## Modelling notes on ontology terms

The ontology carries neutral definitions only; modelling rationale and data-quality caveats are kept here so that they are not visible to a system under evaluation. Subject IRIs are given in full.

- `https://orienting.eu/oriont-lcia-ext#hasFlowUuid` (`oriont-lcia-ext.ttl`): FEDEFL UUID. The same property as in oriont-lci-ext, because it is the shared join key between inventory and impact assessment.
