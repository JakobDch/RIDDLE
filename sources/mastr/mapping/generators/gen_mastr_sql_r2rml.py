# -*- coding: utf-8 -*-
"""Generates schema.sql and the R2RML mapping for MaStR from the actual headers."""
import json, sys, os, re, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # sources/mastr
hdr = json.load(open(os.path.join(BASE, "data", "zenodo_csv_headers.json"), encoding="utf-8"))
cols = {k.replace("bnetza_mastr_", "").replace("_raw.csv", "").replace(".csv", ""):
        (v if isinstance(v, list) else v.get("columns", [])) for k, v in hdr.items()}

UNIT_TABS = ["wind", "solar", "biomass", "combustion", "gsgk", "hydro", "storage", "nuclear"]
ADMIN_TABS = ["market_actors", "market_roles", "permit", "grid_connections", "grids",
              "locations_extended", "balancing_area", "storage_units", "retrofit_units",
              "changed_dso_assignment", "deleted_units", "deleted_market_actors"]
KEEP = UNIT_TABS + ADMIN_TABS

PII = {"MarktakteurVorname", "MarktakteurNachname", "Titel", "Email", "Telefon",
       "Webseite", "Fax", "Kontaktdaten", "KontaktdatenMarktrolle",
       "AndereMarktrollenKontaktdaten", "Personenart_nv"}

CLASSNAME = {"wind": "WindUnit", "solar": "SolarUnit", "biomass": "BiomassUnit",
             "combustion": "CombustionUnit", "gsgk": "GeothermalMineGasUnit",
             "hydro": "HydroUnit", "storage": "StorageUnit", "nuclear": "NuclearUnit"}
ADMIN_CLASS = {"market_actors": "MarketActor", "market_roles": "MarketRole",
               "permit": "Permit", "grid_connections": "GridConnectionPoint",
               "grids": "Grid", "locations_extended": "Location",
               "balancing_area": "BalancingArea", "storage_units": "StoragePlant",
               "retrofit_units": "Retrofit",
               "changed_dso_assignment": "GridOperatorReassignment",
               "deleted_units": "DeletedUnit",
               "deleted_market_actors": "DeletedMarketActor"}

# primary key per table
PK = {
    **{t: "EinheitMastrNummer" for t in UNIT_TABS},
    "market_actors": "MastrNummer", "market_roles": "MastrNummer",
    "permit": "GenMastrNummer", "grid_connections": "NetzanschlusspunktMastrNummer",
    "grids": "MastrNummer", "locations_extended": "MastrNummer",
    "balancing_area": "Id", "storage_units": "MastrNummer",
    "retrofit_units": "Id", "changed_dso_assignment": None,
    "deleted_units": "EinheitMastrNummer", "deleted_market_actors": "MarktakteurMastrNummer",
}

# Keep names identical to gen_mastr_ontology.py (see the comment there on
# the collisions with the identically named data columns).
FK = {
    "AnlagenbetreiberMastrNummer": ("operatedBy", "actor"),
    "AltAnlagenbetreiberMastrNummer": ("formerlyOperatedBy", "actor"),
    "NetzbetreiberMastrNummer": ("hasGridOperator", "actor"),
    "LokationMastrNummer": ("hasLocation", "location"),
    "GenMastrNummer": ("hasPermit", "permit"),
    "NetzanschlusspunktMastrNummer": ("hasGridConnectionPoint", "gridconnection"),
    "NetzMastrNummer": ("belongsToGrid", "grid"),
    "MarktakteurMastrNummer": ("belongsToMarketActor", "actor"),
}
IRI_SEG = {"actor": "actor", "location": "location", "permit": "permit",
           "gridconnection": "gridconnection", "grid": "grid"}

MASTR = "https://marktstammdatenregister.de/ontology/"
DATA = "https://marktstammdatenregister.de/data/"


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mastr_terms import to_english
try:
    from mastr_manual_terms import MANUAL
except ImportError:
    MANUAL = {}


def english(col):
    if col in MANUAL:
        return MANUAL[col]
    if col.endswith("_nv") and col[:-3] in MANUAL:
        return MANUAL[col[:-3]] + "NotAvailable"
    return to_english(col)


def prop_name(c):
    e = english(c)
    return "has" + e[0].upper() + e[1:]

def sqlcol(c):
    """Column name -> SQL identifier: the German original name in snake_case with umlauts
    transliterated, so that the schema mirrors the source; only ontology and R2RML are English.
    """
    s = c.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    s = re.sub(r"(?<!^)(?=[A-Z])", "_", s).lower()
    s = re.sub(r"[^a-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > 60:
        s = s[:60].rstrip("_")
    return s

# Boolean source columns (values True/False or 0/1) that the name heuristic
# does not recognise (e.g. 'spannung'/'leistung' -> NUMERIC).
BOOL_COLS = {
    'AnlageIstImKombibetrieb',
    'AnschlussAnHoechstOderHochSpannung',
    'AuflageAbschaltungLeistungsbegrenzung',
    'AuflagenAbschaltungEiswurf',
    'AuflagenAbschaltungSchallimmissionsschutzNachts',
    'AuflagenAbschaltungSchallimmissionsschutzTagsueber',
    'AuflagenAbschaltungSchattenwurf',
    'AuflagenAbschaltungSonstige',
    'AuflagenAbschaltungTierschutz',
    'AusschliesslicheVerwendungBiomasse',
    'AusschliesslicheVerwendungImKombibetrieb',
    'AusschreibungZuschlag',
    'AusschreibungZuschlag_kwk',
    'BestandteilGrenzkraftwerk',
    'BiogasInanspruchnahmeFlexiPraemie',
    'BiogasLeistungserhoehung',
    'Buergerenergie',
    'FernsteuerbarkeitDv',
    'FernsteuerbarkeitNb',
    'GeschlossenesVerteilnetz',
    'KundenAngeschlossen',
    'MinderungStromerzeugung',
    'Nachtkennzeichen',
    'NichtVorhandenInMigriertenEinheiten',
    'NichtVorhandenInMigriertenEinheiten_extended',
    'Notstromaggregat',
    'PilotAnlage',
    'PrototypAnlage',
    'Rotorblattenteisungssystem',
    'EinheitlicheAusrichtungUndNeigungswinkel',
}

# Text columns whose names trigger the numeric heuristic ('spannung', 'leistung',
# 'winkel', 'flaeche'); their values are labels such as "Niederspannung ...",
# "Ja, auf 70%", "20 - 40 Grad" (as NUMERIC every value would be lost).
TEXT_COLS = {'Spannungsebene', 'Leistungsbegrenzung', 'HauptausrichtungNeigungswinkel',
             'NebenausrichtungNeigungswinkel', 'ArtDerFlaecheIds'}

# Properties whose source columns are empty in every row of the open-MaStR export
# 2025-02-09 (all 20 tables, incl. solar, storage, grid_connections).
# They are neither declared nor mapped; the SQL schema keeps
# the columns because it mirrors the source. List: MODELING.md.
EMPTY_IN_EXPORT = set([
 "formerlyOperatedBy",
 "hasAreaType",
 "hasBlackStartCapability",
 "hasChangeType",
 "hasDateOfEndOfTemporaryShutdown",
 "hasDateOfTransferToReserve",
 "hasEegTenderAward",
 "hasEndOfActivityNotAvailable",
 "hasExistingPlantMastrNumberBasic",
 "hasGaussKruegerEasting",
 "hasGaussKruegerNorthing",
 "hasGenerationCapacity",
 "hasGridOperator",
 "hasGridOperatorAssignments",
 "hasGridOperatorAssignments1",
 "hasGridOperatorAssignments2",
 "hasGridOperatorAssignments3",
 "hasIslandOperationCapability",
 "hasLegacyPlantMastrNumber",
 "hasLinkedGenerationUnits",
 "hasLinkedUnitsChp",
 "hasManufacturerId",
 "hasMeterNumber",
 "hasName",
 "hasNotificationDate",
 "hasNotificationDateChp",
 "hasNotificationDateEeg",
 "hasNotificationDatePermit",
 "hasOccupiedAgriculturallyUsedArea",
 "hasPlantOperationalStatusChp",
 "hasPlantOperator",
 "hasPowerConsumptionDuringCharging",
 "hasPrequalifiedForBalancingEnergy",
 "hasProportionalAuthorizedUsers",
 "hasRemoteControllabilityDr",
 "hasRetrofit",
 "hasSharedInverterWithStorage",
 "hasSiteDescription",
 "hasTenantElectricityRegistrationDate",
 "hasUnitKind",
 "hasUtmEast",
 "hasUtmNorth",
 "hasUtmZone"
])

def xsd_type(c):
    lc = c.lower()
    if c in TEXT_COLS:
        return "xsd:string", "TEXT"
    if c in BOOL_COLS:
        return "xsd:boolean", "BOOLEAN"
    if c.endswith("_nv") or lc.startswith("ist") or lc.endswith(
            ("pflichtig", "vorhanden", "gefunden", "regelbar", "angeschlossen")):
        return "xsd:boolean", "BOOLEAN"
    if "datum" in lc or lc.endswith("date") or "letzteaktualisierung" in lc or "frist" in lc:
        return "xsd:dateTime", "TIMESTAMPTZ"
    if any(k in lc for k in ["leistung", "kapazitaet", "hoehe", "durchmesser",
                             "grad", "entfernung", "anzahl", "flaeche", "winkel", "spannung"]):
        return "xsd:decimal", "NUMERIC(20,6)"
    return "xsd:string", "TEXT"

# schema.sql
sql = []
sql.append("-- " + "=" * 74)
sql.append("-- German Core Energy Market Data Register (MaStR) — target schema for Ontop")
sql.append("-- " + "=" * 74)
sql.append("-- Scope: electricity generation + administration. Gas and consumption")
sql.append("-- tables are omitted (this halves the size).")
sql.append("--")
sql.append("-- The Zenodo CSVs are already flat -> 1:1 mapping, no normalisation.")
sql.append("-- Column names keep the original German identifiers (snake_case, umlauts")
sql.append("-- transliterated). The schema mirrors the source data as it is; only the")
sql.append("-- semantic layer (ontology + R2RML) is English. The R2RML mapping links the two.")
sql.append("--")
sql.append("-- GDPR: personal-data columns are not included:")
sql.append("--   " + ", ".join(sorted(PII)))
sql.append("-- " + "=" * 74)
sql.append("")

colmap = {}   # (tab, origcol) -> sqlcol
for t in KEEP:
    if t not in cols:
        continue
    sql.append(f"-- {t}: {len([c for c in cols[t] if c not in PII])} columns")
    sql.append(f"CREATE TABLE mastr_{t} (")
    lines = []
    used = set()
    for c in cols[t]:
        if c in PII:
            continue
        sc = sqlcol(c)
        base, k = sc, 2
        while sc in used:
            sc = f"{base}_{k}"; k += 1
        used.add(sc)
        colmap[(t, c)] = sc
        _, sqltype = xsd_type(c)
        lines.append(f"    {sc:62s} {sqltype}")
    sql.append(",\n".join(lines))
    sql.append(");")
    pk = PK.get(t)
    if pk and (t, pk) in colmap:
        sql.append(f"CREATE INDEX idx_{t}_pk ON mastr_{t} ({colmap[(t,pk)]});")
    for fkcol in FK:
        if (t, fkcol) in colmap:
            sql.append(f"CREATE INDEX idx_{t}_{colmap[(t,fkcol)][:24]} "
                       f"ON mastr_{t} ({colmap[(t,fkcol)]});")
    sql.append("")

open(os.path.join(BASE, "mapping", "schema.sql"), "w", encoding="utf-8").write("\n".join(sql))
print("schema.sql written:", len([t for t in KEEP if t in cols]), "tables")

# R2RML
m = []
w = m.append
w("@prefix rr:    <http://www.w3.org/ns/r2rml#> .")
w("@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .")
w("@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .")
w(f"@prefix mastr: <{MASTR}> .")
w("")
w("# " + "=" * 74)
w("# R2RML: German Core Energy Market Data Register (MaStR) -> mastr: ontology")
w("# " + "=" * 74)
w("# Source : mapping/schema.sql (1:1 from the Zenodo CSVs)")
w("# Target : ontology/mastr.ttl (technology classes aligned to OEO)")
w("# Engine : Ontop (PostgreSQL)")
w("#")
w("# Note: ontology terms are English, but the SQL columns referenced below keep")
w("# the original German identifiers, because the schema mirrors the source data.")
w("# This mapping is exactly the bridge between the two.")
w("#")
w("# IRI strategy")
w("#   Unit                .../data/unit/{technology}/{einheit_mastr_nummer}  (wind, solar, biomass, combustion, gsgk, hydro, storage, nuclear; deleted)")
w("#   MarketActor         .../data/actor/{mastr_nummer}     <- link to gleif_l1")
w("#   Location            .../data/location/{mastr_nummer}")
w("#   Permit              .../data/permit/{gen_mastr_nummer}")
w("#   GridConnectionPoint .../data/gridconnection/{...}")
w("#   Grid                .../data/grid/{mastr_nummer}")
w("#")
w("# Link to gleif_l1: mastr_market_actors.registernummer + registergericht")
w("#   correspond to gleif_l1.ra_entity_id + ra_id. GLEIF stores German company")
w("#   register numbers verbatim, e.g. 'HRB 3832'. The mapping from register")
w("#   court to GLEIF RA code is not part of this mapping.")
w("# " + "=" * 74)
w("")

def obj_for(t, c, is_pk=False):
    """Returns the predicateObjectMap lines for a column.

    The primary key (is_pk) is always emitted as a datatype property, never as an object
    property; otherwise e.g. permit.GenMastrNummer would point to itself instead of
    carrying the number.
    """
    sc = colmap[(t, c)]
    if c in FK and not is_pk:
        pname, seg = FK[c]
        if pname in EMPTY_IN_EXPORT:
            return None
        if t == "grid_connections" and pname == "hasLocation":
            # hasLocation's inverse hasUnit has range mastr:Unit and would type
            # every grid connection point as a unit
            pname = "gridConnectionPointLocation"
        return (f"    rr:predicateObjectMap [\n"
                f"        rr:predicate mastr:{pname} ;\n"
                f"        rr:objectMap [ rr:template \"{DATA}{IRI_SEG[seg]}/{{{sc}}}\" ]\n"
                f"    ] ;")
    dt, _ = xsd_type(c)
    if prop_name(c) in EMPTY_IN_EXPORT:
        return None
    if (t, c) == ("storage", "EegAnlagenschluessel"):
        # empty in every row; the EEG key of storage units is in AnlagenschluesselEeg
        # (same property hasEegPlantKey -> would be a second POM of one predicate)
        return None
    return (f"    rr:predicateObjectMap [\n"
            f"        rr:predicate mastr:{prop_name(c)} ;\n"
            f"        rr:objectMap [ rr:column \"{sc}\" ; rr:datatype {dt} ]\n"
            f"    ] ;")

IRI_OF_TAB = {
    # one IRI template per technology (data/unit/<tech>/<nr>): Ontop then answers
    # a query on one technology from its own table instead of the union of all eight
    **{t: (f"unit/{t}", "EinheitMastrNummer") for t in UNIT_TABS},
    "market_actors": ("actor", "MastrNummer"),
    "market_roles": ("marketrole", "MastrNummer"),
    "permit": ("permit", "GenMastrNummer"),
    "grid_connections": ("gridconnection", "NetzanschlusspunktMastrNummer"),
    "grids": ("grid", "MastrNummer"),
    "locations_extended": ("location", "MastrNummer"),
    "balancing_area": ("balancingarea", "Id"),
    "storage_units": ("storageplant", "MastrNummer"),
    "retrofit_units": ("retrofit", "Id"),
    "deleted_units": ("unit/deleted", "EinheitMastrNummer"),
    "deleted_market_actors": ("actor", "MarktakteurMastrNummer"),
}

n_tm = 0
for t in KEEP:
    if t not in cols or t not in IRI_OF_TAB:
        continue
    seg, pkcol = IRI_OF_TAB[t]
    if (t, pkcol) not in colmap:
        continue
    pk_sql = colmap[(t, pkcol)]
    cls = CLASSNAME.get(t) or ADMIN_CLASS.get(t)
    w("# " + "-" * 74)
    w(f"# {t}  ->  mastr:{cls}")
    w("# " + "-" * 74)
    w(f"<#{t.title().replace('_','')}Map>")
    w(f'    rr:logicalTable [ rr:tableName "mastr_{t}" ] ;')
    w("")
    w("    rr:subjectMap [")
    w(f'        rr:template "{DATA}{seg}/{{{pk_sql}}}" ;')
    w(f"        rr:class mastr:{cls}")
    w("    ] ;")
    w("")
    for c in cols[t]:
        if c in PII:
            continue
        if (t, c) not in colmap:
            continue
        # The primary key is part of the subject IRI and is also emitted as a datatype
        # property, so that the MaStR number (the link to the source data) is queryable.
        pom = obj_for(t, c, is_pk=(c == pkcol))
        if pom:
            w(pom)
    lblcol = None
    for cand in ["NameStromerzeugungseinheit", "Firmenname", "Bezeichnung",
                 "NameDerTechnischenLokation", "NetzanschlusspunktBezeichnung",
                 "Speichername", "Aktenzeichen"]:
        if (t, cand) in colmap:
            lblcol = colmap[(t, cand)]; break
    if lblcol:
        w("    rr:predicateObjectMap [")
        w("        rr:predicate rdfs:label ;")
        w(f'        rr:objectMap [ rr:column "{lblcol}" ; rr:datatype xsd:string ]')
        w("    ] ;")
    # last semicolon -> full stop
    for i in range(len(m) - 1, -1, -1):
        if m[i].endswith(" ;"):
            m[i] = m[i][:-2] + " ."
            break
    w("")
    n_tm += 1

# Three hand-written TriplesMaps are appended at the end of mastr.r2rml.ttl
# (<#ChangedDsoAssignmentMap>, <#ChangedDsoAssignmentUnitMap> (mastr:reassignedUnit
# through the view mastr_reassigned_unit), <#ActorMarketRoleMap>); append them
# again after regenerating.
open(os.path.join(BASE, "mapping", "mastr.r2rml.ttl"), "w", encoding="utf-8").write("\n".join(m))
print(f"mastr.r2rml.ttl written: {n_tm} TriplesMaps")
json.dump({f"{t}|{c}": v for (t, c), v in colmap.items()},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mastr_colmap.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("column mapping saved.")
