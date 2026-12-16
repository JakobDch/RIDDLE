# EPA TRI — Modelling decisions

Companion document to `README.md`. It records the modelling decisions, each
with its justification and, where relevant, the figure that supports it.

## 1. Why a TBox of its own

For TRI there is no official OWL/RDF vocabulary. The only reusable
candidates would be EPA SRS (substance identification) and the FRS data model,
but neither exists as an ontology. The TBox (`endpoints/epa_tri/epa_tri.ttl`)
is therefore purpose-built: 12 classes (11 mapped directly, `ChemicalRelease`
only through its four subclasses), 95 properties (7 object, 88 datatype),
consistently in English.

It is deliberately not aligned with `eea_industrial`. A common superclass
"release" would be technically easy, but would blur exactly the difference for
which both datasets are in the benchmark. The alignment is the task of the
questions, not of the modelling.

## 2. The central structural decision: the form as an entity

TRI attaches quantities not to the facility but to the submission
(facility × chemical × year, key `DOC_CTRL_NUM`). This is carried over into
the model: `tri:ReportingForm` is a class of its own, and the path from the
facility to the quantity runs via `tri:submittedBy` / `tri:reportedOn`.

The alternative would be to connect the facility directly with releases (as
E-PRTR does). Against this: the unit (`Pounds` / `Grams`), the form type (R/A)
and the production ratio are properties of the submission, not of the
facility. Shortening the path would leave them without a subject.

Consequence: "How many facilities are there?" (23,975) and "How many
facilities reported in 2023?" (21,870) are different questions with different
answers.

## 3. Unpivoting: which columns become entities, and which do not

The source is a 122-column wide format. What is resolved:

| Section | Columns → entities | Class |
|---|---|---|
| 5 (on-site) | 11 leaf columns | `ChemicalRelease` + 4 subclasses |
| 6 (off-site) | 35 columns (POTW + M codes) | `OffsiteTransfer` |
| 8 (waste) | 11 columns | `WasteManagementQuantity` |

Two filters apply:

1. Leaf columns only. The source carries total columns: `5.4` =
   5.4.1 + 5.4.2, `5.5.1` = 5.5.1A + 5.5.1B, `5.5.3` = 5.5.3A + 5.5.3B.
   If these were unpivoted as well, every affected quantity would be in the
   graph twice. They remain form properties (`tri:undergroundInjectionTotal`,
   `tri:landfillsTotal`, `tri:surfaceImpoundmentTotal`).
2. Amounts ≠ 0 only. Form A submissions report `0.000` everywhere by
   definition. Without a filter, 57 unpivoted columns × 236,928 forms would
   produce around 13.5 million individuals, of which only 1,022,466 carry a
   value (306,035 releases + 245,154 transfers + 471,277 waste quantities).
   The zero cases remain reachable via the form totals.

The unpivots use `CROSS JOIN LATERAL (VALUES …)`, not `UNION`, because `UNION`
unpivots produce faulty plans in Ontop.

### Ontop limitation: computed alias next to a lateral join

Ontop 5.4.0 aborts with
`InvalidMappingSourceQueriesException: The placeholder(s) ucode … do(es) not
occur in source query` when a value computed via `CASE … AS alias` is used in
a query that also contains a `CROSS JOIN LATERAL`; the SQL parser then fails
to resolve the alias. The mapping therefore computes the `CASE` expression in
an inner subquery, so that Ontop only sees a simple projected column:

```sql
FROM (SELECT *, CASE WHEN unit_of_measure = 'Grams' THEN 'GM' ELSE 'LB' END AS ucode
      FROM tri_form) t
CROSS JOIN LATERAL (VALUES …) AS v(code, sect, amt)
```

This applies to all 6 unpivot maps and to `<#FormMap>`.

`tri:secondaryNaics` (NAICS 2–6) is mapped through one unpivot TriplesMap:
five predicate-object maps with the same predicate make Ontop return a wrong
`COUNT` (1,829 instead of 2,370).

## 4. Units: QUDT IRIs, no conversion

`unit of measure` is per form either `Pounds` or `Grams` (grams for
dioxin-like substances: 2,395 of 236,928 forms).

- No conversion to kg. The unit contrast to `eea_industrial` (kg/year) is
  intentional.
- QUDT IRIs instead of a separate code list (`unit:LB`, `unit:GM`), on
  every quantity via `tri:unit`. `eia860` also uses QUDT unit IRIs; shared
  IRIs make the contrast machine-evaluable instead of merely documented.
- The original string is additionally kept as `tri:unitOfMeasure`.

## 5. CAS as a property of its own — the hard substance join

`tri:casNumber` holds the source format (`7439-92-1`); `tri:casNormalized`
holds digits without hyphens and leading zeros. The latter is the join key to
`uslci.lci_flow.cas`.

Measured CAS formats:

| | |
|---|---|
| TRI: CAS format | consistently with a hyphen |
| TRI: chemicals with a genuine CAS | 533 of 568 |
| TRI: without CAS | 35 categories, carry N codes (`N420`) in the CAS column |
| `uslci`: flows with CAS (excluding `n.a.`) | 2,820 (878 distinct) |
| `uslci`: with a hyphen | 2,456 = 87.1 % |
| `uslci`: without a hyphen | 4 distinct values |
| Intersection after normalisation | 195 |

The four hyphen-less `uslci` values are `7732203`/`7732190`/`7732205` (water
variants) and one `NaN`; none of them is a TRI chemical. The naive raw
join therefore reaches the same 195 hits *by coincidence*. The normalisation
guarantees the equality instead of making it depend on the data.

That the 35 categories have no CAS is itself a federation finding: precisely
the quantitatively large items ("Lead compounds", second in the top chemicals
by form count) are not linkable via CAS.

## 6. Crosswalk to `eia860`

The chain has four links:

```
tri_facility.frs_id → camd_frs_ids.frs_id → camd_plant_id
                    → camd_eia_crosswalk.eia_plant_id = eia860_plant.plant_code
```

Measured (2021–2023):

| | |
|---|---|
| Crosswalk rows (generator/boiler level) | 6,935 |
| distinct `EIA_PLANT_ID` | 1,550 |
| of which in `eia860.eia860_plant` | 1,470 = 94.8 % |
| `FRS_ids.csv` (ORIS → FRS) | 1,671 |
| TRI facilities via FRS → ORIS → EIA | 424 (onto 438 EIA plants) |

`tri:PowerPlantLink` aggregates the crosswalk to plant level
(`DISTINCT camd_plant_id, eia_plant_id` → 1,552 links), because TRI does not
know generators and a link at generator level would suggest a precision that
the TRI side does not have.

The unit level is kept separately: `tri:UnitMatch` (one per crosswalk row)
carries CAMD unit, generator, capacity, fuel, status, status date, retirement
year, EIA generator, boiler, capacity, unit type, fuel, retirement year,
plant-id change flag (boolean) and the generator/boiler match method, and is
linked to the plant-level `tri:PowerPlantLink` via `tri:inPowerPlantLink`.

The 94.8 % match the expectation: the crosswalk dates from 2020/21 and
contains plants that are decommissioned and absent from `eia860` (survey year
2023).

## 7. Derived tables next to the raw table

`tri_facility` (23,975) and `tri_chemical` (568) do not exist in the
source; there the master data stand redundantly in every form row. They are
derived at load time (`DISTINCT ON`, the most recent reporting year wins).
`tri_form` remains the unchanged raw table with all 122 columns.

Without this derivation every facility question would run via a `DISTINCT`
over 236,928 form rows, and "which address does facility X have?" would be
ambiguous where addresses changed between years, an ambiguity that stems from
the redundancy and not from the subject matter.

`tri:Facility` carries, besides the core master data, `tri:biaCode`,
`tri:standardForeignParentCompanyName` and `tri:secondaryNaics`, all from the
same most-recent form row. Because 928 facilities changed their primary NAICS
code between 2021 and 2023, the primary NAICS code is also mapped per form as
`tri:formPrimaryNaics` on `tri:ReportingForm`. Facility name and parent
company are constant for every facility. 15 chemicals have differing name or
flag attributes (CAS, SRS id, Clean Air Act, classification, metal, metal
category, carcinogen, PBT, PFAS) between years; these are mapped from the most
recent year only (`tri_chemical`), not per form.

Unmapped columns are `horizontal_datum` and `sic_2`..`sic_6` (empty in
2021–2023), `s8_1_releases` (0 in every row), the crosswalk `MOD_*` columns
(normalised id copies used for matching) and the CAMD/EIA state, name and
coordinates per unit (plant attributes).

## 8. Sources of ambiguity in the data

| Source | Why ambiguous |
|---|---|
| `tri:totalReleases` | not the sum of all section 6 transfers; recycling/energy/treatment are excluded |
| Section 5/6 vs. section 8 | overlap by construction — the same quantity, a different cut |
| `form type` R vs. A | "How many reports?" — both types or only form R? |
| Facility count | 23,975 in total vs. 21,741/22,112/21,870 per reporting year |
| Total columns vs. leaves | "How much went into landfills?" — `5.5.1` or `5.5.1A + 5.5.1B`? |

Data caveats:
- Parent company "NA" is a literal placeholder (parent name 6,534 facilities,
  standardized parent 4,043, foreign parent 18,847), not a company.
- 26,536 forms are Form A certifications without quantities.
- Totals sit next to their parts on the form (`tri:totalReleases`,
  `tri:onSiteReleaseTotal`, subtotals 5.4/5.5.1/5.5.3) and as unpivoted
  quantities; summing both double-counts.
- Facility master data come from the most recent reporting year.

## 9. Verification

`mapping/verify_sparql.py` runs 46 checks, each SPARQL against the same
question in SQL; the release sums 6 and 6.1 run in addition only with
`VERIFY_FULL=1`
because they exceed a 5-minute database statement timeout. Covered: entity
counts, facility count per year, unpivoting per medium and per category, sums
(air 2023, water in total), unit split pounds/grams, top 5 chemicals, CAS
format spot check, crosswalk joins, DUNS/federal facility, BIA, secondary
NAICS, unit-level crosswalk, the per-form primary NAICS (21, 21.1), an untyped
`COUNT(*)` for every predicate mapped in more than one TriplesMap (22.x:
`tri:unit`, `reportedOn`, `sectionCode`, `amount`, `mediumCode`, `frsId`,
`state`) and four open-predicate queries, each followed by a plain query
(23.x).

For sums, note that `SUM(?v)` without a subject reference in the
same projection block sums the distinct values in Ontop. All sum checks
therefore carry `COUNT(DISTINCT ?s)` in the same `SELECT`.

## 10. Varchar key columns for IRI templates

Ontop answers a query with an open predicate (`?s ?p ?o`, `VALUES ?p {…}`)
with one SQL `UNION ALL` over all TriplesMaps. Columns that feed IRI templates
of different TriplesMaps share UNION columns, and branches without the column
contribute an untyped `NULL`. Where an integer column meets a text column, or
an untyped `NULL` that PostgreSQL has already resolved to `text` in an earlier
branch, PostgreSQL aborts with `UNION types text and integer cannot be
matched` (e.g. `https://www.eia.gov/data/plant/{eia_plant_id}` against
`http://qudt.org/vocab/unit/{ucode}`, or the integer `year` of the
waste/release/form templates). A failed statement also leaves the pooled
connection in an aborted transaction, so the next query fails with `current
transaction is aborted`.

A `::text` cast in the R2RML does not help (Ontop optimises it away; cf.
`uk_charity` MODELING §8). The schema therefore has stored generated varchar
columns for every integer column that enters an IRI template —
`tri_form.year_key`, `camd_eia_crosswalk.sequence_key`, `camd_plant_key`,
`eia_plant_key` (`schema.sql`) — and every IRI template uses these. The
integer columns remain the source of the integer literals
(`tri:reportingYear`, `tri:camdPlantId`, `tri:eiaPlantId`,
`tri:sequenceNumber`, …). Unique indexes on
`(year_key, doc_ctrl_num, tri_chemical_compound_id)` and on `sequence_key` let
Ontop treat the varchar keys as keys.

Views are not used for this: a view hides the primary key from Ontop (no
self-join elimination on the form) and the column statistics from PostgreSQL,
which makes form-level queries considerably slower.

Integer → varchar yields the same digits (no leading zeros, no decimals; 0
differing values in SQL), so the IRIs are the same as with integer columns.
The `eia860` joins on `https://www.eia.gov/data/plant/{id}` rely on this.

## 11. Modelling notes kept out of the ontology

The following notes document modelling rationale and data caveats. They are
not part of the ontology's `rdfs:comment`s, so that a system under evaluation
does not see them. Subject IRIs are given in full.

- `https://www.epa.gov/tri/ontology#WasteManagementQuantity` (`epa_tri.ttl`): A section 8 production-related waste quantity: how much of the chemical was released, recovered for energy, recycled or treated, on-site or off-site (8.1A-8.7), plus one-time releases (8.8). Section 8 overlaps section 5/6 by design in TRI - asking 'how much waste did facility X manage?' is genuinely ambiguous between the two sections. Only non-zero amounts are materialised.
- `https://www.epa.gov/tri/ontology#formType` (`epa_tri.ttl`): R = full Form R report; A = Form A certification (quantities below thresholds - all amounts zero by definition). 'How many reports did facility X file?' is genuinely ambiguous between counting both types or Form R only.
- `https://www.epa.gov/tri/ontology#totalReleases` (`epa_tri.ttl`): EPA's headline number per form: on-site releases plus off-site transfers for disposal/release. Not the sum of every section 6 transfer - recycling/energy/treatment transfers are excluded. A source of vagueness for 'how much did facility X release?'.
