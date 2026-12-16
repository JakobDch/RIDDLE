# `eia860` — modelling

The modelling counterpart to [`mastr`](../mastr/). The two facility registers describe the same kind of object with different
structures, as `npd`, `nsta` and `bsee` do for petroleum licences.

## Data

| Table | Rows | |
|---|---|---|
| `eia860_generator` | 33,438 | 26,010 operable / 2,178 proposed / 5,250 retired |
| `eia860_plant` | 15,068 | intermediate level that mastr does not have |
| `eia860_solar` | 6,776 | 6,321 operable / 455 retired |
| `eia860_utility` | 6,193 | top level, without a counterpart in mastr |
| `eia860_owner` | 5,380 | ownership interests with a percentage |
| `eia860_boiler_generator` | 7,179 | boiler ↔ generator (Schedule 6A) |
| `eia860_emission_control_equipment` | 5,504 | emission control equipment (6A) |
| `eia860_enviro_equip` | 4,490 | boilers: emission standards + design parameters (6B, 6C) |
| `eia860_multifuel` | 3,800 | fuel switching: 3,050 operable / 24 proposed / 726 retired |
| `eia860_boiler_stack_flue` | 2,906 | boiler ↔ stack/flue (6A) |
| `eia860_boiler_cooling` | 2,904 | boiler ↔ cooling system (6A) |
| `eia860_stack_flue` | 2,397 | stacks and flues (6G; 2,399 rows, 2 duplicate keys) |
| `eia860_boiler_pm` | 2,258 | boiler ↔ particulate control (6A) |
| `eia860_fgp` | 2,160 | flue gas particulate collectors (6E) |
| `eia860_cooling` | 1,810 | cooling systems (6D) |
| `eia860_boiler_nox` | 1,738 | boiler ↔ NOx control (6A) |
| `eia860_wind` | 1,684 | 1,540 operable / 144 retired |
| `eia860_boiler_mercury` | 1,370 | boiler ↔ mercury control (6A) |
| `eia860_storage` | 1,155 | 596 operable / 490 proposed / 69 retired |
| `eia860_boiler_so2` | 915 | boiler ↔ SO2 control (6A) |
| `eia860_fgd` | 827 | flue gas desulfurization units (6F) |
| `eia860_energy_source` | 38 | code list (readable energy source names) |
| Total | 109,990 | 109,952 source rows + 38 codes |

## Ontology: the same OEO anchors as `mastr`

`mastr` aligns its technology classes via `rdfs:subClassOf` to the Open
Energy Ontology (`OEO_00000044` wind energy converting unit, `OEO_00000034` solar
power unit). The same anchors are used here, so "all wind units" is answerable
across both registers without further alignment. Checked:
`?g a OEO_00000044` returns the 1,806 wind generators of all three lifecycles
(1,540 operable).

`mastr:Unit` is not reused. The German "Einheit" and the US "generator" are
not the same: MaStR is flat, EIA-860 has three levels, and a plant can carry
dozens of generators. Equating them would distort counting questions.

## The four core contrasts with `mastr`

### 1. Ownership interests — one of four forms in the benchmark

`eia860_owner` carries ownership interests per generator with a percentage.
MaStR has exactly one operator per facility and cannot express ownership
relations.

The same fact exists in four forms in the benchmark:
`npd` historicised · `nsta` wide repeating group · `bsee` normalised with a
period · `eia860` normalised per generator.

Only 3,769 of 26,010 operable generators have an owner entry; 22,745 do not.
With `Ownership = 'S'` (single) it is usually absent, so "who owns generator
X?" is for the majority not answerable via this table.

### 2. Three levels instead of one

Utility (6,193) → plant (15,068) → generator (33,438). MaStR attaches every
unit directly to the operator. "How many power plants does operator X have?" means
something different in the two sources.

### 3. Three capacity figures for the same facility

Nameplate, summer and winter capacity — 33,218 generators carry all
three, and in 12,250 the summer capacity is below the nameplate rating
(temperature derating). MaStR keeps gross and net capacity; neither of them
corresponds directly to any of the three.

### 4. Life cycle as a sheet structure

The source distributes generators over three Excel sheets (Operable /
Proposed / Retired), not over a status column. "How many generators are
there?" is thereby underspecified: 26,010, 28,188 or 33,438.

## Source and Ontop notes

- The obvious download path returns HTTP 200 with HTML, only
  `/archive/xls/` gives the ZIP. See `ATTRIBUTION.md`.
- The header is in row 2; row 1 is a title row.
- Ontop aggregation: a bare `SUM(?v)` without a reference to the subject in
  the same SELECT sums the distinct values (409,429 instead of 1,280,543 MW).
  With `COUNT(DISTINCT ?g)` in the same projection block the sum is correct. This
  is a property of Ontop, not of the mapping, and it matters for every gold
  answer that aggregates.
- RDF is a set: 33 generators name the same energy source in
  two slots (`NG` in 1 and 2), from which only one triple arises. SQL counts
  39,575, SPARQL 39,541. This is correct behaviour; the check therefore also
  counts `DISTINCT`.
- Energy source 1..6 is a repeating group like nsta's `CURRLIC1..20` and
  is resolved via `UNION`.
- Hub height is in feet, in MaStR in metres (as with nsta/npd).

## Loaded sheets and columns

Survey year 2023, final release (workbooks 2024-09-20); the publisher's
current release is 2025 final (2026-09-10). Every data sheet of the release is
loaded: 10 workbooks, 30 sheets (Utility 1, Plant 1, Generator 3, Wind 2,
Solar 2, Storage 3, Multifuel 3, Owner 1, EnviroAssoc 8, EnviroEquip 6). Only
NOTE/footnote rows are skipped.

- Lifecycle sheets. The generator, wind, solar, storage and multifuel
  workbooks have one sheet per lifecycle; every sheet is loaded and the tables
  carry a `lifecycle` column. The "Retired and Canceled" sheet names its dates
  `Retirement Month/Year`, the "Proposed" sheet `Current Month/Year` (currently
  planned start of operation) and `Effective Month/Year` (status valid since);
  they map to `eia:retirementMonth/Year`, `eia:plannedOperatingMonth/Year` and
  `eia:statusEffectiveMonth/Year`.
- Schedule 6. `3_5_Multifuel` (3 lifecycle sheets → `eia860_multifuel`,
  on the generator IRI); `6_1_EnviroAssoc`: Boiler Generator, Boiler Cooling,
  Boiler Particulate Matter, Boiler SO2, Boiler NOx, Boiler Mercury, Boiler
  Stack Flue (one table each), Emissions Control Equipment;
  `6_2_EnviroEquip`: Boiler Info & Design Parameters (same 4,490 keys as
  "Emission Standards & Strategies", shared columns identical → joined onto
  `eia860_enviro_equip`), Cooling, FGP, FGD, Stack Flue.
- Mapped attributes (all loaded columns with a meaning): utility address
  and role flags; plant address, balancing authority name, water source, NAICS
  purpose, regulatory status, FERC statuses and docket numbers, ash
  impoundment, transmission owner and its state, grid voltages, gas supply,
  pipeline notes, pipelines 1–3 (`eia:naturalGasPipelineName`, a repeating
  group), `eia:steamPlantType` (constant per plant on all 6_x sheets, 1,571
  plants); generator unit code, ownership code, minimum load, power factor,
  months, CHP/cofire/gasification flags, uprate/derate history and plans,
  repowering, startup sources (`eia:startupSource`), combustion/steam
  technology flags, cold-start time, duct burners, RTO/ISO nodes, oil/gas
  switching, the source's "previously canceled" flag; fuel switching from
  the multifuel sheet (`eia:netSummerCapacityNaturalGasMW` …,
  `eia:cofireEnergySource`); turbine manufacturer/model, design wind speed,
  wind quality class; solar tracking and panel type, azimuth, tilt, DC
  capacity, bifacial, thin-film types, net metering; storage technologies 1–4
  (`eia:storageTechnology`, a repeating group), charge/discharge rates,
  enclosure, use cases (`eia:usedFor…`, "PR" = primary application),
  coupling, and `eia:directlySupportsGenerator` (384 links; 43 of 436
  referenced generators are not in the release); owner ID and address.
  Readable names via `eia:statusName`, `eia:primeMoverName`,
  `eia:ownershipName`, `eia:energySourceName`, `eia:entityTypeName` (layout
  file reference tables and the EIA-860 code lists).
- Boilers: boiler ID, New Source Review permit/date, operator, all
  regulation and strategy columns (strategies 1–3 as
  `eia:{so2,nox,mercury}{Existing,Proposed}Strategy`), HRSG flag,
  in-service/retirement dates (`eia:inServiceYear`,
  `eia:equipmentRetirementYear` — not `eia:retirementYear`, which is
  generator-only), firing types, firing rates, primary fuels
  (`eia:primaryFuel`, not `eia:energySource`), efficiencies, bottom type.

## Model details

- Ownership interests. The lifecycle of the generator an interest belongs
  to comes from the generator table (the key is unique across the three
  sheets). `eia:state` on an ownership interest is the plant state, as
  everywhere else; the owner's state is `eia:ownerState`. Owners are
  identified by `eia:ownerId` (1,925 IDs); one owner holds interests in many
  generators.
- Technology subclasses. Wind and solar generators are typed from the
  generator technology (the wind and solar workbooks have no "Proposed" sheet;
  for operable and retired generators sheet and technology coincide exactly),
  so proposed wind and solar generators are also `WindGenerator` /
  `SolarGenerator`. `StorageGenerator` follows the storage workbook (pumped
  hydro storage is not reported there).
- Boiler → generator: `eia:feedsGenerator` (7,178 links). The association
  names no lifecycle; the generator key is unique across the three generator
  sheets, so the lifecycle comes from the generator table (same rule as
  `eia:hasOwnershipInterest`). One pair is unresolved: plant 59012,
  boiler `HRSG`, generator `STEAM` names no generator of the release.
  4,481 of 4,490 boilers feed at least one generator. The `epa_tri` crosswalk
  (`tri:eiaBoilerId`/`tri:eiaGeneratorId`, literals, no IRIs) is consistent:
  2,412 of its 2,546 boiler–generator pairs are in the association; the other
  134 name boilers and generators absent from the 2023 release.
- Boiler → equipment: `eia:hasCoolingSystem`, `eia:hasParticulateControl`,
  `eia:hasSO2Control`, `eia:hasNOxControl`, `eia:hasMercuryControl`,
  `eia:hasStackFlue`. 15 association rows name boilers that are not in the
  boiler sheets (2 cooling, 1 PM, 1 SO2, 2 NOx, 9 stack); their boiler IRI
  carries only the link.
- Equipment classes (one class-bearing map each): `eia:CoolingSystem`
  1,810, `eia:ParticulateControl` 2,179, `eia:SO2Control` 834,
  `eia:NOxControl` 1,690, `eia:MercuryControl` 1,321, `eia:StackFlue` 2,397,
  `eia:EmissionControlEquipment` 5,504. A control is a control ID per plant;
  its IDs come from the design sheet (FGP/FGD), the boiler association and the
  equipment sheet, so the class map takes the union of the three. Equipment
  rows have no key (25 name no control ID): IRI `.../{plant_code}/{seq}`,
  `seq` = row number within the plant in source order; linked to its controls
  by `eia:partOf{Particulate,SO2,NOx,Mercury}Control`. 14 equipment rows
  (plants 127, 1606, 10796, 50231) name plants absent from the plant sheet
  and get no `eia:atPlant`.
- Equipment status is `eia:equipmentStatus` (cooling, stack, equipment);
  boilers use `eia:status`. Equipment predicates do not reuse generator-only
  predicates.

Mapping rules for correct Ontop aggregation: Wind, solar, storage and
multifuel maps on the generator IRI assert no class, and the wind, solar and
storage properties (`turbineManufacturer`, `singleAxisTracking`, …) carry no
`rdfs:domain`, so that no subclass is inferred from a supplementary table.
No predicate is mapped twice onto one subject template; repeating groups are
one UNION ALL map. Typed (`?g a eia:Generator`) = untyped for every property
on the generator IRI. Reference values: summer capacity 33,265 generators /
1,673,853.2 MW; turbines 1,627 / 78,287; storage MWh 1,062 / 163,293.8.

Columns not loaded (copies, 0 differences against the record they
repeat): utility/plant names everywhere; state, county, status, technology,
prime mover, sector, capacities, operating/retirement/current dates on the
wind, solar, storage and multifuel sheets; Energy Source 1/2, Multiple Fuels?,
Cofire Fuels? and Switch Between Oil and Natural Gas? on the multifuel sheet;
Boiler Status, Type of Boiler on "Boiler Info"; state on the 6_2 sheets. The
6_x tables keep `utility_id` (partition views) and `steam_plant_type`
(mapped once per plant). Dropped rows: 2 duplicate stack keys (4054/`2`
blank row; 10671/`1-2` two rows differing only in summer/winter exit
temperature, first kept). Cast losses: 51 placeholders ("NA", "N/A", "unk",
"none", …) in "Pond Landfill Requirements" → NULL; none elsewhere.

Properties of the data: `RETIRED` includes 755 cancelled and 116 indefinitely
postponed projects. `eia:percentOwned` is a fraction 0–1. Boiler, equipment,
cooling and stack status codes and FGD bypass flags occur in mixed case
(`re`, `op`, `y`/`n`). Firing rates are in tenths of tons, barrels or Mcf per
hour. Control IDs are only unique within a plant and within a pollutant (the
same ID can name a PM and an SO2 control).

## Checking

`mapping/verify_sparql.py` (against the Ontop endpoint of `eia860`): targeted checks
(OEO inheritance, anti-join, ownership links, boiler → generator, code names,
aggregation over 1,280,543 MW), typed = untyped for every property on the
generator IRI, and a generic pass derived from the mapping: every class and
every predicate SQL = SPARQL, multiply mapped predicates also as plain rows.

## Notes on ontology terms

The ontology carries neutral definitions only. The following notes on modelling rationale and data-quality caveats are kept here, outside the ontology, so that a system under evaluation does not see them. Subject IRIs are given in full; the ontology file is `endpoints/eia860/eia860_all.ttl`.

- `https://www.eia.gov/ontology/eia860#Utility`: Reporting-obligated company. Has no equivalent in `mastr`, which has only the plant operator (MarketActor), no superordinate utility level.
- `https://www.eia.gov/ontology/eia860#Plant`: Power plant site. Bundles several generators. `mastr` has no such intermediate level; every unit is attached directly to the operator. 15,068 plants carry 33,438 generators here.
- `https://www.eia.gov/ontology/eia860#Generator`: A single generator, the closest counterpart to the MaStR unit, but not congruent with it (see the ontology header). The key is composite: (Plant Code, Generator ID).
- `https://www.eia.gov/ontology/eia860#WindGenerator`: Same OEO anchor as mastr:WindUnit.
- `https://www.eia.gov/ontology/eia860#SolarGenerator`: Same OEO anchor as mastr:SolarUnit.
- `https://www.eia.gov/ontology/eia860#EnvironmentalEquipment`: Boiler and flue-gas cleaning. Has no equivalent in `mastr`. Linked to its generators (`eia:feedsGenerator`) and controls; it records how emissions are treated, not how much is emitted, so a connection to `traci`/`ghg_factors` runs through the fuels, not through emission quantities.
- `https://www.eia.gov/ontology/eia860#OwnershipInterest`: An owner's stake in one generator, with a percentage. `mastr` has exactly one operator per installation and cannot express ownership shares.

Four variants of the same fact in the benchmark:
  npd    = normalised + historicised (field_licensee_hst)
  nsta   = wide repeating group (CURRLIC1..20 in one row)
  bsee   = normalised with percentage and validity period
  eia860 = normalised with percentage, per generator instead of per field

Only generators with `Ownership = 'J'` (joint) have multiple entries; for 'S' (single) the entry is often missing. "Who owns generator X?" is therefore not answerable via this table for the majority of generators, only via the Utility.
- `https://www.eia.gov/ontology/eia860#operatedByUtility`: Occurs on Plant, Generator and Ownership, so it has no domain.
- `https://www.eia.gov/ontology/eia860#capacity`: A generic (superordinate) term, populated only through the subtypes.
- `https://www.eia.gov/ontology/eia860#summerCapacityMW`: Often lower than nameplate capacity (temperature derating).
- `https://www.eia.gov/ontology/eia860#nameplateEnergyCapacityMWh`: Only for storage units: energy, not power.
- `https://www.eia.gov/ontology/eia860#lifecycle`: OPERABLE / PROPOSED / RETIRED. In the source these are three separate Excel sheets, not one field. 'How many generators are there?' is therefore underspecified: 26,010 operable, 2,178 proposed, 5,250 retired - or 33,438 in total.
- `https://www.eia.gov/ontology/eia860#energySource`: The source carries 'Energy Source 1..6' as a repeating group in one row, the same pattern as nsta's CURRLIC1..20. The R2RML mapping resolves it via UNION.
- `https://www.eia.gov/ontology/eia860#balancingAuthorityCode`: Functionally related to mastr's balancing area (Bilanzierungsgebiet).
- `https://www.eia.gov/ontology/eia860#numberOfTurbines`: Only for wind; mastr does not carry this.
