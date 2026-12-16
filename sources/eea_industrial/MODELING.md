# eea_industrial — modelling notes

## Source -> database

All columns of the seven facility-level CSVs of `data.zip` and of the four
Access master extracts are loaded, except `*_confidentialityReasonName`
(labels of the loaded codes) and `3g_CompetentAuthorityInspections.faxNo` /
`addressConfidentialityReason*`. Not loaded: the pre-aggregated files F1_2,
F1_3, F2_2, F2_3 (releases by sector / Annex I activity; derivable from the
facility-level data). F1_1/F2_1 are loaded as `eea:NationalRelease`,
F3_1/F4_1/F5_1 as `eea:NationalTransfer` / `eea:NationalWasteTransfer` /
`eea:NationalLCPTotal` (see below).

`2_ProductionFacility.dateOfStartOfOperation` is extracted with
`mdb-export -T "%Y-%m-%d"`; without that flag the century is lost (1914-06-28
and 2014-06-28 both read `06/28/14`). Values are ISO dates (as `xsd:string`).

Releases to land (Access 2f_PollutantRelease). The CSVs F1_4/F2_4 carry
air and water only; 2f holds all three media (AIR 372,121, WATER 254,155,
LAND 3,319, plus 81 rows with medium and pollutant CONFIDENTIAL). Only the
3,319 LAND rows are inserted into `eea_pollutant_release` (`target_release =
'LAND'`, `release_id` 626,363–629,681, ordered by the Access key); the
AIR/WATER rows are the CSV rows (comparison in ATTRIBUTION.md) and are not
loaded twice. Columns as for the CSV rows: `pollutant` = Eionet prefLabel of
the Access `pollutantCode`, `pollutant_code` = that code, `releases` =
`totalPollutantQuantityKg`; the facility-level columns (country name, sector
code/name, Annex I activity, facility name, city, coordinates, address
confidentiality) are taken from the facility master, which is what the CSV
extracts contain for every AIR/WATER row (checked: activity code, sector and
address confidentiality equal in 626,362 of 626,362 rows). 234 LAND rows
belong to facilities without a main activity code (sector NULL, as for 7,428
CSV rows). Mapped exactly like the AIR/WATER releases; `eea:medium` →
`MediumCodeValue/LAND`. The accidental-release quantity of 2f is not loaded
(out of scope).

Method of determination (2f, 2f1). Columns on `eea_pollutant_release`:
`pollutant_release_id` (Access key), `method_code` (M/C/E), `method_name`,
`method_further_details` → `eea:methodCode`, `eea:methodName`,
`eea:methodDetails` on the release. Filled for the 3,319 LAND rows and for the
626,264 AIR/WATER rows whose (facility, year, pollutant, medium) is unique in
both sources with an identical quantity; NULL for 98 CSV rows: 81
`CONFIDENTIAL` rows, 6 rows that are the sum of two Access rows, 11 Danish
rows (2018–2020) without an Access counterpart. 2f1 (630,009 rows, several
classifications per release, each with free-text details) is the table
`eea_release_method_classification`; each row is an `eea:MethodClassification`
(`releasemethod/{id}`: code, name, details) linked by
`eea:hasMethodClassification` from the release. Mapped only where the release
is in the table: 629,917 of 630,009 rows (92 belong to the 98 unmatched or
the CONFIDENTIAL Access rows).

Facility details per year (2a). `eea_facility_detail` (873,090 rows, one
per facility and year). Status, employees, operating hours and stack height
change from year to year (11,397 facilities change status), so they are
mapped on a per-year resource `eea:FacilityDetail` (`facilitydetail/{id}`,
like `eea:PermitDetail`) with `eea:reportingYear`, `eea:facilityStatus`,
`eea:numberOfEmployees`, `eea:numberOfOperatingHours`, `eea:stackHeightClass`,
`eea:representativeStackHeightM`, `eea:remarks`, `eea:confidentialityReason`,
linked by `eea:hasFacilityDetail` from the facility. 2a writes 430 facility IDs
in another letter case than the master table; the loader uses the master
spelling, after which all 873,090 rows match a facility of the master table.
Not loaded: `fileId_*`, `confidentialityReasonName` (label).

eSPIRS / EU ETS identifiers (3f1, 3f2). `eea_espirs_identifier` (13,609
rows), `eea_ets_identifier` (36,237 rows), one row per installation, year and
identifier. Mapped as `eea:espirsIdentifier` / `eea:etsIdentifier` on the
installation (distinct identifiers over all years; the year is in the table
only), restricted to installations in `eea_installation` (counts of unmatched
IDs in ATTRIBUTION.md).

National totals F3_1, F4_1, F5_1. Same pattern as `eea:NationalRelease`:
one resource per row of the published file. `eea:NationalTransfer` (8,068;
`eea:pollutant`, `eea:quantityKg`), `eea:NationalWasteTransfer` (2,121;
`eea:wasteTreatment`, `eea:wasteClassification`, `eea:quantityTonnes`),
`eea:NationalLCPTotal` (2,920; EAV like F5_2: `eea:featureType`,
`eea:unitOfMeasure`, `eea:featureValue` — fuels in TJ, SO2/NOX/DUST in tonnes,
installed capacity in MW, 4 rows with feature type CONFIDENTIAL). All carry
`eea:countryName` and `eea:reportingYear`, no `eea:atFacility`. National
totals need not equal the sum over facilities.

Installations without an F6_1 row (source referential gap). 2,205
installation IDs of the authority/inspection table (3g) and 121 parent
installation IDs of waste-incineration parts (F7_1) — 2,305 distinct — have no
row in `eea_installation`. Because of `rdfs:domain eea:ProductionInstallation`
of `eea:inspectedBy` and the `rdfs:range` of `eea:withinInstallation`, mapping
these links would type them as installations without any data (73,152 instead
of 70,847). Both link maps are therefore restricted to installations in
`eea_installation`, so `eea:ProductionInstallation` = 70,847 = SQL. Not
mapped: the `eea:inspectedBy` link of 2,228 authority rows (2,205 IDs) and the
`eea:withinInstallation` link of 649 WI-part rows (121 IDs). The
`eea:CompetentAuthority` resources of those rows are kept (organisation name
and address are reported data); they are simply not linked to an
installation.

NUTS. `eea:nutsCode` is a literal (`NUTSRegionSourceCode`); the source
column does not state the NUTS version. See README for the join to the NUTS
concepts of `eu_vocabularies` (by `skos:notation`, i.e. string match) and to
`mastr`.

## Database -> mapping

Mapped beyond the core classes: `eea:thematicId`, `eea:thematicIdScheme`
(site, facility), `eea:parentCompanyURL`, `eea:buildingNumber`,
`eea:eprtrActivityName`, `eea:riverBasinDistrictName` and the three
confidentiality reason codes on facilities; `eea:sectorCode`,
`eea:eprtrActivityCode`, `eea:confidentialityReason` on pollutant and waste
transfers; `eea:iedActivityName` on installations;
`eea:publicEmissionMonitoring(URL)`, `eea:dateOfGranting`,
`eea:dateOfLastUpdate` (xsd:date) on permit details; `eea:siteVisitURL`;
`eea:batAELStricterCondition`; `eea:buildingNumber`, `eea:authorityPostalCode`,
`eea:telephoneNumber` on competent authorities. Not mapped:
`file_id_eureg` (reporting file number), `publication_date` (one value per
file), facility name/city/coordinates repeated on every release, transfer and
installation row (copies of the facility/installation), the per-row name and
address confidentiality codes of installations, LCPs and WI parts,
`waste_treatment` (label of the mapped code), `cas_number_as_published`
(typographic variant), `function_id` (surrogate).

## Properties of the data

- Date placeholders: `dateOfStartOfOperation` 1900-01-01 (30,364 facilities)
  and 1000-01-01 / 1900-01-01 (installations); permit dates 1900-01-01,
  1900-01-02 and 1000-01-01 are placeholders and are not mapped as
  `eea:dateOfGranting` / `eea:dateOfLastUpdate`.
- `eea_installation` has one row per installation, year and BAT conclusion
  combination for 163 installation-years (893 extra rows): PermitDetail and
  Inspection records are per row, so summing `eea:siteVisitNumber` over
  records counts those inspections twice (280,993 vs. 279,884).
- 17 (facility, year, pollutant, medium) combinations occur more than once,
  all with pollutant "CONFIDENTIAL" (no `eea:pollutant`); 279 waste-transfer
  combinations (facility, year, treatment, classification) occur more than
  once.
- Releases (kg), waste transfers (tonnes) and LCP values (TJ, tonnes, MW,
  hours) use different units.
- National totals (`eea:NationalRelease`) need not equal the sum over
  facilities (confidentiality, thresholds).

## Ontology and verification

The `rdfs:comment`s of the ontology name no other datasets, counts or
modelling intent; such notes are in the last section.

`mapping/verify_sparql.py`: 52/52 targeted checks, 21/21 classes, 98/98
predicates (untyped COUNT(*) = SQL; the 28 predicates mapped by several
TriplesMaps also COUNT = rows = SQL), typed = untyped release COUNT/SUM
(629,600 / 35,500,113,495,374.19 kg).


## Modelling notes on ontology terms

The ontology carries neutral `rdfs:comment` definitions only. The following notes document modelling rationale and data-quality caveats that must not be visible to a system under evaluation, so they are kept here. Subject IRIs are given in full.

- `https://www.eea.europa.eu/ontology/industrial#atFacility` (`eea_industrial.ttl`): Occurs on installations, releases, transfers and installation parts, so it has no rdfs:domain.
- `https://www.eea.europa.eu/ontology/industrial#atInstallationPart` (`eea_industrial.ttl`): Links an LCP observation (energy input, emission, plant characteristic) to its installation part, not via eea:atFacility. LCPs are reported under their own INSPIRE ID, which is not a facility ID: using eea:atFacility here would type 4,548 LCPs as ProductionFacility and raise the facility count from 99,275 to 103,823.
- `https://www.eea.europa.eu/ontology/industrial#PollutantRelease` (`eea_industrial.ttl`): Release of one pollutant by one facility in one reporting year into one medium (air, water or land). Quantity in kg/year. Air and water are two separate CSV files in the source and land comes from the Access table 2f_PollutantRelease; all are loaded into one table and distinguished only by eea:medium, so "how much does facility X emit?" is underspecified.
- `https://www.eea.europa.eu/ontology/industrial#PollutantTransfer` (`eea_industrial.ttl`): Pollutant leaving the facility in waste water for treatment elsewhere. Legally not a release, although the pollutant list and the unit (kg/year) are identical.
- `https://www.eea.europa.eu/ontology/industrial#EmissionToAir` (`eea_industrial.ttl`): SO2, NOx or dust emitted by a large combustion plant, in tonnes. Overlaps in substance with eea:PollutantRelease but is reported on a different level (installation part vs. facility) under a different directive: the same physical emissions appear in both.
- `https://www.eea.europa.eu/ontology/industrial#relevantChapter` (`eea_industrial.ttl`): Multi-valued in a single comma-separated cell ("ChapterIII, ChapterIV"), 32 distinct combinations. Kept as in the source.
- `https://www.eea.europa.eu/ontology/industrial#NationalRelease` (`eea_industrial.ttl`): Pre-computed national total per pollutant, medium and year, as published by the EEA. "How much CO2 did Germany emit in 2023?" can be answered with this aggregate or as a SUM over the facilities; because of confidentiality thresholds the two need not agree.
- `https://www.eea.europa.eu/ontology/industrial#eprtrActivity` (`eea_industrial.ttl`): Eionet eprtr/activity concept. The CSVs print the code as "1(c)" while the vocabulary uses notation "1.(c)" on an opaque numeric identifier; the mapping normalises.
- `https://www.eea.europa.eu/ontology/industrial#naceCode` (`eea_industrial.ttl`): NACE Rev. 2 as skos:notation, e.g. "31.09". A literal, not an IRI: the source does not say which NACE revision applies, so minting a nace: IRI would assert precision the data does not carry.
- `https://www.eea.europa.eu/ontology/industrial#nutsCode` (`eea_industrial.ttl`): Exists only in the Access database (2_ProductionFacility.NUTSRegionSourceCode), not in the published CSVs. 98,919 of 99,275 facilities carry one. Kept as a literal (the source does not state the NUTS version); joins to other datasets are string matches on the code (see README).
- `https://www.eea.europa.eu/ontology/industrial#inspireId` (`eea_industrial.ttl`): The key of every level. Not always a national identifier: unmatched pre-2017 records were given dummy IDs in the namespace <CC>.EEA during the historical mapping exercise.
- `https://www.eea.europa.eu/ontology/industrial#parentCompanyName` (`eea_industrial.ttl`): A name, not an identifier; there is no LEI and no national register number. The join to `gleif_l1` is therefore name matching, not a key join.
