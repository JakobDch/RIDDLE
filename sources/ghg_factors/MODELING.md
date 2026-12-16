# GHG emission factors (DEFRA + EPA) — Modelling

## ECFO reuse

The Emission Conversion Factor Ontology (ECFO, <https://w3id.org/ecfo>, v1.0.0,
CC BY 4.0, listed in LOV) was designed for this kind of data; its own examples
are DEFRA factors. Reused unchanged:

| ECFO term | Used for |
|---|---|
| `EmissionConversionFactor` | the factor itself |
| `hasEmissionSource` / `hasEmissionTarget` | fuel consumed / resulting compound |
| `hasScope` | GHG Protocol scope 1/2/3 |
| `hasSourceUnit` / `hasTargetUnit` | activity unit / result unit |
| `Scope`, `ChemicalCompound`, `Tag` | supporting classes |
| `rdf:value` | the numeric value |
| `qudt:Unit`, `qudt:abbreviation` | units (ECFO imports QUDT) |

This is the highest reuse ratio of any dataset in the benchmark. ECFO has a stated
licence and a stable w3id namespace.

The own extension (`ecfo-ext.ttl`, 2 classes / 16 properties) covers what a
multi-registry setting needs and ECFO does not model:

1. `Registry` as an object. ECFO has `dc:publisher`, but "where do DEFRA and EPA
   disagree" needs the publishing registry as a queryable entity with licence and
   reporting year.
2. Category hierarchy. DEFRA nests four levels deep (Fuels > Gaseous fuels > Butane);
   ECFO offers only a flat `ecfo:Tag`.
3. Global warming potentials, published by both registries and needed to convert
   gas-specific factors to CO₂e.

## Two heterogeneous registries

Two registries, same semantics, no identifier join:

- DEFRA: flat file (version 1.2, republished 2026-07-31), machine-readable by design:
  `ID | Scope | Level 1..4 | UOM | GHG/Unit | value`. 8,740 factors.
- EPA: several logical tables stacked in one sheet with `Table N | Title` headings,
  per-block header rows and sub-group rows. 1,247 rows after parsing (1,220 emission
  factors + 27 grid gross loss values) + 62 GWPs.

Both are mapped onto the same ECFO vocabulary with a `registry` discriminator, so
comparison is possible, but only via semantic alignment on fuel names and units.

Verified for butane:

| Registry | Value | Unit | Gas |
|---|---|---|---|
| EPA | 64.77 | kg CO2 per mmBtu | CO2 |
| EPA | 6.67 | kg CO2 per gallon | CO2 |
| DEFRA | 3033.38 | kg CO2e (per tonne) | CO2e |
| DEFRA | 1.7453 | kg CO2e (per litre) | CO2e |

The same fuel has four different reference units in two registries; a comparison
question has to reconcile them.

## Verification against Ontop 5.4.0

`mapping/verify_sparql.py` checks against SQL: 9,960 emission factors (8,740
DEFRA + 1,220 EPA), 4 scopes, 4 target compounds, 62 GWPs, 3,059 Scope-1 factors, 27 grid
gross loss values on 27 eGRID subregions (none typed, none with `rdf:value`), and an untyped `COUNT(*)` for every predicate produced by more than one
TriplesMap (`ecfo:hasScope`, `rdf:type ecfo:Scope`, `rdfs:label`, `qudt:abbreviation`).

### Modelling notes

1. The EPA sheet needs a positional parser. Treating any single-cell row
   as a block heading would turn footnotes into "categories" (e.g. *"The factors
   represented in the table above represent combustion emissions only…"*). The structure
   is `Table N | Title` for headings, two header rows (names, then units), and single-cell
   rows for sub-groups; the loader parses each table by position (see below).
2. GWP vintages differ across sources. EPA cites IPCC AR5
   (CH₄ = 28, N₂O = 265), while TRACI in `../traci` uses AR4 (CH₄ = 25, N₂O = 298).
   Comparing CO₂e figures across the two without checking the vintage gives wrong
   numbers.
3. ECFO ships predefined `Scope1/2/3` individuals. The data scopes "Scope 1/2/3" are
   mapped onto exactly these IRIs (`ecfo:Scope1` … `ecfo:Scope3`, the ontology itself is not
   changed); "Outside of Scopes" has no ECFO counterpart and keeps
   `…/data/scope/Outside%20of%20Scopes`. `ecfo:Scope` therefore has 4 instances, the same
   as the data.
4. DEFRA encodes the gas in the unit string, not in a separate column:
   `kg CO2e of CH4 per unit`. The loader parses it into `target_gas`; without that, all
   4 gas variants of a factor look identical.

## Limitations

- `hasEmissionSource` is a bare IRI built from the level-3 label
  (`.../data/source/Butane`). Where the two registries happen to use the same wording,
  this creates an accidental join; differing wording ("Natural Gas" vs "Natural gas")
  does not match. There is no fuel-name normalisation table.
- EPA rows have no scope in the source (only DEFRA labels scopes explicitly). EPA
  scopes are not derived from the table titles ("Scope 3 Category 5: …"), so
  `ecfo:hasScope` is absent on EPA factors.

## EPA tables: field use

`load_ghg.py` parses each EPA table positionally:

- `level_2` = fuel group (Table 1), vehicle type (Tables 3–5) or factor set (Table 6,
  total output vs. non-baseload); `level_3` = row label (fuel, material, vehicle,
  subregion, model year in Table 3); `level_4` = column heading; `column_text` = model
  year range (Table 4) or subregion name (Table 6); `activity_unit` = unit column
  (Tables 2, 8, 10). The table unit of Table 9 and the treatment method are kept
  separate.
- The GWP Tables 11/12 (62 gases and refrigerant blends) are loaded into `ghg_gwp`, not
  as emission conversion factors.
- Not loaded:
  - Table 12 `Blend Composition`: text recipe of each refrigerant blend
    (component shares); the blend's GWP is loaded, the recipe is not a factor.
  - Table 11 `Chemical Formula`: used only as the gas key for CO2/CH4/N2O/SF6/NF3;
    the formula itself adds nothing beyond the gas name.
  - The notes and sources below every table: commentary on use and provenance,
    not data.

## Data caveats

- DEFRA lists a CO2e total and the CO2/CH4/N2O components of the same activity as
  separate rows (`ghg_unit` "kg CO2e" vs "kg CO2e of CO2 per unit"); summing all rows of
  an activity counts it twice.
- 1,705 DEFRA rows (v1.2) have no value in the source.
- EPA heat-content rows (`Heat Content (HHV)`, mmBtu per unit) are conversion factors
  without an emission target; EPA `target_gas` is empty for them.

## DEFRA flat file v1.2 and the full set

- Version 1.2. The publisher republished the 2026 flat file on 2026-07-31 (front
  page: version 1.2, "Updated 2026-07-10"): 125 factors that v1.1 (2026-06-11) reported
  as 0 are blank. These 125 are the only differences between the two files (same 8,740
  IDs, all other fields equal): 56 WTT cars by market segment (CNG, hybrid, LPG; Mini
  also PHEV), 4 WTT cars by size (Small car CNG/LPG), 27 WTT vans (CNG, LPG, Unknown), 16
  WTT HGVs 0 % laden per tonne.km, 4 WTT liquid fuels (lubricants, naphtha, refinery
  miscellaneous, waste oils), 2 WTT biomethane, 16 hotel stays (Argentina … Taiwan).
  DEFRA value 0: 178 rows in v1.2 (303 in v1.1); DEFRA without value: 1,705 (1,580 in
  v1.1). The database is loaded from v1.2; checksums in ATTRIBUTION.md.
- Flat file vs full set. Every numeric cell of the full set's factor sheets (same
  release, xlsx of 2026-06-10) is in the flat file under the same Level 1, and every flat
  value is in the full set; the only extra numbers are header cells (the year 2026) and 16
  zeros for WTT HGVs 0 % laden per tonne.km that the flat file v1.2 leaves blank. Not in the
  flat file: the sheets "Fuel properties" (39 fuels × net/gross calorific value, density,
  litres per tonne, kWh per kg and per litre; 305 values) and "Conversions" (unit
  conversion tables, 110 values) are properties and conversions, not emission factors,
  and are not loaded.

## EPA grid gross loss

Table 6 `Grid Gross Loss (%)` is loaded as one more row per eGRID subregion in
`ghg_factor` (27 values; Puerto Rico has none): `level_1` "Electricity", `level_2` empty
(the column belongs to neither the total-output nor the non-baseload group), `level_3`
subregion acronym, `level_4` "Grid Gross Loss (%)", `column_text` subregion name, no unit
and no target gas (the source has no unit row for it). The value is the published
fraction (0.042 = 4.2 %). EPA's note: the loss rates serve Scope 3 Category 3 (T&D
losses) and are not applied to an end user's Scope 2.

These rows are not emission factors in the graph: `<#FactorMap>` and
`<#EmissionSourceLinkMap>` leave them out (no `ecfo:EmissionConversionFactor`, no
`rdf:value`, no category levels; those properties have the domain
`ecfo:EmissionConversionFactor`, so any of them would type the row through the
ontology), and `<#GridGrossLossMap>` puts the value only as
`ecfox:hasGridGrossLossFraction` on the subregion resource `…/data/source/{level_3}`
(the resource the subregion's Table 6 factors point to with `ecfo:hasEmissionSource`;
untyped, label = acronym, e.g. `…/data/source/AKGD` 0.041). The property has no
`rdfs:domain`.

## Reproduction

```bash
python load_ghg.py
python verify_sparql.py
```
