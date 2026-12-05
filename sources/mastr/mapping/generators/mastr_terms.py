# -*- coding: utf-8 -*-
"""German -> English vocabulary for the MaStR ontology.

The MaStR column names are German compounds. For an internationally
publishable ontology the identifiers must be English; the German
original name is kept as rdfs:label@de and skos:notation (it is the
link to the data source).

Translation is morpheme-based: frequent components of German compounds
are replaced, longer ones first (otherwise "Einheit" would split the word
"Einheitenbetreiber" incorrectly).
"""

# Complete terms (take precedence over the morpheme replacement)
WHOLE = {
    "EinheitMastrNummer": "UnitMastrNumber",
    "LokationMastrNummer": "LocationMastrNumber",
    "AnlagenbetreiberMastrNummer": "OperatorMastrNumber",
    "AltAnlagenbetreiberMastrNummer": "FormerOperatorMastrNumber",
    "NetzbetreiberMastrNummer": "GridOperatorMastrNumber",
    "NetzbetreiberMastrNummerNeu": "NewGridOperatorMastrNumber",
    "NetzbetreiberMastrNummerAlt": "FormerGridOperatorMastrNumber",
    "MarktakteurMastrNummer": "MarketActorMastrNumber",
    "NetzanschlusspunktMastrNummer": "GridConnectionPointMastrNumber",
    "NetzMastrNummer": "GridMastrNumber",
    "GenMastrNummer": "PermitMastrNumber",
    "EegMastrNummer": "EegMastrNumber",
    "KwkMastrNummer": "ChpMastrNumber",
    "SpeMastrNummer": "StorageMastrNumber",
    "SpeicherMastrNummer": "StorageMastrNumber",
    "BestandsanlageMastrNummer": "LegacyPlantMastrNumber",
    "MastrNummer": "MastrNumber",
    "MastrNummernKombibetrieb": "CombinedOperationMastrNumbers",
    "DatenQuelle": "DataSource",
    "DatumDownload": "DownloadDate",
    "DatumLetzteAktualisierung": "LastUpdateDate",
    "DatumLetzeAktualisierung": "LastUpdateDate",
    "Registrierungsdatum": "RegistrationDate",
    "Inbetriebnahmedatum": "CommissioningDate",
    "GeplantesInbetriebnahmedatum": "PlannedCommissioningDate",
    "DatumEndgueltigeStilllegung": "FinalShutdownDate",
    "DatumBeginnVoruebergehendeStilllegung": "TemporaryShutdownStartDate",
    "DatumWiederaufnahmeBetrieb": "OperationResumptionDate",
    "DatumDesBetreiberwechsels": "OperatorChangeDate",
    "DatumRegistrierungDesBetreiberwechsels": "OperatorChangeRegistrationDate",
    "DatumBaubeginn": "ConstructionStartDate",
    "EinheitBetriebsstatus": "UnitOperationalStatus",
    "EinheitSystemstatus": "UnitSystemStatus",
    "AnlageBetriebsstatus": "PlantOperationalStatus",
    "NameStromerzeugungseinheit": "GenerationUnitName",
    "NameDerTechnischenLokation": "TechnicalLocationName",
    "NetzanschlusspunktBezeichnung": "GridConnectionPointLabel",
    "Bruttoleistung": "GrossCapacity",
    "Nettonennleistung": "NetNominalCapacity",
    "Erzeugungsleistung": "GenerationCapacity",
    "Bundesland": "FederalState",
    "Landkreis": "District",
    "Gemeinde": "Municipality",
    "Gemeindeschluessel": "MunicipalityKey",
    "Gemarkung": "CadastralDistrict",
    "FlurFlurstuecknummern": "CadastralParcelNumbers",
    "Postleitzahl": "PostalCode",
    "Strasse": "Street",
    "Hausnummer": "HouseNumber",
    "Adresszusatz": "AddressSupplement",
    "Ort": "City",
    "Land": "Country",
    "Laengengrad": "Longitude",
    "Breitengrad": "Latitude",
    "Registernummer": "RegisterNumber",
    "RegistergerichtAusland": "ForeignRegisterCourt",
    "Registergericht": "RegisterCourt",
    "Firmenname": "CompanyName",
    "Rechtsform": "LegalForm",
    "Personenart": "PersonType",
    "Marktfunktion": "MarketFunction",
    "Marktrolle": "MarketRole",
    "Behoerde": "Authority",
    "Aktenzeichen": "FileReference",
    "Frist": "Deadline",
    "Art": "Kind",
    "Datum": "Date",
    "Meldedatum": "NotificationDate",
    "Sparte": "Sector",
    "Bezeichnung": "Label",
    "Marktgebiet": "MarketArea",
    "Lokationtyp": "LocationType",
    "Einheittyp": "UnitType",
    "VerknuepfteEinheiten": "LinkedUnits",
    "VerknuepfteEinheit": "LinkedUnit",
    "VerknuepfteErzeugungseinheiten": "LinkedGenerationUnits",
    "Netzanschlusspunkte": "GridConnectionPoints",
    "Speichername": "StorageName",
    "NutzbareSpeicherkapazitaet": "UsableStorageCapacity",
    "Batterietechnologie": "BatteryTechnology",
    "Pumpspeichertechnologie": "PumpedStorageTechnology",
    "AcDcKoppelung": "AcDcCoupling",
    "Nabenhoehe": "HubHeight",
    "Rotordurchmesser": "RotorDiameter",
    "Hersteller": "Manufacturer",
    "HerstellerId": "ManufacturerId",
    "Kuestenentfernung": "DistanceToCoast",
    "Nachtkennzeichen": "NightMarking",
    "ClusterNordsee": "NorthSeaCluster",
    "ClusterOstsee": "BalticSeaCluster",
    "AnzahlModule": "NumberOfModules",
    "ArtDerFlaeche": "AreaType",
    "ArtDerFlaecheIds": "AreaTypeIds",
    "Hauptausrichtung": "MainOrientation",
    "HauptausrichtungNeigungswinkel": "MainOrientationTiltAngle",
    "InAnspruchGenommeneFlaeche": "OccupiedArea",
    "Biomasseart": "BiomassType",
    "Hoechstbemessungsleistung": "MaximumRatedCapacity",
    "ArtDerWasserkraftanlage": "HydroPowerPlantType",
    "ArtDesZuflusses": "InflowType",
    "Ertuechtigung": "Retrofit",
    "Ertuechtigungsart": "RetrofitType",
    "Leistungserhoehung": "CapacityIncrease",
    "WiederinbetriebnahmeDatum": "RecommissioningDate",
    "WeitereBrennstoffe": "AdditionalFuels",
    "WeitererHauptbrennstoff": "AdditionalMainFuel",
    "Energietraeger": "EnergyCarrier",
    "NetzbetreiberpruefungStatus": "GridOperatorReviewStatus",
    "NetzbetreiberpruefungDatum": "GridOperatorReviewDate",
    "Yeic": "Yeic",
    "Id": "Id",
    "RegelzoneNetzanschlusspunkt": "ControlAreaOfGridConnectionPoint",
    "BilanzierungsgebietNetzanschlusspunkt": "BalancingAreaOfGridConnectionPoint",
    "BilanzierungsgebietNetzanschlusspunktId": "BalancingAreaOfGridConnectionPointId",
    "MaximaleEinspeiseleistung": "MaximumFeedInCapacity",
    "MaximaleAusspeiseleistung": "MaximumWithdrawalCapacity",
    "Gasqualitaet": "GasQuality",
    "Messlokation": "MeteringLocation",
    "NochInPlanung": "StillInPlanning",
    "KundenAngeschlossen": "CustomersConnected",
    "GeschlossenesVerteilnetz": "ClosedDistributionGrid",
    "WasserrechtsNummer": "WaterRightNumber",
    "WasserrechtAblaufdatum": "WaterRightExpiryDate",
    "MinderungStromerzeugung": "PowerGenerationReduction",
    "MarktakteurStatus": "MarketActorStatus",
    "BundesnetzagenturBetriebsnummer": "BnetzaOperatingNumber",
    "Marktpartneridentifikationsnummer": "MarketPartnerIdentificationNumber",
    "ArtDerAenderung": "ChangeType",
    "Netzbetreiberzuordnungsaenderungsdatum": "GridOperatorAssignmentChangeDate",
    "RegistrierungsdatumNetzbetreiberzuordnungsaenderung":
        "GridOperatorAssignmentChangeRegistrationDate",
    "NichtVorhandenInMigriertenEinheiten": "NotPresentInMigratedUnits",
    "StrasseNichtGefunden": "StreetNotFound",
    "HausnummerNichtGefunden": "HouseNumberNotFound",
    "AnlagenschluesselEeg": "EegPlantKey",
    "eegAnlagenschluessel": "EegPlantKey",
    "AnlagenkennzifferAnlagenregister": "PlantRegisterIdentifier",
    "Weic": "Weic",
    "Kraftwerksnummer": "PowerPlantNumber",
}

# Morphemes (replace longest first)
MORPH = [
    ("Netzanschlusspunkt", "GridConnectionPoint"),
    ("Netzbetreiber", "GridOperator"),
    ("Anlagenbetreiber", "PlantOperator"),
    ("Stromerzeugungseinheit", "PowerGenerationUnit"),
    ("Erzeugungseinheit", "GenerationUnit"),
    ("Speicherkapazitaet", "StorageCapacity"),
    ("Inbetriebnahme", "Commissioning"),
    ("Stilllegung", "Shutdown"),
    ("Registrierung", "Registration"),
    ("Aktualisierung", "Update"),
    ("Genehmigung", "Permit"),
    ("Bilanzierungsgebiet", "BalancingArea"),
    ("Marktakteur", "MarketActor"),
    ("Bezeichnung", "Label"),
    ("Kapazitaet", "Capacity"),
    ("Leistungsaufnahme", "PowerConsumption"),
    ("Leistungsbegrenzung", "PowerLimitation"),
    ("Leistungserhoehung", "CapacityIncrease"),
    ("Nennleistung", "NominalCapacity"),
    ("Leistung", "Capacity"),
    ("Brennstoff", "Fuel"),
    ("Wechselrichter", "Inverter"),
    ("Spannungsebene", "VoltageLevel"),
    ("Zuschlagsnummer", "AwardNumber"),
    ("Ausschreibung", "Tender"),
    ("Zuschlag", "Award"),
    ("Gebotsmenge", "BidVolume"),
    ("Betriebsstatus", "OperationalStatus"),
    ("Systemstatus", "SystemStatus"),
    ("Betreiberwechsel", "OperatorChange"),
    ("Speicher", "Storage"),
    ("Nummer", "Number"),
    ("Datum", "Date"),
    ("Einheiten", "Units"),
    ("Einheit", "Unit"),
    ("Lokation", "Location"),
    ("Anlage", "Plant"),
    ("Netz", "Grid"),
    ("Flaeche", "Area"),
    ("Hoehe", "Height"),
    ("Anzahl", "Number"),
    ("Technologie", "Technology"),
    ("Verknuepfte", "Linked"),
    ("Geplantes", "Planned"),
    ("Geplante", "Planned"),
    ("Auflagen", "Restrictions"),
    ("Auflage", "Restriction"),
    ("Abschaltung", "Shutdown"),
    ("Pruefung", "Review"),
    ("Meldung", "Notification"),
    ("Zuordnung", "Assignment"),
    ("Aenderung", "Change"),
    ("Art", "Type"),
    ("Name", "Name"),
]


def to_english(col: str) -> str:
    """German MaStR column name -> English identifier (UpperCamelCase)."""
    suffix = ""
    base = col
    if base.endswith("_nv"):
        base, suffix = base[:-3], "NotAvailable"
    if base in WHOLE:
        return WHOLE[base] + suffix
    out = base
    for de, en in MORPH:
        out = out.replace(de, en)
    # remove umlauts/special characters
    out = (out.replace("ae", "ae").replace("oe", "oe").replace("ue", "ue")
              .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
    out = "".join(ch for ch in out if ch.isalnum())
    if out and out[0].islower():
        out = out[0].upper() + out[1:]
    return out + suffix


if __name__ == "__main__":
    import json, sys, os
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    B = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # sources/mastr
    h = json.load(open(os.path.join(B, "data", "zenodo_csv_headers.json"), encoding="utf-8"))
    allc = set()
    for v in h.values():
        allc |= set(v if isinstance(v, list) else v.get("columns", []))
    print(f"{len(allc)} distinct columns\n")
    rest = []
    for c in sorted(allc):
        e = to_english(c)
        # German remnants left?
        if any(x in e for x in ["ung", "keit", "heit", "isch", "lich", "Zu", "Ver", "Ge"]):
            rest.append((c, e))
    print(f"Potentially still German: {len(rest)}")
    for c, e in rest[:40]:
        print(f"   {c:52s} -> {e}")
