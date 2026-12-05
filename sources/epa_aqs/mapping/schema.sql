-- US EPA Air Quality System (AQS) / AirData — PostgreSQL schema
-- The SQL schema keeps the original columns of the source. The AQS CSVs
-- carry columns with spaces and capital letters ("State Code",
-- "Sample Measurement"); these are mapped to PG-friendly lowercase_snake_case,
-- the original name is given as a comment on the column.
--
-- Keys (the central peculiarity of the source):
--   Site    = (state_code, county_code, site_number)                 3 parts
--   Monitor = Site + (parameter_code, poc)                           5 parts
-- AQS has no single-column site or monitor ID. The composite keys therefore
-- stay composite; no surrogate ID is introduced (the IRIs in the R2RML are
-- assembled from the original parts).
-- All codes stay TEXT: they are zero-padded ("01", "003", "0010") and would
-- lose their identity as integers.

DROP TABLE IF EXISTS aqs_hourly       CASCADE;
DROP TABLE IF EXISTS aqs_monitor      CASCADE;
DROP TABLE IF EXISTS aqs_site         CASCADE;
DROP TABLE IF EXISTS aqs_parameter    CASCADE;
DROP TABLE IF EXISTS aqs_param_eionet CASCADE;

-- 1. Parameter code list (from the official EPA code table parameters.csv)
CREATE TABLE aqs_parameter (
    parameter_code          TEXT PRIMARY KEY,   -- "Parameter Code"
    parameter_name          TEXT,               -- "Parameter"
    parameter_abbreviation  TEXT,               -- "Parameter Abbreviation"
    parameter_alternate_name TEXT,              -- "Parameter Alternate Name"
    cas_number              TEXT,               -- "CAS Number"
    standard_units          TEXT,               -- "Standard Units"
    still_valid             TEXT,               -- "Still Valid"
    round_or_truncate       TEXT                -- "Round or Truncate"
);
COMMENT ON TABLE  aqs_parameter IS 'EPA AQS parameter code table (parameters.csv), 1491 codes';
COMMENT ON COLUMN aqs_parameter.parameter_abbreviation IS 'Short notation (O3, NO2) = join key to the Eionet notation';

-- 2. Bridge EU <-> US: AQS parameter -> Eionet aq/pollutant
-- Built by data/build_parameter_codelist.py via notation match.
-- Mapped as skos:closeMatch (not exactMatch, see ontology).
CREATE TABLE aqs_param_eionet (
    parameter_code      TEXT PRIMARY KEY REFERENCES aqs_parameter(parameter_code),
    abbreviation        TEXT NOT NULL,
    epa_parameter_name  TEXT,
    eionet_uri          TEXT NOT NULL,
    eionet_label        TEXT,
    eionet_notation     TEXT
);
COMMENT ON TABLE aqs_param_eionet IS 'closeMatch bridge to dd.eionet.europa.eu/vocabulary/aq/pollutant (eea_airquality/eea_industrial family)';

-- 3. Sites (aqs_sites.csv) — sosa:Platform
CREATE TABLE aqs_site (
    state_code              TEXT NOT NULL,      -- "State Code"    FIPS, zero-padded
    county_code             TEXT NOT NULL,      -- "County Code"
    site_number             TEXT NOT NULL,      -- "Site Number"   (hourly: "Site Num")
    latitude                DOUBLE PRECISION,   -- "Latitude"
    longitude               DOUBLE PRECISION,   -- "Longitude"
    datum                   TEXT,               -- "Datum"         WGS84 | NAD83 (mixed)
    elevation               DOUBLE PRECISION,   -- "Elevation"
    land_use                TEXT,               -- "Land Use"
    location_setting        TEXT,               -- "Location Setting"
    site_established_date   DATE,               -- "Site Established Date"
    site_closed_date        DATE,               -- "Site Closed Date"
    met_site_state_code     TEXT,               -- "Met Site State Code"
    met_site_county_code    TEXT,               -- "Met Site County Code"
    met_site_site_number    TEXT,               -- "Met Site Site Number"
    met_site_type           TEXT,               -- "Met Site Type"
    met_site_distance       DOUBLE PRECISION,   -- "Met Site Distance"
    met_site_direction      TEXT,               -- "Met Site Direction"
    gmt_offset              INTEGER,            -- "GMT Offset"
    owning_agency           TEXT,               -- "Owning Agency"
    local_site_name         TEXT,               -- "Local Site Name"
    address                 TEXT,               -- "Address"
    zip_code                TEXT,               -- "Zip Code"
    state_name              TEXT,               -- "State Name"
    county_name             TEXT,               -- "County Name"
    city_name               TEXT,               -- "City Name"
    cbsa_name               TEXT,               -- "CBSA Name"
    tribe_name              TEXT,               -- "Tribe Name"
    extraction_date         DATE,               -- "Extraction Date"
    PRIMARY KEY (state_code, county_code, site_number)
);
COMMENT ON TABLE  aqs_site IS 'AQS monitoring sites (aqs_sites.csv) -> sosa:Platform';
COMMENT ON COLUMN aqs_site.datum IS 'Source mixes WGS84 and NAD83 within one file — NOT reprojected';

-- 4. Monitors (aqs_monitors.csv) — sosa:Sensor
-- Key with 5 parts: site + parameter + POC. The POC distinguishes several
-- instruments that measure the same substance at the same site.
CREATE TABLE aqs_monitor (
    state_code              TEXT NOT NULL,      -- "State Code"
    county_code             TEXT NOT NULL,      -- "County Code"
    site_number             TEXT NOT NULL,      -- "Site Number"
    parameter_code          TEXT NOT NULL,      -- "Parameter Code"
    parameter_name          TEXT,               -- "Parameter Name"
    poc                     INTEGER NOT NULL,   -- "POC"  Parameter Occurrence Code
    latitude                DOUBLE PRECISION,   -- "Latitude"
    longitude               DOUBLE PRECISION,   -- "Longitude"
    datum                   TEXT,               -- "Datum"
    first_year_of_data      INTEGER,            -- "First Year of Data"
    last_sample_date        DATE,               -- "Last Sample Date"
    monitor_type            TEXT,               -- "Monitor Type"
    networks                TEXT,               -- "Networks"
    reporting_agency        TEXT,               -- "Reporting Agency"
    pqao                    TEXT,               -- "PQAO"
    collecting_agency       TEXT,               -- "Collecting Agency"
    exclusions              TEXT,               -- "Exclusions"
    monitoring_objective    TEXT,               -- "Monitoring Objective"
    last_method_code        TEXT,               -- "Last Method Code"
    last_method             TEXT,               -- "Last Method"
    measurement_scale       TEXT,               -- "Measurement Scale"
    measurement_scale_def   TEXT,               -- "Measurement Scale Definition"
    naaqs_primary_monitor   TEXT,               -- "NAAQS Primary Monitor"
    qa_primary_monitor      TEXT,               -- "QA Primary Monitor"
    local_site_name         TEXT,               -- "Local Site Name"
    address                 TEXT,               -- "Address"
    state_name              TEXT,               -- "State Name"
    county_name             TEXT,               -- "County Name"
    city_name               TEXT,               -- "City Name"
    cbsa_name               TEXT,               -- "CBSA Name"
    tribe_name              TEXT,               -- "Tribe Name"
    extraction_date         DATE,               -- "Extraction Date"
    PRIMARY KEY (state_code, county_code, site_number, parameter_code, poc)
);
COMMENT ON TABLE  aqs_monitor IS 'AQS monitors (aqs_monitors.csv) -> sosa:Sensor; identity = site+parameter+POC';
COMMENT ON COLUMN aqs_monitor.poc IS 'Parameter Occurrence Code: separates several instruments for the same substance at the same site';

-- 5. Hourly values (hourly_44201_2023.csv + hourly_42602_2023.csv)
-- sosa:Observation. Both parameter files go into one table; the source
-- separates them only for download, the rows have the same schema.
--
-- obs_id: technical surrogate ID (BIGSERIAL). Rationale: the domain key
-- would have 6 parts (site+parameter+POC+GMT timestamp); it works as an
-- IRI template, but is expensive as a join key in a 12.6-million-row table.
-- The IRI in the R2RML is nevertheless built from the domain parts (not
-- from obs_id) so that the IRIs are stable and meaningful.
CREATE TABLE aqs_hourly (
    obs_id                  BIGSERIAL PRIMARY KEY,
    state_code              TEXT NOT NULL,      -- "State Code"
    county_code             TEXT NOT NULL,      -- "County Code"
    site_num                TEXT NOT NULL,      -- "Site Num"   (master file: "Site Number")
    parameter_code          TEXT NOT NULL,      -- "Parameter Code"
    poc                     INTEGER NOT NULL,   -- "POC"
    latitude                DOUBLE PRECISION,   -- "Latitude"
    longitude               DOUBLE PRECISION,   -- "Longitude"
    datum                   TEXT,               -- "Datum"
    parameter_name          TEXT,               -- "Parameter Name"
    date_local              DATE,               -- "Date Local"
    time_local              TEXT,               -- "Time Local"   "HH:MM"
    datetime_local          TIMESTAMP,          -- derived: "Date Local" + "Time Local"
    date_gmt                DATE,               -- "Date GMT"
    time_gmt                TEXT,               -- "Time GMT"     "HH:MM"
    datetime_gmt            TIMESTAMP,          -- derived: "Date GMT" + "Time GMT"
    datetime_gmt_end        TIMESTAMP,          -- derived: datetime_gmt + 1 hour (interval end)
    sample_measurement      DOUBLE PRECISION,   -- "Sample Measurement"
    units_of_measure        TEXT,               -- "Units of Measure"
    mdl                     DOUBLE PRECISION,   -- "MDL"
    uncertainty             DOUBLE PRECISION,   -- "Uncertainty"
    qualifier               TEXT,               -- "Qualifier"
    method_type             TEXT,               -- "Method Type"  FRM | FEM | Non-FRM
    method_code             TEXT,               -- "Method Code"
    method_name             TEXT,               -- "Method Name"
    state_name              TEXT,               -- "State Name"
    county_name             TEXT,               -- "County Name"
    date_of_last_change     DATE                -- "Date of Last Change"
);
COMMENT ON TABLE  aqs_hourly IS 'AQS hourly raw data 2023, ozone (44201) + NO2 (42602) -> sosa:Observation';
COMMENT ON COLUMN aqs_hourly.datetime_local IS 'Local STANDARD time (without daylight saving time), assembled during loading';
COMMENT ON COLUMN aqs_hourly.datetime_gmt_end IS 'End of the measurement hour; makes the implicit hourly interval explicit for time:Interval';

-- 6. Indexes (after loading; see load_epa_aqs.py)
-- are created by the loader after the COPY, otherwise loading takes many
-- times longer.
