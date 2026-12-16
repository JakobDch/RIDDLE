# MaStR — Modelling (Ontology + R2RML)

## Language policy

Identifiers and comments in the ontology and the R2RML mapping are English. The
original German column name is preserved on every property as `rdfs:label`@de and
`skos:notation`.

The SQL schema keeps the German column names (snake_case, umlauts transliterated):
it mirrors the source data as it is. The R2RML mapping is the bridge between the German
source layer and the English semantic layer:

```turtle
rr:predicate mastr:hasGrossCapacity ;                       # English ontology term
rr:objectMap [ rr:column "bruttoleistung" ; ... ]           # German source column
```

```turtle
mastr:hasGrossCapacity  a owl:DatatypeProperty ;
    rdfs:label "has gross capacity"@en ;
    rdfs:label "Bruttoleistung"@de ;                        # link to the source data
    skos:notation "Bruttoleistung" .
```

The German labels link each property to the term a German energy analyst finds in the
register.

## Hybrid model: OEO for technology, own classes for administration

The Open Energy Ontology (35,061 triples, 2,107 classes) was compared systematically with
the MaStR concepts. Technology is covered well: OEO offers classes for plants and for units:
`onshore/offshore wind farm` and `wind energy converting unit`, `field photovoltaic power
plant` and `solar power unit`, `biogas power plant` and `biofuel power unit`, `hydro power
unit`, `nuclear power unit`, `energy storage unit`, `power generating unit`, plus `power
plant operator` and `electricity grid`. A MaStR record is a unit, so the unit classes are the
anchors: `WindUnit` under `wind energy converting unit` (OEO_00000044), `SolarUnit` under
`solar power unit` (OEO_00000034), `BiomassUnit` under `biofuel power unit` (OEO_00000003),
`HydroUnit` under `hydro power unit` (OEO_00010085), `NuclearUnit` under `nuclear power unit`
(OEO_00000029), `StorageUnit` under `energy storage unit` (OEO_00000399). `CombustionUnit`
and `GeothermalMineGasUnit` (sewage sludge, mine gas, pressure relief, geothermal and solar
thermal units) have no narrower class and stand under `power generating unit` (OEO_00000334).

Administration is not covered: there is no market role, no grid connection point, no
permit in the regulatory sense (`licence` in OEO means copyright licences), no balancing
area beyond `bidding zone`.

OEO has only 8 datatype properties, which cover metadata (`has doi`, `has uuid`,
`has publication date`). For the 348 data columns it offers no attachment points — the
same situation as with ORIONT (93 classes, 2 datatype properties), with the same answer:
declare own properties.

Technology classes are therefore aligned to OEO via `rdfs:subClassOf`, the administrative
side gets dedicated classes, and all data columns get their own datatype properties.

## Structure

The 1,421 columns contain only 348 distinct column names. The eight
unit tables are largely the same table with technology-specific additions. Measured:

| Table | Columns | exclusive |
|---|---|---|
| wind | 152 | 35 (hub height, manufacturer, distance to coast, curtailment restrictions) |
| biomass | 148 | 31 |
| solar | 144 | 28 (module count, orientation, tenant electricity) |
| combustion | 136 | 29 |
| gsgk | 134 | 17 |
| storage | 134 | 17 (battery technology, usable capacity, pumped operation) |
| hydro | 126 | 10 |
| nuclear | 105 | 2 |

117 columns occur in at least six of the eight unit tables, hence
the superclass `mastr:Unit` carrying the shared characteristics, with eight technology
subclasses for the specific ones.

The ontology has 21 classes, 13 object properties, 275 datatype properties (the 43
properties whose source columns are empty in the whole export are not declared; list
below).

## Scope

Electricity generation + administration, 20 tables, loaded in full (no row caps). Gas and
consumption tables are omitted; this halves the size and none of the cross-source links
depends on them.

Personal data: the columns columns (`MarktakteurVorname`, `MarktakteurNachname`, `Email`,
`Telefon`, `Webseite`, `Fax`, …) are neither loaded, modelled nor mapped.

## Modelling and data notes

1. One IRI template per technology. Unit IRIs are `data/unit/<technology>/<MaStR number>`
   (`wind`, `solar`, `biomass`, `combustion`, `gsgk`, `hydro`, `storage`, `nuclear`; `deleted` for
   the deletion list). With one shared template `data/unit/<number>` Ontop cannot tell that a
   hydro unit never occurs in the solar table, so every unit property becomes a UNION over all
   eight unit tables (4.95 million solar rows included), 7–80 s per query. With separate
   templates a query on one technology reads only its table (the 21 mastr block readings
   take about 2 s in total). References that do not know the technology
   (`mastr:reassignedUnit` of a grid-operator reassignment) take it from the view
   `mastr_reassigned_unit` (`schema.sql`): technology of the registered unit, `deleted` for
   units on the deletion list, `unknown` for 18 numbers found in neither.
2. `hasMastrNumber` is shared across five classes (MarketActor, Location,
   StoragePlant, MarketRole, Grid). A count over it mixes these classes. When writing gold
   answers, filter by a class-specific property.
3. Primary keys are emitted as datatype properties too. They sit inside the
   subject IRI, but without an explicit property the MaStR number is not queryable —
   and it is the link back to the source data.
4. Name collisions between object and datatype properties break Ontop
   (`DataProperty not found`). The columns `Anlagenbetreiber` and `Marktrolle` produce
   the same names as the intended object properties, so these are named `operatedBy` and
   `performsMarketRole` (`hatMarktrolle` is taken by the identically named data column).
5. Ontology and mapping use one type heuristic. Both generators carry identical copies of
   the same function; two diverging implementations can disagree on a datatype (decimal vs.
   string), which Ontop rejects.
6. Explicit column types. A name-based type heuristic misreads columns such as
   `AnschlussAnHoechstOderHochSpannung` (boolean) or `Spannungsebene` (text such as
   "Niederspannung (= Hausanschluss/…)") as numeric. The generators therefore carry
   explicit lists: `BOOL_COLS` (boolean columns, `True`/`False`, in
   `grids.KundenAngeschlossen` `0.0`/`1.0`; `BOOLEAN` / `xsd:boolean`, e.g.
   `hasConnectionToExtraHighOrHighVoltage`, `hasRestrictionShutdownPowerLimitation`,
   `hasCitizenEnergyCompany`, `hasRemoteControllabilityNb/Dv`, `hasTenderAward`,
   `hasRestrictionsShutdown*`, `hasCustomersConnected`,
   `hasUniformOrientationAndTiltAngle`) and `TEXT_COLS` (`Spannungsebene`,
   `Leistungsbegrenzung` ("Ja, auf 70%"), `HauptausrichtungNeigungswinkel` and
   `NebenausrichtungNeigungswinkel` ("20 - 40 Grad"), `ArtDerFlaecheIds`; `TEXT` /
   `xsd:string`).
7. Domains are computed per property, not per column. The market-actor column
   `DatumLetzeAktualisierung` (sic) and the `DatumLetzteAktualisierung` column of all other
   tables map to the same property `hasLastUpdateDate`; a domain taken from one column's
   table would type every record of the other tables as that class. `hasLastUpdateDate`
   therefore has no `rdfs:domain`.
8. Grid operator reassignments. `changed_dso_assignment` (136,804 records, no key
   column) is mapped as `mastr:GridOperatorReassignment`, keyed by the unit number, with
   `reassignedUnit`, `reassignmentLocation`, `newGridOperator`, `formerGridOperator` and the
   dates. `reassignedUnit` has no `rdfs:range`, and the location links of reassignments and
   grid connection points are `reassignmentLocation` and `gridConnectionPointLocation`
   (domain `GridConnectionPoint`, range `Location`), not `hasLocation`: the inverse of
   `hasLocation`, `hasUnit`, has range `mastr:Unit` and would type these records (and the
   referenced units outside the extract) as units. The unit → grid operator link exists
   only via `mastr:GridOperatorReassignment` (`newGridOperator`, `formerGridOperator`):
   the unit tables' `NetzbetreiberMastrNummer` is empty in the export.
9. `mastr:performsMarketRole` links actors to their market roles.
10. The column `Name` is empty in every unit table of the export; the
    actual name lives in `NameStromerzeugungseinheit`. `hasName` is therefore not mapped
    (see the list of empty columns below).
11. `Bundesland` legitimately contains `Ausschließliche Wirtschaftszone` (exclusive
    economic zone) for offshore units — not a data error.
12. Unit IRIs are shared by the unit tables and `deleted_units`; links to
    actors/locations/grid connection points outside the extract are untyped or typed only by
    `rdfs:range`.

## Loaded data

- `load_mastr.py` loads every row (COPY, optional staging schema
  `MASTR_SCHEMA`, table selection `MASTR_TABLES`); 23,363,944 rows in the 20 tables, e.g.
  solar 4,953,448, storage 1,755,316, grid_connections 4,437,132, market_actors 4,391,393,
  locations_extended 5,379,349, storage_units 1,755,232. Per column the non-null count
  equals the number of non-empty raw CSV values.
- Unit links: wind, biomass, combustion, hydro, gsgk and nuclear units resolve
  completely (operator 152,914 / 152,914, location 147,103 / 147,103); solar adds
  4,936,762 operator links (4,936,747 resolved) and 4,877,090 location links (all resolved),
  storage 1,752,452 (1,752,447 resolved) and 1,734,290 (all resolved). The 20 unresolved
  operator links name an actor number that has no record in the export itself.

## Columns empty in the whole export (not declared, not mapped)

The following 43 properties are present in the register schema but empty in every row of the
open-MaStR export 2025-02-09 (over all 20 tables). They are not declared in the ontology
or mapped; the SQL columns stay (the schema mirrors the source). The generators carry the list as
`EMPTY_IN_EXPORT`.

| Property | Source column(s) | Tables |
|---|---|---|
| `formerlyOperatedBy` | `AltAnlagenbetreiberMastrNummer` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasAreaType` | `ArtDerFlaeche` | solar |
| `hasBlackStartCapability` | `Schwarzstartfaehigkeit` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasChangeType` | `ArtDerAenderung` | changed_dso_assignment |
| `hasDateOfEndOfTemporaryShutdown` | `DatumBeendigungVorlaeufigenStilllegung` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasDateOfTransferToReserve` | `DatumUeberfuehrungInReserve` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasEegTenderAward` | `eegAusschreibungZuschlag` | storage |
| `hasEndOfActivityNotAvailable` | `Taetigkeitsende_nv` | market_actors |
| `hasExistingPlantMastrNumberBasic` | `BestandsanlageMastrNummer_basic` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGaussKruegerEasting` | `GaussKruegerRechts` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGaussKruegerNorthing` | `GaussKruegerHoch` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGenerationCapacity` | `Erzeugungsleistung` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGridOperator` | `NetzbetreiberMastrNummer` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGridOperatorAssignments` | `Netzbetreiberzuordnungen` | biomass, combustion, gsgk, hydro, nuclear, permit, solar, storage, wind |
| `hasGridOperatorAssignments1` | `Netzbetreiberzuordnungen_1` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasGridOperatorAssignments2` | `Netzbetreiberzuordnungen_2` | biomass, combustion, gsgk, hydro, solar, storage, wind |
| `hasGridOperatorAssignments3` | `Netzbetreiberzuordnungen_3` | biomass, gsgk |
| `hasIslandOperationCapability` | `Inselbetriebsfaehigkeit` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasLegacyPlantMastrNumber` | `BestandsanlageMastrNummer` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasLinkedGenerationUnits` | `VerknuepfteErzeugungseinheiten` | combustion |
| `hasLinkedUnitsChp` | `VerknuepfteEinheiten_kwk` | biomass, combustion, gsgk |
| `hasManufacturerId` | `HerstellerId` | wind |
| `hasMeterNumber` | `Zaehlernummer` | solar |
| `hasName` | `Name` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasNotificationDate` | `Meldedatum` | biomass, combustion, gsgk, hydro, nuclear, permit, solar, storage, wind |
| `hasNotificationDateChp` | `Meldedatum_kwk` | biomass, combustion, gsgk |
| `hasNotificationDateEeg` | `Meldedatum_eeg` | biomass, gsgk, hydro, solar, storage, wind |
| `hasNotificationDatePermit` | `Meldedatum_permit` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasOccupiedAgriculturallyUsedArea` | `InAnspruchGenommeneLandwirtschaftlichGenutzteFlaeche` | solar |
| `hasPlantOperationalStatusChp` | `AnlageBetriebsstatus_kwk` | biomass, combustion, gsgk |
| `hasPlantOperator` | `Anlagenbetreiber` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasPowerConsumptionDuringCharging` | `LeistungsaufnahmeBeimEinspeichern` | storage |
| `hasPrequalifiedForBalancingEnergy` | `PraequalifiziertFuerRegelenergie` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasProportionalAuthorizedUsers` | `AnteiligNutzungsberechtigte` | combustion |
| `hasRemoteControllabilityDr` | `FernsteuerbarkeitDr` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasRetrofit` | `Ertuechtigung` | hydro |
| `hasSharedInverterWithStorage` | `GemeinsamerWechselrichterMitSpeicher` | solar |
| `hasSiteDescription` | `Standort` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasTenantElectricityRegistrationDate` | `MieterstromRegistrierungsdatum` | solar |
| `hasUnitKind` | `Einheitart` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasUtmEast` | `UtmEast` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasUtmNorth` | `UtmNorth` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |
| `hasUtmZone` | `UtmZonenwert` | biomass, combustion, gsgk, hydro, nuclear, solar, storage, wind |

Likewise, `StorageMap` maps `hasEegPlantKey` only from `AnlagenschluesselEeg` (234,433
values); the column `EegAnlagenschluessel` is empty in all 1,755,316 storage rows.

## Properties carried only by the solar, storage and grid connection tables

| Property | Source column | Non-null |
|---|---|---:|
| `belongsToGrid` | `NetzMastrNummer` (grid_connections) | 4,437,132 |
| `hasAreaOfUse` | `Nutzungsbereich` (solar) | 3,871,685 |
| `hasAssignedActivePowerOfInverter` | `ZugeordneteWirkleistungWechselrichter` (solar) | 4,950,716 |
| `hasAssignedBidVolume` | `ZugeordneteGebotsmenge` (solar) | 3,544 |
| `hasBalancingAreaOfGridConnectionPointId` | `BilanzierungsgebietNetzanschlusspunktId` (grid_connections) | 4,436,091 |
| `hasBatteryTechnology` | `Batterietechnologie` (storage) | 1,754,047 |
| `hasClaimingOfPaymentUnderEeg` | `InanspruchnahmeZahlungNachEeg` (solar) | 1,239,522 |
| `hasEegAwardNumber` | `eegZuschlagsnummer` (storage) | 110 |
| `hasGasQuality` | `Gasqualitaet` (grid_connections) | 1,017 |
| `hasGridConnectionCapacity` | `Netzanschlusskapazitaet` (grid_connections) | 263 |
| `hasGridConnectionPointLabel` | `NetzanschlusspunktBezeichnung` (grid_connections) | 1,582,007 |
| `hasGridConnectionPointMastrNumber` | `NetzanschlusspunktMastrNummer` (grid_connections) | 4,437,132 |
| `hasLastChange` | `LetzteAenderung` (grid_connections) | 4,437,131 |
| `hasMainOrientation` | `Hauptausrichtung` (solar) | 4,398,463 |
| `hasMaximumFeedInCapacity` | `MaximaleEinspeiseleistung` (grid_connections) | 293 |
| `hasMaximumWithdrawalCapacity` | `MaximaleAusspeiseleistung` (grid_connections) | 645 |
| `hasMeteringLocation` | `Messlokation` (grid_connections) | 2,343,048 |
| `hasNetBottleneckCapacity` | `Nettoengpassleistung` (grid_connections) | 2,265,262 |
| `hasNumberOfModules` | `AnzahlModule` (solar) | 4,859,205 |
| `hasOccupiedArea` | `InAnspruchGenommeneFlaeche` (solar) | 16,707 |
| `hasPvReportingPortalRegistrationNumber` | `RegistrierungsnummerPvMeldeportal` (solar) | 553,943 |
| `hasPvReportingPortalRegistrationNumberNotAvailable` | `RegistrierungsnummerPvMeldeportal_nv` (solar) | 4,924,702 |
| `hasSecondaryOrientation` | `Nebenausrichtung` (solar) | 1,016,203 |
| `hasStillInPlanning` | `NochInPlanung` (grid_connections) | 4,437,132 |
| `hasTenantElectricityAssigned` | `MieterstromZugeordnet` (solar) | 942,928 |
| `hasTenantElectricityFirstAssignmentAward` | `MieterstromErsteZuordnungZuschlag` (solar) | 5,007 |
| `hasTenantElectricityNotificationDate` | `MieterstromMeldedatum` (solar) | 5,007 |
| `hasVoltageLevel` | `Spannungsebene` (grid_connections) | 4,436,091 |
| `hasPowerLimitation` | `Leistungsbegrenzung` (solar) | 3,520,604 |
| `hasUniformOrientationAndTiltAngle` | `EinheitlicheAusrichtungUndNeigungswinkel` (solar) | 4,373,440 |
| `hasMainOrientationTiltAngle` | `HauptausrichtungNeigungswinkel` (solar) | 4,367,574 |
| `hasSecondaryOrientationTiltAngle` | `NebenausrichtungNeigungswinkel` (solar) | 1,006,010 |
| `hasAreaTypeIds` | `ArtDerFlaecheIds` (solar) | 17,292 |
| `gridConnectionPointLocation` | `LokationMastrNummer` (grid_connections) | 4,437,132 |


## Verification against Ontop 5.4.0

`mapping/verify_sparql.py` derives its checks from mapping and ontology: every class
(SPARQL `COUNT(DISTINCT)` vs SQL distinct IRIs over all maps of the class and its subclasses,
domain- and range-typed IRIs, both directions of `owl:inverseOf`), every predicate mapped
more than once (untyped `COUNT(*)` vs SQL distinct (s, o)), and typed vs untyped
`hasGrossCapacity` aggregates over `mastr:Unit`, plus 19 hand-written checks.

On the full load (all 20 tables, 23,363,944 rows, endpoint `:18164`): 168 checks, 0
mismatches: all class checks (`mastr:Unit` 6,870,275 = the eight unit tables, `SolarUnit`
4,953,448, `StorageUnit` 1,755,316, `GridConnectionPoint` 4,438,581 = 4,437,132 records +
range-typed IRIs, `Location` 5,386,374, `MarketActor` 4,391,409), all 123 predicates mapped
more than once (e.g. `hasDataSource`, 20 maps, 23,363,944; `operatedBy` 6,842,128;
`hasLocation` 6,758,483), typed = untyped = SQL `hasGrossCapacity` (6,870,275 values,
366,360,503.505 kW), 0 unit IRIs in two tables. The display query "largest wind units"
and the GLEIF-bridge and operator multi-hop queries return in seconds.

Federation-relevant queries work: aggregating wind units per operating company returns
PROKON (284), RWE Wind Onshore (268), EnBW Windkraftprojekte (179). The
link to `gleif_l1` returns register numbers in exactly the format GLEIF stores
(`HRB13903` + `Amtsgericht Aachen`).

## Reproduction

```bash
python fetch_mastr.py [dir] [table ...]   # streams selected CSVs from the Zenodo ZIP via HTTP range
python load_mastr.py      # loads every row (COPY); MASTR_SCHEMA / MASTR_TABLES for a staging load
python verify_sparql.py   # MASTR_EP / MASTR_PORT select the endpoint and database
```

Ontology and mapping are generated by the scripts in `mapping/generators/`.
Regenerate after changing the term vocabulary:

```bash
python gen_mastr_ontology.py && python gen_mastr_sql_r2rml.py && python validate_mastr.py
```

The three hand-written TriplesMaps at the end of `mastr.r2rml.ttl` (`ChangedDsoAssignmentMap`,
`ChangedDsoAssignmentUnitMap`, `ActorMarketRoleMap`) must be re-appended after a regeneration.
