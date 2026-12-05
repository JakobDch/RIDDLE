# Modelling decisions `eia_stats`

All figures are measured on the Ontop endpoint (Ontop 5.4.0 on the PostgreSQL
database `eia_stats`).

## 1. Data Cube instead of entities

The three routes deliver measured values at dimension combinations, not
things with properties. A row "TX, Wind, 2023, 40,303.7 MW" is a statement
about a cell of a cube, which is what the W3C RDF Data Cube (`qb:`) models.

The SQL tables are therefore in long format (one row = one observation = one
value). There is no unpivot step (such as `CROSS JOIN LATERAL` in `ocds`); the
R2RML maps are 1:1 mappings.

## 2. Measure dimension instead of one column per measure

The EIA-923 route carries 14 measures (GEN, CONS_TOT, CONS_EG, COST, RECEIPTS,
STOCKS, ASH_CONTENT, SULFUR_CONTENT, …), each with its own unit (megawatt
hours, million MMBtu, dollars per MMBtu, percent). A cube with one value column
per measure would be about 90 % empty and would have 14 different units in one
row.

The model uses `qb:measureType` as a measure dimension, `sdmx-measure:obsValue`
as the only value property and `sdmx-attribute:unitMeasure` as the unit per
observation. This is the alternative foreseen by qb and it fits the structure
of the source (one value column + one column name).

## 3. Aggregate codes stay in the data and are marked

All three routes mix individual values and totals in the same column:

| Dimension | Aggregate codes | of |
|---|---|---|
| state/location | `US`, 11 census regions | 64 |
| sector | `90`, `94`–`99` | 15 |
| fueltype | `ALL`, `FOS`, `REN`, `COW`, `SUN`, `WND`, … | 45 |
| producertype | `TOT` | 8 |
| energysource | `ALL` | 14 |

In total 37 of the 166 codes. They are not removed, because the source
delivers them and a question about "the USA" is legitimate. They carry
`eiastat:isAggregate true` and can therefore be filtered in a query.

The sector codes are also ambiguous: "How high was generation in the
industrial sector?" may mean `6`, `7` or `97`.

## 4. The plantCode join uses the register template

The facility-fuel route generates the following for its plant dimension:

```turtle
rr:objectMap [ rr:template "https://www.eia.gov/data/plant/{plantcode}" ]
```

This is identical to the subject template of `<#PlantMap>` in
`eia860.r2rml.ttl` (there `{plant_code}`, same column meaning). The value of
`eiastat:plant` is therefore the register plant, without string matching,
`owl:sameAs` or an alignment step.

Measured against the `eia860` endpoint: 14,106 of 14,106 plant IRIs of the
statistics exist there as `eia:Plant`. The full match follows from the build,
which filters the series to the eia860 plant codes (see `data/DOWNLOAD.md`);
the check confirms that IRI generation agrees on both sides. Because of the
filter, plants retired before the 2023 register are missing with their whole
history, and plants added after it are missing too (2018: 306 plants fewer
than EIA publishes, 2025: 1,054 fewer).

## 4b. Monthly plant values: a separate cube without `refYear`

The monthly net generation per plant (same API route and cut as the annual
series, 2001-01 to 2025-12) is a fourth cube, `eiastat:datasetFacilityFuelMonthly`
(table `eia_stats_facility_fuel_monthly`, TriplesMap
`<#FacilityFuelMonthlyObsMap>`, observation IRIs
`…/data/obs/facility-fuel-monthly/{obs_id}`). It shares `eiastat:plant`,
`fuelType`, `primeMover`, `qb:measureType` (GEN), `obsValue` and `unitMeasure`
with the annual cube; the period is `sdmx-dimension:refPeriod`
`…/period/YYYY-MM` plus the literal `eiastat:refMonth` (`xsd:gYearMonth`,
column `period` = `'YYYY-MM'`).

The months carry no `eiastat:refYear`: a query that selects facility
observations by `eiastat:refYear` (e.g. `?o eiastat:plant ?p ;
eiastat:refYear "2023"^^xsd:gYear ; sdmx-measure:obsValue ?v`) must return the
annual value only. With a year on the months as well, such a pattern would
return the annual value and its twelve months, and `SUM` would roughly double.
Measured: observations with `eiastat:refYear` 919,418 = annual rows, monthly
observations with `eiastat:refYear` 0. A question by month uses
`eiastat:refMonth "2025-12"^^xsd:gYearMonth`; a year of months
`FILTER(STRSTARTS(STR(?m), "2025-"))`.

Untyped counts over the shared predicates include the months (`?o a
qb:Observation` 3,059,125, of which 919,418 annual; `?o eiastat:plant ?p`
2,321,846, of which 182,139 annual; likewise `sdmx-measure:obsValue`); a query
restricts by `qb:dataSet` or by `eiastat:refYear`/`eiastat:refMonth`.

## 5. Own SKOS list for US states

Checked and not used: GeoNames (API key required), DBpedia (unstable
resources), Wikidata QIDs (not self-explanatory). There is no established,
stably dereferenceable IRI scheme for US states without an external
dependency.

The model uses an own list under `https://www.eia.gov/code/state/{code}` with
the 2-letter code that `eia860.state` also carries. The code connects register
and statistics, and the list is `sdmx-dimension:refArea`-compatible, as
`eurostat` is with NUTS IRIs.

The list is fed from `epod_location.json`, not from `/facet/stateId`: only the
location list also contains the census regions that the EIA-923 route uses.

## 6. Micro and macro figures

Register total and official aggregate (Texas 2023, nameplate):

| | `eia860` (register) | `eia_stats` (statistics) | |
|---|---|---|---|
| Wind | 40,303.7 MW | 40,303.7 MW | identical |
| Solar | 15,064.3 MW | 15,074.2 MW | +0.07 % |

For wind the aggregate statistic equals the register total; both come from
Form EIA-860. The verification script checks this equality.

In the EIA-923 route the statistics carry the code `DPV` (estimated
small-scale photovoltaics) with 3,125 observations; in the register it occurs
0 times (de minimis threshold 1 MW). `DPV` therefore carries
`match_type='noMatch'` and has no SKOS match edge.

The agreement thus depends on the energy source: for utility-scale wind,
register and statistics give the same figure; for solar they do not.

## 7. Crosswalk: one TriplesMap per SKOS predicate

R2RML has no case distinction in the predicate, hence one map each for
`skos:closeMatch`, `skos:exactMatch`, `skos:broadMatch`, `skos:narrowMatch` and
the rows without a single register code (DPV, the coal and petroleum groups:
only `skos:scopeNote`, no edge). 35 crosswalk rows, 31 of them with a register
counterpart. The scope notes are English and describe the correspondence only.

`skos:exactMatch rdfs:subPropertyOf skos:closeMatch`, and both are
`owl:SymmetricProperty`. A question for `?c skos:closeMatch ?t` therefore also
returns the exactMatch edges and their inverses: 43 instead of the 13
closeMatch rows. The check restricts to the directed set via
`eiastat:eia860Code`.

## 7b. Coverage, codes and properties of the data

- All source rows and columns are loaded (CSV row counts = table row counts)
  and every column is mapped; `obs_id` is a row counter used only in the IRI.
- The crosswalk notes (`skos:scopeNote`) describe the correspondence only.
  Pumped storage `HPS` corresponds to the register energy source `WAT` (the
  register's `PS` is a prime mover, not an energy source code). `OBM` (other
  biomass) and `TSN` (total solar incl. DPV) are broader than the register
  code and are therefore `skos:narrowMatch`. `COL` and `PET` (no single
  register code) carry only a scope note.
- Labels for the 20 prime mover codes (the API facet has no names; labels
  from the EIA-860 layout file) and the 18 measure codes as `skos:Concept` in
  `eiastat:measureScheme` (labels for the measure IRIs used by
  `qb:measureType`).
- "Thousand physical units" (`CONS_*`, `RECEIPTS`, `STOCKS`) means short tons
  for coal, barrels for petroleum and Mcf for gas; values of different fuel
  types cannot be summed. `GEN` is in thousand megawatthours in the
  operational-data route but in megawatthours in the facility route.
  Aggregate codes (`eiastat:isAggregate`) as described in section 3.

## 8. Notes on the source and on Ontop

1. `sdmx-dimension:*` are object properties: all SDMX-RDF dimensions carry
   `rdfs:range rdfs:Resource`. An `rr:column` with `rr:datatype` on one of
   them makes Ontop fail at start-up with `MappingOntologyMismatchException`.
   Dimension values are therefore IRIs, with the literal value on a separate
   datatype property (`eiastat:refYear`). The same applies to `eurostat`.
2. Reused vocabularies bring their own instances. `?c a skos:Concept` yields
   336 instead of 184: the SDMX ontology itself declares 135 `sdmx-concept:`
   concepts, plus 17 crosswalk targets (`…/code/eia860-energysource/…`, typed
   through the SKOS range of the mapping relations). Counting queries
   therefore restrict to the own IRI space (here via `skos:inScheme`).
3. `DEMO_KEY` is a shared quota, not per IP: `OVER_RATE_LIMIT` can occur from
   several machines at once, over hours. The publication downloads
   (XLSX/bulk) are therefore used where possible; for the capability route
   they also deliver more measures (4 instead of 1).
4. The EIA writes `.` for "no value". `COPY` aborts on it
   (`InvalidTextRepresentation`), so numeric columns are loaded with
   `FORCE_NULL`; 5 cells are affected.
5. Facet names are case-sensitive: `stateId` and `primeMover` with capital
   letters, `fueltypeid`/`sectorid` lower case. A wrong name returns HTTP 400
   with a hint text that is easily misread as a rate limit.
6. The bulk file differs from the API. `ELEC.zip` (issues of 2026-07-24 and
   2026-10-23) leaves out plant-years that the facility-fuel route of API v2
   publishes: for the eia860 plant set 1,785 plant-years (e.g. Barry 2018,
   2020, 2023, 2025), with identical values wherever both carry one (rounding
   to 2 vs 3 decimals aside). Plant series are therefore taken from the API
   (registered key, 39 pages); note 3 applies to the shared `DEMO_KEY` only.

## Notes on ontology terms

The ontology carries neutral definitions only. The following notes on modelling rationale and data-quality caveats are kept here, outside the ontology, so that a system under evaluation does not see them. Subject IRIs are given in full; the ontology file is `endpoints/eia_stats/eia_stats_all.ttl`.

- `https://www.eia.gov/ontology/eia-stats#producerType`: Producer type of the capability route (8 categories): electric utility (EU), independent power producers (IPP), combined heat and power by sector (CHP_ELEC/CHP_COM/CHP_IND), commercial and industrial self-generation (COM/IND), and total industry (TOT). TOT is an aggregate over the others; summing all of them double-counts.
- `https://www.eia.gov/ontology/eia-stats#energySource`: Energy source of the capability route (14 groups: COL, PET, NG, OOG, NUC, HYC, WND, SOL, GEO, WOO, OBM, HPS, OT, ALL). Coarser than the 37 energy source codes of the eia860 register (there SUN, WAT, BIT, SUB, LIG etc. are individual), so a question about a specific fuel has different resolution on each side. The correspondence is given as skos:closeMatch/exactMatch/broadMatch in the crosswalk. ALL is an aggregate over all the others.
- `https://www.eia.gov/ontology/eia-stats#sector`: Economic sector of the EIA-923 route (15 codes). 1..8 are individual sectors, 90/94..99 are aggregates (99 = All Sectors, 98 = Electric Power, ...). 'Industry' could mean 6, 7, or 97.
- `https://www.eia.gov/ontology/eia-stats#fuelType`: Fuel of the EIA-923 route (45 codes), the finest fuel breakdown in the dataset. Includes DPV (estimated small-scale photovoltaic), a code that has no counterpart in the eia860 plant register.
- `https://www.eia.gov/ontology/eia-stats#primeMover`: Prime mover of the facility-fuel route (steam turbine ST, gas turbine GT, PV installation PV, ...). The same code list as the eia860 register's `prime_mover` column.
- `https://www.eia.gov/ontology/eia-stats#plant`: The plant the observation refers to. The value is the plant IRI of the eia860 register (https://www.eia.gov/data/plant/{plant_code}), which ties the aggregate observation to the register plant without string matching.
- `https://www.eia.gov/ontology/eia-stats#stateScheme`: Two-letter state codes plus census regions and 'US'. The same codes as in the `state` column of eia860.
- `https://www.eia.gov/ontology/eia-stats#measureScheme`: The measures of the routes as codes (GEN, CONS_TOT, COST, capability, ...). They are values of the measure dimension via qb:measureType, because the EIA-923 route delivers 14 measures, each with its own unit.
- `https://www.eia.gov/ontology/eia-stats#refYear`: Reporting year of the observation as a literal. Complements sdmx-dimension:refPeriod (which requires an IRI) with the directly comparable value.
- `https://www.eia.gov/ontology/eia-stats#isAggregate`: True if the code is a sum over other codes of the same scheme (US, TOT, ALL, 99, ...). Summing such codes together with their components counts values several times.
- `https://www.eia.gov/ontology/eia-stats#eia860Code`: The energy source code that the eia860 register uses for the same fact.
- `https://www.eia.gov/ontology/eia-stats#dsdFacilityFuel`: The only route with a facility dimension. Its value range is eia:Plant, the same IRIs as in the register.
