-- GHG emission factors (UK DEFRA + US EPA): target schema for Ontop.
-- Two independent registries with the same semantics but different
-- structure; there is no identifier join between them, only semantic alignment.
--
--   DEFRA  'Factors by Category' sheet, 8,740 factor rows, flat-file format:
--          ID | Scope | Level 1..4 | Column Text | UOM | GHG/Unit | value
--          A four-level category hierarchy, machine-readable by design.
--
--   EPA    'Emission Factors Hub' sheet, ~591 rows, block layout: several
--          logical tables stacked in one sheet, separated by heading rows.
--          Parsed table by table rather than via one header row.
--
-- Both are unified into one fact table with a `registry` discriminator, so that
-- "compare the DEFRA and EPA factor for the same fuel" is a single query.

CREATE TABLE ghg_registry (
    registry_code                VARCHAR(20)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    publisher                    TEXT,
    year                         INTEGER,
    licence                      TEXT,
    source_url                   TEXT
);

-- One row per emission conversion factor.
CREATE TABLE ghg_factor (
    factor_id                    BIGSERIAL     PRIMARY KEY,
    registry_code                VARCHAR(20)   NOT NULL,
    source_ref                   VARCHAR(120), -- DEFRA: original ID string
    scope                        VARCHAR(40),  -- 'Scope 1' | 'Scope 2' | 'Scope 3'
    level_1                      TEXT,         -- DEFRA hierarchy / EPA block name
    level_2                      TEXT,
    level_3                      TEXT,
    level_4                      TEXT,
    column_text                  TEXT,         -- further qualifier
    activity_unit                VARCHAR(120), -- UOM: unit of the activity data
    ghg_unit                     VARCHAR(160), -- 'kg CO2e', 'kg CO2e of CH4 per unit'
    target_gas                   VARCHAR(40),  -- CO2e | CO2 | CH4 | N2O (parsed)
    value                        DOUBLE PRECISION
);

CREATE INDEX idx_ghg_registry ON ghg_factor (registry_code);
CREATE INDEX idx_ghg_scope    ON ghg_factor (scope);
CREATE INDEX idx_ghg_l1       ON ghg_factor (level_1);
CREATE INDEX idx_ghg_l3       ON ghg_factor (level_3);
CREATE INDEX idx_ghg_gas      ON ghg_factor (target_gas);

-- Global warming potentials, published by both registries.
CREATE TABLE ghg_gwp (
    registry_code                VARCHAR(20)   NOT NULL,
    gas                          VARCHAR(40)   NOT NULL,
    gwp_100yr                    DOUBLE PRECISION,
    PRIMARY KEY (registry_code, gas)
);
