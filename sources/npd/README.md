# NPD / Sodir — Norwegian Offshore Register (Oil & Gas)

Government register of the Norwegian Offshore Directorate (Sodir, named
*Norwegian Petroleum Directorate* / NPD until the end of 2023) covering the
Norwegian continental shelf: wellbores, fields, production licences,
discoveries, operators and licensees, production figures, seismic surveys and
offshore facilities. 257,271 rows across 70 tables.

In subject matter this is the **operator/licence-register counterpart to
[`nsta`](../nsta/)** (UK shelf) and to [`bsee`](../bsee/) (Gulf of Mexico).

## What the data covers

| Area | Example classes | Size |
|---|---|---|
| Wellbores | `Wellbore` plus ~30 subtypes (`ExplorationWellbore`, `ProductionWellbore`, `WildcatWellbore`, `BlowoutWellbore`, …) | `wellbore_mud` 27,682; `wellbore_formation_top` 26,296; `wellbore_core_photo` 18,183 |
| Fields & production | `Field`, `FieldOperator`, `FieldLicensee`, `FieldOwner`, `FieldReserve`, `FieldMonthlyProduction`, `NCSYearlyProduction` | `field_production_monthly` 13,973 |
| Licences | `ProductionLicence`, `…Licensee`, `…Operator`, `…Status`, `…Transfer`, `…WorkObligation` | `licence_licensee_hst` 17,254 |
| Discoveries | `Discovery`, `DiscoveryArea`, `DiscoveryReserve` | |
| Facilities | `FixedFacility`, `MoveableFacility`, `FPSOFacility`, the `Jacket*`/`Condeep*` variants, `Pipeline` and its subtypes | |
| Surveys | `SeismicSurvey`, `ElectromagneticSurvey`, `SiteSurvey`, `SurveyArea` | |
| Stratigraphy | `LithostratigraphicUnit`, `WellboreStratum`, `WellboreCore` | `strat_litho_wellbore` 26,296 |
| Companies | `Company`, `CompanyReserve`, `MergerTakeoverTransfer` | |

The class hierarchy is unusually fine-grained: wellbores and facilities are
split into separate classes by type (`JackUp3LegsFacility` vs.
`JackUp4LegsFacility`), which matters for granularity questions.

## Retrieval note

**All 147 string-valued columns sit behind `rr:sqlQuery`**, none behind an
`rr:tableName`. No database index is therefore possible on any of them, and
entity search over SQL is slow here (~35 s measured). For name lookups in this
dataset, prefer the SPARQL route.

## Sources of this description

- **[`ATTRIBUTION.md`](./ATTRIBUTION.md)** — source (Sodir/NPD FactPages via
  [ontop/npd-benchmark](https://github.com/ontop/npd-benchmark)), licence
  (NLOD 2.0) and the loading path into PostgreSQL.
- The R2RML mapping [`../../endpoints/npd/npd.r2rml.ttl`](../../endpoints/npd/npd.r2rml.ttl)
  and the ontology [`../../endpoints/npd/npd.owl`](../../endpoints/npd/npd.owl) —
  the class and table names above.
- **`SELECT count(*)` against the loaded database** — every row count above.
- [Sodir FactPages](https://factpages.sodir.no/) and
  [sodir.no/en/facts](https://www.sodir.no/en/facts/) — the subject matter
  of the register (discoveries, fields, wells, operators, licensees, production
  licences; updated daily) and the renaming from NPD to Norwegian Offshore
  Directorate on 2024-01-01.

## Data state

NPD FactPages state of 2013-05-08. The sync date `dateSyncNPD` is
2013-05-08 in all 51 tables that carry one (every non-null value); the last production month in `field_production_monthly` is
2013-02. The npd-benchmark README calls its basis "NPD FactPages Semantic Web
Data (March 2014)"; that date does not match the dump. Everything "current" in
this dataset (operators, licensees, field status, company names such as
*Statoil Petroleum AS*, today Equinor) is the state of 2013-05-08, not today's
Sodir register.

## Licence

See [`ATTRIBUTION.md`](./ATTRIBUTION.md): NLOD 2.0, attribution required —
*"Contains data from the Norwegian Offshore Directorate (Sodir)."*

## Mapping

The data are the npd-benchmark state. The mapping is the published
npd-benchmark mapping (upstream `mappings/postgres/npd-v2-ql.obda`, commit
`5b1eeb3` of 2020-12-06) in R2RML form
([`../../endpoints/npd/npd.r2rml.ttl`](../../endpoints/npd/npd.r2rml.ttl)), plus
an extension and three changes described below.

### Extension

The npd-benchmark mapping covers every data term of the npd-v2 ontology. Source
columns without an npd-v2 term are mostly denormalised copies (names of the
linked company, field, wellbore or licence; FactPages URLs; the point layers
`wlbpoint`, `fclpoint`, `fldarea`, `dscarea`, which repeat the attributes of
the main tables) and stay unmapped. The benchmark extension namespace
`https://w3id.org/benchmark/npd-ext#` (prefix `npdx:`, declared at the end of
`npd.owl`, maps at the end of `npd.r2rml.ttl`) adds:

- `npdx:organisationNumberBrReg` — Brønnøysund organisation number of 315 of
  531 companies (`company.cmpOrgNumberBrReg`), the bridge to company registers;
- `npdx:FieldDescription` with heading, text and update date, linked from the
  field by `npdx:hasFieldDescription` (table `field_description`, 433 sections);
- `npdx:formationWithHcLevel1/2/3`, `npdx:formationAtTotalDepth` (exploration
  wellbores) and `npdx:drillingOperatorGroup` (exploration and development
  wellbores).

Unmapped columns with content: `baaarea` attributes, survey-area status and
dates (`seaarea`, `seamultiline`), licence-area attributes (`prlarea`,
`prlareasplitbyblock`), `fclpoint` facility attributes, `wlbFacilityTypeDrilling`
and the `licence_petreg_message`/`tuf_petreg_message` texts.

### Differences from the upstream mapping

1. **`npdv:SuspReenteredLaterWellbore`** (`Mapping:01036`, upstream
   `npd-v2-ql.obda:4103-4105`). The upstream PostgreSQL mapping filters
   `wlbStatus='"SUSP"."REENTERED" LATER'` — a quoting artefact of the
   MySQL→PostgreSQL conversion; the MySQL mapping
   (`mappings/mysql/npd-v2-ql-mysql.obda:4105`) and the data have
   `SUSP.REENTERED LATER`. This mapping filters on the data value:
   116 exploration wellbores.
2. **`npdv:dependsOnTask`** (`Mapping:NPD:Manual13`, upstream
   `npd-v2-ql.obda:4719-4721`, same in the MySQL file). Upstream builds both
   task IRIs from `prlTaskRefID` (subject `…/task/{A.prlTaskRefID}`, object
   `…/task/{B.prlTaskRefID}`), so neither matches the task subject template
   `licence/{prlNpdidLicence}/task/{prlTaskID}`. Here the dependent task is
   `…/task/{A.prlTaskID}` and the referenced task `…/task/{B.prlTaskID}`
   (join `A.prlTaskRefID = B.prlTaskID`): 318 dependencies = SQL join, all
   within the same licence.
3. Licence work-obligation tasks (`licence/{id}/task/{taskId}`). Upstream
   maps two columns each onto `npdv:taskType` (`prlTaskTypeEn` +
   `prlTaskTypeNo`), `npdv:status` (`prlTaskStatusEn` + `prlTaskStatusNo`) and
   `npdv:name` (`prlTaskName` + `wlbName`) on the same subject, which makes
   Ontop's `COUNT` drop one value per subject. Here the second column of each
   pair has its own predicate in the extension namespace:
   `npdx:taskTypeNorwegian` (`prlTaskTypeNo`, 2,708),
   `npdx:taskStatusNorwegian` (`prlTaskStatusNo`, 2,708) and
   `npdx:taskWellboreName` (`wlbName`, 91). `npdv:taskType`, `npdv:status` and
   `npdv:name` on tasks carry only the English type, the English status and
   the task name (2,708 each). Statuses of fields, discoveries, facilities and
   wellbores and the names of all other entities follow upstream.

The ontology's `sql:column` annotations on `npdv:taskType`, `npdv:status` and
`npdv:name` are upstream documentation and list both columns of each pair.

### Verification

`mapping/verify_sparql.py` compares 15 SPARQL counts with the SQL truth
(endpoint `:18150`); all pass.
