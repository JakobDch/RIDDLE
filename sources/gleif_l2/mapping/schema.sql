-- GLEIF LEI Level 2 (RR-CDF 2.1 + Reporting Exceptions): target schema for Ontop.
-- Two source files:
--   RR    : 492,586 relationships ("who owns whom"), 54 columns
--   REPEX : 6,461,043 reporting exceptions ("why is no parent known"), 12 columns
--   (publish 2026-11-04)
--
-- The CSVs unroll repeatable elements into numbered columns
-- (Period.1..5, Qualifiers.1..5, Quantifiers.1..5, Reason.1..5, Reference.1..5).
-- Normalised into satellite tables here.
--
-- Column widths measured on the data (RR complete, REPEX 200k sample).
-- Target system: PostgreSQL.

-- Relationship: one row per (StartNode, EndNode, RelationshipType)
-- StartNode = the child/subsidiary, EndNode = the parent
-- Both NodeIDs are LEIs -> direct link to gleif_l1.lei_entity
CREATE TABLE rr_relationship (
    rr_id                        BIGSERIAL     PRIMARY KEY,
    start_node                   VARCHAR(30)   NOT NULL,   -- LEI child
    start_node_type              VARCHAR(10),              -- always 'LEI'
    end_node                     VARCHAR(30)   NOT NULL,   -- LEI parent
    end_node_type                VARCHAR(10),
    relationship_type            VARCHAR(60),  -- IS_ULTIMATELY_CONSOLIDATED_BY | ...
    relationship_status          VARCHAR(30),  -- ACTIVE | INACTIVE | NULL
    -- Registration of the relationship record
    reg_initial_date             TIMESTAMPTZ,
    reg_last_update              TIMESTAMPTZ,
    reg_status                   VARCHAR(40),  -- PUBLISHED | LAPSED | PENDING_*
    reg_next_renewal             TIMESTAMPTZ,
    reg_managing_lou             VARCHAR(30),
    reg_validation_sources       VARCHAR(60),  -- FULLY_CORROBORATED | ...
    reg_validation_documents     VARCHAR(60),  -- ACCOUNTS_FILING | ...
    reg_validation_reference     VARCHAR(1000),
    UNIQUE (start_node, end_node, relationship_type)
);

CREATE INDEX idx_rr_start  ON rr_relationship (start_node);
CREATE INDEX idx_rr_end    ON rr_relationship (end_node);
CREATE INDEX idx_rr_type   ON rr_relationship (relationship_type);
CREATE INDEX idx_rr_status ON rr_relationship (relationship_status);

-- Periods. period_type distinguishes three semantically different periods,
-- each of which has its own property in the ontology:
--   RELATIONSHIP_PERIOD    -> hasRelationshipPeriod
--   ACCOUNTING_PERIOD      -> hasAccountingPeriod
--   DOCUMENT_FILING_PERIOD -> hasDocumentFilingPeriod
CREATE TABLE rr_period (
    rr_id                        BIGINT        NOT NULL,
    period_seq                   INTEGER       NOT NULL,
    period_type                  VARCHAR(40),
    start_date                   TIMESTAMPTZ,
    end_date                     TIMESTAMPTZ,
    PRIMARY KEY (rr_id, period_seq)
);

CREATE INDEX idx_rr_period_type ON rr_period (period_type);

-- Qualifier: in the data exclusively ACCOUNTING_STANDARD
-- (IFRS | US_GAAP | GOVERNMENT_ACCOUNTING_STANDARD | OTHER_ACCOUNTING_STANDARD)
CREATE TABLE rr_qualifier (
    rr_id                        BIGINT        NOT NULL,
    qual_seq                     INTEGER       NOT NULL,
    qualifier_dimension          VARCHAR(60),
    qualifier_category           VARCHAR(60),
    PRIMARY KEY (rr_id, qual_seq)
);

-- Quantifier: ownership share (in the data only ACCOUNTING_CONSOLIDATION/PERCENTAGE)
CREATE TABLE rr_quantifier (
    rr_id                        BIGINT        NOT NULL,
    quant_seq                    INTEGER       NOT NULL,
    measurement_method           VARCHAR(60),
    quantifier_amount            NUMERIC(18,6),
    quantifier_units             VARCHAR(30),
    PRIMARY KEY (rr_id, quant_seq)
);

-- Reporting exceptions: why was no relationship reported?
-- The counterpart to rr_relationship, used for anti-join questions
-- ("for which companies is no parent company known, and why?")
CREATE TABLE repex_exception (
    lei                          VARCHAR(30)   NOT NULL,
    category                     VARCHAR(80)   NOT NULL,  -- DIRECT_/ULTIMATE_ACCOUNTING_CONSOLIDATION_PARENT
    PRIMARY KEY (lei, category)
);

CREATE INDEX idx_repex_category ON repex_exception (category);

CREATE TABLE repex_reason (
    lei                          VARCHAR(30)   NOT NULL,
    category                     VARCHAR(80)   NOT NULL,
    reason_seq                   INTEGER       NOT NULL,
    reason                       VARCHAR(60),   -- NON_CONSOLIDATING | NATURAL_PERSONS | NO_LEI | ...
    reference                    VARCHAR(1000),
    PRIMARY KEY (lei, category, reason_seq)
);

CREATE INDEX idx_repex_reason ON repex_reason (reason);
