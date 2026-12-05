-- TRACI 2.2 (US EPA): relational target schema for Ontop
-- Source: openLCA JSON-LD export (traci22_fedefl13_jsonld.zip)
--   1 lcia_method | 10 lcia_categories | 308,569 impact factors
--   242 locations | 1 source
--
-- This is the LCIA (impact assessment) layer that sits on top of the LCI
-- inventory in ../uslci. Both use Federal Elementary Flow List (FEDEFL) UUIDs,
-- which is what makes the cross-source join work.
--
-- Structure is a flat three-level hierarchy:
--   method -> category -> factor(flow, value, unit)
-- High cardinality, low depth, in contrast to the deeply chained
-- USLCI process data.

CREATE TABLE lcia_method (
    method_id                    VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(200),
    description                  TEXT,
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ,
    source_id                    VARCHAR(60)
);

CREATE TABLE lcia_category (
    category_id                  VARCHAR(60)   NOT NULL PRIMARY KEY,
    method_id                    VARCHAR(60),
    name                         VARCHAR(200),
    category                     TEXT,          -- grouping path, e.g. 'TRACI 2.2'
    description                  TEXT,
    ref_unit                     VARCHAR(60),   -- e.g. 'kg CO2 eq', 'PM 2.5 eq'
    direction                    VARCHAR(20),   -- INPUT | OUTPUT
    version                      VARCHAR(40),
    last_change                  TIMESTAMPTZ
);

CREATE INDEX idx_cat_method ON lcia_category (method_id);
CREATE INDEX idx_cat_name   ON lcia_category (name);

-- The characterisation factors. flow_id is the FEDEFL UUID and therefore the
-- join key to ../uslci (lci_flow.flow_id / lci_exchange.flow_id).
CREATE TABLE lcia_factor (
    factor_id                    BIGSERIAL     PRIMARY KEY,
    category_id                  VARCHAR(60)   NOT NULL,
    flow_id                      VARCHAR(60)   NOT NULL,
    flow_name                    TEXT,
    flow_category                TEXT,          -- environmental compartment
    value                        DOUBLE PRECISION,
    unit_id                      VARCHAR(60),
    unit_name                    VARCHAR(60),
    flow_property_id             VARCHAR(60),
    flow_property_name           VARCHAR(120),
    location_id                  VARCHAR(60)    -- regionalised factors (107,870 of 308,569)
);

CREATE INDEX idx_factor_flow     ON lcia_factor (flow_id);
CREATE INDEX idx_factor_category ON lcia_factor (category_id);
CREATE INDEX idx_factor_flowcat  ON lcia_factor (flow_category);

CREATE TABLE lcia_location (
    location_id                  VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         VARCHAR(300),
    code                         VARCHAR(60),
    category                     TEXT,
    description                  TEXT,
    latitude                     DOUBLE PRECISION,
    longitude                    DOUBLE PRECISION
);

CREATE TABLE lcia_source (
    source_id                    VARCHAR(60)   NOT NULL PRIMARY KEY,
    name                         TEXT,
    description                  TEXT,
    text_reference               TEXT,
    year                         INTEGER,
    url                          TEXT
);
