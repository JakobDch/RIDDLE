# destatis — modelling notes

## Ontology annotations

The ontology carries neutral definitions only; modelling rationale and data-quality caveats are kept here so that they are not visible to a system under evaluation. Subject IRIs are given in full.

- `https://www-genesis.destatis.de/ontology/cube#partnerCountry` (`destatis.ttl`): Partner country of a cross-border electricity flow, destatis dimension LAEN01 of table 43312-0002. It is not mapped to `sdmx-dimension:refArea`, because refArea is already taken by the reporting area (Germany), and one of the values is the inseparable double position 'Belgien und Luxemburg' (ST190), which no single country IRI can represent. A NUTS IRI would therefore be wrong for this dimension.
- `https://www-genesis.destatis.de/ontology/cube#obsMarker` (`destatis.ttl`): Reason why an observation carries no value. destatis markers: '.' = confidential (statistical secrecy, too few reporting units), '...' = figure not yet available, '-' = nothing occurred.

The marker is never part of the value; obsValue stays a plain decimal. Rows without a value are emitted as qb:Observation with this marker and without obsValue (a marker never occurs together with a value).

The property is bound to the SDMX concept `sdmx-concept:obsStatus` via `qb:concept`, not via `rdfs:subPropertyOf sdmx-attribute:obsStatus`. Reason (Ontop 5.4.0): `sdmx-attribute:obsStatus` is a `qb:CodedProperty` with an object range, so Ontop's OWL 2 QL translator classifies every subproperty as an object property and then rejects the literal mapping with `MappingOntologyMismatchException`. `qb:concept` expresses the same alignment without forcing the representation.

## Mapping coverage

- Source → database: both flat CSVs load completely (14,904 + 13,320 rows,
  no duplicate keys, no thousands separators). Constant source columns
  (`statistics_label`, `time_code`, `1/2/3_variable_code/label`) are not
  loaded; their content is fixed by the DataSet and the code lists.
- Unmapped: `statistik_code` (constant 43312), the `*_label` columns (the
  German labels come from the SKOS code lists, which carry the same strings),
  `tab_43312_0002.monat_code` (contained in `zeit`).
- Rows with a marker (`.`, `...`, `-`) are observations with
  `dstat:obsMarker` and without a value (6,756).
- Pumped-storage crosswalk: `WAS-SP-01` → RA110, `WAS-PSP-02` → RA120,
  `WAS-PSP-03` → RA130; both pumped-storage codes → `mastr:StorageUnit`
  (see the README).
- `INSGESAMT` is the total over all energy carriers (resp. partner countries)
  and stands next to them; confidential cells (`.`) make the sum of the
  individual carriers smaller than `INSGESAMT`; `-` means that nothing
  occurred, i.e. zero, but carries no value.

## Code lists on the endpoint

- Ontop does not serve the `skos:prefLabel` of the SKOS code list
  `codelist_country.ttl`, so the ten values of `dstat:partnerCountry`
  (`…/vocab/country/ST126` … `ST-SONST`, `INSGESAMT`) are labelled from the
  table `codelist_country` (10 rows, German label from `land_label`, English
  name from `COUNTRY_EN` in `generate_codelists.py`) via two TriplesMaps
  `<#CountryConcept>` (class, `skos:inScheme`, `skos:prefLabel`@de,
  `skos:notation`) and `<#CountryLabelEn>` (`skos:prefLabel`@en). `ST190` is
  labelled "Belgium and Luxembourg", `ST-SONST` "other countries",
  `INSGESAMT` "total".
- The DDL of `codelist_merkmal` and `codelist_energietraeger.label_en` is in
  `schema.sql`, the English labels and measure units in
  `generate_codelists.py`, which also writes the English labels into the three
  TTL code lists.
