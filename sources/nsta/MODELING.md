# `nsta` — modelling

`nsta` is the modelling counterpart of `npd`: the same geological province (the North Sea),
the same entities (licence, field, well, pipeline) and the same operators, but organised by
British administrative logic. The same subject matter is modelled in opposite ways in the two
sources.

## Data

| Layer | Rows | Particularity |
|---|---|---|
| `nsta_wellbore` | 26,748 | 13,374 wells × 2 CRS (ED50 + WGS84) |
| `nsta_field_production` | 133,702 | monthly values, volumes in up to 3 units |
| `nsta_subsea_point` | 20,004 | infrastructure |
| `nsta_surface_installation` | 318 | platforms, FPSOs, buoys, terminals; 309 current + 9 removed (snapshot 2026-11-04) |
| `nsta_pipeline` | 9,093 | of which 68 removed (decommissioning) |
| `nsta_relinquishment` | 8,082 | relinquishments as a table of their own |
| `nsta_unlicensed_block` | 4,127 | negative holdings |
| `nsta_licence_party` | 1,417 | licensees and operators, resolved from multi-values |
| `nsta_licence_group` | 1,179 | group lists of the licences, resolved from multi-values (not paired with the parties) |
| `nsta_licence_block` | 708 | quadrant/block |
| `nsta_licence_field` | 569 | resolved from multi-values |
| `nsta_field` | 478 | with `CURRLIC1..20`/`EQUITY1..20` |
| `nsta_licence` | 349 | current licences |
| `nsta_carbon_storage_licence` | 27 | CO₂ storage |
| Total | 206,801 | |

Source: 15 of the 310 ArcGIS feature services of NSTA Open Data are fetched
(`data/fetch_nsta.py`), 14 of them loaded; see README "Source coverage" for the
selection and the reasons. All layers are from the snapshot of 2026-07-28 except
the two surface-installation layers (snapshot 2026-11-04).

## Ontology: npd-v2 reused

`npd-v2` (University of Oslo) already covers `Wellbore`, `Field`, `ProductionLicence`, `Company`,
`Facility`, `Pipeline`, `Block` and `Quadrant` and is used in the benchmark for `npd`. With a
second, independent vocabulary the federated question "which corporate groups operate on both
sides of the median line?" would first require an ontology alignment.

The own extension (`nsta.ttl`, merged into `endpoints/nsta/nsta_all.ttl`) has 16 classes and
253 properties (27 object, 226 datatype), only for what npd-v2 does not cover.

Only npd-v2 terms that exist in `endpoints/npd/npd.owl` are reused (for status
and block: `currentStatus`, `blockId`, `statusForLicence`). `blockForLicence` is
an own property, because npd-v2 has no block→licence edge
(Norwegian licences are area-based, not block-based).

## Four contrasts with `npd`

### 1. Participations wide vs. normalised

The source stores up to 20 licensees side by side in one row
(`CURRLIC1..20` + `EQUITY1..20`); 11 fields have ≥6 participants. `npd` uses
the normalised, historicised `field_licensee_hst` for this.

The SQL schema keeps the repeating group as in the source. The R2RML resolves it via
`UNION ALL` over 20 slots into 1,002 uniform `nsta:EquityInterest` nodes, so the graph is
queryable while the data keep the source structure.

The shares do not always sum to 100 (field ALBA has 8 + 0 + 36); this is left as published.

### 2. Duplicate units

Almost every depth is present in feet and metres (`TDMDDEPF`/`TDMDDEPM`),
temperatures in °C and °F; 26,406 wells carry both values.
`npd` keeps metric only. "How deep is well X?" therefore has two
equally valid, numerically different answers, which follow directly from the schema.

For production, oil is present as mass, as m³ and as mbd.

### 3. Four operator roles instead of one

`SUBAREAOP` (spud point), `TDOPERATOR` (total depth), `RESWOP` (responsibility),
`RESDOP` (reporting obligation). `npd` has only `wlbDrillingOperator`.
578 wells have a different operator at total depth than at the
spud point, so "who operates the well?" is not the same question across
both sources.

### 4. Relinquishment as a table vs. an event history

`nsta_relinquishment` is a table of its own with 8,082 entries; `npd`
models the same process implicitly as a phase change in
`licence_phase_hst`: a state table against an event history.

## Observations

- Licence IRIs arise from four tables. The relinquishments refer to
  2,797 historical licences that do not appear in the current
  holdings (349), 2,892 in total. A separate `<#HistoricLicenceMap>` types
  them, so that "which licence was relinquished?" has an answer.
  The gap between the active holdings and the history is an anti-join case.
- Corporate groups come from several columns (well 69, field 35,
  group lists of the licences 61, together 97; with the further roles,
  production, blocks, relinquishments, pipelines, subsea points and surface
  installations 524, all labelled). A map over only one column would miss groups.
- `LICORG`/`FIELDS`/`SUBOPORG` are comma-separated multi-values in one
  column, up to 643 characters long. The raw columns are kept as in the source
  and are also resolved into `nsta_licence_party` /
  `nsta_licence_field`; both views are intended. A company name can itself
  contain a comma (`ARCO BRITISH LIMITED, LLC (FC005677)`), so the loader
  splits only where the next fragment does not start with a legal-form
  suffix (`LLC`, `INC`, `LP`, `LTD`, `PLC`, `BV`, `SA`; only `LLC` occurs,
  in 4 lists: P103 licensees and operators, P110, P213). In 3 operator lists
  the source itself cuts the last name (`SUBOPORG` is limited to 200
  characters, e.g. `BP EXPLORATION OPERATING C`). The loader applies no
  length cap to text columns; the longest licensee lists are 643 (licence
  blocks) and 638 (relinquishments) characters.
- Licence parties carry no corporate group. `LICORGGRP`/`SUBOPGRPS` list
  each group of a licence once, in their own order; they are not parallel to
  the names: 131 of 698 party lists have a different number of names and
  groups (118 licensee, 13 operator lists; e.g. P11 `ITHACA ENERGY (UK) LIMITED
  → SHELL PLC`). No rule in the source pairs a name with its group, so
  `nsta:LicenceParty` has no `nsta:belongsToGroup`.
  The group lists are kept as published: as literals on the licence
  (`nsta:licenseeGroupNames`, `nsta:operatorGroupNames`) and resolved in
  `nsta_licence_group` (1,179 rows, 61 groups), which only feeds the set of
  `nsta:OrganisationGroup` nodes. Wellbore and field groups
  (`belongsToGroup` from `SUBOPGRP`, `CURR_OPER`) are one value per record.
  `NO OPERATOR` (licences without an operator) is not mapped as a corporate group.
- Organisation IRIs are name-based: apart from `ADMORGNO`, the source carries
  no organisation key. `ghg_factors:hasEmissionSource` has the same limitation.
- `ADMORGNO` is a Companies House number and thus the link to
  GLEIF (RA000585), the counterpart of `cmpOrgNumberBrReg` in `npd`
  (Brønnøysund, RA000472). A register-number mapping table can therefore serve
  a third country.
- Field names and field records are separate classes. Wellbore targets,
  production records and licence field lists point to the field name
  (`nsta:FieldName`, 609 names, all labelled), not to the field record
  (`nsta:Field`, 478 = SQL); the ranges of `nsta:targetField` and
  `nsta:producedByField` are `nsta:FieldName`. `nsta:refersToField` links the
  478 names that have a field record; the other 131 names (sub-areas such as
  `BRAE-SOUTH [Part of BRAE]`, onshore fields) have none. Queries that select
  fields by `rdfs:label` through `targetField`/`producedByField` work directly;
  a query that requires `?f a nsta:Field` on the target of these properties
  needs `?n nsta:refersToField ?f`.
- Surface installations have the class `nsta:SurfaceInstallation` (subclass of
  `npdv:Facility`, as `bsee` platforms), IRI
  `surfaceinstallation/{removed}/{objectid}`, with the point geometry in WGS84
  kept as attributes (`nsta:latitude`, `nsta:longitude`). They use the same
  properties as subsea points (`infrastructureType`, `featureId`,
  `description`, `currentStatus`, `startDate`, `pipelineEndDate`,
  `pipelineEndReason`, `originalX/Y`, `sourceCrsCode/Name`,
  `pointDescription`, `remarks`, `legacyId`, `reportingGroup`; these shared
  properties carry no `nsta:SubseaPoint`/`nsta:Pipeline` domain, and
  `pipelineEndDate`/`pipelineEndReason` are labelled "end date"/"end reason")
  plus `pipelineSystem`. The layer has no field, licence or company key (only
  the reporting group), so no field or operator link is made.
- Access: see `ATTRIBUTION.md` (a dead CKAN host, asynchronous CSV
  download, layer IDs ≠ 0).

## Mapped and unmapped columns

Mapped: one detail map per table — wellbore registration number, origin,
parent wellbore (`nsta:parentWellbore`, link within the same CRS),
intent, completion and operational status, dates, all depth pairs (ft/m),
coordinates (`topHoleLatitude/Longitude`, `bottomHole…`), classifications,
facility; field type, discovery and production start month (`xsd:gYearMonth`),
original licences, determination status; all production measures of the
monthly records (associated and dry gas, condensate, injection, export,
water, densities); licence terms, phases, areas, licensing round,
administrator; block, relinquishment, carbon storage, pipeline and subsea
attributes; `nsta:originLicence` and `nsta:tdLicence`. Corporate groups of
the further roles link to `nsta:OrganisationGroup`.

Not loaded: the layer `carbon_storage_award` (21 rows, provisional
licence names); the fields `WELLINFO` (constant link), `TOPHOLEXGE/YGE` (DMS
strings of the decimal coordinates), `TOPHOLEXNG/YNG`, `TPHLBNGREF`,
`BH_EASTING/NORTHIN/BNG_REF` (British National Grid, empty offshore),
`TDDEPDATTY`, `STMDDATF/M`, `STRKDTMTY` (wellbore); `PDFDATEADD` (licence),
`REPORTADD` (relinquishment), `DOCADDDATE`, `PMITDOCDT` (carbon storage),
`ORG_ID`, `CURR_ROW`, `BUNDLE_FLG`, `UPD_TYPE`, `UPD_REAS`, `SIMPLIFIED`,
`GlobalID` (pipelines, subsea points); `ORG_ID`, `CURR_ROW`, `INS_DATE`,
`UPD_DATE`, `UPD_TYPE`, `UPD_REAS`, `OPEN_DATA`, `GlobalID` (technical) and
`PLAT_FLAG` (blank or `N`, no documented meaning) of the surface installations.

Loaded but not mapped: `countrycod`, `open_data`, `licprefix`,
`location` of licence blocks (constants); `periodyrmn`, `periodmnnm` (copies
of year and month); the raw multi-value columns `fields`, `licorg`,
`licorggrp`, `suboporg`, `subopgrps` of the licence (normalised in
`nsta_licence_party` and `nsta_licence_field`); `licorg`, `licorggrp`,
`lictype`, `licno`, `licstartdt` of licence blocks (copies of the licence);
`link` of relinquishments (HTML copy of `relreport`); `datapid` (internal id);
`licenddt` of the licence and `calc_km2` of unlicensed blocks (empty in the
source); `nsta_licence_field.seq`.

## Pitfalls for queries

- Every wellbore exists twice (ED50 and WGS84 record);
  count by `nsta:wellRegistrationNumber`.
- `nsta:Pipeline` also covers umbilicals, risers, rock dumps and mattress lines
  (`nsta:infrastructureType`), and one pipeline number spans many segment
  records.
- Pipeline diameters, thicknesses and pressures use `0` and `-9999`/`-9997` for
  "unknown"; minimum hole temperature `0 °C / 32 °F` (2,604 records) is a
  placeholder.
- Operator names on wellbores lack the company number that the licence parties
  carry (`SHELL U.K. LIMITED` vs `SHELL U.K. LIMITED (00140141)`), so the two
  name-based `nsta:Organisation` IRIs of the same company differ.
- The licensing round type is spelled out in licences and blocks but a
  one-letter code in relinquishments.
- Production gas is in thousand sm3, oil and condensate in tonnes, m3 and
  thousand barrels per day.
- Surface installations: the current layer also holds 3 records with status
  `REMOVED`; `nsta:removed true` marks the 9 records of the removed layer; the
  18 terminals have the reporting group `unknown` (not linked).

## Verification

`mapping/verify_sparql.py` (endpoint `:18162`) runs 68 checks, all of which pass. They include
the doubled well count, the UNION resolution of the repeating group, the
two-sidedness of the units, an aggregation over flared gas
(8,043,221.4, identical in both systems), the surface installations, licence
parties without group, the full licensee lists, `nsta:Field` = 478 vs
`nsta:FieldName` = 609, untyped `COUNT(*)` of every predicate mapped by more
than one map, and typed = untyped aggregates.

## Modelling notes kept outside the ontology

The following remarks document modelling rationale and data-quality caveats. The
ontology carries neutral definitions instead, because these notes must not be
visible to a system under evaluation. Subject IRIs are given in full.

- `https://www.nstauthority.co.uk/ontology/ukcs#Wellbore` (`nsta.ttl`): Wellbore on the British shelf. Every wellbore appears twice in the dataset, once in ED50 and once in WGS84. The instances are distinguished via crs and linked via nsta:sameWellboreAs; a naive count therefore yields double the value. The duplication comes from the source.
- `https://www.nstauthority.co.uk/ontology/ukcs#ProductionLicence` (`nsta.ttl`): Unlike in Norway, the UK licence is tied to a quadrant/block ('21/25a'), not to an area. Licence counts are therefore not comparable between npd and nsta.
- `https://www.nstauthority.co.uk/ontology/ukcs#UnlicensedBlock` (`nsta.ttl`): Negative record set, the basis for coverage and anti-join questions.
- `https://www.nstauthority.co.uk/ontology/ukcs#OrganisationGroup` (`nsta.ttl`): Corporate group (SUBOPGRP/LICORGGRP), the join axis to npd and bsee; the matching runs via brand names, not via a key. Measured coverage: 36% against npd, 32% against bsee.
- `https://www.nstauthority.co.uk/ontology/ukcs#Relinquishment` (`nsta.ttl`): Relinquishment of a licence block. In npd this fact exists only implicitly as a phase change in licence_phase_hst: the same process, modelled as a state table here and as an event history there. This is the main source of ambiguity between the two datasets.
- `https://www.nstauthority.co.uk/ontology/ukcs#CarbonStorageLicence` (`nsta.ttl`): CO2 storage licence. Not present in npd-v2; the Norwegian equivalent only came into being after the 2013 data snapshot.
- `https://www.nstauthority.co.uk/ontology/ukcs#EquityInterest` (`nsta.ttl`): A licensee's ownership share in a field. The source stores it as the repeating group CURRLIC1..20/EQUITY1..20 in one row; npd uses the normalised, historised table field_licensee_hst for this. The shares in the source do not always sum to 100 (example ALBA: 8 + 0 + 36); this is left as published.
- `https://www.nstauthority.co.uk/ontology/ukcs#blockForLicence` (`nsta.ttl`): Own property instead of reusing npd-v2: npd-v2 has no block-to-licence edge, because Norwegian licences are granted by area, not by block.
- `https://www.nstauthority.co.uk/ontology/ukcs#sameWellboreAs` (`nsta.ttl`): Links the ED50 and WGS84 instances of the same wellbore.
- `https://www.nstauthority.co.uk/ontology/ukcs#companiesHouseNumber` (`nsta.ttl`): Link to GLEIF (RA000585, Companies House). Counterpart of cmpOrgNumberBrReg in npd (Broennoeysund, RA000472); it closes the same register-number gap for a third country.
