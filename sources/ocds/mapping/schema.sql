-- OCDS (Open Contracting Data Standard): target schema for Ontop
-- Source: releases of the Paraguay DNCP publisher (CC BY 4.0), the reference
-- implementation of OCDS 1.1, downloaded via the OCP data registry.
--
-- OCDS records are deeply nested JSON (median 23 KB per record, outliers up to
-- 5.7 MB). One record bundles tender, parties, items, lots, awards and
-- documents. This schema flattens the entities that the standard itself
-- defines as first class.
--
-- The domain is the same as in ../ted (public procurement), under a different
-- standard: OCDS is JSON with an ocid as global identifier, TED is eForms-UBL
-- XML with notice-local ids. Comparing them requires semantic alignment, not a
-- key join.

CREATE TABLE ocds_release (
    ocid                         VARCHAR(120)  NOT NULL PRIMARY KEY,
    release_id                   VARCHAR(120),
    release_date                 TIMESTAMPTZ,
    language                     VARCHAR(20),
    initiation_type              VARCHAR(40),
    buyer_party_id               VARCHAR(120),
    tender_id                    VARCHAR(120),
    tender_title                 TEXT,
    tender_status                VARCHAR(60),
    tender_status_details        TEXT,
    procurement_method           VARCHAR(60),
    procurement_method_details   TEXT,
    main_procurement_category    VARCHAR(60),   -- goods | works | services
    award_criteria               VARCHAR(60),
    submission_method            VARCHAR(120),
    date_published               TIMESTAMPTZ,
    tender_value_amount          DOUBLE PRECISION,
    tender_value_currency        VARCHAR(20),
    tender_period_start          TIMESTAMPTZ,
    tender_period_end            TIMESTAMPTZ,
    award_period_start           TIMESTAMPTZ,
    award_period_end             TIMESTAMPTZ,
    has_enquiries                BOOLEAN,
    number_of_tenderers          INTEGER,       -- tender.numberOfTenderers
    procuring_entity_id          VARCHAR(160),  -- tender.procuringEntity.id -> ocds_party
    budget_amount                DOUBLE PRECISION, -- planning.budget.amount
    budget_currency              VARCHAR(20),
    budget_description           TEXT
);

CREATE INDEX idx_ocds_status ON ocds_release (tender_status);
CREATE INDEX idx_ocds_method ON ocds_release (procurement_method);
CREATE INDEX idx_ocds_cat    ON ocds_release (main_procurement_category);

-- Release tags (planning | tender | award | contract | implementation)
CREATE TABLE ocds_release_tag (
    ocid                         VARCHAR(120)  NOT NULL,
    tag                          VARCHAR(40)   NOT NULL,
    PRIMARY KEY (ocid, tag)
);

-- Parties. Unlike TED, OCDS gives every party an id that is stable within the
-- publisher, plus a structured identifier (scheme + id): the national company
-- register number, a candidate link to ../gleif_l1.
CREATE TABLE ocds_party (
    ocid                         VARCHAR(120)  NOT NULL,
    party_id                     VARCHAR(160)  NOT NULL,
    name                         TEXT,
    identifier_scheme            VARCHAR(60),   -- e.g. 'PY-RUC'
    identifier_id                VARCHAR(120),  -- national register / tax number
    identifier_legal_name        TEXT,
    country_name                 TEXT,
    region                       TEXT,
    locality                     TEXT,
    street_address               TEXT,
    PRIMARY KEY (ocid, party_id)
);

CREATE INDEX idx_ocds_party_ident ON ocds_party (identifier_scheme, identifier_id);
CREATE INDEX idx_ocds_party_name  ON ocds_party (name);

CREATE TABLE ocds_party_role (
    ocid                         VARCHAR(120)  NOT NULL,
    party_id                     VARCHAR(160)  NOT NULL,
    role                         VARCHAR(60)   NOT NULL,  -- buyer|supplier|tenderer|...
    PRIMARY KEY (ocid, party_id, role)
);

CREATE INDEX idx_ocds_role ON ocds_party_role (role);

-- Lots
CREATE TABLE ocds_lot (
    ocid                         VARCHAR(120)  NOT NULL,
    lot_id                       VARCHAR(120)  NOT NULL,
    title                        TEXT,
    description                  TEXT,
    status                       VARCHAR(60),
    value_amount                 DOUBLE PRECISION,
    value_currency               VARCHAR(20),
    PRIMARY KEY (ocid, lot_id)
);

-- Items with their classification. The classification scheme is what makes the
-- comparison with ../ted possible: Paraguay uses its own catalogue, TED uses CPV.
CREATE TABLE ocds_item (
    ocid                         VARCHAR(120)  NOT NULL,
    item_id                      VARCHAR(120)  NOT NULL,
    related_lot                  VARCHAR(120),
    description                  TEXT,
    quantity                     DOUBLE PRECISION,
    unit_name                    VARCHAR(120),
    classification_scheme        VARCHAR(60),
    classification_id            VARCHAR(80),
    classification_description   TEXT,
    unit_value_amount            DOUBLE PRECISION, -- unit.value: price per unit
    unit_value_currency          VARCHAR(20),
    PRIMARY KEY (ocid, item_id)
);

CREATE INDEX idx_ocds_item_class ON ocds_item (classification_scheme, classification_id);

-- Additional classifications of an item (almost always UNSPSC)
CREATE TABLE ocds_item_classification (
    ocid                         VARCHAR(120)  NOT NULL,
    item_id                      VARCHAR(120)  NOT NULL,
    scheme                       VARCHAR(60)   NOT NULL,
    class_id                     VARCHAR(80)   NOT NULL,
    description                  TEXT,
    PRIMARY KEY (ocid, item_id, scheme, class_id)
);

CREATE INDEX idx_ocds_item_cls_id ON ocds_item_classification (scheme, class_id);

-- Awards
CREATE TABLE ocds_award (
    ocid                         VARCHAR(120)  NOT NULL,
    award_id                     VARCHAR(120)  NOT NULL,
    award_date                   TIMESTAMPTZ,
    status                       VARCHAR(60),
    value_amount                 DOUBLE PRECISION,
    value_currency               VARCHAR(20),
    PRIMARY KEY (ocid, award_id)
);

CREATE TABLE ocds_award_supplier (
    ocid                         VARCHAR(120)  NOT NULL,
    award_id                     VARCHAR(120)  NOT NULL,
    supplier_party_id            VARCHAR(160)  NOT NULL,
    supplier_name                TEXT,
    PRIMARY KEY (ocid, award_id, supplier_party_id)
);

-- Lots of an award (relatedLot of the award items)
CREATE TABLE ocds_award_lot (
    ocid                         VARCHAR(120)  NOT NULL,
    award_id                     VARCHAR(120)  NOT NULL,
    lot_id                       VARCHAR(120)  NOT NULL,
    PRIMARY KEY (ocid, award_id, lot_id)
);

-- Contracts
CREATE TABLE ocds_contract (
    ocid                         VARCHAR(120)  NOT NULL,
    contract_id                  VARCHAR(160)  NOT NULL,
    award_id                     VARCHAR(120),
    status                       VARCHAR(60),
    status_details               TEXT,
    date_signed                  TIMESTAMPTZ,
    value_amount                 DOUBLE PRECISION,
    value_currency               VARCHAR(20),
    period_start                 TIMESTAMPTZ,
    period_end                   TIMESTAMPTZ,
    PRIMARY KEY (ocid, contract_id)
);

-- @extension-tables (marker read by `load_ocds.py --only-extension`, which starts here)

-- Payments under a contract (contracts[].implementation.transactions; budget execution)
CREATE TABLE ocds_transaction (
    ocid                         VARCHAR(120)  NOT NULL,
    transaction_id               VARCHAR(200)  NOT NULL,
    contract_id                  VARCHAR(160)  NOT NULL,  -- -> ocds_contract
    transaction_date             TIMESTAMPTZ,
    request_date                 TIMESTAMPTZ,
    value_amount                 DOUBLE PRECISION,
    value_currency               VARCHAR(20),
    payer_party_id               VARCHAR(160),            -- -> ocds_party (same ocid)
    payer_name                   TEXT,
    payee_party_id               VARCHAR(160),            -- -> ocds_party (same ocid)
    payee_name                   TEXT,
    source_system                VARCHAR(40),             -- SIAF | SICP
    financial_code               VARCHAR(160),            -- budget code of the payment
    PRIMARY KEY (ocid, transaction_id)
);

CREATE INDEX idx_ocds_tx_contract ON ocds_transaction (ocid, contract_id);

-- Bids (OCDS bids extension: bids.details[])
CREATE TABLE ocds_bid (
    ocid                         VARCHAR(120)  NOT NULL,
    bid_id                       VARCHAR(120)  NOT NULL,
    status                       VARCHAR(60),
    value_amount                 DOUBLE PRECISION,
    value_currency               VARCHAR(20),
    PRIMARY KEY (ocid, bid_id)
);

CREATE TABLE ocds_bid_tenderer (
    ocid                         VARCHAR(120)  NOT NULL,
    bid_id                       VARCHAR(120)  NOT NULL,
    tenderer_party_id            VARCHAR(160)  NOT NULL,  -- -> ocds_party (same ocid)
    tenderer_name                TEXT,
    PRIMARY KEY (ocid, bid_id, tenderer_party_id)
);

-- Lots of a bid (relatedLot of the tender items the bid items refer to)
CREATE TABLE ocds_bid_lot (
    ocid                         VARCHAR(120)  NOT NULL,
    bid_id                       VARCHAR(120)  NOT NULL,
    lot_id                       VARCHAR(120)  NOT NULL,
    PRIMARY KEY (ocid, bid_id, lot_id)
);
