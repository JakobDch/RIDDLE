-- EEA Air Quality Download Service (E1a, verified) — relational target schema
--
-- Source: European Environment Agency, "Air Quality Download Service",
-- dataset 2 (E1a "Verified data"), Parquet delivery + PanEuropean
-- station metadata. Licence CC BY-like (EEA Legal Notice, see ATTRIBUTION.md).
--
-- A SOSA/SSN dataset: a sensor repeatedly measures the same quantity at one
-- place. Compared with the register eea_industrial:
--
--   eea_industrial (register)          eea_airquality (time series)
--   1 row = 1 annual report            1 row = 1 hour
--   facility reports on itself         station measures the environment
--   kg/year, aggregated                ug/m3, raw value per hour
--   reporting year as integer          time interval (start/end) per value
--   no quality flags                   validity + verification per value
--   ~2.8 million rows                  18.5 million rows
--
-- Both datasets point with object IRIs into dd.eionet.europa.eu, but the
-- pollutants use different vocabularies (EPRTRPollutantCodeValue vs.
-- aq/pollutant): the same substance in two code lists.
--
-- The SQL schema keeps the original column names of the source (Parquet field
-- names or CSV headers) in lower case; the English terminology is in the
-- ontology.
--
-- Extract:
--    Country     Germany (DE)
--    Pollutants  NO2 (Eionet 8), PM10 (5), O3 (7)
--    Period      2022-01-01 .. 2023-12-31  (two years)
--    Data flow   E1a "verified" (dataset=2)
--
--    One year alone yields 9.30 million rows, below the target size of 15-25
--    million; two years yield 18.52 million rows and allow year-on-year
--    questions. The downloaded Parquet files contain 2013-2024 (109.7 million
--    rows in total); the time filter applies at load time.

-- 1. Station — sosa:Platform
-- From PanEuropean_metadata.csv, filtered to DE and deduplicated at station
-- level. The deduplication is lossless: every station-related column has
-- exactly one value per station (0 conflicts across 936 stations).
--
-- Projection is EPSG:4979 (3D WGS84) throughout, so the coordinates are
-- WGS84 lat/lon and map to geo:lat/geo:long without conversion.
CREATE TABLE aq_station (
    airqualitystation           TEXT NOT NULL PRIMARY KEY,  -- STA.DE_DEBB007
    airqualitystationeoicode    TEXT,                       -- DEBB007 (EoI)
    airqualitystationnatcode    TEXT,
    countrycode                 TEXT,       -- ISO-2 -> countries-SKOS-IRI
    namespace                   TEXT,
    airqualitynetwork           TEXT,
    timezone                    TEXT,       -- Eionet aq/timezone IRI
    projection                  TEXT,       -- EPSG:4979 throughout
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    altitude                    DOUBLE PRECISION,
    airqualitystationtype       TEXT,       -- background / traffic / industrial
    airqualitystationarea       TEXT        -- urban / suburban / rural ...
);

-- 2. Sampling point — obsx:SamplingPoint (subclass of sosa:Sensor)
-- The regulatory measuring point: one pollutant at one station; the join key
-- to the measurements. A station can measure the same pollutant several
-- times: DE/NO2 has 815 stations but 845 sampling points.
CREATE TABLE aq_samplingpoint (
    samplingpoint               TEXT NOT NULL PRIMARY KEY,  -- SPO.DE_DEBB007_NO2_dataGroup1
    airqualitystation           TEXT NOT NULL REFERENCES aq_station(airqualitystation),
    sample                      TEXT,
    airpollutantcode            TEXT,       -- full Eionet URI (.../aq/pollutant/8)
    pollutant_code              INTEGER,    -- 8 — numeric part split off, join to Parquet
    measurementtype             TEXT,       -- automatic / active / passive
    equivalencedemonstrated     TEXT,
    inletheight                 DOUBLE PRECISION,
    buildingdistance            DOUBLE PRECISION,
    kerbdistance                DOUBLE PRECISION
);

-- 3. Sampling process — sosa:Procedure
-- A separate table, because a sampling point has several processes over time
-- (1,005 of the 7,077 DE rows are sampling-point duplicates, up to 4
-- processes per point). They differ in SamplingProces, MeasurementEquipment
-- and the validity period (ObservationDateBegin/End), i.e. the method, not
-- the place. Merging them into aq_samplingpoint would either lose equipment
-- changes or make the primary key non-unique.
CREATE TABLE aq_samplingprocess (
    process_id                  BIGSERIAL PRIMARY KEY,      -- surrogate (see above)
    samplingproces              TEXT NOT NULL,              -- SPP.DE_...
    samplingpoint               TEXT NOT NULL REFERENCES aq_samplingpoint(samplingpoint),
    measurementequipment        TEXT,       -- Eionet aq/measurementequipment IRI
    observationdatebegin        TIMESTAMP,
    observationdateend          TIMESTAMP,  -- NULL = ongoing
    -- Process-level attributes: they differ between
    -- the processes of 96 DE sampling points; aq_samplingpoint carries
    -- the values of the most recent process.
    sample                      TEXT,
    measurementtype             TEXT,
    equivalencedemonstrated     TEXT,
    inletheight                 DOUBLE PRECISION,
    buildingdistance            DOUBLE PRECISION,
    kerbdistance                DOUBLE PRECISION
);

-- 4. Observation — sosa:Observation (the measurements)
-- 18.5 million rows. Column names as in the Parquet (lower case).
--
-- Surrogate key: (samplingpoint, start) is not unique, because the same hour
-- can occur in several dataGroups/aggregations (aggtype hour/day/var in one
-- file). The surrogate key is also the basis of the observation IRI.
--
-- Three aggregation levels in one table (2023: 9,241,800 hour / 50,095 day /
-- 3,751 var). A sum without a filter on aggtype adds hourly values to daily
-- values; the levels are kept together as in the source.
--
-- value is NUMERIC, not DOUBLE: the source delivers decimal128(38,18).
-- validity/verification are integer codes of Eionet SKOS lists
-- (validity: 1,2,3,4,-1,-99 / verification: 1,2,3).
CREATE TABLE aq_observation (
    observation_id              BIGSERIAL PRIMARY KEY,
    samplingpoint               TEXT NOT NULL,   -- FK only after load (see below)
    pollutant                   INTEGER NOT NULL,-- Eionet aq/pollutant number
    start_time                  TIMESTAMP NOT NULL,  -- source column "Start"
    end_time                    TIMESTAMP NOT NULL,  -- source column "End"
    value                       NUMERIC,             -- NULL on outage
    unit                        TEXT,                -- "ug.m-3" -> QUDT
    aggtype                     TEXT,                -- hour / day / var
    validity                    INTEGER NOT NULL,
    verification                INTEGER NOT NULL,
    resulttime                  TIMESTAMP,
    datacapture                 NUMERIC,
    fkobservationlog            TEXT
);

-- 5. Eionet code lists (from the downloaded SKOS RDFs)
-- Loaded as tables so that labels can be queried without network access and
-- IRI resolution can be checked (verify check 5). The IRIs remain the
-- dd.eionet.europa.eu URIs.
CREATE TABLE aq_pollutant_vocab (
    pollutant_code              INTEGER NOT NULL PRIMARY KEY,
    uri                         TEXT NOT NULL,
    notation                    TEXT,       -- NO2 / PM10 / O3
    preflabel                   TEXT        -- "Nitrogen dioxide (air)"
);

CREATE TABLE aq_validity_vocab (
    validity_code               INTEGER NOT NULL PRIMARY KEY,
    uri                         TEXT NOT NULL,
    preflabel                   TEXT
);

CREATE TABLE aq_verification_vocab (
    verification_code           INTEGER NOT NULL PRIMARY KEY,
    uri                         TEXT NOT NULL,
    preflabel                   TEXT
);

-- The two further code lists whose IRIs occur in the data
-- (aq_station.timezone holds the full timezone URI; observations with
-- aggtype 'day' point to aggregationprocess/P1D). Loaded in full (13 / 93
-- concepts). The codes are strings ("UTC+01", "P1D", "AOT40c-P5Y").
-- measurementequipment is not loaded: the column is empty in all DE rows.
CREATE TABLE aq_timezone_vocab (
    timezone_code               TEXT NOT NULL PRIMARY KEY,  -- UTC+01
    uri                         TEXT NOT NULL,
    notation                    TEXT,
    preflabel                   TEXT
);

CREATE TABLE aq_aggregationprocess_vocab (
    aggregation_code            TEXT NOT NULL PRIMARY KEY,  -- P1D
    uri                         TEXT NOT NULL,
    notation                    TEXT,
    preflabel                   TEXT
);

-- 6. Indexes
-- Without these, the aggregate checks in verify_sparql.py run into the
-- statement_timeout at 18.5 million rows.
CREATE INDEX idx_obs_sp        ON aq_observation (samplingpoint);
CREATE INDEX idx_obs_poll      ON aq_observation (pollutant);
CREATE INDEX idx_obs_start     ON aq_observation (start_time);
CREATE INDEX idx_obs_agg       ON aq_observation (aggtype);
CREATE INDEX idx_obs_validity  ON aq_observation (validity);
-- The aggregate check (daily mean of one station) uses this index:
CREATE INDEX idx_obs_sp_start  ON aq_observation (samplingpoint, start_time);
-- Expression indexes for the UTC+01 view in section 7: Ontop filters on
-- the view columns, and PostgreSQL inlines the view, so the comparison
-- reaches these indexes (timezone(interval, timestamp) is IMMUTABLE).
CREATE INDEX idx_obs_start_ts    ON aq_observation ((start_time AT TIME ZONE INTERVAL '+01:00'));
CREATE INDEX idx_obs_end_ts      ON aq_observation ((end_time AT TIME ZONE INTERVAL '+01:00'));
CREATE INDEX idx_obs_sp_start_ts ON aq_observation (samplingpoint, (start_time AT TIME ZONE INTERVAL '+01:00'));
CREATE INDEX idx_sp_station    ON aq_samplingpoint (airqualitystation);
CREATE INDEX idx_sp_poll       ON aq_samplingpoint (pollutant_code);
CREATE INDEX idx_proc_sp       ON aq_samplingprocess (samplingpoint);

-- 7. Observation times with offset — view for the Ontop mapping
-- Start/End are UTC+01 clock times without daylight saving (hourly and
-- var values; daily values are in the station's reported time zone, which
-- is UTC+01 for every DE station). The view attaches that offset, so the
-- columns are TIMESTAMPTZ instants. The Ontop endpoint runs its JVM in
-- GMT+01:00, which makes the JDBC session render them as
-- "2022-01-01T00:00:00+01:00". The view has no key of its own; the lens
-- file (eea_airquality.lenses.json) declares observation_id unique, so
-- Ontop does not wrap it in a DISTINCT.
CREATE VIEW aq_observation_ts AS
SELECT observation_id,
       start_time AT TIME ZONE INTERVAL '+01:00' AS start_ts,
       end_time   AT TIME ZONE INTERVAL '+01:00' AS end_ts
FROM aq_observation;
