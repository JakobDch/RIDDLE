# `bsee` — modelling

`bsee` covers the same domain as `npd`/`nsta` (offshore hydrocarbons), but with a different
legal and data model and without an identifier join. Sources of the same domain that cannot
be linked by key require semantic alignment (as `agribalyse` and `uslci` do).

## Data

| Table | Rows | Particularity |
|---|---|---|
| `bsee_prod_by_platform` | 1,694,426 | production per platform, as a rate per day |
| `bsee_production` | 870,151 | production per lease, monthly (15 rows without lease number) |
| `bsee_platform_inc` | 108,179 | incidents of non-compliance (INCs) issued at platform inspections |
| `bsee_assignment` | 74,030 | transfers |
| `bsee_completion` | 72,823 | well completions per producing interval, with completion status |
| `bsee_borehole` | 57,454 | key = API number (plus field code and surface area/block from the API list) |
| `bsee_decom_cost_estimate` | 36,491 | decommissioning summary per lease (30,474), right-of-way (5,226) and right-of-use (791) |
| `bsee_lease_area_block` | 31,866 | area/block grid |
| `bsee_apd_submission` | 19,992 | electronic drilling permit submissions (originals and revisions) |
| `bsee_pipeline_segment` | 19,455 | |
| `bsee_apd` | 14,494 | applications for permit to drill (received/approval date, rig) |
| `bsee_platform` | 7,091 | with `INSTALL_DATE`/`REMOVAL_DATE` |
| `bsee_decom_cost_well` | 6,774 | P50/P70/P90 (14 proposed wells without API number) |
| `bsee_platform_removal` | 5,717 | removal disposition of removed structures |
| `bsee_decom_cost_pipeline` | 4,655 | P50/P70/P90 per pipeline segment (4,387 installed, 268 proposed) |
| `bsee_decom_cost_total` | 3,938 | published cost totals per authorization and item type |
| `bsee_company_name` | 3,856 | name history: one row per name and validity period |
| `bsee_lease_owner` | 3,634 | participations, normalised |
| `bsee_company` | 3,518 | key `MMS_COMPANY_NUM`, current name |
| `bsee_incident` | 2,012 | safety incidents (accident investigations) |
| `bsee_decom_cost_platform` | 1,442 | P50/P70/P90 |
| Total | 3,041,998 | 21 tables |

After `mastr`, `bsee` is the second-largest dataset in the benchmark and the only other
volume test for Ontop.

## Ontology: npd-v2 terms only where they fit

Reused: `npdv:Wellbore`, `npdv:Facility`, `npdv:Pipeline`, `npdv:Company`.

`npdv:ProductionLicence` is not reused. A lease is a private-law tenancy contract with a
royalty obligation and tradable ownership shares; a concession is a sovereign permission.
Equating the two would be wrong and would remove the alignment task that the dataset poses.

## Five contrasts with `npd`/`nsta`

### 1. Aggregation level of production

| Source | Production hangs off | Reference quantity |
|---|---|---|
| `npd` | field | month/year, volume |
| `nsta` | field/unit | month, volume (3 units) |
| `bsee` | lease and platform | month (volume) or day (rate) |

"How much did X produce?" has three legitimate reference levels and two kinds of quantity
(volume vs. rate) across the federation. This is a difference in substance, not in
technique.

### 2. Participations: the third modelling variant

- `npd`: normalised and historicised (`field_licensee_hst`)
- `nsta`: wide repeating group (`CURRLIC1..20`/`EQUITY1..20`)
- `bsee`: normalised with a percentage and a validity period

No other triple of datasets in the benchmark models the same fact in three schemas.

### 3. Meaningful vs. opaque key

`API_WELL_NUMBER` is hierarchically encoded (state/region, area, sequential number), so
regional questions can be answered without a join. `npd` uses an opaque counter
(`wlbNpdidWellbore`), `nsta` an `OBJECTID`.

### 4. Decommissioning costs as a percentile distribution

`P50`/`P70`/`P90` instead of a single value; 6,774 well records carry all three. A question
about "the decommissioning costs" is underspecified without a percentile. The ambiguity
follows from the domain model, not from a modelling decision; `npd` and `nsta` have no
counterpart.

The cost model has four record types, all subclasses of
`bsee:DecommissioningCostEstimate`:

| Class | Source table | Cost properties |
|---|---|---|
| `bsee:WellDecommissioningCost` | `bsee_decom_cost_well` | `decommissioningCostP50/P70/P90`, `decommissioningCostDeterministic` (well plugging and abandonment) |
| `bsee:PlatformDecommissioningCost` | `bsee_decom_cost_platform` | `removalCostP50/P70/P90`, `removalCostDeterministic`, `siteClearanceCostP50/P70/P90`, `siteClearanceCostDeterministic` |
| `bsee:PipelineDecommissioningCost` | `bsee_decom_cost_pipeline` | `pipelineDecommissioningCostP50/P70/P90`, `pipelineDecommissioningCostDeterministic` |
| `bsee:DecommissioningSummary` (subclass `bsee:LeaseDecommissioningSummary` for leases) | `bsee_decom_cost_estimate` | none; counts of wells, platforms, site clearances and pipelines per authorization |

The published totals per authorization and item type (`mv_decom_cost_totals`) are
`bsee:DecommissioningCostTotal` with their own properties (`costItemType`, `itemCount`,
`totalCostP50/P70/P90/Deterministic`). They are not a subclass of
`bsee:DecommissioningCostEstimate`, and their cost properties are not subproperties of
`bsee:decommissioningCost`, because they are sums of the item records; summing over the
superproperty or the superclass would otherwise count every item twice. The installed
pipeline total (3,708,462,014 USD P90 over 4,387 items), the platform removal P50 total
(2,531,389,184) and the installed well P90 total (34,366,878,219) equal the sums of the item
records; the proposed pipeline totals (275 items, 273,179,542 USD P90) differ slightly from
the 268 proposed item records (263,959,600 USD).

Pipeline cost records link to the segment via `bsee:decommissioningCostOf` (4,654 of 4,655;
one installed segment is not in the segment register). The source rows also repeat the
segment's status, size, product, origin and destination; these copies are not mapped (they
differ from the segment register in up to 120 of 4,654 rows, i.e. they are the state at
estimate time, while the current attributes are reachable via the segment).

- All cost properties are `rdfs:subPropertyOf bsee:decommissioningCost`. The platform
  properties are not subproperties of the well percentiles, so `bsee:decommissioningCostP90`
  returns well costs only.
- Deterministic vs. probabilistic: BSEE states that the total estimate of an item is its
  deterministic value plus the chosen percentile (source column suffix `_INDTR`). An item
  with a deterministic estimate has percentiles of 0.
- `bsee:estimateBasis` is `"installed"` (drilled well / installed platform) or `"proposed"`.
- Platform records and summaries carry the authorization they are held under
  (`bsee:authorizationType` = lease / right-of-use and easement / right-of-way,
  `bsee:authorizationNumber`); `bsee:onLease` is set only for leases. Summaries of
  rights-of-way and rights-of-use have no lease status, area or block in the source. A
  structure held under two authorizations has two records with identical values (19
  installed platforms), so platform sums must be taken per `bsee:decommissioningCostOf`.
- `bsee:decommissioningCostOf` links well records to the borehole and installed-platform
  records to the platform (1,437 records, 1,418 platforms; all match `bsee_platform`). The 5
  proposed platforms are not in the platform register and have no link.
- `bsee:blockMaximumWaterDepth` is in metres (BSEE field definition), `bsee:waterDepth` in
  feet.

### 5. Aspects without a counterpart

`bsee_incident` (safety incidents, 2,012) and the `REMOVAL_DATE` history on 5,761 platforms.
Both are missing from `npd`.

Two kinds of "incident": BSEE uses the word for two different record types, and both are
loaded as separate, unrelated classes: `bsee:Incident` (accident investigations: date,
accident type list, investigation level and status) and `bsee:IncidentOfNonCompliance`
(`mv_platstruc_platformincs`, 108,179 notices issued at platform inspections: INC code,
enforcement action, issue and inspection date, company, platform). The enforcement codes are
W (warning), C (component shut-in) and S (facility shut-in), given in words in
`bsee:enforcementAction`; 19 INCs have no code. 14,629 INC rows are identical to another row
in every column; they are kept, because BSEE's own per-platform INC count
(`mv_platstruc_inccount`) counts them (it matches the row count for 5,485 of 5,487
platforms). `bsee:atPlatform` is set for 108,117 INCs whose structure is in the platform
register, `bsee:issuedTo` for 88,237 whose company number is in the company register.

Removal disposition: `mv_platstruc_removaldisp` (5,717 structures) gives what became of a
removed structure: To Shore 3,196, Rigs-to-Reef 610, Reuse 81, empty 1,830.
`bsee:removalDisposition` is set on the 3,887 platforms with a value (all of them have a
removal date; one source row has no platform in the register).

## Wells at three levels: register, completions, permits

- Borehole register (`bsee:Borehole`, 57,454): one current status per drilled leg. The API
  list (`mv_api_list_all`) has the same 57,454 API numbers with identical values in every
  shared column; it only adds the bottom-hole field code (`bsee:fieldNameCode`) and the
  surface area/block (`bsee:surfaceAreaCode`, `bsee:surfaceBlockNumber`), which are joined
  into `bsee_borehole`.
- Completions (`bsee:Completion`, 72,823, `mv_api_wellcomps_all`): one row per completion of
  a borehole in a producing interval, with completion date, interval code, completion status
  code (`bsee:completionStatus`: OSI 25,102, GSI 23,311, PGW 12,415, POW 6,024, GLO 3,319,
  WIW 1,118, …), squeezed date, lease and unit. The source has no natural key (only all nine
  columns together are unique), so the IRI uses the source row number. Every completion
  links to its borehole (`bsee:forBorehole`). The status is the status reported for that
  completion, not a current status: 11,850 wells (first ten API digits) have a producing
  completion code (POW/PGW/GLO), and 7,777 of them have only plugged-and-abandoned or
  sidetracked legs in the register. The raw-data files do not give the meanings of the status
  codes; the codes stay codes.
- Drilling permits. `apd.zip` has two members of different grain: `mv_apddata_all` (14,494
  rows, received 1998–2026) is one application for permit to drill per row with received and
  approval date, rig and planned location → `bsee:DrillingPermit`; `mv_apd_main_all` (20,070
  rows, 2004–2026) is one electronic submission per row, an original application or a
  revision (Revised New Well 8,860, Revised Sidetrack 3,083, …) with requested spud date, BOP,
  drive pipe and rig details → `bsee:DrillingPermitSubmission`. The two overlap (6,361 API
  numbers occur in both; an original eWell submission reappears as the application in
  `mv_apddata_all`), so they are two unrelated classes: counting "permits" over both would
  double count. `mv_apddata_all` has no key (API numbers repeat, 318 are empty, 45 read
  `CANCELED`), so the IRI uses the row number. In `mv_apd_main_all`, 78 `SN_APD` occur twice
  and differ only in the company name (two name states of the same company number); the first
  row is kept (20,070 → 19,992). The submission's well-name suffix is composed as
  `ST{nn}BP{nn}` from the two separate source columns, the format of the borehole register.
  `bsee:forBorehole` and `bsee:operatedBy` are set only where the API number or company
  number is in the respective register (permits 14,042 / 12,434, submissions 19,990 /
  19,392).

## Observations

- Unknown file names return HTTP 200 with HTML, not a 404, so a downloader that checks only
  the status code writes HTML into the ZIPs. `fetch_bsee.py` therefore checks the ZIP magic
  (`PK`). Two plausible but wrong names: `LeaseAreaBlockRawData.zip` (correct:
  `LABRawData.zip`) and `PlatformStrucRawData.zip` (correct: `PlatStrucRawData.zip`).
- Lease IRIs arise from many sources: `<#LeaseMap>` types the leases of three tables (lease
  blocks, production, ownership) explicitly; further lease nodes arise only as the object of
  `bsee:onLease`, `bsee:surfaceLease`, `bsee:originLease` or `bsee:destinationLease`
  (boreholes, platforms, assignments, incidents, pipelines, cost records, completions,
  drilling permits and permit submissions). Leases referenced only that way have no master
  data, which supports anti-join questions.
- Companies are renamed. The source company file holds one row per name state
  (`MMS_START_DATE`..`MMS_TERM_DATE`; a renaming ends the old state with code `C`); 257
  companies have several (00078: California Oil Company 1961, Chevron Oil Company 1965,
  Chevron U.S.A. Inc. since 1977). `bsee:Company` carries the current state as its label,
  address and termination data, and the earliest start as `bsee:qualificationDate`; every
  state is a `bsee:CompanyNameRecord` (`bsee:recordedName`, `bsee:nameValidFrom`,
  `bsee:nameValidUntil`, `bsee:nameEndCode`).
- `DUNS_NUMBER` is empty in all 3,518 companies, so it cannot bridge to company registers.
  Unlike `npd` (Brønnøysund) and `nsta` (Companies House), `bsee` has no national register
  number. The dataset is internally key-based, but externally connectable only via names.
- `bsee_borehole.COMPANY_NAME` and `bsee_platform.BUS_ASC_NAME` are plain text without an FK
  to `bsee_company`, so the join well/platform → company is name-based within the source
  (`bsee:operatorName`), as the source lays it out. Platform production records and pipeline
  segments carry the company number and link via `bsee:operatedBy`; that link, like
  `bsee:atPlatform`, is set only where the number exists in the company or platform register,
  so `bsee:Company` and `bsee:Platform` keep the register as their extent. Leases, by
  contrast, are typed from every reference.
- Lease production has exactly one record per lease and month; `seq` in the key is a row
  counter, not a split by completion. Gas is reported in two properties by source well type
  (`leaseGasWellGasProduction`, `leaseOilWellGasProduction`), liquids as oil and condensate.
- Pipeline segments appear more than once in the source (641 segments, 650 extra rows). The
  rows differ only in the right-of-way status (set in one, empty in the other; two segments
  also carry two right-of-way numbers). The loader keeps one row per segment and takes the
  set status.
- Readable code values exist only where BSEE/BOEM publish a list: pipeline status
  (`bsee:pipelineStatus`) and transported product (`bsee:transportedProduct`) from the BOEM
  pipeline metadata. Codes without a published meaning stay codes: pipeline status DECP,
  DECR, OPMO, APMO; product codes such as OTHER or FIBER_OPTIC; termination, casing-cut,
  completion-stub and aliquot codes; right-of-way status (mixed codes and words in the
  source).
- Units: pipeline maximum water depth is in feet (median ratio 3.2 to the block maximum
  water depth in metres), segment length in feet, pressure in psi.
- Columns loaded but not mapped: `bsee_company.sort_name/search_name` (sorting and search
  variants of the company name, e.g. upper case without punctuation; the name itself is
  `rdfs:label`), `division_name` (empty), `bsee_lease_owner.owner_group_code` (181 rows, 5
  codes; same definition as the aliquot code, which is mapped),
  `bsee_lease_owner.mms_strt_date` (3,366 rows; start of the ownership record in the
  regulator's system, no source definition that separates it from the effective date, which
  is mapped), `assgn_term_date` (empty),
  `bsee_prod_by_platform.structure_name/install_date/removal_date` (copies of the platform
  attributes, reachable via `bsee:atPlatform`); `bsee_platform_inc.structure_name` (copy of
  the platform label); `bsee_apd.mms_company_num`, `bsee_apd_submission.mms_company_num`,
  `bsee_platform_inc.mms_company_num` (used for the company link only);
  `bsee_decom_cost_pipeline` status/size/product/origin/destination (state at estimate time,
  see the cost section).
- Source columns not loaded: platform `NAD_YEAR_CD`, `PROJ_CODE`, `PTFRM_X/Y_LOCATION`,
  `SURF_N_S/E_W_DIST/CODE` (projected coordinates and offsets, redundant with
  latitude/longitude); pipeline `CATHODIC_CODE` and proposed-well `EXPIRATION_DATE` (empty);
  well cost `SURF_AREA_CODE/SURF_BLOCK_NUM` (the surface location is reachable via the
  surface lease and the borehole); lease owner `SN_LSE_OWNER`, `LEASE_NUM` (row counter and
  copy of the lease number); production `TRIM_LEASE_NUM` (copy of the lease number without
  leading characters); APD `SURF_X/Y_COORD_LOC`, `SURF_N_S/E_W_DIST/CODE` (projected
  coordinates and offsets, redundant with latitude/longitude); APD submission
  `SURF/BOTM_STATE_LEASE_NUM` (1 value / empty), the 12 `SV_*`/`BV_*` columns (surface and
  bottom location as stated in the approved exploration or development plan, with plan
  control code and number; a plan reference, the plans themselves are not in the holding),
  `ABS_CERT_EXPR_DT`, `CG_CERT_EXPR_DT` (expiry of the rig's classification and Coast Guard
  certificates), `SAFE_BRN_APRV_DT`, `SAFE_BURN_DIST`, `SAFE_BRN_RMK` (approval of the rig's
  safe welding/burning plan).
- Rows kept without their usual key: 15 lease production rows have no `LEASE_NUMBER`
  (2024-03 … 2026-05; 1,627,063 bbl oil, 0.007 % of all oil); they are kept (key `seq`, no
  `bsee:onLease`). 14 of the 36 proposed-well cost rows have no `API_WELL_NUMBER`; they are
  kept, numbered after all rows with an API number, carry `no-api` in their IRI and have no
  `bsee:decommissioningCostOf`. The column `ACCIDENT_TYPE` takes 400 characters; its longest
  value (the incident of 2017-11-08) has 150.
- Properties without a domain: `bsee:fieldNameCode`, `bsee:districtCode`,
  `bsee:surfaceLatitude/Longitude`, `bsee:wellNameSuffix`, `bsee:kickoffMeasuredDepth` and
  `bsee:segmentNumber` occur on more than one kind of record (platforms, boreholes, permits,
  permit submissions, pipeline segments or pipeline cost records), so they carry no
  `rdfs:domain` (a domain would type those records as platforms or boreholes).
- `assignor`/`assignee` are `owl:DatatypeProperty`, because the source columns are
  plain-text names.
- OWL inheritance in the decommissioning costs: `?d a bsee:DecommissioningCostEstimate`
  returns 49,362 = well (6,774) + platform (1,442) + pipeline (4,655) + summary per
  authorization (36,491). This is correct reasoning, but differs from a count of item
  estimates, as with `LocalOperatingUnit ⊑ LegalEntity` in `gleif_l1`.
- Company regions in one map: `bsee:qualifiedInRegion` comes from four region columns. With
  four predicate-object maps of one TriplesMap, Ontop's `COUNT` returns 3,518 (one per
  company) instead of 6,230 values; the columns are therefore stacked in one `rr:sqlQuery`
  (`<#CompanyRegionMap>`) with a single POM.

## Scope of the load

The publisher page lists 47 raw-data files (as of 2026-11-04); 15 are fetched
(`data/fetch_bsee.py`), 13 of them are loaded. Per ZIP:

| ZIP | Loaded members | Not loaded (reason) |
|---|---|---|
| `company` | `mv_companies_all` (+ `mv_companies_active` for the active flag) | — |
| `borehole` | `mv_boreholes_all` | — |
| `api_well` | `mv_api_wellcomps_all` (completions); `mv_api_list_all` (3 extra columns joined into the borehole table) | — |
| `apd` | `mv_apddata_all`, `mv_apd_main_all` | — |
| `lease_area_block` | `mv_lease_area_block` | — |
| `lease_owner` | `mv_lease_owners_main` | — |
| `assignments` | `mv_assignments` | — |
| `production` | `mv_productiondata` | `mv_productionsum`, `mv_productionsumwd` (39 + 39 annual totals, aggregates of the lease production); `mv_production_waterdepth` (31,662, maximum water depth per lease, copy of the block water depth) |
| `prod_by_platform` | `mv_prod_by_platform_all` | — |
| `platform` | `mv_platstruc_structures`, `mv_platstruc_platformincs`, `mv_platstruc_removaldisp` | `mv_platstruc_authorityhist` (7,127, authorization history of structures; the authorization is on the cost records); `mv_platstruc_rightofways` (5,227) and `mv_platstruc_ruers` (752), registers of rights-of-way and rights-of-use (number, status, holder name; pipelines carry their right-of-way number and status); `mv_platstruc_leases` (31,666, lease number and status, copy of the lease block register); `mv_platstruc_inccount` (5,487, INC count per platform, aggregate of the loaded INCs); `mv_platstruc_cgrefcodes` (6, code list without a column it decodes in the loaded members) |
| `decom_cost_est` | all 8 members (estimates, well spud/proposed, platform installed/proposed, pipeline installed/proposed, totals) | — |
| `pipeline_permit` | `mv_pipeperm_segments` | `mv_pipeperm_applications` (84,409) and `mv_pipeperm_submittals` (84,297): permit workflow per segment (permit type code, letter/receipt/status dates, coordinator, free text); process data, not the pipeline |
| `incident_inv` | `mv_acc_investigations` | — |
| `pipeline_loc` | — | whole ZIP (1,957,795 rows): geometry vertices of the pipelines, coordinates only, no attribute beyond the segment number |
| `ocs_production` | — | whole ZIP (4 files, 44 rows): monthly and annual OCS-wide oil and gas totals per region, aggregates of the lease production |

## Checking

`mapping/verify_sparql.py` (default endpoint `:18163`) runs 99 checks: 66 targeted checks
(classes, links, the completion, permit, INC, removal and pipeline cost records, OWL
inheritance, percentile completeness, the platform removal P90 sum without double counting
(3,752,515,849 over 1,418 platforms), an aggregation over all 870,151 production records
(23,480,759,421 bbl oil, identical in both systems)) plus 33 checks of every predicate that
is mapped by more than one predicate-object map: the untyped `COUNT(*)` over Ontop equals the
distinct (subject, object) pairs the mapping yields in SQL (e.g. `bsee:onLease` 2,796,790
from 16 POMs).

## Notes on the ontology terms

The ontology carries neutral definitions. The modelling rationale and the data-quality
caveats per term are kept here, outside the served vocabulary, so that they are not visible
to a system under evaluation. Subject IRIs are given in full.

- `https://www.data.bsee.gov/ontology/ocs#Borehole` (`bsee.ttl`): borehole. Unlike npd's
  wlbNpdidWellbore, the key API_WELL_NUMBER is hierarchically encoded (state/region, county
  or OCS area, sequential number), so regional questions can be answered without a join.
- `https://www.data.bsee.gov/ontology/ocs#Lease` (`bsee.ttl`): lease contract over an OCS
  block. Not modelled as npdv:ProductionLicence: a lease is a private-law contract with
  royalty obligation and tradeable ownership shares, whereas a licence/concession is a
  sovereign permit. Equating them would be wrong and would remove the alignment case.
- `https://www.data.bsee.gov/ontology/ocs#LeaseOwnership` (`bsee.ttl`): ownership interest
  in a lease, normalised with percentage and period. This is the third modelling variant of
  the same fact in the benchmark: npd = normalised + historised (field_licensee_hst); nsta =
  wide repeating group (CURRLIC1..20/EQUITY1..20); bsee = normalised with percentage and
  validity period.
- `https://www.data.bsee.gov/ontology/ocs#LeaseProductionRecord` (`bsee.ttl`): production at
  lease level; npd/nsta report at field level. 'How much did X produce?' therefore refers to
  different aggregation levels across sources.
- `https://www.data.bsee.gov/ontology/ocs#PlatformProductionRecord` (`bsee.ttl`): third
  aggregation level: production per platform and day.
- `https://www.data.bsee.gov/ontology/ocs#Company` (`bsee.ttl`): unlike nsta, the source
  carries a key (MMS_COMPANY_NUM); its DUNS number column is empty (see Observations). The
  dataset is internally key-based, but externally linkable only via names.
- `https://www.data.bsee.gov/ontology/ocs#Incident` (`bsee.ttl`): safety incident; no
  counterpart in npd or nsta.
- `https://www.data.bsee.gov/ontology/ocs#DecommissioningCostEstimate` (`bsee.ttl`):
  decommissioning cost estimate. The costs are given as percentiles (P50/P70/P90), not as a
  single value, so a question about 'the decommissioning costs' is underspecified without a
  percentile.
- `https://www.data.bsee.gov/ontology/ocs#onLease` (`bsee.ttl`): occurs on borehole,
  platform, lease block, ownership, assignment, production, incident and cost records, hence
  no domain.
- `https://www.data.bsee.gov/ontology/ocs#dunsNumber` (`bsee.ttl`): unlike npd
  (Broennoeysund) and nsta (Companies House), BSEE carries no national register number but a
  DUNS number column, which is empty in all companies.
- `https://www.data.bsee.gov/ontology/ocs#barrelsOilPerDay` (`bsee.ttl`): a rate, not a
  quantity; not directly comparable with monthly volumes.
- `https://www.data.bsee.gov/ontology/ocs#decommissioningCost` (`bsee.ttl`): umbrella
  property, never populated directly, only via the percentile and deterministic
  subproperties.
- `https://www.data.bsee.gov/ontology/ocs#totalMeasuredDepth` (`bsee.ttl`): feet only,
  unlike nsta, which carries both ft and m.
- `https://www.data.bsee.gov/ontology/ocs#removalDate` (`bsee.ttl`): removal of the
  structure.
