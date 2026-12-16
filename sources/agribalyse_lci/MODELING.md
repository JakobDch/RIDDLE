# AGRIBALYSE 3.2 Core LCI — Modelling (ontology + R2RML)

## Approach

Same pattern as `../uslci/` (both are openLCA databases): ORIONT as backbone with the
KG4S2026 `oriont-ext` properties, the `oriont-lci-ext` extension of `../uslci` for the
inventory structure (Exchange as first-class object, functional unit, units, flow
properties, sources, uncertainty), and a small extension of its own,
`oriont-agrilci-ext.ttl`:

| Term | For |
|---|---|
| `agrilci:Parameter`, `hasParameter`, `hasParameterName/Value/Formula`, `isInputParameter`, `hasParameterUncertaintyType/GeometricMean/GeometricSd` | openLCA process parameters (115,590) |
| `agrilci:AllocationFactor`, `hasAllocationFactor`, `allocatedProduct`, `allocatedExchange`, `hasAllocationType`, `hasAllocationFactorValue`, `hasAllocationFormula` | allocation factors of multi-output processes (35,891) |
| `agrilci:hasReferenceUnit`, `hasDefaultFlowProperty` | unit groups as their own table |
| `agrilci:hasUnitSynonym` | unit synonyms |
| `agrilci:hasCiqualCode` | Ciqual food code from the process name |
| `agrilci:isPlaceholderDataset` | `[Dummy]` placeholder processes |
| `agrilci:hasProjectDescription` | process documentation field "project" |
| `agrilci:hasTag` | openLCA tags of processes and flows |

The parameter and allocation-factor terms (`agrilci:Parameter` … `hasAllocationFormula`, the
first two rows) have `agrilci:` IRIs but are declared in the uslci extension
`oriont-lci-ext.ttl`, because `../uslci` maps its process parameters and allocation factors
with the same terms; this dataset merges that extension anyway, so no dataset depends on
the other's own extension. `oriont-agrilci-ext.ttl` keeps the remaining
terms (2 object properties, 5 datatype properties).

Parameter uncertainty gets its own properties because the `lciext:hasUncertainty*`
properties have domain `lciext:Exchange`; reusing them would type every parameter as an
exchange. For the same reason flows reuse `oriont:hasLocation` (its domain union includes
`oriont:Flow` after the multi-domain correction) and units reuse the domain-free
`lciext:hasDescription` and `lciext:hasConversionFactor`.

The merged ontology served by the endpoint (`endpoints/agribalyse_lci/agribalyse_lci_all.ttl`)
is ORIONT + `oriont_extension.ttl` + `oriont-lci-ext.ttl` (uslci) +
`oriont-agrilci-ext.ttl`, with `owl:imports` stripped and multiple `rdfs:domain` axioms
merged into one `owl:unionOf` (see [../_shared/oriont/MODELING.md](../_shared/oriont/MODELING.md)).
A change to the uslci extension therefore also changes this endpoint's ontology.

IRI namespace: `https://agribalyse.ademe.fr/lci/data/{activity|exchange|flowinstance|flow|flowobject|unit|unitgroup|flowproperty|flowpropertyfactor|location|source|parameter|allocationfactor|efcat|flowclass}/…`,
keyed by the openLCA `REF_ID` UUIDs (exchanges by process UUID + internal id; allocation
factors by the openLCA row id, because they have no UUID).

## Extraction

The `.zolca` file is an Apache Derby database. `mapping/extract_zolca.py` runs one
`SYSCS_UTIL.SYSCS_EXPORT_QUERY` per table through Derby's `ij` tool (no openLCA needed) and
writes UTF-8 CSV plus a row-count file. `mapping/load_agribalyse_lci.py` builds the 12
tables of `schema.sql` (same layout as uslci).

| PostgreSQL table | Rows | Derby source | Derby rows |
|---|---|---|---|
| `lci_process` | 17,968 | TBL_PROCESSES + TBL_PROCESS_DOCS (1:1) | 17,968 / 17,968 |
| `lci_exchange` | 365,021 | TBL_EXCHANGES | 365,021 |
| `lci_flow` | 89,860 | TBL_FLOWS | 89,860 |
| `lci_flow_property_factor` | 89,860 | TBL_FLOW_PROPERTY_FACTORS | 89,860 |
| `lci_flow_property` | 23 | TBL_FLOW_PROPERTIES | 23 |
| `lci_unit` | 179 | TBL_UNITS | 179 |
| `lci_unit_group` | 21 | TBL_UNIT_GROUPS | 21 |
| `lci_location` | 581 | TBL_LOCATIONS | 581 |
| `lci_source` | 60 | TBL_SOURCES | 60 |
| `lci_process_source` | 1,208 | TBL_SOURCE_LINKS | 3,668 |
| `lci_parameter` | 115,590 | TBL_PARAMETERS | 115,739 |
| `lci_allocation_factor` | 35,891 | TBL_ALLOCATION_FACTORS | 35,891 |

After these tables are built, the loader removes the 142 processes whose description
carries "Copyright protected data: 3=Restricted ACYVIA", together with their 4,370
exchanges, 16,076 allocation factors and 1,756 parameters (licence, see
[ATTRIBUTION.md](ATTRIBUTION.md)). No other process references them; links run via flows.

Rows not loaded:

- `TBL_SOURCE_LINKS`: 2,458 rows whose owner id exists in no table of the database
  (neither a process documentation nor any other entity, LCIA tables included), and 2
  exact duplicates of another (process, source) pair.
- `TBL_PARAMETERS`: 132 parameters of scope `IMPACT` (they belong to the bundled LCIA
  methods) and 17 `PROCESS` parameters whose owner id (5949058) exists in no table.
- Tables not loaded as such: `TBL_PROCESS_DOCS` (merged into `lci_process`),
  `TBL_CATEGORIES` (resolved into `/`-separated category paths), `TBL_ACTORS` (0 rows),
  `TBL_DQ_SYSTEMS` (2 rows, referenced by no process), `TBL_CURRENCIES` (13 rows, no exchange
  has costs), all `TBL_IMPACT_*` tables (44 LCIA methods, 531 categories, 1.5 million
  characterisation factors of the openLCA method package, not part of the inventory),
  `TBL_PRODUCT_SYSTEMS`, `TBL_PROCESS_LINKS`, `TBL_SOCIAL_*` (empty).
- Columns not loaded: BLOB columns `OTHER_PROPERTIES` (non-empty for 1 flow) and
  `TBL_LOCATIONS.GEODATA` (outlines of 537 locations); columns that are empty for every row
  (process documentation: validity period, technology/geography/time descriptions,
  modelling constants, completeness, data selection, data collection period, use advice,
  flow completeness, intended application, data generator/documentor/owner, publication,
  preceding dataset, access restrictions; exchanges: default provider, location, costs,
  currency, data-quality entry, base uncertainty; flows: synonyms; sources: year, text
  reference, external file); purely technical columns (`LIBRARY`, `LAST_INTERNAL_ID`,
  `DEFAULT_PROVIDER_TYPE`, internal BIGINT keys).

Transformations:

- Internal BIGINT keys → UUIDs; category ids → category paths.
- `LAST_CHANGE` epoch milliseconds → timestamp; 0 means unset → NULL (only 1 process and
  56,713 flows carry a real timestamp). `VERSION` packed long → `MM.mm.uuu`.
- `DISTRIBUTION_TYPE` + `PARAMETER1..3` → named uncertainty columns, using openLCA's
  `UncertaintyType` order (1 log-normal: geometric mean/sd; 2 normal: mean/sd; 3 triangle:
  min/mode/max; 4 uniform: min/max). Parameters only use log-normal (4,289).
- Exchange `isQuantitativeReference` from `TBL_PROCESSES.F_QUANTITATIVE_REFERENCE`
  (exactly one per process).
- Empty strings → NULL (211,592 exchange descriptions are empty strings in the source).
- Personal data: the process descriptions carry SimaPro record blocks such as
  `Record: Data entry by: <name> / Telephone: …; E-mail: …; Company: …`. E-mail addresses
  (4,715, including a comma-obfuscated form) and labelled telephone/fax numbers (2,380) are
  replaced by `[e-mail removed]` / `[number removed]` in every free-text field. Names of
  data-entry persons and companies are kept as the attribution the source gives.
- `ciqual_code` = the text inside `[Ciqual code: …]` of the process name (2,551 processes,
  2,549 distinct codes; 48 codes have a suffix such as `3000_1`, kept verbatim; codes 8110
  and 8232 occur twice). No "Code AGB" product code exists in the database (the string
  "AGB 3.1.1" in descriptions is a release label), so none is mapped.
- `is_placeholder` = name starts with `[Dummy]` (175). These processes are kept unchanged;
  173 consist of only their reference product, 2 have 2–3 exchanges. Their description
  says "This dataset is empty by lack of data representing this product".

## Mapping

23 triples maps, one per subject type and source table; no predicate is produced for the
same subject template by two maps (checked by `validate_mapping.py`), every `rr:column`
carries the `rr:datatype` of its SQL type (`ext:hasMeasureValue` is `xsd:decimal`, so the
flow-instance view casts the amount to `NUMERIC`). Class assertions on flow-instance IRIs
come from exactly one map (rdf:type template, as in KG4S2026). The KG4S2026 competency
questions run unchanged: an ORIONT flow instance per exchange with `isInputOf`/`isOutputOf`,
`hasFlowName`, `hasMeasureValue`, `hasMeasureUnit`, `hasEFCategorisation`/
`hasFlowClassification`.

Not mapped: `lci_unit.unit_group_name` (copy of the unit group label),
`lci_flow_property.description` (empty). No `lciext:hasDefaultProvider`/`suppliedBy`
triples exist, because the source has no default providers.

## Verification against Ontop 5.4.0 (endpoint :18173)

`verify_sparql.py`: 119/119 passed.

- 18 class counts (`COUNT(DISTINCT)`), e.g. Activity 17,968, Exchange 365,021,
  Flow 454,881 (= 89,860 flows + 365,021 flow instances), ElementaryFlow 237,017,
  ProductFlow 117,223, WasteFlow 10,781, FlowObject 89,860, Parameter 115,590,
  AllocationFactor 35,891, Agent 0.
- 83 predicates: untyped `SELECT (COUNT(*)) { ?s <p> ?o }` against the summed SQL rows of
  all maps producing it, for every object and datatype property, including the 11 predicates
  produced by several maps (e.g. `rdfs:label` 314,890 from 11 maps, `ext:hasMeasureUnit`
  730,042 from 2, `lciext:hasDescription` 288,301 from 6).
- 7 class-filtered aggregates without DISTINCT (a pattern that Ontop 5.4 under-counts
  over unions of triples maps sharing a subject): all exact.
- 11 content checks, e.g. 272 exchanges (54 inputs) of "Soft wheat grain, conventional,
  breadmaking quality, 15% moisture, at farm gate {FR} U", 175 placeholders, 2,551
  Ciqual codes, 16,376 processes located in `FR`, 32,707 causal allocation factors pointing
  to an exchange.

## Data caveats

- Amounts refer to the reference amount of each process's quantitative reference, which is
  not always 1 (the soft-wheat process is inventoried per 7,100 kg, one hectare's yield).
- Supply chains are open: inputs that came from the removed ecoinvent background have no
  providing process in this database. Totals over a supply chain are therefore incomplete.
- 81 processes are `LCI_RESULT` (aggregated); combining them with their own upstream
  processes double counts.
- Placeholders (`[Dummy]`) supply product flows that 993 other processes use as inputs, but
  contribute nothing to their inventories.
- 5 processes have the creation date 1899-12-30 (a null date of the originating software).
- A few French names in descriptions are double-encoded in the source (e.g. `ChÃƒÂ¨nevis`);
  kept as delivered.

## Reproduction

See `data/DOWNLOAD.md`.
