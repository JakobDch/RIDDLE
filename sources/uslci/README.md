# USLCI / Federal LCA Commons — life cycle inventories (LCI)

Real life cycle inventory data of the US federal agencies (NREL/USDA/EPA/NETL/FHWA).
It is the only large LCI database we found under CC0, and therefore a substitute for
ecoinvent without licence restrictions. Use case: corporate carbon accounting / Scope 3
reporting, connected to `../catena_x/` (PCF) and `../ghg_factors/`.

## Release and scope

USLCI v1.2026-06.0 (Federal LCA Commons repository
`National_Renewable_Energy_Laboratory/USLCI_Database_Public`, openLCA JSON-LD export, entries
dated 2026-06-30; includes the eLCI library). The release depends on the openLCA library
`U.S._electricity_baseline_v1.2026-06.0` (named in `openlca.json` of the export). The
release v1.2026-09.0 does not contain the library and is not used. Licence CC0 1.0.

| Content | Count | Source |
|---|---|---|
| Processes (`oriont:Activity`) | 1,442 = 1,425 repository + 17 library | export + library |
| Exchanges (`lciext:Exchange`) | 80,389 = 80,372 + the 17 reference exchanges of the library processes | export + library |
| Flows (`oriont:FlowObject`, `/data/flow/`) | 5,716 = 4,471 repository + 1,245 library (1,240 FEDEFL v1.3.0 elementary flows, 3 ecosystem-service flows, 2 electricity product flows) | export + library |
| Process parameters (`agrilci:Parameter`) | 1,247 in 105 processes | export |
| Allocation factors (`agrilci:AllocationFactor`) | 61,030 in 67 processes (60,484 causal, 277 physical, 269 economic) | export |
| Locations / actors / sources | 341 / 82 / 582 (library: 18 / 2 / 2) | export + library |
| Flow properties / units / unit groups | 21 / 73 / 5 (library: 2 flow properties, 4 unit groups) | export + library |

Objects taken from the library are only those the export references (exchanges, default
providers, process locations, flow property factors) plus what these objects themselves
reference; they carry `lciext:hasLibrary "U.S._electricity_baseline_v1.2026-06.0"`. The
library's 17 processes are loaded as the library publishes them as JSON: description,
documentation and the reference exchange; their remaining inventory exists in the library
only as matrices and is not loaded. Provenance (URL, retrieval date 2026-11-04, SHA-256 of
the library file) is recorded in `elci_library_objects.json` (written by
`mapping/extract_library_objects.py`) and in `data/DOWNLOAD.md`.

In the zip but not loaded: the 12 currencies and the one global parameter (no cost data
is used). Further fields never loaded are listed in [MODELING.md](MODELING.md).

## Contents

| Artefact | Content |
|---|---|
| `data/DOWNLOAD.md` | how to obtain the input files, which are not part of this folder: `uslci_jsonld.zip` (29 MB, openLCA JSON-LD export of v1.2026-06.0: 1,425 processes, 4,471 flows, 580 sources, 323 locations, 80 actors, 12 currencies, 6 flow properties, 1 unit group, 1 parameter), `elci_library_objects.json` (the 1,245 flows, 17 processes and other objects taken from the library), `flcac_repos.json` (all 27 FLCAC repositories) |
| `mapping/` | `schema.sql` (12 tables), `extract_library_objects.py`, `load_uslci.py`, `validate_mapping.py`, `verify_sparql.py` (142 SPARQL-vs-SQL checks, see [MODELING.md](MODELING.md)) |
| `../../endpoints/uslci/` | R2RML mapping `uslci.r2rml.ttl` (42 triples maps) and the merged ontology `uslci_all.ttl`: ORIONT + `oriont-ext` (from `../_shared/oriont/`) + the extension `oriont-lci-ext` — process chaining, functional unit, units, provenance, substance identity, library membership, and the parameter and allocation-factor terms shared with `../agribalyse_lci` (`agrilci:` IRIs) |

The openLCA schema `olca-schema` (CC0) serves as the normalisation template.

Endpoint: `http://127.0.0.1:18169/sparql` (Ontop), PostgreSQL database `uslci`.

## Modelling specification: ORIONT

The ontology and the R2RML mapping of this dataset follow the model of Baumanns/Deich/Meisen/Pomp, "Semantic Modeling of Life Cycle Assessment Data
Using Knowledge Graphs" (KG4S2026); the backbone is the ORIONT ontology with the
`oriont-ext:` extension.

The specification, including the deviations from the paper, is in
[../_shared/oriont/MODELING.md](../_shared/oriont/MODELING.md); `oriont.owl` and
`oriont_extension.ttl` are located there as well. The main deviation is the FlowObject join
via FEDEFL UUIDs instead of via flow names (the name join of the paper overcounts on these
data).

## Notes
- The structure is relational and chained across several levels
  (process → exchange → flow → flow_property → unit_group), which gives VKG queries
  several join levels. Example: "Soybeans; dry processing; region 4, at farm"
  (UNIT_PROCESS, 23 exchanges); every exchange carries
  `{flow, flowProperty, unit, amount, isInput, isQuantitativeReference}`.
- Further CC0 repositories from the same source as additional federation participants:
  US Electricity Baseline (electricity mix per balancing authority), USEEIO, NETL Coal,
  NIST CONMAT/BSYS, USDA agricultural datasets, FEDEFL (Federal Elementary Flow List).
- FEDEFL is the shared flow nomenclature anchor between USLCI and TRACI
  (`../traci/`) and the cross-source join key within the LCA domain: 2,021 of the
  3,983 elementary flows carry a TRACI 2.2 characterisation factor (1,337 repository flows,
  684 library flows).
- The API requires a free api.data.gov key (DEMO_KEY works for tests);
  GitHub/UI bulk download without a key.
