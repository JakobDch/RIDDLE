-- eurostat: relational target schema for Ontop (W3C RDF Data Cube).
-- Source: Eurostat SDMX bulk TSV (see ATTRIBUTION.md).
--
-- Official macro statistics as the counterpart to the micro registers:
--
--   nrg_inf_epc        <->  mastr / eia860   (capacity: statistics vs. register)
--   demo_r_pjanaggr3   <->  cms / synthea    (population as denominator)
--   nama_10r_2gdp      <->  fiben / gleif    (economic strength of the region)
--   hlth_rs_physreg    <->  cms              (physicians per region)
--
-- The SQL schema keeps the original dimension names of the source
-- (geo, siec, plant_tec, operator, unit, sex, age, TIME_PERIOD -> time_period
-- because of PG lower-casing). One cube is one table in long format:
-- dimensions + obs_value + obs_flag. Every row becomes one qb:Observation.
--
-- obs_value: NUMERIC (xsd:decimal in the mapping). Eurostat flags (b, p, e, c, d,
-- u, ...) are kept in obs_flag, not in the value. Cells that contain only ':'
-- (missing) are not loaded; ': f' cells (missing with flag, e.g.
-- c=confidential) are loaded with obs_value NULL and filtered out in the
-- mapping via WHERE obs_value IS NOT NULL, so they are visible in SQL but
-- produce no Observation.
--
-- geo: filtered by the licence filter (only EU27 + EFTA + candidates, see
-- ATTRIBUTION.md) and validated against the NUTS code list of eu_vocabularies
-- (data/nuts_codes.txt), so every loaded row has a resolvable
-- NUTS IRI http://data.europa.eu/nuts/code/{geo}.

-- nrg_inf_epc: electricity production capacities by main fuel groups and
-- operator (annual, country geo). Macro counterpart of mastr/eia860.
CREATE TABLE nrg_inf_epc (
    freq        TEXT    NOT NULL,   -- A
    siec        TEXT    NOT NULL,   -- energy carrier (SIEC code, e.g. RA420)
    plant_tec   TEXT    NOT NULL,   -- plant technology (CAP_NET_ELC, ...)
    operator    TEXT    NOT NULL,   -- TOTAL | PRR_MAIN | PRR_AUTO
    unit        TEXT    NOT NULL,   -- MW
    geo         TEXT    NOT NULL,   -- NUTS-0 code
    time_period TEXT    NOT NULL,   -- year, e.g. '2023'  -> xsd:gYear
    obs_value   NUMERIC,
    obs_flag    TEXT,
    PRIMARY KEY (siec, plant_tec, operator, unit, geo, time_period)
);

-- nrg_cb_pem: net electricity generation by type of fuel (monthly, country
-- geo). The only monthly cube -> xsd:gYearMonth.
CREATE TABLE nrg_cb_pem (
    freq        TEXT    NOT NULL,   -- M
    siec        TEXT    NOT NULL,
    unit        TEXT    NOT NULL,   -- GWH | PC
    geo         TEXT    NOT NULL,
    time_period TEXT    NOT NULL,   -- month, e.g. '2024-03' -> xsd:gYearMonth
    obs_value   NUMERIC,
    obs_flag    TEXT,
    PRIMARY KEY (siec, unit, geo, time_period)
);

-- demo_r_pjanaggr3: population on 1 January by broad age group, sex and
-- NUTS-3 region (annual, geo down to NUTS-3).
CREATE TABLE demo_r_pjanaggr3 (
    freq        TEXT    NOT NULL,   -- A
    unit        TEXT    NOT NULL,   -- NR
    sex         TEXT    NOT NULL,   -- T | M | F
    age         TEXT    NOT NULL,   -- TOTAL | Y_LT15 | Y15-64 | Y_GE65 | UNK
    geo         TEXT    NOT NULL,   -- NUTS 0-3
    time_period TEXT    NOT NULL,   -- year -> xsd:gYear
    obs_value   NUMERIC,
    obs_flag    TEXT,
    PRIMARY KEY (unit, sex, age, geo, time_period)
);

-- nama_10r_2gdp: gross domestic product at current market prices by NUTS-2
-- region (annual; 7 units for the same fact: MIO_EUR, EUR_HAB,
-- MIO_PPS_EU27_2020, PPS_EU27_2020_HAB, ..., so "the GDP of the region" is vague).
CREATE TABLE nama_10r_2gdp (
    freq        TEXT    NOT NULL,   -- A
    unit        TEXT    NOT NULL,
    geo         TEXT    NOT NULL,   -- NUTS 0-2
    time_period TEXT    NOT NULL,   -- year -> xsd:gYear
    obs_value   NUMERIC,
    obs_flag    TEXT,
    PRIMARY KEY (unit, geo, time_period)
);

-- hlth_rs_physreg: physicians by NUTS-2 region (annual; three units: NR
-- absolute, P_HTHAB per 100,000 inhabitants, HAB_P inhabitants per physician).
CREATE TABLE hlth_rs_physreg (
    freq        TEXT    NOT NULL,   -- A
    unit        TEXT    NOT NULL,   -- NR | P_HTHAB | HAB_P
    geo         TEXT    NOT NULL,   -- NUTS 0-2
    time_period TEXT    NOT NULL,   -- year -> xsd:gYear
    obs_value   NUMERIC,
    obs_flag    TEXT,
    PRIMARY KEY (unit, geo, time_period)
);

-- codelist / codelist_label: the SDMX code lists, held relationally.
-- codelist_*.ttl contains the same concepts as skos:ConceptSchemes and is
-- passed to Ontop as ontology, but Ontop 5.4.0 serves none of it:
-- skos:prefLabel, skos:notation and skos:inScheme lie outside OWL 2 QL and are
-- discarded on loading without an error. Without these tables
-- `?a skos:prefLabel ?b` returns 0, although 2,658 concepts are declared.
-- The tables are loaded from the same TTL files (mapping/load_codelists.py)
-- and mapped in eurostat.r2rml.ttl.
--
-- The GEO code list is not included: the geo dimension resolves to the NUTS
-- IRIs of eu_vocabularies (http://data.europa.eu/nuts/code/{geo}). See README.
CREATE TABLE codelist (
    concept_iri TEXT PRIMARY KEY,   -- https://ec.europa.eu/eurostat/vocab/siec/CF
    kind        TEXT NOT NULL,      -- Concept | ConceptScheme
    notation    TEXT,               -- exact Eurostat code, as in the cubes
    scheme_iri  TEXT,               -- NULL for kind='ConceptScheme'
    broader_iri TEXT                -- SDMX parent code (NULL = none)
);

CREATE TABLE codelist_label (
    concept_iri TEXT NOT NULL,
    lang        TEXT NOT NULL,      -- en | de | fr
    label       TEXT NOT NULL,
    PRIMARY KEY (concept_iri, lang)
);

CREATE INDEX ix_epc_geo   ON nrg_inf_epc (geo);
CREATE INDEX ix_epc_siec  ON nrg_inf_epc (siec);
CREATE INDEX ix_pem_geo   ON nrg_cb_pem (geo);
CREATE INDEX ix_pem_siec  ON nrg_cb_pem (siec);
CREATE INDEX ix_demo_geo  ON demo_r_pjanaggr3 (geo);
CREATE INDEX ix_demo_time ON demo_r_pjanaggr3 (time_period);
CREATE INDEX ix_gdp_geo   ON nama_10r_2gdp (geo);
CREATE INDEX ix_phys_geo  ON hlth_rs_physreg (geo);
