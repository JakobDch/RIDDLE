-- TED (Tenders Electronic Daily): relational target schema for Ontop
-- Source: eForms-UBL XML notices (daily package), 1,749 notices:
--   ContractAwardNotice 973 | ContractNotice 691 | PriorInformationNotice 85
--
-- The XML is deeply nested with 1,141 distinct element paths. This schema
-- extracts only the core entities that the ePO ontology models and that
-- cross-source questions need, not the full eForms surface.
--
-- OP-TED publishes RML mappings, but they are RML over XML (XPath), not R2RML,
-- and they call an external hashing service for IRI generation. They serve as a
-- specification reference only; the relational normalisation and the R2RML
-- mapping are written for this benchmark.

-- One row per notice
CREATE TABLE ted_notice (
    notice_id                    VARCHAR(80)   NOT NULL PRIMARY KEY,
    notice_type                  VARCHAR(60),   -- ContractNotice | ContractAwardNotice | ...
    ubl_version                  VARCHAR(20),
    issue_date                   DATE,
    notice_language              VARCHAR(20),
    legal_basis                  VARCHAR(80),
    form_type                    VARCHAR(60),   -- planning | competition | result
    notice_subtype               VARCHAR(20),
    buyer_org_id                 VARCHAR(80),   -- first buyer -> ted_organisation (notice-local); all buyers in ted_notice_buyer
    source_file                  VARCHAR(200),
    contract_folder_id           VARCHAR(80),   -- cbc:ContractFolderID: procedure identifier, shared by all notices of one procedure
    procedure_code               VARCHAR(40),   -- cac:TenderingProcess/cbc:ProcedureCode (open | restricted | neg-wo-call ...)
    procedure_title              TEXT,          -- cac:ProcurementProject/cbc:Name at notice level
    total_value                  DOUBLE PRECISION, -- efac:NoticeResult/cbc:TotalAmount (BT-161, result notices)
    total_currency               VARCHAR(20)
);

CREATE INDEX idx_ted_notice_folder ON ted_notice (contract_folder_id);

-- Buyers of a notice (cac:ContractingParty; joint procurement has several)
CREATE TABLE ted_notice_buyer (
    notice_id                    VARCHAR(80)   NOT NULL,
    org_local_id                 VARCHAR(40)   NOT NULL,  -- -> ted_organisation
    buyer_position               INTEGER,                 -- order in the notice
    PRIMARY KEY (notice_id, org_local_id)
);

CREATE INDEX idx_ted_notice_type ON ted_notice (notice_type);
CREATE INDEX idx_ted_notice_date ON ted_notice (issue_date);

-- Organisations. The identifiers are notice-local (ORG-0001), so the same
-- company appears under different ids in different notices. The only stable
-- handle is company_id (national register number), the link to ../gleif_l1.
CREATE TABLE ted_organisation (
    notice_id                    VARCHAR(80)   NOT NULL,
    org_local_id                 VARCHAR(40)   NOT NULL,  -- ORG-0001
    name                         TEXT,
    company_id                   VARCHAR(120),  -- national register number
    company_id_scheme            VARCHAR(40),   -- EAS scheme, e.g. '002' = FI
    country_code                 VARCHAR(20),   -- ISO 3166-1 alpha-3
    city                         TEXT,
    postal_zone                  VARCHAR(40),
    nuts_code                    VARCHAR(20),
    street                       TEXT,
    company_size                 VARCHAR(20),   -- efbc:CompanySizeCode (micro | small | medium | large)
    PRIMARY KEY (notice_id, org_local_id)
);

CREATE INDEX idx_ted_org_company ON ted_organisation (company_id);
CREATE INDEX idx_ted_org_country ON ted_organisation (country_code);
CREATE INDEX idx_ted_org_nuts    ON ted_organisation (nuts_code);

-- Lots (the actual procurement objects)
CREATE TABLE ted_lot (
    notice_id                    VARCHAR(80)   NOT NULL,
    lot_id                       VARCHAR(40)   NOT NULL,  -- LOT-0001
    name                         TEXT,
    description                  TEXT,
    procurement_type             VARCHAR(40),   -- works | supplies | services
    cpv_code                     VARCHAR(20),   -- main commodity classification
    nuts_code                    VARCHAR(20),   -- place of performance
    country_code                 VARCHAR(20),
    estimated_value              DOUBLE PRECISION,
    estimated_currency           VARCHAR(20),
    start_date                   DATE,
    end_date                     DATE,
    PRIMARY KEY (notice_id, lot_id)
);

CREATE INDEX idx_ted_lot_cpv  ON ted_lot (cpv_code);
CREATE INDEX idx_ted_lot_nuts ON ted_lot (nuts_code);

-- Additional CPV codes per lot (a lot may carry several)
CREATE TABLE ted_lot_cpv (
    notice_id                    VARCHAR(80)   NOT NULL,
    lot_id                       VARCHAR(40)   NOT NULL,
    cpv_code                     VARCHAR(20)   NOT NULL,
    is_main                      BOOLEAN,
    PRIMARY KEY (notice_id, lot_id, cpv_code)
);

-- Award results
CREATE TABLE ted_lot_result (
    notice_id                    VARCHAR(80)   NOT NULL,
    result_id                    VARCHAR(40)   NOT NULL,
    lot_id                       VARCHAR(40),
    award_value                  DOUBLE PRECISION, -- always NULL; kept because the partition views select it
    award_currency               VARCHAR(20),      -- always NULL (see award_value)
    tender_count                 INTEGER,       -- received submissions with statistics code 'tenders'
    result_code                  VARCHAR(40),   -- selec-w | clos-nw | open-nw
    highest_tender_value         DOUBLE PRECISION, -- cbc:HigherTenderAmount (BT-711)
    lowest_tender_value          DOUBLE PRECISION, -- cbc:LowerTenderAmount (BT-710)
    tender_value_currency        VARCHAR(20),
    PRIMARY KEY (notice_id, result_id)
);

-- Winning tenders of a lot result (efac:LotResult/efac:LotTender)
CREATE TABLE ted_lot_result_tender (
    notice_id                    VARCHAR(80)   NOT NULL,
    result_id                    VARCHAR(40)   NOT NULL,
    tender_id                    VARCHAR(40)   NOT NULL,
    PRIMARY KEY (notice_id, result_id, tender_id)
);

-- Tenders (offers), linking a winning organisation to a lot
CREATE TABLE ted_tender (
    notice_id                    VARCHAR(80)   NOT NULL,
    tender_id                    VARCHAR(40)   NOT NULL,
    lot_id                       VARCHAR(40),
    tender_value                 DOUBLE PRECISION,
    tender_currency              VARCHAR(20),
    tenderer_org_id              VARCHAR(40),   -- group lead (or first member) of the tendering party -> ted_organisation.org_local_id
    tendering_party_id           VARCHAR(40),   -- TPA-xxxx -> ted_tendering_party
    rank_code                    VARCHAR(10),   -- cbc:RankCode
    PRIMARY KEY (notice_id, tender_id)
);

-- Members of a tendering party (a consortium has several organisations)
CREATE TABLE ted_tendering_party (
    notice_id                    VARCHAR(80)   NOT NULL,
    tendering_party_id           VARCHAR(40)   NOT NULL,
    org_local_id                 VARCHAR(40)   NOT NULL,  -- -> ted_organisation
    group_lead                   BOOLEAN,
    PRIMARY KEY (notice_id, tendering_party_id, org_local_id)
);

CREATE INDEX idx_ted_tender_org ON ted_tender (notice_id, tenderer_org_id);

-- Settled contracts of award notices (efac:NoticeResult/efac:SettledContract).
-- contract_id is notice-local (CON-0001).
CREATE TABLE ted_contract (
    notice_id                    VARCHAR(80)   NOT NULL,
    contract_id                  VARCHAR(40)   NOT NULL,  -- CON-0001
    contract_number              VARCHAR(200),  -- efac:ContractReference/cbc:ID (BT-150), the buyer's contract identifier
    title                        TEXT,          -- cbc:Title (BT-721); notice language preferred when several
    conclusion_date              DATE,          -- cbc:IssueDate (BT-145): date the contract was concluded
    award_date                   DATE,          -- cbc:AwardDate (BT-1451): date the winner was chosen
    PRIMARY KEY (notice_id, contract_id)
);

-- Tenders included in a contract (efac:SettledContract/efac:LotTender, BT-3202)
CREATE TABLE ted_contract_tender (
    notice_id                    VARCHAR(80)   NOT NULL,
    contract_id                  VARCHAR(40)   NOT NULL,
    tender_id                    VARCHAR(40)   NOT NULL,
    PRIMARY KEY (notice_id, contract_id, tender_id)
);

-- Lot results that name a contract (efac:LotResult/efac:SettledContract/cbc:ID);
-- one contract can cover several lot results
CREATE TABLE ted_lot_result_contract (
    notice_id                    VARCHAR(80)   NOT NULL,
    result_id                    VARCHAR(40)   NOT NULL,
    contract_id                  VARCHAR(40)   NOT NULL,
    PRIMARY KEY (notice_id, result_id, contract_id)
);

-- CELEX -> ELI crosswalk (link to ../../eurlex)
-- ted_notice.legal_basis holds BT-01 as a bare CELEX number (1,749/1,749 notices
-- in the sample carry one). A CELEX number does not determine the ELI IRI
-- (32014L0024 -> .../eli/dir/2014/24/oj, 32007R1370 -> .../eli/reg/2007/1370/oj),
-- so the pairing is looked up from the eurlex snapshot instead of templated.
-- Built by data/build_legal_basis_crosswalk.py; unmatched values (the token
-- 'other', national codes) get no row.
CREATE TABLE ted_legal_basis_celex (
    celex                        VARCHAR(40)   NOT NULL PRIMARY KEY,
    eli_iri                      VARCHAR(300)  NOT NULL,
    resource_type                VARCHAR(40)
);

CREATE INDEX idx_ted_legal_basis_celex ON ted_legal_basis_celex (celex);
