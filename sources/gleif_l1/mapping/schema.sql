-- GLEIF LEI Level 1 (LEI-CDF 3.1): relational target schema for Ontop.
-- Lossless normalisation of the 338-column golden copy CSV.
-- The CSV unrolls repeatable CDF elements into numbered columns
-- (OtherEntityName.1..5, OtherAddress.1..5, LegalEntityEvent.1..5, ...).
-- These are moved into satellite tables here.
--
-- Target system: PostgreSQL (Ontop reference). For other DBMS only adapt the types.
-- Load path: mapping/load_gleif_l1.py streams the CSV and writes the
--          target tables with COPY

-- Core table: one row per LEI
CREATE TABLE lei_entity (
    lei                          VARCHAR(20)  NOT NULL PRIMARY KEY,
    legal_name                   VARCHAR(1000),
    legal_name_lang              VARCHAR(20),
    legal_jurisdiction           VARCHAR(20),      -- ISO 3166 (country or subdivision)
    legal_form_code              VARCHAR(20),      -- ELF code, e.g. '6CHY'
    other_legal_form             VARCHAR(1000),
    entity_category              VARCHAR(60),      -- GENERAL|FUND|SOLE_PROPRIETOR|BRANCH|...
    entity_sub_category          VARCHAR(60),
    entity_status                VARCHAR(30),      -- ACTIVE|INACTIVE|NULL
    entity_creation_date         TIMESTAMPTZ   ,
    entity_expiration_date       TIMESTAMPTZ   ,
    entity_expiration_reason     VARCHAR(120),
    -- Entry in the national business register (bridge to npd/mastr)
    ra_id                        VARCHAR(30),      -- GLEIF RA code, e.g. 'RA000472'
    ra_entity_id                 VARCHAR(500),     -- national registry number, 'HRB 3832'
    ra_other_id                  VARCHAR(500),
    -- Registration life cycle
    reg_initial_date             TIMESTAMPTZ   ,
    reg_last_update              TIMESTAMPTZ   ,
    reg_status                   VARCHAR(40),      -- ISSUED|LAPSED|RETIRED|PENDING_*
    reg_next_renewal             TIMESTAMPTZ   ,
    reg_managing_lou             VARCHAR(30),      -- LEI of the managing LOU
    reg_validation_sources       VARCHAR(120),
    val_authority_id             VARCHAR(30),
    val_authority_entity_id      VARCHAR(500),
    val_authority_other_id       VARCHAR(500),
    conformity_flag              VARCHAR(40),      -- CDF 3.1: CONFORMING|NON_CONFORMING|NOT_APPLICABLE
    -- Entity.AssociatedEntity (empty in the golden copy 2026-11-04)
    associated_entity_type       VARCHAR(60),      -- FUND_FAMILY | OTHER
    associated_lei               VARCHAR(30),
    associated_entity_name       VARCHAR(1000),
    associated_entity_name_lang  VARCHAR(20)
);

CREATE INDEX idx_lei_entity_ra        ON lei_entity (ra_id, ra_entity_id);
CREATE INDEX idx_lei_entity_status    ON lei_entity (entity_status);
CREATE INDEX idx_lei_entity_regstatus ON lei_entity (reg_status);
CREATE INDEX idx_lei_entity_jur       ON lei_entity (legal_jurisdiction);
CREATE INDEX idx_lei_entity_lou       ON lei_entity (reg_managing_lou);

-- Addresses: all four CDF address types in one table, distinguished by addr_kind
--   LEGAL | HEADQUARTERS | OTHER | TRANSLITERATED_OTHER
-- addr_seq separates repeated OTHER addresses (1..5).
CREATE TABLE lei_address (
    lei                          VARCHAR(20)  NOT NULL,
    addr_kind                    VARCHAR(24)  NOT NULL,
    addr_seq                     INTEGER      NOT NULL DEFAULT 1,
    addr_type                    VARCHAR(120),     -- only for OTHER: ALTERNATIVE_LANGUAGE etc.
    lang                         VARCHAR(20),
    first_address_line           VARCHAR(1000),
    additional_line_1            VARCHAR(1000),
    additional_line_2            VARCHAR(1000),
    additional_line_3            VARCHAR(1000),
    address_number               VARCHAR(200),
    address_number_within_bldg   VARCHAR(200),
    mail_routing                 VARCHAR(500),
    city                         VARCHAR(300),
    region                       VARCHAR(100),     -- ISO 3166-2
    country                      VARCHAR(20),      -- ISO 3166-1 alpha-2
    postal_code                  VARCHAR(100),
    PRIMARY KEY (lei, addr_kind, addr_seq)
);

CREATE INDEX idx_lei_address_country ON lei_address (country);
CREATE INDEX idx_lei_address_city    ON lei_address (city);

-- Further entity names (trading name, previous name, transliterated, ...)
CREATE TABLE lei_other_name (
    lei                          VARCHAR(20)  NOT NULL,
    name_kind                    VARCHAR(24)  NOT NULL,  -- OTHER | TRANSLITERATED
    name_seq                     INTEGER      NOT NULL,
    name_value                   VARCHAR(1000),
    name_type                    VARCHAR(120),           -- TRADING_OR_OPERATING_NAME, ...
    lang                         VARCHAR(20),
    PRIMARY KEY (lei, name_kind, name_seq)
);

-- Life-cycle events (CDF 3.1): name change, merger, liquidation, ...
CREATE TABLE lei_event (
    lei                          VARCHAR(20)  NOT NULL,
    event_seq                    INTEGER      NOT NULL,
    event_type                   VARCHAR(120), -- CHANGE_LEGAL_NAME|MERGERS_AND_ACQUISITIONS|...
    event_status                 VARCHAR(40),
    effective_date               TIMESTAMPTZ   ,
    recorded_date                TIMESTAMPTZ   ,
    validation_documents         VARCHAR(120),
    validation_reference         VARCHAR(2000),
    group_id                     VARCHAR(200),     -- up to 128 chars in the golden copy 2026-11-04
    group_type                   VARCHAR(120),
    group_sequence_no            VARCHAR(40),
    PRIMARY KEY (lei, event_seq)
);

CREATE INDEX idx_lei_event_type ON lei_event (event_type);

-- Fields affected by an event (nested 1..N group)
CREATE TABLE lei_event_field (
    lei                          VARCHAR(20)  NOT NULL,
    event_seq                    INTEGER      NOT NULL,
    field_seq                    INTEGER      NOT NULL,
    affected_field               VARCHAR(500),
    field_xpath                  VARCHAR(1000),
    PRIMARY KEY (lei, event_seq, field_seq)
);

-- Successor entities (on merger/conversion)
CREATE TABLE lei_successor (
    lei                          VARCHAR(20)  NOT NULL,
    succ_seq                     INTEGER      NOT NULL,
    successor_lei                VARCHAR(30),
    successor_name               VARCHAR(1000),
    PRIMARY KEY (lei, succ_seq)
);

CREATE INDEX idx_lei_successor_lei ON lei_successor (successor_lei);

-- Further validation authorities
CREATE TABLE lei_other_validation_authority (
    lei                          VARCHAR(20)  NOT NULL,
    va_seq                       INTEGER      NOT NULL,
    validation_authority_id      VARCHAR(30),
    validation_authority_entity_id VARCHAR(500),
    PRIMARY KEY (lei, va_seq)
);
