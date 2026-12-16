-- eia_stats — aggregated US energy statistics of the EIA (Data Cube)
--
-- Source: U.S. Energy Information Administration (public domain).
--
-- The macro counterpart to the plant register `eia860`: same agency, same
-- states, partly the same fuel codes, but a different data shape:
--
--   eia860 (micro)                     eia_stats (macro)
--   one record per facility            one row per combination of dimensions
--   entities with attributes           observations (qb:Observation)
--   reference date 2023                time series 1990/2001-2026
--   threshold 1 MW                     includes estimated small-scale units (DPV)
--   Utility -> Plant -> Generator      State x Sector x FuelType x Period
--
-- "How much solar capacity does California have?" can be answered from both
-- datasets, with systematically different numbers (register status vs.
-- official aggregate, DPV missing from the register, utility vs. total scope).
--
-- The SQL schema keeps the original field names of the EIA (stateid,
-- producertypeid, energysourceid, sectorid, fueltypeid, plantcode,
-- primemover); the English qb: terms are in the ontology and R2RML.
--
-- All tables are in long format (one row = one observation = one value),
-- the counterpart of qb:Observation, without an unpivot step (such as the
-- CROSS JOIN LATERAL used for `ocds`).
--
-- Several measures per route: `measure` is a column of its own (measure
-- dimension, qb:measureType). The EIA-923 route delivers 14 measures (GEN,
-- CONS_*, COST*, RECEIPTS*, STOCKS, ASH_CONTENT, SULFUR_CONTENT), each with
-- its own unit; a cube with one value column per measure would be 90 % empty.
-- Hence measure as a dimension, `units` as an attribute.


-- 1. Capability — route state-electricity-profiles/capability
-- Existing capacity per State x Producer Type x Energy Source, annually
-- 1990-2024; the macro counterpart to eia860_generator.
--
-- Four measures (see data/DOWNLOAD.md, section 2):
--   nameplate-capacity  MW     <-> eia860_generator.nameplate_capacity_mw
--   summer-capacity     MW     <-> eia860_generator.summer_capacity_mw
--   generators          count  <-> COUNT(*) over eia860_generator
--   facilities          count  <-> COUNT(DISTINCT plant_code)
-- The aggregate side can thus be recomputed row by row from the register
-- (micro-macro comparison).
CREATE TABLE eia_stats_capability (
    obs_id          BIGSERIAL    PRIMARY KEY,
    period          INTEGER      NOT NULL,   -- year
    stateid         TEXT         NOT NULL,   -- 2-letter code, join to eia860.state
    producertypeid  TEXT         NOT NULL,   -- EU|IPP|CHP_*|COM|IND|TOT (TOT = aggregate)
    energysourceid  TEXT         NOT NULL,   -- 14 groups, ALL = aggregate
    measure         TEXT         NOT NULL,   -- nameplate-capacity | summer-capacity
                                             -- | generators | facilities
    value           DOUBLE PRECISION,        -- NULL where the source reports '.'
    units           TEXT
);

-- 2. Electric power operational data (Form EIA-923), annual only
-- Generation, fuel consumption, fuel cost and fuel properties per
-- Location x Sector x FuelType x year.
--
-- `location` mixes hierarchy levels: 51 states + DC + PR, Census regions
-- (NEW, MAT, ENC, WNC, SAT, ESC, WSC, MTN, PCC, PCN, 90) and 'US' (national
-- total). Summing over all rows counts values three to four times. The same
-- holds for sectorid (99 = All Sectors, 98 = Electric Power, ...) and
-- fueltypeid (ALL, FOS, REN, COW, ... are aggregates over individual fuels).
CREATE TABLE eia_stats_epod (
    obs_id          BIGSERIAL    PRIMARY KEY,
    period          INTEGER      NOT NULL,
    location        TEXT         NOT NULL,   -- State | Census Region | US
    sectorid        TEXT         NOT NULL,   -- 1..8 individual sectors, 90..99 aggregates
    fueltypeid      TEXT         NOT NULL,   -- 45 codes, some of them aggregates
    measure         TEXT         NOT NULL,   -- GEN | CONS_* | COST* | RECEIPTS* | ...
    value           DOUBLE PRECISION,
    units           TEXT                     -- differs per measure
);

-- 3. Facility fuel (Form EIA-923 per plant) — the federation join
-- Generation per power plant and year. `plantcode` is the same key as
-- eia860_plant.plant_code, so the observation is attached to the register
-- plant without string matching (the R2RML produces the eia860 plant IRI,
-- see eia_stats.r2rml.ttl).
--
-- Restricted to annual values, fueltypeid='ALL' and primemover='ALL' (plant
-- totals), and plantcodes that exist in the eia860 database.
CREATE TABLE eia_stats_facility_fuel (
    obs_id          BIGSERIAL    PRIMARY KEY,
    period          INTEGER      NOT NULL,
    plantcode       INTEGER      NOT NULL,   -- == eia860_plant.plant_code
    fueltypeid      TEXT         NOT NULL,   -- 'ALL' (plant total)
    primemover      TEXT         NOT NULL,   -- 'ALL' (plant total)
    measure         TEXT         NOT NULL,   -- 'GEN'
    value           DOUBLE PRECISION,
    units           TEXT                     -- 'megawatthours'
);

-- 3b. Facility fuel, monthly
-- Same route and cut as table 3 (plant totals, measure GEN, eia860 plant
-- filter), frequency monthly, 2001-01 to 2025-12 (no 2026 months).
-- Separate table so that the annual observations stay separate; the mapping
-- gives the months no eiastat:refYear (see eia_stats.r2rml.ttl, section 3b).
CREATE TABLE eia_stats_facility_fuel_monthly (
    obs_id          BIGSERIAL    PRIMARY KEY,
    period          TEXT         NOT NULL,   -- 'YYYY-MM' (xsd:gYearMonth)
    plantcode       INTEGER      NOT NULL,   -- == eia860_plant.plant_code
    fueltypeid      TEXT         NOT NULL,   -- 'ALL'
    primemover      TEXT         NOT NULL,   -- 'ALL'
    measure         TEXT         NOT NULL,   -- 'GEN'
    value           DOUBLE PRECISION,
    units           TEXT                     -- 'megawatthours'
);

-- 4. Code lists — built from the /facet/ endpoints of API v2
-- Become skos:Concept in one skos:ConceptScheme each. Keeping them in a
-- separate table keeps the R2RML readable and makes the code lists queryable
-- via SPARQL ("which fuel codes exist at all?").
CREATE TABLE eia_stats_codelist (
    scheme          TEXT         NOT NULL,   -- state | producertype | energysource
                                             -- | sector | fueltype | primemover | measure
    code            TEXT         NOT NULL,
    label           TEXT,
    is_aggregate    BOOLEAN      NOT NULL DEFAULT FALSE,  -- sum code?
    PRIMARY KEY (scheme, code)
);

-- 5. Fuel crosswalk to eia860 — skos:closeMatch
-- The aggregate side partly uses coarser or different codes than the register:
--   statistics SPV/DPV/TPV/STH/SUN  <->  register SUN
--   statistics WND/WNT/WNS          <->  register WND
-- DPV (estimated small-scale PV) has no counterpart in the register; a check
-- in verify_sparql.py tests this.
CREATE TABLE eia_stats_fuel_crosswalk (
    stat_scheme     TEXT         NOT NULL,   -- energysource | fueltype
    stat_code       TEXT         NOT NULL,
    eia860_code     TEXT,                    -- NULL = no counterpart in the register
    match_type      TEXT         NOT NULL,   -- closeMatch | exactMatch | broadMatch | narrowMatch | noMatch
    note            TEXT,
    PRIMARY KEY (stat_scheme, stat_code)
);

CREATE INDEX ix_cap_state    ON eia_stats_capability (stateid);
CREATE INDEX ix_cap_src      ON eia_stats_capability (energysourceid);
CREATE INDEX ix_cap_period   ON eia_stats_capability (period);
CREATE INDEX ix_epod_loc     ON eia_stats_epod (location);
CREATE INDEX ix_epod_fuel    ON eia_stats_epod (fueltypeid);
CREATE INDEX ix_epod_measure ON eia_stats_epod (measure);
CREATE INDEX ix_epod_period  ON eia_stats_epod (period);
CREATE INDEX ix_ff_plant     ON eia_stats_facility_fuel (plantcode);
CREATE INDEX ix_ff_period    ON eia_stats_facility_fuel (period);
CREATE INDEX ix_ffm_plant    ON eia_stats_facility_fuel_monthly (plantcode);
CREATE INDEX ix_ffm_period   ON eia_stats_facility_fuel_monthly (period);
