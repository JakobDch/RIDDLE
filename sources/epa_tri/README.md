# EPA TRI — US Toxics Release Inventory

Annual pollutant releases and transfers of US industrial facilities (Form R /
Form A), reporting years 2021–2023, US as a whole.

EPA publishes TRI Basic Data Files for 1987–2024.
The window ends with reporting year 2023 to match EIA-860 survey year 2023,
which the TRI↔EIA plant crosswalk in this data space targets. Loaded are the
TRI Basic data files (≈100 fields per form); Basic Plus
(receiving-facility identity of off-site transfers, revision/trade-secret
flags, source-reduction text, Form R sections 8.11/9.1) is not loaded.

This dataset is the modelling counterpart to
[`eea_industrial`](../eea_industrial/) (E-PRTR/IED). The same subject matter — an industrial facility releases a
pollutant into an environmental medium or transfers it off-site — is available
in two jurisdictions modelled in fundamentally different ways. This divergence
is the purpose of both datasets; it is deliberately not harmonised.

## Contents

| Artefact | Content |
|---|---|
| `data/` | `fetch_epa_tri.py` (downloads `tri_basic_2021_2023.zip`, `camd_eia_crosswalk.csv`, `camd_frs_ids.csv`), `CAMD_EIA_LICENSE.txt` |
| `endpoints/epa_tri/epa_tri.ttl` | English TBox, 12 classes (11 mapped directly, `ChemicalRelease` via its four subclasses) / 95 properties (7 object, 88 datatype); no official TRI OWL exists |
| `endpoints/epa_tri/epa_tri.r2rml.ttl` | R2RML mapping (15 TriplesMaps) |
| `mapping/` | `schema.sql` (5 tables), `load_epa_tri.py`, `verify_sparql.py` |
| Endpoint | Ontop 5.4.0 |

`verify_sparql.py` runs 46 SPARQL checks against the SQL truth. The two
release-sum checks 6 and 6.1 run in addition only with `VERIFY_FULL=1`; they
exceed a 5-minute database statement timeout.

## Four contrasts to `eea_industrial`

All four are properties of the source, not modelling freedom:

1. Flat instead of hierarchical. TRI knows exactly one spatial unit
   (facility, `TRIFD`). E-PRTR has a four-level INSPIRE hierarchy
   Site → Facility → Installation → InstallationPart.
2. CAS instead of a code list. TRI identifies substances via a CAS number +
   EPA SRS ID (568 chemicals, 533 of them with a genuine CAS). E-PRTR uses
   a 91-entry code list without CAS. → `tri:casNormalized` is the
   only hard substance join in the benchmark (see below).
3. Pounds and grams instead of kg. `unit of measure` is per form
   either `Pounds` or `Grams` (grams for dioxin-like substances). The
   quantities are not converted; each quantity instead carries a
   QUDT unit IRI (`unit:LB` / `unit:GM`).
4. Medium as a column instead of as a value. The source is a
   122-column annual file: every release medium and every
   transfer M code is a column of its own. The unpivoting happens
   in the R2RML, not in the SQL schema.

In addition there is a structural difference that affects counting questions:
in TRI releases hang off the form (facility × chemical × year), not
directly off the facility. The path from the facility to the quantity always
leads via `tri:submittedBy` / `tri:reportedOn`.

## Modelling summary

Details and justifications are in `MODELING.md`.

### Wide format via `CROSS JOIN LATERAL`, not via `UNION`

The 122 columns are resolved into entities in the R2RML — 11 release,
35 transfer and 11 waste management columns. All unpivots use
`CROSS JOIN LATERAL (VALUES …)`; `UNION` unpivots produce faulty plans in
Ontop.

Only leaf columns become individuals. The source carries total columns
(`5.4` = 5.4.1+5.4.2, `5.5.1` = A+B, `5.5.3` = A+B). These remain form
properties; otherwise every quantity would be counted twice.

Only amounts ≠ 0 are materialised. Form A submissions report `0.000`
everywhere by definition. Without this filter, 57 unpivoted columns × 236,928
forms would produce around 13.5 million individuals, of which only 1.02
million carry a value (306,035 releases + 245,154 transfers + 471,277 waste
quantities). The zero cases remain reachable via the form totals.

### Units explicit, not converted

`tri:unit` refers per quantity to `unit:LB` or `unit:GM`. QUDT is used instead
of a separate code list because `eia860` also uses QUDT unit IRIs, and shared
IRIs make the pounds-versus-kg contrast to `eea_industrial` machine-evaluable
instead of merely documented. The original string is additionally kept as
`tri:unitOfMeasure`.

### Sources of ambiguity

- `tri:totalReleases` is not the sum of all section 6 transfers —
  recycling/energy/treatment are excluded. "How much did facility X
  release?" has different correct answers depending on the reading.
- Section 5/6 and section 8 overlap by construction: the same quantity
  appears in both, under a different cut.
- `form type` R vs. A: "How many reports?" is underspecified between the two
  form types and form R alone.
- Facility counts depend on the year: 23,975 facilities in total, but only
  21,741 (2021) / 22,112 (2022) / 21,870 (2023) with a report in the
  respective year.

## Measured federation figures

Both figures are measured (`verify_sparql.py` outputs them).

### CAS → `uslci`

| Quantity | Value |
|---|---|
| TRI chemicals with a normalised CAS | 533 (of 568; 35 categories carry N codes instead of a CAS) |
| `uslci` flows with a CAS (excluding `n.a.`) | 2,820 (878 distinct) |
| of these with a hyphen | 2,456 (87.1 %) |
| Intersection after normalisation | 195 |

Format: TRI delivers CAS consistently with hyphens
(`7439-92-1`). `uslci` mixes: 87.1 % with a hyphen, plus exactly four
hyphen-less values (`7732203`/`7732190`/`7732205` = water variants, and one
`NaN`). None of the four is a TRI chemical, so the naive raw join arrives at
the same 195 by coincidence. `cas_normalized` (digits without hyphens and
leading zeros, applied on both sides) guarantees the equality instead of
leaving it to the data.

### CAMD-EIA crosswalk → `eia860`

| Quantity | Value |
|---|---|
| Crosswalk rows | 6,935 |
| distinct `EIA_PLANT_ID` | 1,550 |
| of these present in `eia860.eia860_plant` | 1,470 (94.8 %) |
| `FRS_ids.csv` rows (ORIS → FRS) | 1,671 |
| TRI facilities via FRS → ORIS → EIA | 424 (onto 438 EIA plants, 439 PowerPlantLinks) |

The chain is `tri_facility.frs_id` → `camd_frs_ids.frs_id` →
`camd_plant_id` → `camd_eia_crosswalk.eia_plant_id` =
`eia860_plant.plant_code`. 424 TRI facilities are thereby identifiable as
power stations, so emission reports and plant technology become linkable.

## Scope

269,077 rows in 5 tables. `tri_form` and `camd_eia_crosswalk` carry
generated varchar copies of their integer key columns for the IRI templates
(see `MODELING.md` §10).

| Table | Rows | Content |
|---|---:|---|
| `tri_form` | 236,928 | original file, 122 columns, one row per submission |
| `tri_facility` | 23,975 | derived master data per `TRIFD` (most recent reporting year; the primary NAICS code per form is also on `tri:ReportingForm` as `tri:formPrimaryNaics`) |
| `tri_chemical` | 568 | derived chemical register (CAS/SRS/flags) |
| `camd_eia_crosswalk` | 6,935 | EPA bridge ORIS ↔ EIA plant |
| `camd_frs_ids` | 1,671 | ORIS → FRS ID |

Per reporting year:

| Year | Forms | reporting facilities |
|---|---:|---:|
| 2021 | 78,241 | 21,741 |
| 2022 | 80,040 | 22,112 |
| 2023 | 78,647 | 21,870 |

From the wide format the VKG additionally produces 1,022,466 quantity
individuals (all SPARQL-verified):

| Class | Individuals |
|---|---:|
| `ChemicalRelease` (on-site, 11 media) | 306,035 |
| ↳ `AirRelease` | 248,880 |
| ↳ `WaterRelease` | 31,215 |
| ↳ `LandRelease` | 23,555 |
| ↳ `UndergroundInjection` | 2,385 |
| `OffsiteTransfer` (35 M codes) | 245,154 |
| `WasteManagementQuantity` (section 8) | 471,277 |
| `PowerPlantLink` | 1,552 |

## Notes

- There are no static download URLs. The TRI download page wires its button to
  `void(0);`; only the `efservice` route is addressable. In addition,
  `data.epa.gov/efservice` responds to HEAD with HTTP 500, but serves the
  same URL correctly via GET. Details in `ATTRIBUTION.md`.
- Aborted downloads are not detectable from the HTTP status: the partial file is valid CSV up to
  the point of abort. `fetch_epa_tri.py` therefore checks the last row for
  completeness (122 fields), not the HTTP status.
- EPA revises TRI retroactively (annual updates in October). The
  snapshot here was retrieved on 2026-08-07; every published figure must
  name this date.
- FRS is not included (732 MB ZIP, and the `FRS ID` stands as column 3 in
  every TRI row anyway). Justification in `ATTRIBUTION.md`.
- Aggregate queries are slow. A `SUM` over an unpivoted release class
  with a join to the form takes ~6–7 minutes (the 57 LATERAL branches over
  236,928 form rows are resolved at runtime). `verify_sparql.py` therefore
  sets a client timeout of 1,800 s. For frequent aggregate questions a
  materialised index on `tri_form` is advisable, not a change to the mapping.
- Licence: public domain (17 U.S.C. §105, EPA Data License, verified
  verbatim on 2026-08-07). Crosswalk additionally MIT © 2020 U.S. EPA.

## Reproduction

```bash
python data/fetch_epa_tri.py     # -> data/tri_basic_2021_2023.zip + crosswalk
python mapping/load_epa_tri.py   # -> PostgreSQL 'epa_tri'
python mapping/verify_sparql.py  # 46 SPARQL vs. SQL checks (+2 with VERIFY_FULL=1)
```

Ontop container (mapping, properties and ontology from `endpoints/epa_tri/`):

```bash
docker run -d --name epa_tri-ontop \
  -p 127.0.0.1:18133:8080 -v "$PWD/endpoints/epa_tri:/opt/ontop/input:ro" \
  -e ONTOP_MAPPING_FILE=/opt/ontop/input/epa_tri.r2rml.ttl \
  -e ONTOP_PROPERTIES_FILE=/opt/ontop/input/epa_tri.properties \
  -e ONTOP_ONTOLOGY_FILE=/opt/ontop/input/epa_tri.ttl \
  -e ONTOP_DEV_MODE=true ontop/ontop:5.4.0
```
