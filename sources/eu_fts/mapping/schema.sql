-- EU Financial Transparency System (FTS), years 2023 + 2024
-- Source : https://ec.europa.eu/budget/financial-transparency-system/
--          {YEAR}_FTS_dataset_en.xlsx (39 columns)
-- Licence: CC BY 4.0 + Decision 2011/833/EU (see ATTRIBUTION.md)
--
-- The source column names are long plain-text headings with special
-- characters ("Beneficiary's contracted amount (EUR)"). They are normalised
-- to snake_case; the original title is given as a comment on each column.
--
-- The data contain no natural persons: the FTS beneficiaries are
-- organisations. The Commission does not publish names where natural
-- persons are beneficiaries; such rows carry generic designations.

DROP VIEW  IF EXISTS v_fts;
DROP TABLE IF EXISTS fts_commitment CASCADE;
DROP TABLE IF EXISTS nuts_region;

-- Fact table: one row per (legal commitment x beneficiary).
-- 2023: 118,331 rows | 2024: 106,358 rows | together 224,689.
-- "Reference of the Legal Commitment" is not unique: a commitment can have
-- several beneficiaries (consortium). The key is the row itself (row_id),
-- in domain terms (commitment_reference, beneficiary_name).
CREATE TABLE fts_commitment (
    row_id                        bigserial PRIMARY KEY,
    year                          integer,       -- "Year"
    budget                        text,          -- "Budget"
    commitment_reference          text,          -- "Reference of the Legal Commitment"
    budget_reference              text,          -- "Reference (Budget)"
    beneficiary_name              text,          -- "Name of beneficiary"
    beneficiary_registration_no   text,          -- "Main registration number of beneficiary"
    beneficiary_vat_no            text,          -- "VAT number of beneficiary"
    is_nfpo                       boolean,       -- "Not-for-profit organisation (NFPO)"
    is_ngo                        boolean,       -- "Non-governmental organisation (NGO)"
    is_coordinator                boolean,       -- "Coordinator"
    address                       text,          -- "Address"
    city                          text,          -- "City"
    postal_code                   text,          -- "Postal code"
    beneficiary_country           text,          -- "Beneficiary country"
    nuts2_label                   text,          -- "NUTS2" (plain text, not a code)
    nuts2_code                    text,          -- resolved from it, see below
    -- Amounts. The source distinguishes the beneficiary's share and the
    -- total commitment; both are kept because the difference matters in
    -- domain terms (consortium split).
    beneficiary_contracted_amount           numeric(20,4), -- "Beneficiary's contracted amount (EUR)"
    beneficiary_estimated_contracted_amount numeric(20,4), -- "Beneficiary's estimated contracted amount (EUR)"
    beneficiary_estimated_consumed_amount   numeric(20,4), -- "Beneficiary's estimated consumed amount (EUR)"
    commitment_contracted_amount            numeric(20,4), -- "Commitment contracted amount (EUR)"
    additional_reduced_amount               numeric(20,4), -- "Additional/Reduced amount (EUR) (B)"
    commitment_total_amount                 numeric(20,4), -- "Commitment total amount (EUR) (A+B)"
    commitment_consumed_amount              numeric(20,4), -- "Commitment consumed amount (EUR)"
    amount_source                 text,          -- "Source of (estimated) detailed amounts"
    expense_type                  text,          -- "Expense type"
    call_id                       text,          -- "Call ID"
    project_id                    text,          -- "Project ID"
    project_acronym               text,          -- "Project Acronym"
    subject                       text,          -- "Subject of grant or contract"
    responsible_department        text,          -- "Responsible department"
    budget_line_number            text,          -- "Budget line number"
    budget_line_name              text,          -- "Budget line name"
    programme_name                text,          -- "Programme name"
    beneficiary_group_code        text,          -- "Beneficiary Group Code"
    beneficiary_type              text,          -- "Beneficiary type"
    project_start_date            date,          -- "Project start date"
    project_end_date              date,          -- "Project end date"
    contract_type                 text,          -- "Type of contract*"
    management_type               text,          -- "Management type"
    benefiting_country            text           -- "Benefiting country"
);

-- NUTS resolution. The FTS column "NUTS2" contains region names, not codes,
-- and the spelling varies between years ("Region de Bruxelles-Capitale / ..."
-- 2023 vs. "Région de Bruxelles-Capitale/..." 2024). The loader resolves the
-- names via the official NUTS SKOS file (Publications Office, version
-- 20260701-0), matching accent-normalised against prefLabel and altLabel;
-- 181,460 of 183,404 filled values are resolved (98.9 %). This table holds
-- the matched regions, from which the mapping generates the
-- data.europa.eu/nuts/code/ IRIs.
CREATE TABLE nuts_region (
    nuts_code  text PRIMARY KEY,
    nuts_label text,
    nuts_level integer
);

-- Code list of the seven amount kinds. It is a table, not inline VALUES in
-- the R2RML: Ontop 5.4.0 does not pass column names through from
-- "SELECT ... FROM (VALUES ...) AS p(..)" once a derived alias is added (see
-- uk_charity/schema.sql). Depending on the amount kind meant, the same
-- beneficiary has different "received" totals.
DROP TABLE IF EXISTS amount_kind;
CREATE TABLE amount_kind (
    kind  text PRIMARY KEY,
    lbl   text NOT NULL,
    scope text NOT NULL   -- 'beneficiary' or 'commitment'
);

INSERT INTO amount_kind (kind, lbl, scope) VALUES
 ('beneficiary_contracted',           'Beneficiary''s contracted amount',           'beneficiary'),
 ('beneficiary_estimated_contracted', 'Beneficiary''s estimated contracted amount', 'beneficiary'),
 ('beneficiary_estimated_consumed',   'Beneficiary''s estimated consumed amount',   'beneficiary'),
 ('commitment_contracted',            'Commitment contracted amount (A)',           'commitment'),
 ('commitment_additional_reduced',    'Additional/reduced amount (B)',              'commitment'),
 ('commitment_total',                 'Commitment total amount (A+B)',              'commitment'),
 ('commitment_consumed',              'Commitment consumed amount',                 'commitment');

-- View with text keys (as in uk_charity/mapping/schema.sql): Ontop merges
-- TriplesMaps via SQL UNION; when integer and text columns meet there,
-- PostgreSQL fails with
--     ERROR: UNION types text and integer cannot be matched
-- A "::text" in the mapping is optimised away, a view column is not.
CREATE VIEW v_fts AS
SELECT CAST(row_id AS varchar) AS rid,
       CAST(year   AS varchar) AS yr,
       f.*
FROM fts_commitment f;

-- Indexes on the grouping and join columns of the expected queries.
CREATE INDEX ix_fts_year        ON fts_commitment (year);
CREATE INDEX ix_fts_country     ON fts_commitment (beneficiary_country);
CREATE INDEX ix_fts_nuts        ON fts_commitment (nuts2_code) WHERE nuts2_code IS NOT NULL;
CREATE INDEX ix_fts_programme   ON fts_commitment (programme_name);
CREATE INDEX ix_fts_commitment  ON fts_commitment (commitment_reference);
CREATE INDEX ix_fts_nfpo        ON fts_commitment (is_nfpo) WHERE is_nfpo;
CREATE INDEX ix_fts_ngo         ON fts_commitment (is_ngo) WHERE is_ngo;
CREATE INDEX ix_fts_benefname   ON fts_commitment (beneficiary_name);
CREATE INDEX ix_fts_vat         ON fts_commitment (beneficiary_vat_no) WHERE beneficiary_vat_no IS NOT NULL;
CREATE INDEX ix_fts_deptmt      ON fts_commitment (responsible_department);
