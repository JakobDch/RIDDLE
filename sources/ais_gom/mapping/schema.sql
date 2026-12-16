-- ais_gom: NOAA/BOEM MarineCadastre AIS, Gulf of Mexico, 2023-01.
-- The column names keep the original fields of the source (MMSI,
-- BaseDateTime, LAT, LON, SOG, COG, VesselType ...) in Postgres lower case.
--
-- The database backend has no PostGIS, therefore:
--   * location is kept as lat/lon DOUBLE PRECISION with B-tree indexes;
--   * the proximity join to bsee uses bounding-box arithmetic plus a
--     haversine recomputation (see verify_sparql.py), not ST_DWithin;
--   * geo:asWKT is a materialised text column (wkt), so the R2RML mapping
--     needs no run-time CONCAT (nested expressions over template IRIs take
--     minutes on large tables in Ontop).

DROP TABLE IF EXISTS ais_position CASCADE;
DROP TABLE IF EXISTS ais_trajectory CASCADE;
DROP TABLE IF EXISTS ais_vessel CASCADE;
DROP TABLE IF EXISTS ais_vessel_type CASCADE;

-- 1. Vessel type code list (ITU-R M.1371); feeds the SKOS concepts.
CREATE TABLE ais_vessel_type (
    vessel_type   INTEGER      NOT NULL PRIMARY KEY,
    type_label    VARCHAR(120) NOT NULL,
    type_group    VARCHAR(60)  NOT NULL,   -- Cargo, Tanker, Passenger, ...
    group_slug    VARCHAR(40)  NOT NULL    -- IRI-safe: TugTowing, ...
);

-- 2. Vessel master data, derived, one row per MMSI.
-- Not a register: all fields except the MMSI are self-reported in the AIS
-- static messages and may be missing, outdated or wrong. A vessel can transmit
-- under several names or types within the month; the load takes the most
-- frequent value and counts the deviations in type_variants.
CREATE TABLE ais_vessel (
    mmsi               VARCHAR(9)   NOT NULL PRIMARY KEY,
    vessel_name        VARCHAR(200),
    imo                VARCHAR(20),
    call_sign          VARCHAR(20),
    vessel_type        INTEGER,
    length             DOUBLE PRECISION,
    width              DOUBLE PRECISION,
    draft              DOUBLE PRECISION,
    cargo              VARCHAR(20),
    transceiver_class  VARCHAR(4),
    n_obs              INTEGER      NOT NULL DEFAULT 0,
    type_variants      INTEGER      NOT NULL DEFAULT 1,  -- >1 = contradictory
    first_seen         TIMESTAMP,
    last_seen          TIMESTAMP,
    CONSTRAINT fk_vessel_type FOREIGN KEY (vessel_type)
        REFERENCES ais_vessel_type (vessel_type)
);

-- 3. Position reports, thinned to a 5-minute grid (see README, "The extract").
-- report_id is a synthetic key: the source has none, and the pair
-- (mmsi, base_date_time), unique after resampling, is unwieldy in an IRI.
CREATE TABLE ais_position (
    report_id       BIGINT           NOT NULL PRIMARY KEY,
    mmsi            VARCHAR(9)       NOT NULL,
    base_date_time  TIMESTAMP        NOT NULL,
    lat             DOUBLE PRECISION NOT NULL,
    lon             DOUBLE PRECISION NOT NULL,
    sog             DOUBLE PRECISION,   -- knots;   102.3 = "not available"
    cog             DOUBLE PRECISION,   -- degrees; 360   = "not available"
    heading         DOUBLE PRECISION,   -- degrees; 511   = "not available"
    status          VARCHAR(10),        -- ITU navigational status
    vessel_type     INTEGER,
    report_date     DATE             NOT NULL,
    wkt             TEXT             NOT NULL   -- "POINT(lon lat)", materialised
);

-- 4. Daily trajectories, aggregated at load time: one vessel on one UTC
-- calendar day. The daily cut is a convention: a voyage across midnight falls
-- into two trajectories, so "the voyage" of a vessel is underspecified.
CREATE TABLE ais_trajectory (
    traj_id           VARCHAR(24)      NOT NULL PRIMARY KEY,  -- {mmsi}_{yyyymmdd}
    mmsi              VARCHAR(9)       NOT NULL,
    traj_date         DATE             NOT NULL,
    start_time        TIMESTAMP        NOT NULL,
    end_time          TIMESTAMP        NOT NULL,
    report_count      INTEGER          NOT NULL,
    max_sog           DOUBLE PRECISION,
    avg_sog           DOUBLE PRECISION,
    stationary_share  DOUBLE PRECISION,   -- share of reports with SOG < 0.5 kn
    min_lat           DOUBLE PRECISION,
    max_lat           DOUBLE PRECISION,
    min_lon           DOUBLE PRECISION,
    max_lon           DOUBLE PRECISION
);

-- 5. Indexes
-- Without PostGIS the proximity join rests on these B-trees alone. The
-- composite index (lat, lon) serves the bounding-box pre-selection:
-- Postgres cuts by lat first and filters lon within the index.
CREATE INDEX ix_pos_lat_lon   ON ais_position (lat, lon);
CREATE INDEX ix_pos_mmsi_time ON ais_position (mmsi, base_date_time);
CREATE INDEX ix_pos_time      ON ais_position (base_date_time);
CREATE INDEX ix_pos_date      ON ais_position (report_date);
CREATE INDEX ix_pos_type      ON ais_position (vessel_type);
CREATE INDEX ix_pos_sog       ON ais_position (sog);

CREATE INDEX ix_traj_mmsi ON ais_trajectory (mmsi);
CREATE INDEX ix_traj_date ON ais_trajectory (traj_date);
CREATE INDEX ix_traj_bbox ON ais_trajectory (min_lat, max_lat);

CREATE INDEX ix_vessel_type ON ais_vessel (vessel_type);
CREATE INDEX ix_vessel_imo  ON ais_vessel (imo);
CREATE INDEX ix_vessel_name ON ais_vessel (vessel_name);
