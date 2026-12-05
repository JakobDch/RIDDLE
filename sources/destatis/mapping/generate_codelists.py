# -*- coding: utf-8 -*-
"""Generates the SKOS code lists of the destatis cube from the loaded data.

The GENESIS flat CSV ships the codes and the German labels (columns
``*_attribute_code`` / ``*_attribute_label``), so the code lists are generated
from the data, not typed.

Four schemes are generated:
  codelist_energy_carrier.ttl  46 energy carriers (+ INSGESAMT)  -- the anchor
  codelist_measure.ttl          6 Merkmale = the measure dimension
  codelist_country.ttl            10 partner countries of the trade table
  codelist_month.ttl           12 months

plus three relational code lists for the mapping (Ontop does not serve the
SKOS annotations of the TTL files; rationale in schema.sql):
  codelist_energietraeger   46 rows (label_de, label_en, SIEC, mastr)
  codelist_merkmal           6 rows (label_de, label_en, unit)
  codelist_country          10 rows (label_de, label_en)

Federation anchor: every destatis energy carrier gets, where defensible,
  (a) skos:closeMatch to the SIEC concept of `eurostat`
      (https://ec.europa.eu/eurostat/vocab/siec/{CODE}) and
  (b) skos:closeMatch to the matching `mastr` technology class
      (https://marktstammdatenregister.de/ontology/{Class}).

closeMatch, not exactMatch, because the three classifications are not
congruent: destatis surveys the grid operators (feeding-in installations),
SIEC classifies energy products, mastr registers installations by design
type. exactMatch would also chain transitively across the classifications.

mastr carries the energy carrier only as a string attribute
(mastr:hasEnergyCarrier), so only its eight technology classes
(mastr:SolarUnit, mastr:WindUnit, ...) can serve as anchors, and several
destatis carriers point to the same class (all coal types ->
mastr:CombustionUnit).
"""
import os
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONT = os.path.join(BASE, "ontology")
DSN = dict(host="127.0.0.1", port=55432, dbname="destatis",
           user="riddle", password="riddle")

DS = "https://www-genesis.destatis.de/vocab"
SIEC = "https://ec.europa.eu/eurostat/vocab/siec"
MASTR = "https://marktstammdatenregister.de/ontology"

# Crosswalk destatis energy carrier -> (SIEC code, mastr class), checked by
# hand against the SIEC code list of `eurostat` (codelist_siec.ttl) and the
# technology classes of the `mastr` ontology. None = no defensible
# counterpart; then no edge is generated.
CROSSWALK = {
    # Renewables
    "PHOTO-01":    ("RA420",  "SolarUnit"),        # Photovoltaik
    "SOLTH-01":    ("RA410",  "SolarUnit"),        # Solarthermie
    "WIND-01":     ("RA300",  "WindUnit"),         # Windkraft (onshore + offshore)
    "WAS-LF-01":   ("RA110",  "HydroUnit"),        # Laufwasser
    "WAS-SP-01":   ("RA110",  "HydroUnit"),        # Speicherwasser (without pumping
                                                   #  -> SIEC "Pure hydro power")
    "WAS-PSP-02":  ("RA120",  "StorageUnit"),      # Pumpspeicher m. nat. Zufluss
                                                   #  -> SIEC "Mixed hydro power";
                                                   #  a storage unit in the MaStR
                                                   #  (MaStRV Anlage B.1.9.3)
    "WAS-PSP-03":  ("RA130",  "StorageUnit"),      # Pumpspeicher without nat. inflow
                                                   #  -> SIEC "Pure pumped hydro"
    # SIEC separates by pumping (RA110 natural inflow only, RA120 inflow +
    # pumping, RA130 pumping only); the MaStR records every pumped storage
    # plant as a storage unit, never as hydropower.
    "GEOTH-01":    ("RA200",  "GeothermalMineGasUnit"),   # Geothermie
    "WRM-02":      ("RA600",  "GeothermalMineGasUnit"),   # Waermepumpen
    "BIO-F-01":    ("R5110-5150_W6000RI", "BiomassUnit"), # Feste biogene Stoffe
    "BIO-FL-01":   ("R5200",  "BiomassUnit"),      # Fluessige biogene Stoffe
                                                   #  -> Liquid biofuels (the
                                                   #     umbrella term; R5220
                                                   #     would be biodiesel only)
    "GAS-BIO":     ("R5300",  "BiomassUnit"),      # Biogas
    "GAS-BIO-02":  ("R5300",  "BiomassUnit"),      # Biomethan (Bioerdgas)
    "GAS-DEP":     ("R5310",  "BiomassUnit"),      # Deponiegas
    "GAS-KL":      ("R5312",  "BiomassUnit"),      # Klaergas -> Sewage sludge gas
    "KLS-01":      ("W6230",  "BiomassUnit"),      # Klaerschlamm -> Waste sludges
    "ABF-03":      ("W6200",  "CombustionUnit"),   # Abfall (Hausmuell) -> Municipal waste
    "ABF-02":      ("W6100",  "CombustionUnit"),   # Abfall (Industrie) -> Industrial waste
    # Nuclear energy
    # N9000 "Nuclear fuels and other fuels n.e.c." is the fuel, N900H
    # would be the heat. The survey counts installations/capacity -> fuel.
    "ENRKER":      ("N9000",  "NuclearUnit"),      # Kernenergie
    # Coal
    "KHL-S-01":    ("C0100",  "CombustionUnit"),   # Steinkohlen -> Hard coal
    "KHL-S-BRIK":  ("C0320",  "CombustionUnit"),   # Steinkohlenbriketts -> Patent fuel
    "KHL-S-KOKS":  ("C0311",  "CombustionUnit"),   # Steinkohlenkoks -> Coke oven coke
    "KHL-S-KWS":   (None,     "CombustionUnit"),   # Kohlenwertstoffe: no SIEC counterpart
    "KHL-B-ROH":   ("C0220",  "CombustionUnit"),   # Rohbraunkohlen -> Lignite
    "KHL-B-HART":  ("C0210",  "CombustionUnit"),   # Hartbraunkohlen -> Sub-bituminous coal
    "KHL-B-BRIK":  ("C0330",  "CombustionUnit"),   # Braunkohlenbriketts -> Brown coal briquettes
    "KHL-B-KOKS":  ("C0314",  "CombustionUnit"),   # Braunkohlenkoks -> Semi cokes
    "KHL-B-STK":   (None,     "CombustionUnit"),   # Staub-/Trockenkohle
    "KHL-B-WSK":   (None,     "CombustionUnit"),   # Wirbelschichtkohle
    # Gases
    "GAS-E-02":    ("G3000",  "CombustionUnit"),   # Erdgas, Erdoelgas
    "GAS-FL":      ("O4630",  "CombustionUnit"),   # Fluessiggas (LPG)
    "GAS-HO-02":   ("C0371",  "CombustionUnit"),   # Hochofengas -> Blast furnace gas
    "GAS-K-01":    ("C0350",  "CombustionUnit"),   # Kokereigas -> Coke oven gas
    "GAS-GRUB":    (None,     "GeothermalMineGasUnit"),  # Grubengas: no SIEC counterpart
    "GAS-RAF":     ("O4610",  "CombustionUnit"),   # Raffineriegas -> Refinery gas
    "GAS-H2":      ("HYD",    "CombustionUnit"),   # Wasserstoff -> Hydrogen (H2)
    "GAS-SONST":   ("C0360",  "CombustionUnit"),   # Sonstige herg. Gase -> Gas works gas
    # Mineral oil
    "OEL-H-L-01":  ("O4671",  "CombustionUnit"),   # Heizoel leicht -> Gas oil and diesel oil
    "OEL-H-S-01":  ("O4680",  "CombustionUnit"),   # Heizoel schwer -> Fuel oil
    "DIESEL-01":   ("O4671",  "CombustionUnit"),   # Dieselkraftstoff -> Gas oil and diesel oil
    "PKOKS-01":    ("O4694",  "CombustionUnit"),   # Petrolkoks -> Petroleum coke
    "OEL-SONST":   ("O4600",  "CombustionUnit"),   # Sonstige Mineraloelprodukte -> Oil products
    # Other
    "WRM-01":      ("H8000",  None),               # Waerme
    "SP-SONST-01": (None,     "StorageUnit"),      # Andere Speicher
    "ENRSET":      ("X9900",  None),               # Sonstige Energietraeger
    "INSGESAMT":   ("TOTAL",  "Unit"),             # Insgesamt
}

# English labels of the three relationally kept code lists
# The German labels come from the loaded data (nothing typed); the
# English ones are given here because the source provides none.
ENERGY_CARRIER_EN = {
    "ABF-02":      "waste (industrial)",
    "ABF-03":      "waste (household and municipal)",
    "BIO-F-01":    "solid biogenic material",
    "BIO-FL-01":   "liquid biogenic material",
    "DIESEL-01":   "diesel fuel",
    "ENRKER":      "nuclear energy",
    "ENRSET":      "other energy sources",
    "GAS-BIO":     "biogas",
    "GAS-BIO-02":  "biomethane",
    "GAS-DEP":     "landfill gas",
    "GAS-E-02":    "natural gas and petroleum gas",
    "GAS-FL":      "liquefied petroleum gas",
    "GAS-GRUB":    "mine gas",
    "GAS-H2":      "hydrogen",
    "GAS-HO-02":   "blast furnace gas and converter gas",
    "GAS-K-01":    "coke oven gas",
    "GAS-KL":      "sewage gas",
    "GAS-RAF":     "refinery gas",
    "GAS-SONST":   "other manufactured gases",
    "GEOTH-01":    "geothermal energy",
    "INSGESAMT":   "total",
    "KHL-B-BRIK":  "lignite briquettes",
    "KHL-B-HART":  "hard lignite",
    "KHL-B-KOKS":  "lignite coke",
    "KHL-B-ROH":   "raw lignite",
    "KHL-B-STK":   "pulverised and dried lignite",
    "KHL-B-WSK":   "fluidised-bed lignite",
    "KHL-S-01":    "hard coal",
    "KHL-S-BRIK":  "hard coal briquettes",
    "KHL-S-KOKS":  "hard coal coke",
    "KHL-S-KWS":   "coal by-products from hard coal",
    "KLS-01":      "sewage sludge",
    "OEL-H-L-01":  "light heating oil",
    "OEL-H-S-01":  "heavy heating oil",
    "OEL-SONST":   "other mineral oil products",
    "PHOTO-01":    "photovoltaics",
    "PKOKS-01":    "petroleum coke",
    "SOLTH-01":    "solar thermal energy",
    "SP-SONST-01": "other storage",
    "WAS-LF-01":   "run-of-river hydropower",
    "WAS-PSP-02":  "pumped storage with natural inflow",
    "WAS-PSP-03":  "pumped storage without natural inflow",
    "WAS-SP-01":   "reservoir hydropower",
    "WIND-01":     "wind power",
    "WRM-01":      "heat",
    "WRM-02":      "heat pumps (ground and ambient heat)",
}

# Merkmal -> (English label, unit). The unit is that of the Merkmal in
# the data; ANL014 (installation count, source "Anzahl") deliberately gets none.
MEASURE_EN = {
    "SPE001": ("electricity fed into the grid",       "MWh"),
    "LST013": ("net nominal capacity",                "MW"),
    "ANL014": ("installations feeding into the grid", None),
    "EKT102": ("imports of electricity",              "MWh"),
    "EKT202": ("exports of electricity",              "MWh"),
    "SDO001": ("net exchange balance",                "MWh"),
}

# Partner country (GENESIS country key) -> English name. ST190 is the
# source's inseparable double position, ST-SONST the rest of the world.
COUNTRY_EN = {
    "INSGESAMT": "total",
    "ST126":     "Denmark",
    "ST129":     "France",
    "ST148":     "Netherlands",
    "ST151":     "Austria",
    "ST152":     "Poland",
    "ST158":     "Switzerland",
    "ST164":     "Czechia",
    "ST190":     "Belgium and Luxembourg",
    "ST-SONST":  "other countries",
}

HDR = """# {title}
# Generated by mapping/generate_codelists.py from the LOADED destatis data
# (GENESIS flat-CSV of EVAS 43312 — codes and German labels come from the
# source file itself, nothing is guessed).
# Data source: Statistisches Bundesamt (Destatis), GENESIS-Online;
# Datenlizenz by-2-0 (see ATTRIBUTION.md).
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<{scheme}> a skos:ConceptScheme ;
    skos:prefLabel {en} ;
    skos:prefLabel {de} ;
    skos:notation "{notation}" .
"""


def lit(s, lang):
    return '"%s"@%s' % (s.replace('\\', '\\\\').replace('"', '\\"'), lang)


def write(fname, title, scheme, notation, label_en, label_de, concepts,
          crosswalk=False, en=None):
    out = [HDR.format(title=title, scheme=scheme, notation=notation,
                      en=lit(label_en, "en"), de=lit(label_de, "de"))]
    n_siec = n_mastr = 0
    for code, label in concepts:
        b = [f"\n<{scheme}/{code}> a skos:Concept",
             f"    skos:inScheme <{scheme}>",
             f"    skos:prefLabel {lit(label, 'de')}",
             *([f"    skos:prefLabel {lit(en[code], 'en')}"]
               if en and en.get(code) else []),
             f'    skos:notation "{code}"']
        if crosswalk:
            siec, mcls = CROSSWALK.get(code, (None, None))
            if siec:
                b.append(f"    skos:closeMatch <{SIEC}/{siec}>")
                n_siec += 1
            if mcls:
                b.append(f"    skos:closeMatch <{MASTR}/{mcls}>")
                n_mastr += 1
        out.append(" ;\n".join(b) + " .\n")
    path = os.path.join(ONT, fname)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(out))
    extra = (f"  [closeMatch: {n_siec} -> SIEC, {n_mastr} -> mastr]"
             if crosswalk else "")
    print(f"[OK] {fname:34s} {len(concepts):>3} concepts{extra}")
    return len(concepts), n_siec, n_mastr


def validate_crosswalk():
    """Checks every closeMatch target against the source files.

    A hand-set code can exist and still have a different meaning (e.g.
    Klaergas on 'Biogases from thermal processes' instead of 'Sewage sludge
    gas'); the IRI stays syntactically valid and Ontop serves it without
    complaint, so this check is the only place where such an error shows.
    """
    ds = os.path.dirname(BASE)
    siec_ttl = os.path.join(ds, "eurostat", "ontology", "codelist_siec.ttl")
    mastr_ttl = os.path.join(ds, "mastr", "ontology", "mastr.ttl")
    import re
    siec_codes = set(re.findall(r"vocab/siec/([^>]+)> a skos:Concept",
                                open(siec_ttl, encoding="utf-8").read()))
    mastr_cls = set(re.findall(r"^mastr:(\w+)\s*\n\s*a owl:Class",
                               open(mastr_ttl, encoding="utf-8").read(),
                               re.M))
    bad = []
    for code, (siec, mcls) in CROSSWALK.items():
        if siec and siec not in siec_codes:
            bad.append(f"{code}: SIEC code {siec!r} does not exist")
        if mcls and mcls not in mastr_cls:
            bad.append(f"{code}: mastr class {mcls!r} does not exist")
    if bad:
        raise SystemExit("[ERROR] invalid crosswalk targets:\n  "
                         + "\n  ".join(bad))
    print(f"[OK] crosswalk validated: all targets exist "
          f"({len(siec_codes)} SIEC concepts, {len(mastr_cls)} mastr classes "
          f"cross-checked)")


def main():
    validate_crosswalk()
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()

    def distinct(sql):
        cur.execute(sql)
        return cur.fetchall()

    # 1. Energy carriers — the federation anchor
    et = distinct("""SELECT DISTINCT energietraeger_code, energietraeger_label
                     FROM tab_43312_0001 ORDER BY 1""")
    n_et, n_siec, n_mastr = write(
        "codelist_energy_carrier.ttl",
        "destatis code list: Energietraeger (energy carriers) of EVAS 43312",
        f"{DS}/energy-carrier", "ENRG07",
        "Energy carrier (destatis EVAS 43312)",
        "Energietraeger (destatis EVAS 43312)", et, crosswalk=True,
        en=ENERGY_CARRIER_EN)

    # unused crosswalk entries indicate a typo in a code
    unused = set(CROSSWALK) - {c for c, _ in et}
    if unused:
        print(f"[WARN] crosswalk codes without data: {sorted(unused)}")

    # 2. Merkmale = the measure dimension (both tables)
    me = distinct("""SELECT DISTINCT merkmal_code, merkmal_label
                     FROM (SELECT merkmal_code, merkmal_label FROM tab_43312_0001
                           UNION SELECT merkmal_code, merkmal_label
                                 FROM tab_43312_0002) t ORDER BY 1""")
    write("codelist_measure.ttl",
          "destatis code list: Merkmale (measures) of EVAS 43312",
          f"{DS}/measure", "MERKMAL",
          "Measure (destatis EVAS 43312)", "Merkmal (destatis EVAS 43312)", me,
          en={c: v[0] for c, v in MEASURE_EN.items()})

    # 3. Partner countries of the trade table
    la = distinct("""SELECT DISTINCT land_code, land_label
                     FROM tab_43312_0002 ORDER BY 1""")
    write("codelist_country.ttl",
          "destatis code list: Partnerlaender (partner countries) of 43312-0002",
          f"{DS}/country", "LAEN01",
          "Partner country (destatis EVAS 43312)",
          "Partnerland (destatis EVAS 43312)", la, en=COUNTRY_EN)

    # 4. Months
    mo = distinct("""SELECT DISTINCT monat_code, monat_label
                     FROM tab_43312_0001 ORDER BY 1""")
    write("codelist_month.ttl",
          "destatis code list: Monate (months) of EVAS 43312",
          f"{DS}/month", "MONAT",
          "Month (destatis EVAS 43312)", "Monat (destatis EVAS 43312)", mo)

    # 5. The same lists relationally: Ontop does not serve
    #    skos:prefLabel/closeMatch from the ontology (outside OWL 2 QL), so the
    #    federation anchor has to come through the mapping (see schema.sql).
    #    The tables are refilled completely (DELETE + INSERT).
    for name, codes, en in (("energy carriers", et, ENERGY_CARRIER_EN),
                            ("Merkmale", me, MEASURE_EN),
                            ("partner countries", la, COUNTRY_EN)):
        missing = sorted({c for c, _ in codes} - set(en))
        unused = sorted(set(en) - {c for c, _ in codes})
        if missing or unused:
            raise SystemExit(f"[ERROR] English labels {name}: without label "
                             f"{missing}, without data {unused}")

    cur.execute("DELETE FROM codelist_energietraeger")
    cur.executemany(
        "INSERT INTO codelist_energietraeger "
        "(code, label_de, siec_code, mastr_class, label_en) "
        "VALUES (%s,%s,%s,%s,%s)",
        [(code, label) + CROSSWALK.get(code, (None, None))
         + (ENERGY_CARRIER_EN[code],) for code, label in et])

    # 6. Merkmale relationally (rationale in schema.sql)
    cur.execute("DELETE FROM codelist_merkmal")
    cur.executemany(
        "INSERT INTO codelist_merkmal (code, label_de, label_en, unit) "
        "VALUES (%s,%s,%s,%s)",
        [(code, label) + MEASURE_EN[code] for code, label in me])

    # 7. Partner countries relationally (rationale in schema.sql)
    cur.execute("DELETE FROM codelist_country")
    cur.executemany(
        "INSERT INTO codelist_country (code, label_de, label_en) "
        "VALUES (%s,%s,%s)",
        [(code, label, COUNTRY_EN[code]) for code, label in la])
    conn.commit()

    cur.execute("SELECT count(*), count(siec_code), count(mastr_class), "
                "count(label_en) FROM codelist_energietraeger")
    a, b, c, d = cur.fetchone()
    print(f"[OK] codelist_energietraeger (SQL)   {a:>3} rows "
          f"[{b} SIEC, {c} mastr, {d} label_en]")
    for t in ("codelist_merkmal", "codelist_country"):
        cur.execute(f"SELECT count(*) FROM {t}")
        print(f"[OK] {t + ' (SQL)':32s} {cur.fetchone()[0]:>3} rows")

    print(f"\nFederation anchor: {n_siec} closeMatch edges to SIEC "
          f"(eurostat), {n_mastr} to mastr — out of {n_et} energy carriers.")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
