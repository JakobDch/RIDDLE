-- DWD Climate Data Center -- hourly air temperature and relative humidity
--
-- The SQL schema mirrors the source and keeps the German DWD identifiers
-- (STATIONS_ID, MESS_DATUM, QN_9, TT_TU, RF_TU, Bundesland, ...); ontology and
-- R2RML are in English. Postgres folds unquoted identifiers to lower case, so
-- the R2RML references the columns in lower case.

DROP TABLE IF EXISTS dwd_observation      CASCADE;
DROP TABLE IF EXISTS dwd_device           CASCADE;
DROP TABLE IF EXISTS dwd_station_geography CASCADE;
DROP TABLE IF EXISTS dwd_station_operator CASCADE;
DROP TABLE IF EXISTS dwd_parameter        CASCADE;
DROP TABLE IF EXISTS dwd_quality_level    CASCADE;
DROP TABLE IF EXISTS dwd_federal_state    CASCADE;
DROP TABLE IF EXISTS dwd_station          CASCADE;


-- Bundesland -> NUTS-1. The only assignment in the dataset that does not come
-- from the source: the DWD supplies only the name. The NUTS code is the
-- federation anchor to mastr/eurostat (eu_vocabularies supplies the IRIs).
CREATE TABLE dwd_federal_state (
    bundesland      TEXT PRIMARY KEY,   -- original DWD spelling
    nuts1_code      TEXT NOT NULL,      -- e.g. 'DE9'
    name_en         TEXT NOT NULL
);

-- Station = sosa:Platform. Master data from the fixed-width station list.
CREATE TABLE dwd_station (
    stations_id     INTEGER PRIMARY KEY,
    stationsname    TEXT    NOT NULL,
    bundesland      TEXT    REFERENCES dwd_federal_state (bundesland),
    von_datum       DATE,
    bis_datum       DATE,
    stationshoehe   NUMERIC(8,2),       -- m above sea level
    geo_breite      NUMERIC(9,4),       -- WGS84, EPSG:4326
    geo_laenge      NUMERIC(9,4),
    abgabe          TEXT                -- 'Frei' / 'Nein'
);

-- Location history: the same station may have been relocated.
CREATE TABLE dwd_station_geography (
    geography_id    SERIAL PRIMARY KEY,
    stations_id     INTEGER NOT NULL REFERENCES dwd_station (stations_id),
    von_datum       DATE    NOT NULL,
    bis_datum       DATE,               -- NULL = valid until today
    stationshoehe   NUMERIC(8,2),
    geo_breite      NUMERIC(9,4),
    geo_laenge      NUMERIC(9,4),
    stationsname    TEXT
);

-- Operator history (Metadaten_Stationsname_Betreibername_*).
CREATE TABLE dwd_station_operator (
    operator_id     SERIAL PRIMARY KEY,
    stations_id     INTEGER NOT NULL REFERENCES dwd_station (stations_id),
    betreibername   TEXT    NOT NULL,
    von_datum       DATE,
    bis_datum       DATE
);

-- Observed property. Two rows (TT_TU, RF_TU); the columns carry the
-- foreign-vocabulary IRIs so that the R2RML does not have to hard-code them.
CREATE TABLE dwd_parameter (
    parameter       TEXT PRIMARY KEY,   -- 'TT_TU' | 'RF_TU'
    beschreibung    TEXT NOT NULL,      -- German original term
    label_en        TEXT NOT NULL,
    einheit         TEXT NOT NULL,      -- '°C' | '%'
    wmo_variable    TEXT,               -- codes.wmo.int/wmdr/ObservedVariableAtmosphere/...
    qudt_quantitykind TEXT,             -- qudt.org/vocab/quantitykind/...
    qudt_unit       TEXT                -- qudt.org/vocab/unit/...
);

-- Quality level QN_9 (code list from the official dataset description).
CREATE TABLE dwd_quality_level (
    qn_code         INTEGER PRIMARY KEY,
    beschreibung    TEXT NOT NULL,      -- German
    label_en        TEXT NOT NULL
);

-- Device = sosa:Sensor: device instances with installation/removal period per
-- station and observed property.
CREATE TABLE dwd_device (
    device_id       SERIAL PRIMARY KEY,
    stations_id     INTEGER NOT NULL REFERENCES dwd_station (stations_id),
    parameter       TEXT    NOT NULL REFERENCES dwd_parameter (parameter),
    geraetetyp      TEXT,               -- e.g. 'PT 100 (Luft)', 'EE33'
    messverfahren   TEXT,               -- e.g. 'Temperaturmessung, elektr.'
    geberhoehe      NUMERIC(8,2),       -- sensor height above ground [m]
    von_datum       DATE    NOT NULL,   -- installation
    bis_datum       DATE,               -- removal; NULL = still in use
    UNIQUE (stations_id, parameter, geraetetyp, von_datum)
);

-- Measured values. One row per station+hour with both observed properties, as
-- in produkt_tu_stunde_*.txt. The primary key catches the duplicates at the
-- historical/recent seam.
-- The source's missing value -999 becomes NULL during loading (see load_dwd.py).
CREATE TABLE dwd_observation (
    stations_id     INTEGER   NOT NULL REFERENCES dwd_station (stations_id),
    mess_datum      TIMESTAMP NOT NULL,   -- UTC, hourly value
    qn_9            INTEGER   REFERENCES dwd_quality_level (qn_code),
    tt_tu           NUMERIC(6,1),         -- air temperature [°C], NULL if -999
    rf_tu           NUMERIC(6,1),         -- rel. humidity [%],   NULL if -999
    quelle          TEXT NOT NULL,        -- 'historical' | 'recent'
    PRIMARY KEY (stations_id, mess_datum)
);

CREATE INDEX idx_obs_station    ON dwd_observation (stations_id);
CREATE INDEX idx_obs_datum      ON dwd_observation (mess_datum);
CREATE INDEX idx_obs_qn         ON dwd_observation (qn_9);
CREATE INDEX idx_device_station ON dwd_device (stations_id);
CREATE INDEX idx_device_param   ON dwd_device (parameter);
CREATE INDEX idx_geo_station    ON dwd_station_geography (stations_id);
CREATE INDEX idx_station_bl     ON dwd_station (bundesland);
