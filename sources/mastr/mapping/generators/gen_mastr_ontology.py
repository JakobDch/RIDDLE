# -*- coding: utf-8 -*-
"""Generates the MaStR ontology from the actual CSV headers.

Model:
  - superclass mastr:Unit with the shared columns
  - 8 technology subclasses, aligned to OEO (rdfs:subClassOf OEO_...)
  - dedicated classes for the administrative side (OEO does not cover it)
  - ~348 datatype properties, generated from the column names,
    with a German rdfs:label (the link to the source column)
  - personal-data columns are not modelled
"""
import json, sys, os, re, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # sources/mastr
hdr = json.load(open(os.path.join(BASE, "data", "zenodo_csv_headers.json"), encoding="utf-8"))
cols = {k: (v if isinstance(v, list) else v.get("columns", [])) for k, v in hdr.items()}

def tab(name):
    return name.replace("bnetza_mastr_", "").replace("_raw.csv", "").replace(".csv", "")

cols = {tab(k): v for k, v in cols.items()}

# Scope: electricity generation and administration (gas and consumption excluded)
UNIT_TABS = ["wind", "solar", "biomass", "combustion", "gsgk", "hydro", "storage", "nuclear"]
ADMIN_TABS = ["market_actors", "market_roles", "permit", "grid_connections", "grids",
              "locations_extended", "balancing_area", "storage_units", "retrofit_units",
              "changed_dso_assignment", "deleted_units", "deleted_market_actors"]
KEEP = UNIT_TABS + ADMIN_TABS

# Personal-data columns, excluded
PII = {"MarktakteurVorname", "MarktakteurNachname", "Titel", "Email", "Telefon",
       "Webseite", "Fax", "Kontaktdaten", "KontaktdatenMarktrolle",
       "AndereMarktrollenKontaktdaten", "Personenart_nv"}

# OEO alignment of the technology classes (labels checked against oeo-full.owl)
OEO = "https://openenergyplatform.org/ontology/oeo/OEO_"
ALIGN = {
    "wind":       (OEO + "00000308", "wind energy converting unit / onshore wind farm"),
    "solar":      (OEO + "00000165", "field photovoltaic power plant"),
    "biomass":    (OEO + "00000004", "biogas power plant"),
    "hydro":      (OEO + "00010085", "hydro power unit"),
    "combustion": (OEO + "00240010", "combined heat and power generating unit"),
    "storage":    (OEO + "00230000", "energy storage capacity (storage context)"),
    "gsgk":       (OEO + "00000192", "geothermal power plant"),
    "nuclear":    (OEO + "00020054", "nuclear energy transformation"),
}
# English class names; the German original term is kept as rdfs:label@de.
CLASSNAME = {
    "wind": "WindUnit", "solar": "SolarUnit", "biomass": "BiomassUnit",
    "combustion": "CombustionUnit", "gsgk": "GeothermalMineGasUnit",
    "hydro": "HydroUnit", "storage": "StorageUnit", "nuclear": "NuclearUnit",
}
CLASSLABEL_DE = {
    "WindUnit": "Windeinheit", "SolarUnit": "Solareinheit",
    "BiomassUnit": "Biomasseeinheit", "CombustionUnit": "Verbrennungseinheit",
    "GeothermalMineGasUnit": "Geothermie-/Grubengas-Einheit",
    "HydroUnit": "Wassereinheit", "StorageUnit": "Speichereinheit",
    "NuclearUnit": "Kerneinheit", "Unit": "Einheit",
    "MarketActor": "Marktakteur", "MarketRole": "Marktrolle",
    "Permit": "Genehmigung", "GridConnectionPoint": "Netzanschlusspunkt",
    "Grid": "Netz", "Location": "Lokation", "BalancingArea": "Bilanzierungsgebiet",
    "StoragePlant": "Speicheranlage", "Retrofit": "Ertuechtigung",
    "GridOperatorReassignment": "Netzbetreiberwechsel",
    "DeletedUnit": "Geloeschte Einheit", "DeletedMarketActor": "Geloeschter Marktakteur",
}
ADMIN_CLASS = {
    "market_actors": ("MarketActor", "Operator or other actor registered in MaStR"),
    "market_roles": ("MarketRole", "Role of a market actor (e.g. plant operator, grid operator)"),
    "permit": ("Permit", "Official permit issued for a plant"),
    "grid_connections": ("GridConnectionPoint", "Point at which a location connects to a grid"),
    "grids": ("Grid", "Electricity or gas grid operated by a grid operator"),
    "locations_extended": ("Location", "Technical location grouping units and grid connection points"),
    "balancing_area": ("BalancingArea", "Balancing area of a grid connection point"),
    "storage_units": ("StoragePlant", "Storage plant (plant perspective, not unit perspective)"),
    "retrofit_units": ("Retrofit", "Retrofit or capacity increase of an EEG plant"),
    "changed_dso_assignment": ("GridOperatorReassignment", "Change of grid operator assignment"),
    "deleted_units": ("DeletedUnit", "Unit deleted from the register"),
    "deleted_market_actors": ("DeletedMarketActor", "Market actor deleted from the register"),
}

unit_sets = {t: set(c for c in cols[t] if c not in PII) for t in UNIT_TABS if t in cols}
# shared = in >= 6 of the 8 unit tables (not strictly all, see MODELING.md)
cnt = collections.Counter()
for t, s in unit_sets.items():
    cnt.update(s)
COMMON = {c for c, n in cnt.items() if n >= 6}
SPECIFIC = {t: sorted(s - COMMON) for t, s in unit_sets.items()}

# Foreign-key columns -> ObjectProperties instead of DatatypeProperties
# The columns 'Anlagenbetreiber' and 'Marktrolle' yield datatype properties of the
# same name, so the object properties need different names; a term that is both an
# object and a datatype property makes Ontop abort ("DataProperty not found").
FK = {
    "AnlagenbetreiberMastrNummer": ("operatedBy", "MarketActor"),
    "AltAnlagenbetreiberMastrNummer": ("formerlyOperatedBy", "MarketActor"),
    "NetzbetreiberMastrNummer": ("hasGridOperator", "MarketActor"),
    "LokationMastrNummer": ("hasLocation", "Location"),
    "GenMastrNummer": ("hasPermit", "Permit"),
    "NetzanschlusspunktMastrNummer": ("hasGridConnectionPoint", "GridConnectionPoint"),
    "NetzMastrNummer": ("belongsToGrid", "Grid"),
    "MarktakteurMastrNummer": ("belongsToMarketActor", "MarketActor"),
    "EinheitMastrNummer": None,   # is the primary key of the unit
    "MastrNummer": None,
}

MASTR = "https://marktstammdatenregister.de/ontology/"
DATA = "https://marktstammdatenregister.de/data/"


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mastr_terms import to_english
try:
    from mastr_manual_terms import MANUAL
except ImportError:
    MANUAL = {}


def english(col):
    """German column name -> English identifier."""
    if col in MANUAL:
        return MANUAL[col]
    if col.endswith("_nv") and col[:-3] in MANUAL:
        return MANUAL[col[:-3]] + "NotAvailable"
    return to_english(col)


def prop_name(col):
    """Column name -> English property name with 'has' prefix."""
    e = english(col)
    return "has" + e[0].upper() + e[1:]


ACRONYMS = {"Eeg", "Chp", "Kwk", "Mastr", "Bnetza", "Ags", "Nace", "Mw", "Kw", "Dr",
            "Dv", "Nb", "Ac", "Dc", "Id", "Ids", "Yeic", "Weic", "Ablav", "Iso"}


def humanize(name):
    """CamelCase -> readable English label.

    'hasGrossCapacity' -> 'has gross capacity'
    'hasEegMastrNumber' -> 'has EEG MaStR number'   (acronyms stay recognisable)
    """
    parts = re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", name)
    out = []
    for p in parts:
        if p in ACRONYMS:
            out.append("MaStR" if p == "Mastr" else p.upper())
        else:
            out.append(p.lower())
    return " ".join(out)


def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


out = []
w = out.append

w("@prefix owl:   <http://www.w3.org/2002/07/owl#> .")
w("@prefix rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .")
w("@prefix rdfs:  <http://www.w3.org/2000/01/rdf-schema#> .")
w("@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .")
w("@prefix skos:  <http://www.w3.org/2004/02/skos/core#> .")
w(f"@prefix mastr: <{MASTR}> .")
w(f"@prefix oeo:   <https://openenergyplatform.org/ontology/oeo/> .")
w("")
w("# " + "=" * 74)
w("# Marktstammdatenregister (MaStR) Ontology")
w("# " + "=" * 74)
w("# Generated from the actual column headers of the Zenodo export (2025-02-09).")
w("#")
w("# Structure:")
w("#   - mastr:Unit as superclass carrying the columns that occur in >= 6 of the")
w("#     8 unit tables (address, capacity, operational status, operator, ...)")
w("#   - 8 technology subclasses for the technology-specific columns.")
w("#     gsgk and nuclear have NO exclusive columns (they are proper subsets).")
w("#   - dedicated classes for the administrative side: the Open Energy Ontology")
w("#     (OEO) covers technology very well but administration hardly at all.")
w("#   - alignment to OEO via rdfs:subClassOf, so the link to the energy-domain")
w("#     ontology standard is preserved.")
w("#")
w("# Why dedicated datatype properties:")
w("#   OEO has 2107 classes but only 8 datatype properties, and those cover")
w("#   metadata (has doi / has uuid). For the 348 data columns it offers no")
w("#   attachment points. ORIONT (93 classes, 2 datatype properties) is in the")
w("#   same situation and is extended the same way: own properties.")
w("#")
w("# Language policy: identifiers and comments are English. The original German")
w("#   column name is retained as rdfs:label@de and skos:notation, since it is")
w("#   the link to the source data.")
w("#")
w("# GDPR: personal-data columns (first name, surname, email, phone, ...) are")
w("#   not modelled and not mapped.")
w("# " + "=" * 74)
w("")
w(f"<{MASTR.rstrip('/')}>")
w("    a owl:Ontology ;")
w('    rdfs:label "German Core Energy Market Data Register (MaStR) Ontology"@en ;')
w('    rdfs:label "Marktstammdatenregister-Ontologie"@de ;')
w('    rdfs:comment """Models the electricity-generation part and the')
w('administrative structure of the German Core Energy Market Data Register')
w('(Marktstammdatenregister, MaStR) operated by the Federal Network Agency')
w('(Bundesnetzagentur). Technology classes are aligned to the Open Energy')
w('Ontology (OEO)."""@en .')
w("")

w("# " + "-" * 74)
w("# 1. UNITS")
w("# " + "-" * 74)
w("")
w("mastr:Unit")
w("    a owl:Class ;")
w('    rdfs:label "Unit"@en ;')
w('    rdfs:label "Einheit"@de ;')
w('    rdfs:comment """An electricity generation or storage unit registered in')
w('MaStR. Superclass of all technologies; carries the shared characteristics')
w('(site, capacity, operational status, operator)."""@en .')
w("")

for t in UNIT_TABS:
    if t not in cols:
        continue
    cn = CLASSNAME[t]
    oeo_uri, oeo_lbl = ALIGN[t]
    w(f"mastr:{cn}")
    w("    a owl:Class ;")
    w("    rdfs:subClassOf mastr:Unit ;")
    w(f"    rdfs:subClassOf <{oeo_uri}> ;   # OEO: {oeo_lbl}")
    w(f'    rdfs:label "{esc(humanize(cn).capitalize())}"@en ;')
    if cn in CLASSLABEL_DE:
        w(f'    rdfs:label "{CLASSLABEL_DE[cn]}"@de ;')
    n_spec = len(SPECIFIC.get(t, []))
    w(f'    rdfs:comment "MaStR source table \'{t}\' ({len(cols[t])} columns, '
      f'{n_spec} technology-specific)."@en .')
    w("")

w("# " + "-" * 74)
w("# 2. ADMINISTRATIVE SIDE (not covered by OEO)")
w("# " + "-" * 74)
w("")
for t in ADMIN_TABS:
    if t not in cols:
        continue
    cn, desc = ADMIN_CLASS[t]
    w(f"mastr:{cn}")
    w("    a owl:Class ;")
    w(f'    rdfs:label "{esc(humanize(cn).capitalize())}"@en ;')
    if cn in CLASSLABEL_DE:
        w(f'    rdfs:label "{CLASSLABEL_DE[cn]}"@de ;')
    w(f'    rdfs:comment "{esc(desc)} (MaStR source table \'{t}\', '
      f'{len(cols[t])} columns)."@en .')
    w("")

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

w("# " + "-" * 74)
w("# 3. OBJECT PROPERTIES (foreign keys)")
w("# " + "-" * 74)
w("")
seen_op = set()
for colname, spec in FK.items():
    if spec is None:
        continue
    pname, rng = spec
    if pname in seen_op or pname in EMPTY_IN_EXPORT:
        continue
    seen_op.add(pname)
    doms = sorted({CLASSNAME.get(t, ADMIN_CLASS.get(t, (None,))[0])
                   for t in KEEP if t in cols and colname in cols[t]})
    doms = [d for d in doms if d]
    w(f"mastr:{pname}")
    w("    a owl:ObjectProperty ;")
    if len(doms) == 1:
        w(f"    rdfs:domain mastr:{doms[0]} ;")
    w(f"    rdfs:range mastr:{rng} ;")
    w(f'    rdfs:label "{esc(humanize(pname))}"@en ;')
    w(f'    skos:notation "{esc(colname)}" ;')
    w(f'    rdfs:comment "Derived from MaStR source column \'{colname}\'."@en .')
    w("")

w("mastr:gridConnectionPointLocation")
w("    a owl:ObjectProperty ;")
w("    rdfs:domain mastr:GridConnectionPoint ;")
w("    rdfs:range mastr:Location ;")
w('    rdfs:label "location of the grid connection point"@en ;')
w('    skos:notation "LokationMastrNummer" ;')
w('    rdfs:comment """The location (technical site) served by the grid connection point."""@en .')
w("")

# unit <-> location reverse direction
w("mastr:hasUnit")
w("    a owl:ObjectProperty ;")
w("    rdfs:domain mastr:Location ;")
w("    rdfs:range mastr:Unit ;")
w("    owl:inverseOf mastr:hasLocation ;")
w('    rdfs:label "has unit"@en .')
w("")
w("mastr:performsMarketRole")
w("    a owl:ObjectProperty ;")
w("    rdfs:domain mastr:MarketActor ;")
w("    rdfs:range mastr:MarketRole ;")
w('    rdfs:label "performs market role"@en ;')
w('    rdfs:comment """Property name chosen to avoid a clash with the identically named source data column."""@en .')
w("")

w("# " + "-" * 74)
w("# 4. DATATYPE PROPERTIES")
w("# " + "-" * 74)
w("# One property per distinct column name. The German column name is kept")
w("# as rdfs:label.")
w("")

# Type heuristic from the column name, identical to the one in gen_mastr_sql_r2rml.py;
# diverging types between ontology and mapping make Ontop abort with
# MappingOntologyMismatchException.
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

def xsd_type(c):
    lc = c.lower()
    if c in TEXT_COLS:
        return "xsd:string"
    if c in BOOL_COLS:
        return "xsd:boolean"
    if c.endswith("_nv") or lc.startswith("ist") or lc.endswith(
            ("pflichtig", "vorhanden", "gefunden", "regelbar", "angeschlossen")):
        return "xsd:boolean"
    if "datum" in lc or lc.endswith("date") or "letzteaktualisierung" in lc or "frist" in lc:
        return "xsd:dateTime"
    if any(k in lc for k in ["leistung", "kapazitaet", "hoehe", "durchmesser",
                             "grad", "entfernung", "anzahl", "flaeche", "winkel", "spannung"]):
        return "xsd:decimal"
    return "xsd:string"

# Primary key per table: these columns are also emitted as datatype properties
# (the MaStR number must be queryable in the graph), although they are in FK or
# contained in the subject IRI.
PK_OF_TAB = {
    **{t: "EinheitMastrNummer" for t in UNIT_TABS},
    "market_actors": "MastrNummer", "market_roles": "MastrNummer",
    "permit": "GenMastrNummer", "grid_connections": "NetzanschlusspunktMastrNummer",
    "grids": "MastrNummer", "locations_extended": "MastrNummer",
    "balancing_area": "Id", "storage_units": "MastrNummer", "retrofit_units": "Id",
    "deleted_units": "EinheitMastrNummer",
    "deleted_market_actors": "MarktakteurMastrNummer",
}

allcols = {}
for t in KEEP:
    if t not in cols:
        continue
    owner = CLASSNAME.get(t) or ADMIN_CLASS.get(t, (None,))[0]
    pk = PK_OF_TAB.get(t)
    for c in cols[t]:
        if c in PII:
            continue
        if c in FK and c != pk:
            continue
        allcols.setdefault(c, set()).add(owner)

# Several source columns can map to the same property name (e.g. the
# market_actors typo 'DatumLetzeAktualisierung' and 'DatumLetzteAktualisierung'
# -> hasLastUpdateDate). The domain is computed over all columns of a
# property, otherwise the first column's owner becomes the domain and Ontop types
# every subject of the property with it (e.g. every unit, permit, location, ...
# as mastr:MarketActor).
owners_of_prop = {}
for c in allcols:
    owners_of_prop.setdefault(prop_name(c), set()).update(x for x in allcols[c] if x)

for c in sorted(allcols):
    pn = prop_name(c)
    if pn in EMPTY_IN_EXPORT:
        continue
    owners = sorted(owners_of_prop[pn])
    w(f"mastr:{pn}")
    w("    a owl:DatatypeProperty ;")
    # set domain only if unambiguous; otherwise omit it (Ontop does not need it)
    if len(owners) == 1:
        w(f"    rdfs:domain mastr:{owners[0]} ;")
    elif set(owners) <= set(CLASSNAME.values()):
        w("    rdfs:domain mastr:Unit ;")
    w(f"    rdfs:range {xsd_type(c)} ;")
    w(f'    rdfs:label "{esc(humanize(pn))}"@en ;')
    w(f'    rdfs:label "{esc(c)}"@de ;')
    w(f'    skos:notation "{esc(c)}" ;')
    w(f'    rdfs:comment "Maps MaStR source column \'{esc(c)}\'."@en .')
    w("")

path = os.path.join(BASE, "ontology", "mastr.ttl")
open(path, "w", encoding="utf-8").write("\n".join(out))
print(f"written: {path}")
print(f"  unit classes      : {len(UNIT_TABS)} + 1 superclass")
print(f"  admin classes     : {len(ADMIN_TABS)}")
print(f"  ObjectProperties : {len(seen_op)+2}")
print(f"  DatatypeProperties: {len(allcols)}")
print(f"  shared columns (>=6 unit tables): {len(COMMON)}")
for t in UNIT_TABS:
    if t in SPECIFIC:
        print(f"     {t:11s} exclusive: {len(SPECIFIC[t])}")
