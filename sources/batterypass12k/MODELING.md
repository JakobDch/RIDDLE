# `batterypass12k` — modelling

This dataset provides battery passport instances next to the Catena-X
passport model. `catena_x` ships the BatteryPass aspect model (SAMM) with a
single sample payload; this dataset supplies 10,800 passports with the content
that the GBA pilots actually published.

## Data holdings

| Table | Rows | |
|---|---|---|
| `bp_comment` | 79,178 | Comments and disclaimers per passport section |
| `bp_assurance` | 28,778 | Data collection / verification assured by |
| `bp_material_share` | 25,194 | Supplier shares of a traced material |
| `bp_traced_material` | 19,794 | Primary and secondary traced raw material |
| `bp_inconsistency` | 18,963 | Injected inconsistency types (non-conformant passports) |
| `bp_passport` | 10,800 | One row per passport JSON file |
| `bp_organisation` | 23 | Every company name occurring anywhere |
| `bp_pilot_partner` | 15 | Consortium partners per pilot |
| `bp_pilot` | 6 | The six GBA MVP pilots |
| `bp_country` | 4 | Country name → EU Vocabularies code |
| Total | 182,755 | PostgreSQL 61 MB |

Loaded from the zip directly (`mapping/load_batterypass12k.py`); the
conformance label, the inconsistency types and the number of changed fields
come from the metadata workbook shipped in the zip.

## Ontology: own vocabulary, aligned at three points

`gbp:` (`https://www.globalbattery.org/ontology/battery-passport#`), 8 classes,
15 object and 67 datatype properties.

1. `gbp:Battery ⊑ cx:Part`, with `gbp:SerialisedBattery ⊑ cx:SerialPart`
   (8,987 individual batteries) and `gbp:BatteryBatch ⊑ cx:Batch` (1,813
   batch passports of Pilot 09). In Catena-X a battery pass is attached to a
   serialised part twin, so the part classes are the anchor;
   `?b a cx:SerialPart` returns 8,987.
2. `gbp:Organisation ⊑ org:Organization`: 23 organisations, identified
   by brand name (no register key exists in the source; none of the Chinese
   producers is in `gleif_l1`).
3. Countries as EU Vocabularies IRIs
   (`http://publications.europa.eu/resource/authority/country/CHN` etc.) via
   the lookup table `bp_country`, the same IRIs `eu_vocabularies` serves and
   `dvf`/`uk_price_paid` use for NUTS. Free-text values that are not countries
   ('not applicable') produce no link.

### Passport and battery are two resources

| Resource | IRI | Carries |
|---|---|---|
| `gbp:BatteryPassport` | `…/passport/{serial}` | tracing period, traceability/interoperability/verification indicators, bill-of-materials shares, assurance parties, conformance label, disclaimers |
| `gbp:Battery` | `…/battery/{serial}` | chemistry, model, cell type, cells, mass, energy, capacity, voltage, temperature range, lifetime, producers, production countries |

The split follows the source: the GBA pages describe the *pilot's passport*
(what was traced, by whom, how well) separately from the *battery* it was
issued for. A question about "the weight of passport X" attaches a battery
property to the passport.

### Raw and typed values side by side

The JSON files are inconsistent in their value types (a number here, a string
such as `'2000 cycles'`, `'not disclosed'` or `''` there; partly by origin,
partly by injection). Every such field is mapped twice:

- the typed property (`gbp:physicalAmountKg`, `gbp:expectedLifetimeCycles`,
  `gbp:tracingPeriodStart`, …) is present only where the value parses;
- the raw property (`gbp:physicalAmountRaw`, `gbp:expectedLifetimeRaw`,
  `gbp:tracingPeriodStartRaw`, …) carries the source string verbatim.

An aggregate over the typed property silently drops the unparsable records;
the raw property shows what was dropped. Measured: 13,108 of 16,175
materialised materials carry a typed physical mass.

### What is not materialised

- Traced-material rows whose material is `'not applicable'` (3,619: pilots
  that traced only one material) and their 1,813 supplier-share rows. They
  exist in SQL (`bp_traced_material`), not in the graph; the graph has
  16,175 materials and 23,381 shares.
- Assurance rows whose "organisation" is `'not applicable'` / `'no
  applicable'` (3,619) produce no `gbp:dataVerificationAssuredBy` link.
- `gbp:evManufacturer` is absent for the 3,581 batteries whose EV OEM is
  `'not applicable'`; the printed value is kept as `gbp:evManufacturerName`.

## Measured contrasts relevant for questions

### 1. Five countries per battery

`gbp:producedIn` (pack), `gbp:cellProducedIn`, `gbp:vehicleProducedIn` on the
battery; `gbp:originCountry` on each traced material and on each supplier
share. In this release all packs and cells come from China (10,800), the
vehicle country is China for 7,219 and absent for 3,581, the primary material
originates from Australia (5,393) or Chile (1,788), supplier shares from
China (10,761), Australia (1,813) and Zimbabwe (1,813). "Where does battery X
come from?" is a scope question with five loci.

### 2. Traced versus physical mass

| Relation | Materials |
|---|---|
| physical = traced | 7,386 |
| physical > traced | 3,610 |
| physical < traced | 2,636 (2,112 among materialised materials) |

"How much lithium does battery X contain?" has the physical and the traced
reading; the source's own disclaimer says the physical weights "could have
been smoothed or rounded".

### 3. Lifetime without a unit

| Form | Batteries | Range |
|---|---|---|
| bare number (`'1200'`) | 8,987 | 10 … 3,300 |
| with unit (`'2000 cycles'`) | 1,813 | 10 … 2,300 |

The value `10` (917 bare, 188 with unit) is an injected "unrealistic" value.
`gbp:expectedLifetimeCycles` carries the digits for both forms; the unit of
the bare form is an assumption.

### 4. Conformance as data

5,400 passports are conformant, 5,400 carry 1–6 injected inconsistencies
(18,963 statements over six types, roughly 3,100 each). Signatures that a
query can see: 3,085 invalid chemistry codes (`'XXX_INVALID_CODE'`,
`'INVALID'`), 3,185 tracing periods ending before they start, 2,138
manufacturing months before the tracing start, 1,043 non-positive masses,
3,226 voltage arrays of the wrong length (no typed voltages), 523 supplier
share sums above 100 %. "How many LFP batteries did CATL produce?" changes by
1,930 depending on whether non-conformant passports count.

Note the asymmetry: the dataset authors' own consistency notion is narrower
than physics. Among the *conformant* passports, 1,342 have an energy density
that does not match energy ÷ mass within 5 %, and 395 have kWh ≠ Ah × V within
10 %. Those are not labelled.

### 5. Name variants (identity, data locus)

The pilot partner lists and the passport fields spell the same company
differently: `EVE` ↔ `EVE Power`, `FinDreams` ↔ `FinDreams Battery`,
`Smart` ↔ `Smart Automobile`, `Botree` ↔ `Botree Recycling`. They are
distinct `gbp:Organisation` resources and are not merged, because the source
does not assert the identity.

### 6. Six pilots, six models

Every pilot has exactly one battery model, one producer and one OEM
(`Pilot 09` additionally the only batch passports and the only lifetime
values with a unit). The variation inside a pilot is in serial numbers,
energy values, tracing dates and the injected errors. The dataset is broad in
schema and narrow in entities.

## Coverage of the source

- Source → database: every field of the passport JSON files is loaded. Not
  loaded: the top-level flag `synthetic` (always `true`) and the metadata-workbook
  columns `filename` / `_matched_json` (= serial number + `.json`),
  `fields_changed_from_base` (the list of fields varied from the pilot base
  passport; only their number is loaded as `gbp:numChangedFields`),
  `validation`, `validation_fields_changed_from_base`, `validation_num_changed`
  and `correct_num_changed_if_applicable`. These columns are validation
  metadata of the generator (how a synthetic passport was derived and how the
  authors checked that derivation), not content of a battery passport.
- Caveat: for 39 passports the workbook's own validation marks
  `num_changed` as wrong and gives a corrected count
  (`correct_num_changed_if_applicable`); `gbp:numChangedFields` carries the
  uncorrected `num_changed`.
- Database → mapping: all columns are mapped except the derived role counters
  `bp_organisation.n_as_*` and `bp_country.country_name` (countries are EU
  Vocabularies IRIs; their names are served by `eu_vocabularies`). The passport
  section of a comment is stated by `gbp:batteryInformationDisclaimer` and
  `gbp:billOfMaterialsDisclaimer`, both subproperties of `gbp:disclaimer`
  (which therefore returns all 79,178 comments).
- Supplier names are never disclosed: `bp_material_share.company_name` is empty,
  `not traced` or `not disclosed` in every row.

## Verification

`mapping/verify_sparql.py`: 33 checks, SPARQL (Ontop 5.4.0) against SQL.
Checked: entity counts and alignment typing (`cx:Part`, `cx:SerialPart`,
`cx:Batch`, `org:Organization`), every object-property link count, the country
IRIs, the conformance signatures above, the comment sections.

Notes on Ontop 5.4.0 that shape the mapping:

1. Ontop 5.4.0 rejects `alias.*` in `rr:sqlQuery` when the target uses
   columns from that alias ("placeholder … does not occur in source query"),
   so the mapping lists the columns explicitly.
2. `gbp:supplierShare` has an `rdfs:domain`; the share TriplesMaps therefore
   carry the same filter as the material TriplesMap, so that unmaterialised
   materials are not typed as `gbp:TracedMaterial` through the share links.
3. ASK over an `rr:sqlQuery` with several LEFT JOINs fails in Ontop 5.4.0
   ("Was expecting a unique and known DB term type to be extracted for the
   SQL variable serial_number…") while SELECT works. FedX uses ASK for source
   selection, so the battery join lives in the view `bp_battery_v`
   (schema.sql) and the TriplesMap uses `rr:tableName`.
