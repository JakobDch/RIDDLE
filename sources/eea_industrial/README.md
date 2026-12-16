# EEA Industrial — European industrial emissions register (E-PRTR + IED/LCP)

The European register of industrial emissions: which installation releases
which pollutant in which quantity, who permitted it and how often it has been
inspected. Version 16.0 (Feb. 2026), reporting years 2007–2024, 34 countries;
4,400,470 rows in 19 tables.

It is the European counterpart to [`eia860`](../eia860/): the same subject
matter, an installation that emits, modelled differently in another legal
order.

## Files

| Artefact | Content |
|---|---|
| `data/` (not in the repository) | input of the loader: `data.zip` (147.6 MB, 16 CSVs, 12 of them loaded) + 9 Access extracts (`*.csv.gz`) + 9 Eionet SKOS vocabularies (`eionet/`) + `pollutant_cas_crosswalk.csv`; how to obtain them: [ATTRIBUTION.md](ATTRIBUTION.md) |
| `../../endpoints/eea_industrial/` | `eea_industrial.ttl` (own English TBox; code lists reused, not rebuilt); `eea_industrial.r2rml.ttl` (50 TriplesMaps) |
| `mapping/` | `schema.sql` (19 tables), `load_eea_industrial.py`, `verify_sparql.py` |

All checks of `verify_sparql.py` pass: 52/52 targeted checks, 21/21 classes,
98/98 predicates (untyped COUNT(*) = SQL; the 28 predicates mapped by several
TriplesMaps also COUNT = rows = SQL), typed = untyped release COUNT/SUM
(629,600 / 35,500,113,495,374.19 kg). Ontop 5.4.0, port 18132.

## Properties of the data

- Four INSPIRE levels Site → Facility → Installation → InstallationPart
  (97,758 / 99,275 / 70,847 / 4,548) instead of eia860's three. "How many
  installations?" has four legitimate answers.
- Three kinds of quantity with three units for the same process "installation
  releases something": release (kg), pollutant transfer in waste water (kg),
  waste transfer (tonnes). A plain `SUM` over the generic term would add kg to
  tonnes, so only the subproperties carry values.
- LCP emissions (`eea:EmissionToAir`, tonnes, per installation part, IED
  Chapter III) and E-PRTR releases (`eea:PollutantRelease`, kg, per facility,
  Regulation 166/2006) partly describe the same physical emissions under two
  directives, so adding them counts these twice.
- Compliance level: permits, BAT conclusions, 473,997 inspection records.
  US registers have no counterpart.
- EAV table (F5_2, 401,072 rows): `featureType` × `unit` determine the
  semantics; four units in one value column, resolved into three classes in
  the mapping via `CROSS JOIN LATERAL`.
- 67,628 different `parentCompanyName` values without LEI or registration
  number: the join to `gleif_l1` is name matching, not a key join.

## What is loaded from the source

- CSV extracts (12 of 16): facility releases to air (F1_4) and water (F2_4),
  transfers (F3_2), waste transfers (F4_2), LCP energy/emissions (F5_2), IED
  installations (F6_1), incineration plants (F7_1) and the national totals
  F1_1, F2_1, F3_1, F4_1, F5_1 (`eea:NationalRelease`, `eea:NationalTransfer`,
  `eea:NationalWasteTransfer`, `eea:NationalLCPTotal`). Not loaded: the sector
  and Annex I aggregates F1_2, F1_3, F2_2, F2_3, which are derivable from the
  facility-level data.
- Access tables (9 of 33): 1_ProductionSite, 2_ProductionFacility,
  2c_Function, 3g_CompetentAuthorityInspections (site level, NUTS, country
  code, NACE, authority), 2f_PollutantRelease (releases to land, which no CSV
  contains, and the measured/calculated/estimated method of every release),
  2f1 (method classification), 2a (facility status, employees, operating
  hours, stack height per year), 3f1/3f2 (eSPIRS and EU ETS identifiers of
  installations).
- Releases cover air, water and land. Air and water come from the CSVs, land
  (3,319 releases, 301 facilities, 2007–2024) from Access 2f. The AIR/WATER
  rows of 2f are the CSV rows and are not loaded twice (comparison in
  [ATTRIBUTION.md](ATTRIBUTION.md)).
- Access tables not loaded (reason in brackets):
  - 2b, 3b other E-PRTR / IED activities (regulatory detail out of scope);
  - 2d E-PRTR competent authority, 3h permitting authority (regulatory detail out of scope);
  - 2g/2g1 transfers (65,951 rows = CSV F3_2, loaded from there; method classification out of scope);
  - 2h/2h1 individual waste transfers incl. the transboundary waste receiver
    (regulatory detail out of scope; the CSV F4_2 with 852,205 rows is loaded instead);
  - accidental-release quantity in 2f (regulatory detail out of scope);
  - 3a, 3c, 3d, 3i, 3j installation details, permits, BAT conclusions, stricter
    permit conditions, other chapters (loaded via the CSV F6_1 instead);
  - 3e BAT derogations (regulatory detail out of scope);
  - 4, 4a–4e installation parts, LCP details and status, desulphurisation,
    derogations, energy input, emissions (LCP desulphurisation/derogations/status
    out of scope; energy input and emissions loaded via the CSV F5_2 instead);
  - 2e production volume (empty at source); 0a/0b reporting-file metadata.

## Ontology reuse: values as IRIs, not as strings

There is no official E-PRTR/IED OWL ontology; the data model of the
implementing decisions exists only as an XML schema. The code lists are
SKOS/RDF and are reused:

```sparql
# mercury emitters — via the Eionet concept, not via a string
?r eea:pollutant <http://dd.eionet.europa.eu/vocabulary/EPRTRandLCP/EPRTRPollutantCodeValue/HGANDCOMPOUNDS> .
```

| Axis | Reused vocabulary | Own build |
|---|---|---|
| Pollutant | Eionet `EPRTRPollutantCodeValue` (94) | — |
| Medium | Eionet `MediumCodeValue` (3) | — |
| Waste treatment | Eionet `WasteTreatmentValue` (2) | — |
| Fuel | Eionet `FuelInputValue` (8) | — |
| IED activity | Eionet `ied/annex1` (48) | — |
| Country | `data.europa.eu/…/country/{ISO3}`, the same IRIs as `eu_vocabularies`/`ted`/`ocds` | ISO-2→ISO-3 conversion in the mapping |
| NACE | — | `skos:notation` (literal, see below) |
| Structure | INSPIRE-PF only as a naming model (GML, no OWL anchors) | 22 classes, 97 properties |

93 of 93 pollutant names occurring in the data match exactly one Eionet
`prefLabel`. The only rows without a code-list IRI are the 81 `CONFIDENTIAL`
releases; they get no pollutant rather than an invented code.

### The Eionet concepts are not materialised as SKOS

The code-list axes point to external IRIs under `dd.eionet.europa.eu` that are
resolved at the EEA. The endpoint therefore delivers no
`skos:prefLabel`/`skos:inScheme` triples for them; replicating them would
create a second source for the same concepts.

The `skos:notation` in `eea_industrial.ttl` is unaffected by this: it is the
provenance annotation on our own properties (source column name), not a code
list.

NACE remains a literal: the source does not say which NACE revision applies,
and a `nace:` IRI would assert a precision that the data do not support.

## The CAS connection to `uslci` / `traci` / TRI

The Eionet code list carries no CAS numbers (checked against the RDF). They
are in Annex II of Regulation (EC) 166/2006;
`data/pollutant_cas_crosswalk.csv` (91 rows, 58 with CAS) is built from it.
In the RDF the CAS number is attached directly to the Eionet concept, so the
join is one triple wide:

```sparql
?r a eea:PollutantRelease ; eea:pollutant ?p .
?p eea:casNumber ?cas .      # -> uslci.lci_flow.cas
```

246,613 releases are connectable via this route (check 21).

## NUTS is not contained in the CSVs

The published "user friendly" CSVs carry only `countryName`: no
`countryCode`, no NUTS. Both are only in the 2 GB Access DB
(`2_ProductionFacility`). Four master tables are therefore extracted with
`mdbtools` in a throwaway container; the join rate to the CSVs is 100 % (all
27,274 / 7,615 / 4,946 / 51,030 / 64,041 / 1,443 facility IDs match). Result:
98,919 facilities with NUTS (1,401 different regions, all NUTS 2021 codes) →
join to `eu_vocabularies` (the code literal is the `skos:notation` of the NUTS
concept; 1,401/1,401 resolve) and, by district name only, to `mastr`.
Reproduction commands: [ATTRIBUTION.md](ATTRIBUTION.md).

## Notes

- Licence CC BY 4.0, checked against the EEA legal notice and the ISO metadata
  of this version. The INSPIRE Art. 13(1)(a) clause in the same record
  concerns individual values already redacted at the source (`CONFIDENTIAL`),
  not redistribution; see [ATTRIBUTION.md](ATTRIBUTION.md).
- Two unaliased `CASE WHEN` in the same `SELECT` make Ontop 5.4 fail with
  `IllegalArgumentException: Multiple entries with same key: when=when`: the
  parser derives the column name from the first token, and `AS` does not
  help. The mapping therefore puts the CASE expressions in an inner query.
- `dd:EPRTRandLCP/MediumCodeValue/AIR` is not a valid Turtle prefixed name
  (slashes); SPARQL queries use full IRIs in angle brackets.
- Under `legal-content/EN/TXT/HTML/?uri=CELEX:…`, EUR-Lex returns HTTP 202
  with an empty body; only CELLAR content negotiation yields the text.
- No natural key is unique (F5_2: 1,316 duplicates, F6_1: 163, F4_2: 279), so
  surrogate keys are used throughout.
- The source is not referentially closed: 2,205 installations with an
  authority and 121 parent installations of incineration plants (union 2,305)
  have no F6_1 row of their own. Their `eea:inspectedBy` /
  `eea:withinInstallation` links are not mapped, so
  `eea:ProductionInstallation` = 70,847 = F6_1 (see MODELING.md).
- `skos:notation` carries two different things here (NACE of the facility,
  code of the 91 pollutant concepts); a query needs a class reference.
- Reporting gaps according to the EEA: CY, CZ, DE, LT, MT, SK, ES, IS, CH
  incomplete; NO/RS historical only; UK from 2020 Northern Ireland only.

## Connections to other datasets

| Target | Via |
|---|---|
| `uslci`, `traci` | CAS number (Annex II crosswalk), a key join |
| `eu_vocabularies`, `ted`, `ocds` | country SKOS IRIs (identical) |
| `mastr` | NUTS code; additionally `installedCapacityMW` ↔ installation capacity |
| `eia860` | `eea:installedCapacityMW` ↔ `eia:nameplateCapacityMW` (semantically) |
| `ghg_factors` | gas names CO2/CH4/N2O, semantic only, no key |
| `gleif_l1` | `parentCompanyName`, name matching, not a key |
