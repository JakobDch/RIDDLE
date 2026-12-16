-- destatis — relational target schema for Ontop (W3C RDF Data Cube)
--
-- Source: Statistisches Bundesamt (Destatis), GENESIS-Online, EVAS 43312
-- ("Erhebung ueber die Stromein- und -ausspeisung bei Netzbetreibern"),
-- flat CSV (ffcsv) via the REST API. See ATTRIBUTION.md / data/DOWNLOAD.md.
--
-- The German macro counterpart of the installation register `mastr` (family
-- F3b): the same population (electricity-feeding installations), but via the
-- grid-operator survey instead of a register extract:
--
--   43312_anlagen  <->  mastr        (installations/capacity: statistics vs. register)
--   43312_anlagen  <->  eurostat nrg_inf_epc (DE capacity: national vs. EU)
--   43312_handel   <->  eurostat nrg_cb_pem  (electricity trade/generation)
--
-- The SQL schema keeps the original column and code names of the destatis flat
-- CSV (statistics_code, time, 1_variable_code -> monat_code, ...); ontology and
-- R2RML are in English and keep the German terms as rdfs:label@de +
-- skos:notation.
--
-- One cube = one table in long format (dimensions + obs_value); every row with
-- a value or a marker becomes one qb:Observation.
--
-- Measure dimension instead of measure columns: the ffcsv delivers one value
-- per row plus the identifier of the Merkmal (`value_variable_code`: LST013
-- Nettonennleistung / SPE001 Stromeinspeisung / ANL014 Anlagenzahl), as in the
-- qb:measureType approach of `eia_stats`. The unit belongs to the Merkmal
-- (MW / MWh / Anzahl) and is mapped as sdmx-attribute:unitMeasure.
--
-- Missing-value markers never end up in obs_value:
--     '.'    = confidential (de minimis / confidentiality case)
--     '...'  = figure available later (here: reporting year 2026 only)
--     '-'    = nothing occurred
-- Such rows have obs_value NULL and the marker in obs_marker; the mapping
-- emits them as observations with dstat:obsMarker and without obsValue. The
-- category "Insgesamt" is therefore larger than the sum of the reported energy
-- carriers (2024-05, net nominal capacity: 258,754.663 MW versus 238,363.597 MW
-- from 45 carriers with 13 confidential cells); the total row is the official
-- figure.

-- 1. tab_43312_0001 — "Stromeinspeisende Anlagen, Nettonennleistung,
--    Stromeinspeisung: Deutschland, Monate, Energietraeger"
--    Monthly, January 2018 - May 2026. energietraeger_code = '' is the
--    category "Insgesamt"; the loader replaces it by 'INSGESAMT', because an
--    empty key value works neither in a PK nor in an IRI.
CREATE TABLE tab_43312_0001 (
    statistik_code      TEXT    NOT NULL,   -- 43312
    jahr                INTEGER NOT NULL,   -- reporting year, e.g. 2024
    monat_code          TEXT    NOT NULL,   -- MONAT01 .. MONAT12
    monat_label         TEXT    NOT NULL,   -- Januar .. Dezember
    zeit                TEXT    NOT NULL,   -- '2024-05' -> xsd:gYearMonth
    region_code         TEXT    NOT NULL,   -- DG (Germany)
    region_label        TEXT    NOT NULL,   -- Deutschland
    energietraeger_code TEXT    NOT NULL,   -- PHOTO-01, WIND-01, ... | INSGESAMT
    energietraeger_label TEXT   NOT NULL,   -- Photovoltaik, Windkraft, ...
    merkmal_code        TEXT    NOT NULL,   -- LST013 | SPE001 | ANL014
    merkmal_label       TEXT    NOT NULL,   -- Nettonennleistung | ...
    einheit             TEXT    NOT NULL,   -- MW | MWh | Anzahl
    obs_value           NUMERIC,            -- NULL for '.' / '...'
    obs_marker          TEXT,               -- '.' | '...' | NULL
    PRIMARY KEY (jahr, monat_code, energietraeger_code, merkmal_code)
);

-- 2. tab_43312_0002 — "Ein- und Ausfuhr von Elektrizitaet: Deutschland,
--    Monate, Laender". Monthly, January 1990 - May 2026.
--    Partner countries: real countries (Daenemark, Frankreich, ...),
--    'ST-SONST' (other countries), 'ST190' (Belgium and Luxembourg, an
--    inseparable double position) and '' = Insgesamt -> 'INSGESAMT'.
--    obs_value is signed: the exchange balance (SDO001) is negative when
--    Germany is a net exporter.
CREATE TABLE tab_43312_0002 (
    statistik_code      TEXT    NOT NULL,
    jahr                INTEGER NOT NULL,
    monat_code          TEXT    NOT NULL,
    monat_label         TEXT    NOT NULL,
    zeit                TEXT    NOT NULL,   -- '2024-04' -> xsd:gYearMonth
    region_code         TEXT    NOT NULL,   -- DG
    region_label        TEXT    NOT NULL,
    land_code           TEXT    NOT NULL,   -- ST126, ST129, ... | INSGESAMT
    land_label          TEXT    NOT NULL,   -- Daenemark, Frankreich, ...
    merkmal_code        TEXT    NOT NULL,   -- EKT102 | EKT202 | SDO001
    merkmal_label       TEXT    NOT NULL,
    einheit             TEXT    NOT NULL,   -- MWh
    obs_value           NUMERIC,
    obs_marker          TEXT,               -- '.' | '...' | '-' | NULL
    PRIMARY KEY (jahr, monat_code, land_code, merkmal_code)
);

-- 3. codelist_energietraeger — the energy-carrier code list as a table.
-- The code list also exists as SKOS in codelist_energy_carrier.ttl and is
-- passed to Ontop with the ontology, but Ontop 5.4.0 serves from it only the
-- class membership (?c a skos:Concept -> 1,034 hits): `skos:prefLabel` and
-- `skos:closeMatch` lie outside OWL 2 QL and are discarded by the reasoner
-- (0 hits for both, here and at the eurostat endpoint). The federation anchor
-- (closeMatch to SIEC and mastr) and the labels therefore come through the
-- R2RML mapping from this table. The TTL file remains as a self-contained SKOS
-- artefact.
CREATE TABLE codelist_energietraeger (
    code        TEXT PRIMARY KEY,   -- PHOTO-01, WIND-01, ... | INSGESAMT
    label_de    TEXT NOT NULL,      -- German original term
    siec_code   TEXT,               -- Eurostat SIEC code      (NULL = no counterpart)
    mastr_class TEXT,               -- mastr technology class (NULL = no counterpart)
    label_en    TEXT                -- English label (generate_codelists.py)
);

-- 4. codelist_merkmal — the Merkmale (measure dimension) as a table, for the
-- same reason: Ontop does not serve the skos:prefLabel of codelist_measure.ttl,
-- so SPE001/LST013/ANL014/... would have no label. Filled by
-- generate_codelists.py (label_de from the data, label_en and unit from
-- MEASURE_EN there).
CREATE TABLE codelist_merkmal (
    code     TEXT PRIMARY KEY,      -- SPE001 | LST013 | ANL014 | EKT102 | ...
    label_de TEXT NOT NULL,         -- German original term (from the data)
    label_en TEXT NOT NULL,         -- English label
    unit     TEXT                   -- MW | MWh | NULL (installation count)
);

-- 5. codelist_country — the partner countries of the trade table as a table.
-- Without it the country IRIs (.../vocab/country/ST148, ...) would have no
-- label at the endpoint. 10 rows = the 10 categories of
-- tab_43312_0002.land_code (incl. INSGESAMT, ST190 Belgium+Luxembourg and
-- ST-SONST). Filled by generate_codelists.py (label_de from the data,
-- label_en from COUNTRY_EN there).
CREATE TABLE codelist_country (
    code     TEXT PRIMARY KEY,      -- GENESIS country key ST126 ... | INSGESAMT
    label_de TEXT NOT NULL,         -- German original term (from the data)
    label_en TEXT NOT NULL          -- English label
);

CREATE INDEX ix_43312_0001_et    ON tab_43312_0001 (energietraeger_code);
CREATE INDEX ix_43312_0001_zeit  ON tab_43312_0001 (zeit);
CREATE INDEX ix_43312_0001_merk  ON tab_43312_0001 (merkmal_code);
CREATE INDEX ix_43312_0002_land  ON tab_43312_0002 (land_code);
CREATE INDEX ix_43312_0002_zeit  ON tab_43312_0002 (zeit);
CREATE INDEX ix_43312_0002_merk  ON tab_43312_0002 (merkmal_code);
