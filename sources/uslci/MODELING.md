# USLCI — Modelling (Ontology + R2RML)

Verified against Ontop 5.4.0 (142 checks, see "Verification").

## ORIONT as backbone, extended for a full inventory database

This dataset follows the modelling pattern of Baumanns/Deich/Meisen/Pomp,
"Semantic Modeling of Life Cycle Assessment Data Using Knowledge Graphs" (KG4S2026);
see `../_shared/oriont/MODELING.md`. ORIONT is the backbone; the paper's `oriont-ext`
datatype properties are reused unchanged.

ORIONT covers the LCI core well, but a full inventory database needs more than the
paper's single flat HDPE process. Measured against the USLCI fields, 22 of 32
field groups have no ORIONT counterpart. The extension `oriont-lci-ext` (merged into
`endpoints/uslci/uslci_all.ttl`) adds them
without redefining any ORIONT construct:

| Area | What the extension adds |
|---|---|
| Process chaining | `hasDefaultProvider`, `suppliedBy`: the edge that links unit processes into a product system. The paper names this explicitly as future work. |
| Exchange as an object | ORIONT attaches amounts to the Flow. That works for one process; in a database the same flow occurs in hundreds of processes with different amounts. |
| Functional unit | `isQuantitativeReference`, required by ISO 14044. |
| Avoided products | `isAvoidedProduct` (substitution / system expansion). |
| Units, flow properties | as first-class objects, so unit conversion is expressible. |
| Provenance, data quality | sources, agents, pedigree entries, validity periods, uncertainty. |
| Substance identity | `hasCasNumber`, `hasChemicalFormula`, needed to align elementary flows across nomenclatures. |

Result: 6 classes, 15 object properties, 59 datatype properties in the `lciext:` namespace,
plus the parameter and allocation-factor terms in the `agrilci:` namespace (2 classes, 4
object properties, 10 datatype properties; see "Parameters and allocation factors" below).

## Two deviations from the paper

1. FlowObject IRIs are built from the FEDEFL UUID, not from the flow name.
The paper matches LCI to LCIA by exact string comparison on the flow name; in the
supplied graph that hits only 7 of 133 flow objects. On this data it would also
*overcount*: 775 USLCI flow names map to more than one UUID (`Nitrous oxide` exists in
five environmental compartments, `Water` in 17). Using the UUID gives 2,021 verified
matches against `../traci` (1,337 repository flows, 684 flows taken from the library; 2,021
of the 3,983 elementary flows).

2. An Exchange is a first-class object. The mapping still materialises the
ORIONT-style flow view (`isInputOf`/`isOutputOf` with `hasMeasureValue`), so the paper's
competency questions run unchanged, but the quantified occurrence has its own identity.

## Schema

12 tables, faithfully flattened from the openLCA JSON-LD (`process → exchanges → flow`);
the export is already close to relational. Column `library` (7 tables) is NULL for objects
of the USLCI repository and holds the library id for objects taken from the library.

| Table | Rows | of which from the library |
|---|---|---|
| `lci_process` | 1,442 | 17 |
| `lci_exchange` | 80,389 | 17 (reference exchanges of the library processes) |
| `lci_flow` | 5,716 | 1,245 |
| `lci_flow_property_factor` | 6,565 | 1,374 (factors of the library flows) |
| `lci_source` / `lci_location` / `lci_actor` | 582 / 341 / 82 | 2 / 18 / 2 |
| `lci_unit` / `lci_flow_property` | 73 / 21 | 52 units of 4 unit groups / 2 |
| `lci_process_source` | 4,886 | 22 |
| `lci_parameter` | 1,247 | – |
| `lci_allocation_factor` | 61,030 | – |

Equal to the source files: 1,425 process, 4,471 flow, 580 source, 323 location and 80 actor
files; 80,372 repository exchanges; 1,247 process parameters and 61,030 allocation factors in
the process files. 34 units and 13 flow properties occur only embedded in exchanges and are
collected from there; 13 of these 34 units are units of a library unit group and carry their
group and conversion factor.

Personal data: `email`, `telephone`, `telefax` of individual researchers exist in the source
but are neither loaded nor mapped.

## Verification against Ontop 5.4.0

142 checks (`mapping/verify_sparql.py`, endpoint `:18169`):

- 19 class counts (`COUNT(DISTINCT)`): Activity 1,442, Exchange 80,389, Flow 86,105,
  ProductFlow 8,370, ElementaryFlow 71,078, WasteFlow 941, OtherFlow 0, FlowObject 5,716,
  EFCategorisation 67, FlowClassification 85, Location 341, Agent 82, Source 582, Unit 73,
  UnitGroup 5, FlowProperty 21, FlowPropertyFactor 6,565, Parameter 1,247,
  AllocationFactor 61,030.
- 97 predicates: untyped `SELECT (COUNT(*)) { ?s <p> ?o }` against the summed SQL rows of
  all maps producing it: every object and datatype property, including the 10 produced by
  several maps (e.g. `rdfs:label` from 11 maps, `lciext:hasLibrary` from 7), and the
  dynamic `rdf:type` template of the flow instances.
- 9 class-filtered aggregates without DISTINCT: all exact.
- 16 content checks, among them: 0 exchanges without a flow record, 0 default providers
  without a process record, 0 process locations without a location record; 17 library
  activities and 1,245 library flows carry `lciext:hasLibrary`; 60,484 causal allocation
  factors point to an exchange; 4,377 `suppliedBy` edges.

The paper's CQ1 and CQ2 run unchanged. Process chaining works
(`Polyacrylonitrile, PAN: at plant ← Acrylonitrile; at plant`), as does provenance
(process → data generator → source year).

### Notes on the model and the data

1. ORIONT declares multiple domains on several properties, and OWL reads that as a
   conjunction. `oriont:hasLocation` has `rdfs:domain` Activity, Agent, Flow *and* CF,
   so every subject carrying a location is inferred to be an Agent as well; with the
   original ORIONT axioms, `?g a oriont:Agent` returns 1,140 instead of 80 (80 actors +
   1,060 processes with a location). The same applies to `hasFlowClassification`
   (domain = OtherFlow, ProductFlow, WasteFlow), which makes every technosphere flow all
   three at once. The merged ontology (`endpoints/uslci/uslci_all.ttl`) has these as one `owl:unionOf`
   domain, so `?g a oriont:Agent` returns the 82 actors.
2. `owl:imports <https://orienting.eu/oriont>` breaks Ontop: the ontology IRI is not
   dereferenceable (404) and OWLAPI aborts with `UnloadableImportException`. Since all
   ontologies are merged into one file anyway, the merged ontology
   (`endpoints/uslci/uslci_all.ttl`) has no imports.
3. The export references objects of the library it depends on: 46,692 of 80,372
   exchanges reference 1,245 flow UUIDs that the `flows/` directory does not contain, and 17
   `defaultProvider`, 3 process-location, 2 flow-property and 3 unit-group references point
   outside the export. All of them are objects of the openLCA library
   `U.S._electricity_baseline_v1.2026-06.0` that the release names in `openlca.json`: a
   repository with a library dependency exports only its own objects. They are loaded from
   the library (section "Objects from the eLCI library").
4. Units are not exported separately: the `unit_groups/` directory contains only the
   currency group; the units in use (kg, MJ, m3, …) exist embedded in the exchanges and are
   collected from there by the loader; 13 of them are completed from the library's unit
   groups.
5. `oriont:Flow` counts flow definitions and flow instances. In ORIONT, `oriont:Flow` is
   the flow as it occurs in an activity: the domain of `oriont:isInputOf`/`isOutputOf`, so
   every flow instance (`/data/flowinstance/{process}/{internal id}`, one per exchange) is a
   `oriont:Flow` by that domain. The flow definition, the substance or product itself, is
   `oriont:FlowObject`. The `/data/flow/{uuid}` IRIs are `oriont:Flow` as well (`FlowMap`,
   and the range of `lciext:exchangedFlow`). `?x a oriont:Flow` therefore returns 86,105 =
   80,389 flow instances + 5,716 flow IRIs. "How many flows" is answered by `oriont:FlowObject`
   (5,716) or by the `/data/flow/` IRIs, not by the class `oriont:Flow`. ORIONT is
   unchanged.

## Objects from the eLCI library

`openlca.json` of the export names one library,
`U.S._electricity_baseline_v1.2026-06.0`
(https://www.lcacommons.gov/lca-collaboration/ws/public/libraries/U.S._electricity_baseline_v1.2026-06.0).
The library file (166,928,772 bytes, SHA-256 `fb545416…c2b33143`, retrieved 2026-11-04) is an
openLCA library: matrices plus `meta.zip`, the JSON-LD records of its 947 processes, 2,300
flows, 91 locations, 37 flow properties, 31 unit groups, 25 sources and 7 actors. Every
referenced id that the export lacks is there: 1,245 of 1,245 flows, 17 of 17 default providers, 3 of 3 process
locations, 2 of 2 flow properties, 3 of 3 unit groups. No library id coincides with an id of
the export.

- Flows: 1,240 are elementary flows of the Federal Elementary Flow List v1.3.0 (their
  description says so; FEDEFL UUIDs), 3 are ecosystem-service flows ("Transformation, to/from
  …"), 2 are electricity product flows (`Electricity, AC, 120 V` and `2300-7650 V`). 684 of
  them carry TRACI 2.2 characterisation factors (6,042 factors), which links 30,165 more
  exchanges to `../traci` through the shared FlowObject IRI.
- Processes: the 17 default providers are electricity consumption mixes of the
  electricity baseline (US, balancing authorities, FERC regions, Canadian provinces); 441
  exchanges in 396 USLCI processes name one of them as provider. They are loaded as the
  library publishes them as JSON (description, documentation, location, sources, the
  reference exchange of 1 MWh, given in MJ). Their inventory exists only in the library's
  matrices and is not loaded, so they have no further exchanges and no `suppliedBy` edges;
  the library processes they would chain to are not loaded either.
- Locations: the 3 locations referenced by USLCI processes are library records:
  `United States of America (the)` (US, 745 processes), `Global` (GLO, 96) and
  `Central Appalachia` (CA, 6). 15 more locations are those of the library processes.
- Flow properties and unit groups: `Net calorific value`, `Gross calorific value`; the
  unit groups `Units of mass`, `Units of number`, `Units of currency` (referenced by the
  export's flow properties) and `Units of energy` (of the two calorific values).

Selection and provenance are reproducible: `mapping/extract_library_objects.py` reads the
library file (standard library only, run with `python -I`) and writes exactly the referenced
closure, verbatim, to `elci_library_objects.json`. IRIs follow the existing patterns
(`/data/flow/{uuid}`, `/data/activity/{uuid}`, …); `lciext:hasLibrary` marks every library
object (activities, flows, locations, agents, sources, flow properties, unit groups).

## Parameters and allocation factors

- `lci_parameter` (1,247): process-scope parameters with name, description, input flag, value
  and formula (320 calculated parameters). 154 parameters carry no `@id` in the export, so the
  key and IRI are `parameter/{process_id}/{name}` (names are unique within a process). The
  `version` (`00.00.000` for all) and the `@id` are not loaded.
- `lci_allocation_factor` (61,030): allocation type (`PHYSICAL`, `ECONOMIC`, `CAUSAL`; the
  export's suffix `_ALLOCATION` is dropped to match `../agribalyse_lci`), product flow, value,
  and for causal factors the exchange (internal id). Factors have no id; key and IRI are
  `allocationfactor/{process_id}/{position}` (1-based position in the process's list). 24
  (process, type, product, exchange) combinations occur more than once (38 extra rows); all
  rows are kept as in the file.
- Shared terms: the classes and properties (`agrilci:Parameter`, `hasParameter`,
  `hasParameterName/Value/Formula`, `isInputParameter`, `agrilci:AllocationFactor`,
  `hasAllocationFactor`, `allocatedProduct`, `allocatedExchange`, `hasAllocationType`,
  `hasAllocationFactorValue`, plus `hasAllocationFormula` and the parameter uncertainty
  properties used only by agribalyse_lci) carry `agrilci:` IRIs, the namespace of
  `../agribalyse_lci`. They are declared in the extension `oriont-lci-ext`, which
  agribalyse_lci merges as well; uslci therefore does not depend on the agribalyse_lci
  extension and no cycle arises.

## Mapping coverage

- Uncertainty parameters: openLCA writes `geomMean`/`geomSd` (log-normal, 5,218
  exchanges) and `minimum`/`mode`/`maximum` (triangle 476, uniform 46). They are loaded into
  the columns `uncertainty_geom_mean`, `_geom_sd`, `_minimum`, `_mode`, `_maximum` and mapped
  as `lciext:hasUncertaintyGeometricMean`, `…GeometricSd`, `…Minimum`, `…Mode`, `…Maximum`.
  `hasUncertaintyMean`/`Sd` are mapped but empty (no normal distribution in USLCI).
- Further mapped columns: process documentation (data selection, data treatment,
  sampling, restrictions); flow infrastructure flag, reference unit name, version and last
  change; flow property factors (`lciext:FlowPropertyFactor`, with conversion factor) and the
  reference flow property of each flow (`lciext:hasReferenceFlowProperty`); flow property
  category, description, type and unit group; unit groups; location category and
  description; agent category, description, city, postal code, address and web site;
  source category and description.
- Not mapped: `lci_exchange.flow_property_name` (copy of the flow
  property name). `lci_unit.description` is mapped as `lciext:hasDescription` (filled for
  40 units of the library unit groups).
- Never loaded from the source (listed, not added): the 12 currencies and the one
  global parameter (no cost data is used), the process-level pedigree `dqEntry` and the
  `dqSystem`/`exchangeDqSystem` names, the documentation fields
  `dataCollectionDescription`, `projectDescription`, `modelingConstantsDescription`,
  `useAdvice`, `dataSetOwner`, `reviews`; exchange `location` (116) and
  `baseUncertainty` (2); flow `tags` (47) and `location` (3); location `geometry`;
  source `externalFile`; actor `email`/`telephone`/`telefax` (personal data).
- Pitfalls for queries: an `LCI_RESULT` process already contains its upstream chain, so
  combining it with its suppliers double counts; amounts are per functional unit of the
  process (`isQuantitativeReference`), not absolute; 17 activities and 1,245 flows come
  from the electricity-baseline library (`lciext:hasLibrary`), and the 17 library activities
  carry only their reference exchange; `oriont:Flow` includes the per-exchange flow
  instances (finding 5); one USLCI process names its location `5435c69e…` "Canada" in the
  embedded reference, but the record of that id is "Central Appalachia" (code CA).

## Reproduction

```bash
python -I extract_library_objects.py <U.S._electricity_baseline_v1.2026-06.0.zip>   # data/DOWNLOAD.md
python load_uslci.py         # JSON-LD + library objects -> PostgreSQL (one transaction)
python validate_mapping.py
python verify_sparql.py
```

The merged ontology served by the endpoint (ORIONT + ext + lci-ext, imports stripped) is
`endpoints/uslci/uslci_all.ttl`.


## Modelling notes on ontology terms

The following notes document modelling rationale for individual terms. The ontology carries only neutral definitions, because these notes must not be visible to a system under evaluation. Subject IRIs are given in full.

- `https://orienting.eu/oriont-ext#hasMeasureValue` (`oriont-lci-ext.ttl`): Domain extended here to Flow OR Exchange: in this database the quantity is attached to the Exchange, not the Flow.
- `https://orienting.eu/oriont-ext#hasMeasureUnit` (`oriont-lci-ext.ttl`): Domain extended here to Flow OR Exchange: in this database the quantity is attached to the Exchange, not the Flow.
