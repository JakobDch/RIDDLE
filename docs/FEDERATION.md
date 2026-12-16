# Federation in RIDDLE

RIDDLE simulates a data space: every participant answers questions about its own
data through its own SPARQL endpoint, and one federation endpoint exposes all
participants together. This document describes how the endpoints are organised,
how the federation endpoint works, which joins exist across sources, and what
FedX over Ontop cannot do.

## Scope is a property of the question

The benchmark does not evaluate federation engines (that is the subject of
FedBench, LargeRDFBench and FedShop), and it does not ask the system under test to
implement source selection or join planning across endpoints. Instead, the query
scope that a question requires is part of what the system has to determine. A
question about one actor is answered on that participant's endpoint; a question
about the whole data space, including every question that joins sources, is
answered on the federation endpoint.

A system answer is therefore a pair (endpoint, SPARQL query). The sources
overlap on purpose (see "Overlaps" below), so a single participant and the data
space can return different answers to the same query, and a correct answer
requires the correct endpoint.

This creates an ambiguity that does not exist in single-KG benchmarks: the
question may leave open whether one particular actor, which actor, or the whole
data space is meant. Example: "Which companies participate in X?" has different,
partly overlapping answer sets depending on the source. An unambiguous question
has exactly one reading on exactly one endpoint. Scope readings are of type
`vocabulary/source` (`AMBIGUITY_TAXONOMY.md`).

## Architecture

```
                    ┌─────────────────────────────────────┐
  QA system ──────► │ catalogue (DCAT 3): one description │
      │             │ per endpoint, by its publisher      │
      │             └─────────────────────────────────────┘
      │  chooses scope
      ├────────────► participant endpoint i   (Ontop VKG or native RDF store)
      │                    ⋮
      └────────────► federation endpoint      (FedX over all participants)
```

1. Participant endpoints. Every dataset, or every partition of a partitioned
   dataset, has its own SPARQL endpoint. Each Ontop endpoint serves the R2RML
   mapping and merged ontology in `endpoints/<endpoint>/` over the dataset's
   PostgreSQL database. `endpoints/endpoints.tsv` lists container, port, mapping,
   ontology and properties file per Ontop endpoint.
2. Catalogue. `catalog/endpoints_catalog.ttl` (and `.jsonld`) describes every
   offered endpoint as a DCAT 3 data service with the dataset it serves. This is
   the information from which a system chooses the endpoint.
3. Federation endpoint. FedX (RDF4J 6.0.0) exposes all offered participants
   as one SPARQL endpoint, see `federation/README.md`.

## Participant endpoints

| Port | Endpoint | Port | Endpoint | Port | Endpoint |
|---|---|---|---|---|---|
| 18110 | `cx_oem` | 18134 | `eurostat` | 18153 | `cwe_secutable` |
| 18111 | `cx_tier1` | 18135 | `eia_stats` | 18160 | `gleif_l1` |
| 18112 | `cx_tier2` | 18136 | `eea_airquality` | 18161 | `gleif_l2` |
| 18113 | `cx_material` | 18137 | `epa_aqs` ¹ | 18162 | `nsta` |
| 18114 | `catena_x` ¹ | 18138 | `dwd` | 18163 | `bsee` |
| 18115 | `batterypass12k` | 18139 | `ais_gom` | 18164 | `mastr` |
| 18124 | `gtfs_hsl` | 18140 | `cordis` | 18165 | `fiben` |
| 18125 | `gtfs_entur` | 18141 | `dvf` | 18166 | `synthea` |
| 18126 | `ocds` | 18142 | `uk_price_paid` | 18167 | `adventureworks` |
| 18127 | `ted` ¹ | 18143 | `uk_charity` | 18168 | `chinook` |
| 18128 | `eia860` ¹ | 18144 | `eu_fts` | 18169 | `uslci` |
| 18129 | `cms` | 18145 | `irs990` | 18170 | `traci` |
| 18130 | `openfoodfacts` | 18146 | `destatis` | 18171 | `agribalyse` |
| 18131 | `eurlex` | 18147 | `uspto` | 18172 | `ghg_factors` |
| 18132 | `eea_industrial` ¹ | 18150 | `npd` | 18173 | `agribalyse_lci` |
| 18133 | `epa_tri` | 18151 | `gtfs` | 18180 | `eu_vocabularies` (Fuseki) |
| | | 18152 | `cwd` | 18190 | federation (FedX) |

Partition endpoints use ports 19001–19040 and their remainder endpoints
19051–19054 (`partitions/README.md`). All ports are bound to `127.0.0.1`.

¹ Whole-dataset endpoint of a partitioned dataset. It computes reference answers
but is not offered to the system under test and is not a member of the federation:
the data space offers `eea_industrial`, `epa_aqs`, `eia860` and `ted` only through
their partitions, and `catena_x` only through its four role endpoints (`cx_oem`,
`cx_tier1`, `cx_tier2`, `cx_material`). Otherwise the data space would show a
whole dataset next to its parts, while endpoints with the same schema are meant
to be told apart only by their metadata. A block whose intent runs on such an
endpoint lists the endpoints on which the answer is accepted
(`answer_endpoints`, see `blocks/BLOCKS_SPEC.md`).

`eu_vocabularies` (CPV, EU countries, NUTS, EuroVoc; 1,758,163 triples,
20,753 concepts) is a native RDF store served by Fuseki. The same graph is also
available as an Ontop endpoint (`endpoints/eu_vocabularies/`: the source triples
in statement tables with a generated R2RML mapping, see
`sources/eu_vocabularies/MODELING.md`); both variants return identical triples
(compared per predicate, class, datatype and language, and on the full dump).

## Partitions: the same schema on many endpoints

In a real data space many participants share one schema (Catena-X aspect models,
FedShop's 200 shops). Without that, endpoint selection would be solvable from the
vocabulary alone. `partitions/` therefore splits four datasets along real
organisational boundaries: national PRTR authorities (`eea_industrial` by
country), state air agencies (`epa_aqs` by state), utilities filing Form EIA-860
(`eia860`) and national procurement portals (`ted` by buyer country). Each family
has ten partitions plus a remainder endpoint for everything else, published as the
agency that collects the reports. Every partition is a PostgreSQL schema of views
over the parent database with the parent's ontology and R2RML unchanged, so IRIs
repeat across the partitions of a family, as across the Catena-X role endpoints.
Details: `partitions/README.md`.

`gleif_l1` is served as one endpoint: every realistic GLEIF question (by country,
category, status) spans the LEI issuers, and FedX over eleven same-schema
partitions exceeds the time limit of 120 s where the whole endpoint answers in
about 2 s. Its partition definition remains in `partitions/partitions.yaml` but
is not deployed.

## Federation endpoint (:18190)

The federation endpoint is FedX, contained in RDF4J 6.0.0, run unmodified and
exposed as a SPARQL endpoint by the small `FedXServer`
(`federation/FedXServer.java`, `federation/README.md`):

```
http://127.0.0.1:18190/sparql
```

Its members are all offered endpoints: the participants except those marked ¹
above, plus the 44 partition and remainder endpoints (88 members). FedX selects
the relevant sources per triple pattern with `ASK` requests and passes
intermediate results to the next member as `VALUES` blocks (bound joins). Ontop
supports both, so no `SERVICE` clause is needed.

FedX runs with `enableGroupedSourceSelection=false`. With grouped source
selection, FedX sends one `BIND(EXISTS {...})` query per member without common
variables, which Ontop rejects (`OntopUnsupportedInputQueryException: The EXISTS
operator is not supported with no common variables`); the option cannot be set
through the RDF4J repository configuration, hence the separate server. Further
settings (bound-join block size 250, 48 join and union worker threads, hard query
time 120 s) are read from environment variables, see `FedXServer.java`.

Member URLs use host names with hyphens (`gleif-l1-ontop`), because the HTTP
client of RDF4J rejects host names with underscores (HTTP 400).

## Ground truth of federated readings

- The ground truth of a reading is `(endpoint, SPARQL)`. For a single-source
  reading the endpoint is the participant; for a data-space reading it is the
  federation endpoint.
- A federated reference query contains no `SERVICE` clauses. It is posed to
  the federation endpoint like an ordinary query, and every triple pattern in it
  is answerable by one member on its own; joins between sources happen in FedX.
- A reference query finishes within 120 s.

## Federation anchors

Cross-source edges that hold without string heuristics. The hit rates are
measured on the source data. The column through FedX states whether a query
over the federation endpoint can use the edge. An edge that exists in the data but
fails through FedX fails because Ontop cannot answer FedX's source-selection `ASK`
for the properties involved (`MinorOntopInternalBugException: Was expecting a
unique and known DB term type`).

| Edge | Hit rate | Mechanism | Through FedX |
|---|---|---|---|
| `eia_stats` → `eia860` | 13,872/13,872 | plant IRI template adopted character-identically | yes |
| `uk_charity` → `gleif_l1` | 10,880 charity numbers / 10,925 LEIs match a main charity (of 11,061 L1 records under `RA000589`, 11,014 distinct numbers; L1 golden copy 2026-11-04); 9,913 of these charities are registered | charity number as its own `gleif-L1:BusinessRegistryIdentifier` instance under `RA000589`; secondary anchor Companies House `RA000585` | yes for selective joins; a `COUNT` over the whole anchor exceeds the time limit |
| `eu_fts` ↔ `eurostat` | region level NUTS-2 | both carry the official NUTS IRI `http://data.europa.eu/nuts/code/{CODE}` (`fts:nuts2Region`, `sdmx-dimension:refArea`) | no: `fibo:hasAmount`, `fts:year` and `fts:amountKind` fail the source-selection `ASK` |
| `irs990` → `eo_bmf` | 16,395/17,246 (95.1 %) | EIN, internal to the register | single endpoint |
| `uk_price_paid` → NUTS-1 | 1,785,372/1,790,398 (99.7 %) | postcode district → LAD → ITL1 = NUTS1 (see note below) | no: plans on `realign:nutsRegion` exceed the time limit |
| `dvf` → NUTS-3 | 101/101 départements | code table, checked against GISCO | no, as above |
| `ted` → `eurlex` | 1,724/1,749 | CELEX→ELI crosswalk (699 pairs); remainder = token `other` | yes |
| `eurostat` NUTS IRIs | 1,926/1,926 resolve in `eu_vocabularies` | `sdmx-dimension:refArea` = NUTS IRI, down to NUTS-3 | yes, by constructing the observation IRI (see rules below) |
| `eea_industrial` → NUTS | 98,919 (100 %) | facility NUTS code as a literal | yes, joined to `eurostat` via a constructed NUTS IRI |
| `epa_tri` → `eia860` | 1,470/1,550 | camd-eia crosswalk (ORIS↔EIA plant id) | no: every `PowerPlantLink` property fails the source-selection `ASK` |
| `epa_tri` → `uslci` | 195 chemicals | CAS number, normalised | yes |
| `eea_industrial` → CAS | 58/91 pollutants | Annex II crosswalk (Reg. 166/2006) | yes, also to `epa_tri` by CAS |
| `gleif_l1` ↔ `gleif_l2` | 492,586/492,586 relationships with the child in L1, 492,582 with the parent (4 parents not in L1); all 3,243,647 LEIs with a reporting exception are L1 records (both golden copy 2026-11-04) | same entity IRI `…/data/entity/{lei}` | yes for selective joins; anti-joins over a whole country (about 173,000 entities) do not finish |
| `uslci` ↔ `traci` | 1,337 (49 %) | FEDEFL flow UUIDs | yes, by flow IRI |
| `destatis` ↔ `eurostat` / `mastr` | energy carriers | `skos:closeMatch` from the destatis carrier codes to SIEC and to the MaStR technology classes | yes |
| `cordis` ↔ `eu_fts` | same VAT number format | `eurio:vatNumber` | no: the property fails the source-selection `ASK` |

### NUTS and `eu_vocabularies`

`eu_vocabularies` holds the CPV code list, the EU
country authority tables, NUTS (all versions 1999–2024, SKOS-AP-EU) and EuroVoc
(9,454 CPV, 346 country, 3,417 NUTS and 7,536 EuroVoc concepts). Every NUTS IRI of
the participants resolves there except 148 non-NUTS country codes in `cordis` and
48 ITL3 codes in `uk_price_paid` (`ukpp:nuts3BestEffort`); the codes come from
different NUTS versions, which the store records per concept (`skos:inScheme
nuts/scheme/{year}`, `adms:status`). NUTS joins between participants run directly
on the shared IRI; `eu_vocabularies` adds names (`skos:altLabel`; the
`skos:prefLabel` is "code name") and the hierarchy. In FedX, a triple pattern with
a NUTS IRI and a SKOS predicate (`skos:prefLabel`, `skos:notation`) is also
answered by `eu_vocabularies`; `eu_fts` publishes its own `skos:prefLabel` for its
315 regions, so a label lookup returns two labels per region.

British ITL codes are only partly NUTS: at ITL3 level only 122 of 182
(67 %) map onto valid NUTS3 concepts, whereas at ITL1 level 12/12 do. The anchor
therefore sits at NUTS-1; the finer level has a predicate of its own
(`ukpp:nuts3BestEffort`), so that no federated join takes place on a partly
invalid level.

### Soft edges and non-edges

Soft edges (name matching, no key): offshore corporations
`npd`/`nsta`/`bsee` (36/32/12 %), operator names `eea_industrial`→`gleif_l1`,
patent assignees →`gleif_l1`, `eu_fts`→`ted` (no stable identifier, only name and
country).

Non-edge: `irs990` to `gleif_l1`. The GLEIF registration authority list has no
code for the IRS, so no `BusinessRegistryIdentifier` instance exists for an EIN
(0, against 389,138 for `uk_charity`).

### Overlaps

Several actors appear in more than one source on purpose: the
participation pattern (`gleif_l2`, `nsta`, `bsee`, `eia860`, `cms`), procurement
(`ted`/`ocds`), the offshore triangle (`npd`/`nsta`/`bsee`) and the LCA cluster
(`uslci`, `traci`, `agribalyse`, `agribalyse_lci`).

## Writing federated queries for FedX

Every federated reference query in `blocks/blocks.yaml` follows these rules.

- Avoid `rdf:type` patterns and constant `rdfs:label "…"` patterns. FedX
  sends them to many members as source-selection `ASK`s; some Ontop members fail
  on them and FedX drops the connection. Anchor on a distinctive property or on an
  IRI instead.
- Some properties fail the source-selection `ASK` (Ontop
  `MinorOntopInternalBugException`): `e:energySource` (eia860), the
  `PowerPlantLink` properties (epa_tri), `oe:hasCategoryPath` and
  `oe:hasFlowObjectName` (traci), `fibo:hasAmount`, `fts:year`, `fts:amountKind`
  (eu_fts), `eurio:vatNumber` (cordis), constant `tri:mediumCode` values
  (epa_tri).
- Shared SDMX patterns hit several members. `sdmx-dimension:refArea`,
  `sdmx-measure:obsValue` and the time dimension are also answered by `destatis`
  and `eia_stats`; bound joins on them overload the members. Join to `eurostat` by
  constructing the observation IRI with `BIND` and reading its value.
- Do not join two `GROUP BY` subqueries on a computed variable: FedX returns a
  cross product. Combine sources with `UNION` and aggregate outside.
- Literal types matter for speed and correctness. A typed `"2023"^^xsd:gYear`
  constant in a join can take minutes where `FILTER(STR(?y) = "2023")` takes a
  second; inside an `OPTIONAL` the `STR` filter makes FedX return matched rows
  twice, so the typed constant is the correct form there.
- Inferred classes double-count. `?p a e:Plant` also matches plants that
  `eia_stats` infers, which doubles sums; E-PRTR patterns without a facility
  property match national totals.
- Anti-joins. `FILTER NOT EXISTS` across members, and patterns from one member
  that are not connected to each other, can make FedX drop the connection or build
  a cross product; express anti-joins through `OPTIONAL` plus a count difference
  where possible.
- A shared vocabulary removes FedX's exclusive groups. FedX sends patterns
  that only one member can answer as one subquery to that member, and it selects
  sources by vocabulary, not by IRI authority. `uslci` and `agribalyse_lci` share
  the ORIONT vocabulary, so USLCI flow and CAS patterns are not exclusive, and FedX
  chooses bound joins with large intermediate results (about 27,000 member
  requests for one query) although every pattern answers in milliseconds on its
  own endpoint.
- A query that runs into the time limit keeps FedX workers busy and slows the
  following queries.

## Limitations of FedX over Ontop 5.4

- No `SERVICE`. Ontop does not support `SERVICE`. What reaches an Ontop member
  from FedX is always an ordinary query.
- No property paths of variable length. `?a skos:broader+ ?b` fails with
  `OntopUnsupportedInputQueryException: Unsupported arbitrary length path`. This
  affects every SKOS hierarchy served by Ontop, such as euroSciVoc (`cordis`) and
  CPC (`uspto`), and any other transitive traversal (`+`, `*`). No block uses a
  variable-length path; a hierarchy question is written with the depth spelled out
  (lossless for CPC, which has exactly four levels).
- Bound joins arrive as `VALUES`. Ontop translates large `VALUES` lists into
  large SQL; the selective source goes first in the join order.
- Source-selection `ASK` failures for the properties listed above.
- Connection budget. All Ontop endpoints share one PostgreSQL server, so the
  JDBC pool of every endpoint is capped (`jdbc.pool.maxSize=3` for participants,
  2 for partitions).
