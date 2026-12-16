-- USLCI (Federal LCA Commons): relational target schema for Ontop
-- Source: openLCA JSON-LD export of USLCI v1.2026-06.0 (uslci_jsonld.zip):
--   1,425 processes | 4,471 flows | 580 sources | 323 locations | 80 actors
--   12 currencies | 6 flow_properties | 1 unit_group | 1 global parameter
--   (currencies and the global parameter are not loaded)
-- plus the objects the export references but does not contain, taken from the
-- openLCA library U.S._electricity_baseline_v1.2026-06.0 on which the release
-- depends (data/elci_library_objects.json, see extract_library_objects.py):
--   1,245 flows | 17 processes | 18 locations | 2 actors | 2 sources
--   2 flow properties | 4 unit groups
-- Column `library`: NULL for objects of the USLCI repository itself, the
-- library id for objects taken from the library.
--
-- The JSON-LD is already close to relational (process -> exchanges -> flow),
-- so this is a faithful flattening, not a redesign.
--
-- Target system: PostgreSQL (Ontop reference).

-- Process = ORIONT Activity
CREATE TABLE lci_process (
    process_id                   VARCHAR(60)   NOT NULL PRIMARY KEY,  -- @id (UUID)
    name                         TEXT,
    category                     TEXT,          -- '/'-separated NAICS-style path
    description                  TEXT,
    process_type                 VARCHAR(40),   -- UNIT_PROCESS | LCI_RESULT
    is_infrastructure            BOOLEAN,
    location_id                  VARCHAR(60),   -- -> lci_location
    default_allocation_method    VARCHAR(60),
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ,
    -- selected fields from processDocumentation
    valid_from                   TIMESTAMPTZ,
    valid_until                  TIMESTAMPTZ,
    creation_date                TIMESTAMPTZ,
    technology_description       TEXT,
    geography_description        TEXT,
    time_description             TEXT,
    intended_application         TEXT,
    inventory_method_description TEXT,
    completeness_description     TEXT,
    data_selection_description   TEXT,
    data_treatment_description   TEXT,
    sampling_description         TEXT,
    restrictions_description     TEXT,
    is_copyright_protected       BOOLEAN,
    data_generator_id            VARCHAR(60),   -- -> lci_actor
    data_documentor_id           VARCHAR(60),   -- -> lci_actor
    publication_id               VARCHAR(60),    -- -> lci_source
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

CREATE INDEX idx_process_location ON lci_process (location_id);
CREATE INDEX idx_process_type     ON lci_process (process_type);
CREATE INDEX idx_process_category ON lci_process (category);

-- Flow = the substance/product itself. flow_id is the FEDEFL UUID and therefore
-- the join key to ../traci (2,021 of 3,983 elementary flows carry a TRACI factor).
CREATE TABLE lci_flow (
    flow_id                      VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    category                     TEXT,          -- 'Elementary flows/emission/air' etc.
    description                  TEXT,
    flow_type                    VARCHAR(30),   -- PRODUCT_FLOW|ELEMENTARY_FLOW|WASTE_FLOW
    is_infrastructure            BOOLEAN,
    cas                          VARCHAR(60),
    formula                      VARCHAR(200),
    synonyms                     TEXT,
    ref_unit                     VARCHAR(60),
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ,
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

CREATE INDEX idx_flow_type     ON lci_flow (flow_type);
CREATE INDEX idx_flow_category ON lci_flow (category);
CREATE INDEX idx_flow_name     ON lci_flow (name);

-- Exchange = one input or output of a process, the core of the LCI.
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
    flow_property_name           VARCHAR(120),
    default_provider_id          VARCHAR(60),   -- upstream process (supply chain)
    description                  TEXT,
    dq_entry                     VARCHAR(60),
    uncertainty_type             VARCHAR(40),
    uncertainty_mean             DOUBLE PRECISION,
    uncertainty_sd               DOUBLE PRECISION,
    -- the uncertainty parameters openLCA writes
    uncertainty_geom_mean        DOUBLE PRECISION,  -- log-normal
    uncertainty_geom_sd          DOUBLE PRECISION,  -- log-normal
    uncertainty_minimum          DOUBLE PRECISION,  -- triangle, uniform
    uncertainty_mode             DOUBLE PRECISION,  -- triangle
    uncertainty_maximum          DOUBLE PRECISION,  -- triangle, uniform
    PRIMARY KEY (process_id, internal_id)
);

CREATE INDEX idx_exchange_flow     ON lci_exchange (flow_id);
CREATE INDEX idx_exchange_process  ON lci_exchange (process_id);
CREATE INDEX idx_exchange_provider ON lci_exchange (default_provider_id);
CREATE INDEX idx_exchange_input    ON lci_exchange (is_input);

-- Flow properties and units
CREATE TABLE lci_flow_property (
    flow_property_id             VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(200),
    category                     TEXT,
    description                  TEXT,
    flow_property_type           VARCHAR(40),
    unit_group_id                VARCHAR(60),
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

CREATE TABLE lci_unit (
    unit_id                      VARCHAR(60)   NOT NULL PRIMARY KEY,
    unit_group_id                VARCHAR(60),
    unit_group_name              VARCHAR(200),
    name                         VARCHAR(60),
    description                  TEXT,
    conversion_factor            DOUBLE PRECISION,
    is_reference_unit            BOOLEAN,
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

-- Which flow properties does a flow carry (n:m)
CREATE TABLE lci_flow_property_factor (
    flow_id                      VARCHAR(60)   NOT NULL,
    flow_property_id             VARCHAR(60)   NOT NULL,
    conversion_factor            DOUBLE PRECISION,
    is_ref_flow_property         BOOLEAN,
    PRIMARY KEY (flow_id, flow_property_id)
);

-- Location, actor, source
CREATE TABLE lci_location (
    location_id                  VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(300),
    code                         VARCHAR(60),
    category                     TEXT,
    description                  TEXT,
    latitude                     DOUBLE PRECISION,
    longitude                    DOUBLE PRECISION,
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

CREATE TABLE lci_actor (
    actor_id                     VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(300),
    category                     TEXT,
    description                  TEXT,
    country                      VARCHAR(120),
    city                         VARCHAR(120),
    zip_code                     VARCHAR(40),
    address                      TEXT,
    website                      TEXT,
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
    -- email / telephone / telefax exist in the source but are not loaded
    -- (personal contact data of individual researchers).
);

CREATE TABLE lci_source (
    source_id                    VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    category                     TEXT,
    description                  TEXT,
    text_reference               TEXT,
    year                         INTEGER,
    url                          TEXT,
    library                      VARCHAR(80)    -- openLCA library id, NULL = USLCI repository
);

-- Sources cited by a process (n:m)
CREATE TABLE lci_process_source (
    process_id                   VARCHAR(60)   NOT NULL,
    source_id                    VARCHAR(60)   NOT NULL,
    PRIMARY KEY (process_id, source_id)
);

-- Process parameters and allocation factors
-- Parameters: process-scope parameters; 154 of 1,247 carry no @id in the
-- export, so the key is (process, name) -- openLCA requires names to be unique
-- within a process.
CREATE TABLE lci_parameter (
    process_id                   VARCHAR(60)   NOT NULL,              -- -> lci_process
    name                         VARCHAR(255)  NOT NULL,
    description                  TEXT,
    is_input_parameter           BOOLEAN,
    value                        DOUBLE PRECISION,
    formula                      TEXT,
    PRIMARY KEY (process_id, name)
);

-- Allocation factors carry no id in the export; the key is their position in
-- the process's allocationFactors list (1-based).
CREATE TABLE lci_allocation_factor (
    process_id                   VARCHAR(60)   NOT NULL,              -- -> lci_process
    factor_no                    INTEGER       NOT NULL,
    allocation_type              VARCHAR(20),   -- PHYSICAL | ECONOMIC | CAUSAL
    product_flow_id              VARCHAR(60)   NOT NULL,              -- -> lci_flow
    value                        DOUBLE PRECISION,
    exchange_internal_id         INTEGER,       -- causal only: -> lci_exchange(process_id, internal_id)
    PRIMARY KEY (process_id, factor_no)
);

CREATE INDEX idx_allocation_product ON lci_allocation_factor (product_flow_id);
