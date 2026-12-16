-- AGRIBALYSE 3.2 Core (LCI), relational target schema for Ontop.
-- Source: openLCA database `agribalyse 3.2 core.zolca` (Apache Derby, openLCA 2
-- schema), exported table by table with mapping/extract_zolca.py:
--   17,968 processes | 365,021 exchanges | 89,860 flows | 23 flow properties
--   179 units | 21 unit groups | 581 locations | 60 sources
--   115,590 process parameters | 35,891 allocation factors
--
-- Table and column names follow ../../uslci/mapping/schema.sql so that both
-- openLCA-derived participants share one layout. Columns that are empty for
-- every row of this source (validity period, technology/geography/time
-- descriptions, data generator, publication, default providers, costs, ...)
-- are left out; see ../MODELING.md.
--
-- Target system: PostgreSQL (Ontop reference).

-- Process = ORIONT Activity
CREATE TABLE lci_process (
    process_id                   VARCHAR(60)   NOT NULL PRIMARY KEY,  -- openLCA REF_ID (UUID)
    name                         TEXT,
    category                     TEXT,          -- '/'-separated category path
    description                  TEXT,          -- e-mail addresses / telephone numbers removed
    process_type                 VARCHAR(40),   -- UNIT_PROCESS | LCI_RESULT
    is_infrastructure            BOOLEAN,
    location_id                  VARCHAR(60),   -- -> lci_location
    default_allocation_method    VARCHAR(60),
    process_tag                  VARCHAR(60),   -- openLCA tag: material | processing | use | ...
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ,
    -- from the process documentation (TBL_PROCESS_DOCS)
    creation_date                TIMESTAMPTZ,
    inventory_method_description TEXT,
    data_treatment_description   TEXT,
    sampling_description         TEXT,
    project_description          TEXT,
    is_copyright_protected       BOOLEAN,
    -- extracted from the process name (see MODELING.md)
    ciqual_code                  VARCHAR(20),   -- '[Ciqual code: 12112]' -> '12112'
    is_placeholder               BOOLEAN NOT NULL  -- name starts with '[Dummy]'
);

CREATE INDEX idx_process_location ON lci_process (location_id);
CREATE INDEX idx_process_type     ON lci_process (process_type);
CREATE INDEX idx_process_category ON lci_process (category);
CREATE INDEX idx_process_ciqual   ON lci_process (ciqual_code);

-- Flow = the substance/product itself (openLCA REF_ID).
CREATE TABLE lci_flow (
    flow_id                      VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    category                     TEXT,          -- 'Elementary flows/Emission to air/...' etc.
    description                  TEXT,
    flow_type                    VARCHAR(30),   -- PRODUCT_FLOW|ELEMENTARY_FLOW|WASTE_FLOW
    is_infrastructure            BOOLEAN,
    cas                          VARCHAR(60),
    formula                      VARCHAR(255),
    flow_tag                     VARCHAR(255),
    ref_unit                     VARCHAR(60),   -- reference unit of the reference flow property
    ref_flow_property_id         VARCHAR(60),   -- -> lci_flow_property
    location_id                  VARCHAR(60),   -- -> lci_location
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ
);

CREATE INDEX idx_flow_type     ON lci_flow (flow_type);
CREATE INDEX idx_flow_category ON lci_flow (category);
CREATE INDEX idx_flow_name     ON lci_flow (name);

-- Exchange = one input or output of a process.
CREATE TABLE lci_exchange (
    process_id                   VARCHAR(60)   NOT NULL,
    internal_id                  INTEGER       NOT NULL,
    flow_id                      VARCHAR(60),
    is_input                     BOOLEAN,
    is_quantitative_reference    BOOLEAN,       -- the functional unit
    is_avoided_product           BOOLEAN,
    amount                       DOUBLE PRECISION,
    amount_formula               TEXT,
    unit_id                      VARCHAR(60),
    unit_name                    VARCHAR(60),
    flow_property_id             VARCHAR(60),
    description                  TEXT,
    uncertainty_type             VARCHAR(40),
    uncertainty_mean             DOUBLE PRECISION,  -- normal
    uncertainty_sd               DOUBLE PRECISION,  -- normal
    uncertainty_geom_mean        DOUBLE PRECISION,  -- log-normal
    uncertainty_geom_sd          DOUBLE PRECISION,  -- log-normal
    uncertainty_minimum          DOUBLE PRECISION,  -- triangle, uniform
    uncertainty_mode             DOUBLE PRECISION,  -- triangle
    uncertainty_maximum          DOUBLE PRECISION,  -- triangle, uniform
    PRIMARY KEY (process_id, internal_id)
);

CREATE INDEX idx_exchange_flow     ON lci_exchange (flow_id);
CREATE INDEX idx_exchange_process  ON lci_exchange (process_id);
CREATE INDEX idx_exchange_input    ON lci_exchange (is_input);

-- Flow properties, units, unit groups
CREATE TABLE lci_flow_property (
    flow_property_id             VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(200),
    category                     TEXT,
    description                  TEXT,
    flow_property_type           VARCHAR(40),
    unit_group_id                VARCHAR(60)
);

CREATE TABLE lci_unit_group (
    unit_group_id                VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(200),
    category                     TEXT,
    reference_unit_id            VARCHAR(60),   -- -> lci_unit
    default_flow_property_id     VARCHAR(60)    -- -> lci_flow_property
);

CREATE TABLE lci_unit (
    unit_id                      VARCHAR(60)   NOT NULL PRIMARY KEY,
    unit_group_id                VARCHAR(60),
    unit_group_name              VARCHAR(200),
    name                         VARCHAR(60),
    description                  TEXT,
    synonyms                     VARCHAR(255),
    conversion_factor            DOUBLE PRECISION,
    is_reference_unit            BOOLEAN
);

-- Which flow properties does a flow carry (n:m)
CREATE TABLE lci_flow_property_factor (
    flow_id                      VARCHAR(60)   NOT NULL,
    flow_property_id             VARCHAR(60)   NOT NULL,
    conversion_factor            DOUBLE PRECISION,
    is_ref_flow_property         BOOLEAN,
    PRIMARY KEY (flow_id, flow_property_id)
);

-- Location, source
CREATE TABLE lci_location (
    location_id                  VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(300),
    code                         VARCHAR(60),
    category                     TEXT,
    description                  TEXT,
    latitude                     DOUBLE PRECISION,
    longitude                    DOUBLE PRECISION
);

CREATE TABLE lci_source (
    source_id                    VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    category                     TEXT,
    description                  TEXT,
    url                          TEXT
);

-- Sources cited by a process (n:m)
CREATE TABLE lci_process_source (
    process_id                   VARCHAR(60)   NOT NULL,
    source_id                    VARCHAR(60)   NOT NULL,
    PRIMARY KEY (process_id, source_id)
);

-- Process parameters and allocation factors
CREATE TABLE lci_parameter (
    parameter_id                 VARCHAR(60)   NOT NULL PRIMARY KEY,  -- openLCA REF_ID
    process_id                   VARCHAR(60)   NOT NULL,              -- -> lci_process
    name                         VARCHAR(255),
    description                  TEXT,
    is_input_parameter           BOOLEAN,
    value                        DOUBLE PRECISION,
    formula                      TEXT,
    uncertainty_type             VARCHAR(40),
    uncertainty_geom_mean        DOUBLE PRECISION,
    uncertainty_geom_sd          DOUBLE PRECISION
);

CREATE INDEX idx_parameter_process ON lci_parameter (process_id);

CREATE TABLE lci_allocation_factor (
    allocation_factor_id         BIGINT        NOT NULL PRIMARY KEY,  -- openLCA row ID
    process_id                   VARCHAR(60)   NOT NULL,              -- -> lci_process
    product_flow_id              VARCHAR(60)   NOT NULL,              -- -> lci_flow
    allocation_type              VARCHAR(20),   -- PHYSICAL | ECONOMIC | CAUSAL
    value                        DOUBLE PRECISION,
    formula                      TEXT,
    exchange_internal_id         INTEGER        -- causal only: -> lci_exchange(process_id, internal_id)
);

CREATE INDEX idx_allocation_process ON lci_allocation_factor (process_id);
