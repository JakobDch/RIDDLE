-- UK Charity Commission for England and Wales: register and annual returns
-- Source : Full Register Download (Daily Extract), Tab-separated Text in ZIP
--          https://register-of-charities.charitycommission.gov.uk/register/full-register-download
-- Licence: Open Government Licence v3.0 (see ATTRIBUTION.md)
--
-- Column names are the original columns of the source (the SQL keeps the
-- source naming, ontology and R2RML are English; here both coincide, since the
-- source is already in English).
--
-- Not loaded: publicextract.charity_trustee (names of natural
-- persons). See README.md, section "Personal data".

-- drop views on these tables, if present (they depend on the tables)
DROP VIEW IF EXISTS v_charity, v_partb, v_arhistory, v_classification, v_area_of_operation;
DROP TABLE IF EXISTS charity_area_of_operation;
DROP TABLE IF EXISTS charity_classification;
DROP TABLE IF EXISTS charity_annual_return_partb;
DROP TABLE IF EXISTS charity_annual_return_history;
DROP TABLE IF EXISTS charity;

-- 1. Master table. 397,826 rows (185,460 Registered / 212,366 Removed).
--    The key is the pair (registered_charity_number, linked_charity_number):
--    linked_charity_number = 0 is the main charity, > 0 are linked
--    sub-charities under the same registration number.
CREATE TABLE charity (
    date_of_extract                     date,
    organisation_number                 integer,
    registered_charity_number           integer      NOT NULL,
    linked_charity_number               integer      NOT NULL,
    charity_name                        text,
    charity_type                        text,
    charity_registration_status         text,
    date_of_registration                date,
    date_of_removal                     date,
    charity_reporting_status            text,
    latest_acc_fin_period_start_date    date,
    latest_acc_fin_period_end_date      date,
    latest_income                       numeric(18,2),
    latest_expenditure                  numeric(18,2),
    charity_contact_address1            text,
    charity_contact_address2            text,
    charity_contact_address3            text,
    charity_contact_address4            text,
    charity_contact_address5            text,
    charity_contact_postcode            text,
    charity_contact_phone               text,
    charity_contact_email               text,
    charity_contact_web                 text,
    charity_company_registration_number text,
    charity_insolvent                   boolean,
    charity_in_administration           boolean,
    charity_previously_excepted         boolean,
    charity_is_cdf_or_cif               text,
    charity_is_cio                      boolean,
    cio_is_dissolved                    boolean,
    date_cio_dissolution_notice         date,
    charity_activities                  text,
    charity_gift_aid                    boolean,
    charity_has_land                    boolean,
    CONSTRAINT charity_pk PRIMARY KEY (registered_charity_number, linked_charity_number)
);

-- 2. Annual Return Part B: the SoFA-like financial report.
--    79,208 filings x 50 columns. Mandatory only for larger charities
--    (income > 500,000 GBP), hence 79k instead of 185k.
--    The 37 amount columns are unpivoted in the R2RML via CROSS JOIN LATERAL
--    (VALUES ...) into FinancialItem instances (not via UNION, because Ontop
--    fails on wide UNION unpivots).
CREATE TABLE charity_annual_return_partb (
    date_of_extract                        date,
    organisation_number                    integer,
    registered_charity_number              integer NOT NULL,
    latest_fin_period_submitted_ind        boolean,
    fin_period_order_number                integer,
    ar_cycle_reference                     text    NOT NULL,
    fin_period_start_date                  date,
    fin_period_end_date                    date,
    ar_due_date                            date,
    ar_received_date                       date,
    -- Income (SoFA: Income and endowments)
    income_donations_and_legacies          numeric(18,2),
    income_other_trading_activities        numeric(18,2),
    income_charitable_activities           numeric(18,2),
    income_investments                     numeric(18,2),
    income_other                           numeric(18,2),
    income_total_income_and_endowments     numeric(18,2),
    income_legacies                        numeric(18,2),
    income_endowments                      numeric(18,2),
    -- Expenditure (SoFA: Expenditure)
    expenditure_raising_funds              numeric(18,2),
    expenditure_charitable_expenditure     numeric(18,2),
    expenditure_other                      numeric(18,2),
    expenditure_total                      numeric(18,2),
    expenditure_investment_management      numeric(18,2),
    expenditure_grants_institution         numeric(18,2),
    expenditure_governance                 numeric(18,2),
    expenditure_support_costs              numeric(18,2),
    expenditure_depreciation               numeric(18,2),
    -- Gains/losses
    gain_loss_investment                   numeric(18,2),
    gain_loss_pension_fund                 numeric(18,2),
    gain_loss_revaluation_fixed_investment numeric(18,2),
    gain_loss_other                        numeric(18,2),
    -- Balance sheet
    reserves                               numeric(18,2),
    assets_total_fixed                     numeric(18,2),
    assets_own_use                         numeric(18,2),
    assets_long_term_investment            numeric(18,2),
    defined_benefit_pension_scheme         numeric(18,2),
    assets_other_assets                    numeric(18,2),
    assets_total_liabilities               numeric(18,2),
    assets_current_investment              numeric(18,2),
    assets_total_assets_and_liabilities    numeric(18,2),
    creditors_one_year_total_current       numeric(18,2),
    creditors_falling_due_after_one_year   numeric(18,2),
    assets_cash                            numeric(18,2),
    -- Funds
    funds_endowment                        numeric(18,2),
    funds_unrestricted                     numeric(18,2),
    funds_restricted                       numeric(18,2),
    funds_total                            numeric(18,2),
    -- Other
    count_employees                        integer,
    charity_only_accounts                  boolean,
    consolidated_accounts                  boolean,
    -- (regno, ar_cycle_reference) is not unique: 60 charities report two
    -- different accounting periods in one AR cycle (e.g. 297370/AR23:
    -- 2022-04-01..2023-03-31 and 2023-04-01..2023-07-01, because the financial
    -- year was changed). fin_period_order_number makes the key unique (0 duplicates).
    CONSTRAINT charity_arb_pk PRIMARY KEY (registered_charity_number,
                                           ar_cycle_reference,
                                           fin_period_order_number)
);

-- 3. Annual return history: reported gross totals per accounting period
--    for all charities (also small ones without Part B). 1,245,957 rows.
--    Level contrast to Part B: only 2 amounts here, 37 there.
-- (registered_charity_number, ar_cycle_reference, fin_period_start_date) is
-- not fully unique: the source contains 5 duplicates (all cycle AR17, e.g.
-- 1079176/AR17/2016-04-01).
-- The IRI of the AnnualReturnSummary coincides for these pairs, so the VKG
-- shows 1,245,952 instead of 1,245,957 nodes (RDF set semantics);
-- verify_sparql.py therefore compares against
-- COUNT(DISTINCT ...) and not against the row count.
CREATE TABLE charity_annual_return_history (
    date_of_extract             date,
    organisation_number         integer,
    registered_charity_number   integer NOT NULL,
    fin_period_start_date       date,
    fin_period_end_date         date,
    ar_cycle_reference          text    NOT NULL,
    reporting_due_date          date,
    date_annual_return_received date,
    date_accounts_received      date,
    total_gross_income          numeric(18,2),
    total_gross_expenditure     numeric(18,2),
    accounts_qualified          boolean,
    suppression_ind             boolean,
    suppression_type            text
);

-- 4. Classification: 1,742,637 rows in three facets
--    'What' (648,011) / 'Who' (560,987) / 'How' (533,639)
--    -> modelled as one SKOS ConceptScheme per facet.
CREATE TABLE charity_classification (
    date_of_extract            date,
    organisation_number        integer,
    registered_charity_number  integer NOT NULL,
    linked_charity_number      integer NOT NULL,
    classification_code        text,
    classification_type        text,
    classification_description text
);

-- 5. Area of operation: 539,602 rows
--    'Local Authority' (301,015) / 'Country' (168,824) / 'Region' (69,763)
--    with parent relation (parent_geographic_area_*) -> SKOS broader.
CREATE TABLE charity_area_of_operation (
    date_of_extract                   date,
    organisation_number               integer,
    registered_charity_number         integer NOT NULL,
    linked_charity_number             integer NOT NULL,
    geographic_area_type              text,
    geographic_area_description       text,
    parent_geographic_area_type       text,
    parent_geographic_area_description text,
    welsh_ind                         boolean
);

-- 6. Code list of the SoFA positions (37 concepts).
--    These are schema constants, not source data, but kept as a
--    table, not as inline VALUES in the R2RML:
--    Ontop 5.4.0 does not pass through column names from
--    "SELECT ... FROM (VALUES ...) AS p(..)" as soon as a CASE alias is added;
--    the endpoint fails with
--      InvalidMappingSourceQueriesException: The placeholder(s) grp in the
--      target do(es) not occur in source query of the mapping assertion
--    The same class of pitfall as
--    "no CASE alias next to CROSS JOIN LATERAL".
--
--    grp groups the positions by SoFA section and is computed here,
--    so that the mapping only sees a flat table.
DROP TABLE IF EXISTS sofa_position;
CREATE TABLE sofa_position (
    pos text PRIMARY KEY,
    lbl text NOT NULL,
    grp text NOT NULL
);

INSERT INTO sofa_position (pos, lbl, grp)
SELECT pos, lbl,
       CASE
         WHEN pos LIKE 'income%'      THEN 'income'
         WHEN pos LIKE 'expenditure%' THEN 'expenditure'
         WHEN pos LIKE 'gain_loss%'   THEN 'gain_loss'
         WHEN pos LIKE 'assets%'      THEN 'assets'
         WHEN pos LIKE 'funds%'       THEN 'funds'
         WHEN pos LIKE 'creditors%'   THEN 'liabilities'
         ELSE 'other'
       END
FROM (VALUES
    ('income_donations_and_legacies',          'Income: donations and legacies'),
    ('income_other_trading_activities',        'Income: other trading activities'),
    ('income_charitable_activities',           'Income: charitable activities'),
    ('income_investments',                     'Income: investments'),
    ('income_other',                           'Income: other'),
    ('income_total_income_and_endowments',     'Income: total income and endowments'),
    ('income_legacies',                        'Income: legacies'),
    ('income_endowments',                      'Income: endowments'),
    ('expenditure_raising_funds',              'Expenditure: raising funds'),
    ('expenditure_charitable_expenditure',     'Expenditure: charitable expenditure'),
    ('expenditure_other',                      'Expenditure: other'),
    ('expenditure_total',                      'Expenditure: total'),
    ('expenditure_investment_management',      'Expenditure: investment management'),
    ('expenditure_grants_institution',         'Expenditure: grants to institutions'),
    ('expenditure_governance',                 'Expenditure: governance'),
    ('expenditure_support_costs',              'Expenditure: support costs'),
    ('expenditure_depreciation',               'Expenditure: depreciation'),
    ('gain_loss_investment',                   'Gain or loss: investment'),
    ('gain_loss_pension_fund',                 'Gain or loss: pension fund'),
    ('gain_loss_revaluation_fixed_investment', 'Gain or loss: revaluation of fixed investment'),
    ('gain_loss_other',                        'Gain or loss: other'),
    ('reserves',                               'Reserves'),
    ('assets_total_fixed',                     'Assets: total fixed'),
    ('assets_own_use',                         'Assets: own use'),
    ('assets_long_term_investment',            'Assets: long term investment'),
    ('defined_benefit_pension_scheme',         'Defined benefit pension scheme'),
    ('assets_other_assets',                    'Assets: other'),
    ('assets_total_liabilities',               'Assets: total liabilities'),
    ('assets_current_investment',              'Assets: current investment'),
    ('assets_total_assets_and_liabilities',    'Assets: total assets and liabilities'),
    ('creditors_one_year_total_current',       'Creditors: falling due within one year'),
    ('creditors_falling_due_after_one_year',   'Creditors: falling due after one year'),
    ('assets_cash',                            'Assets: cash'),
    ('funds_endowment',                        'Funds: endowment'),
    ('funds_unrestricted',                     'Funds: unrestricted'),
    ('funds_restricted',                       'Funds: restricted'),
    ('funds_total',                            'Funds: total')
) AS p(pos, lbl);

-- 7. Varchar key columns for the IRI templates (needed by Ontop)
-- The IRI templates are built from registered_charity_number (integer),
-- ar_cycle_reference (text), fin_period_order_number (integer) and
-- fin_period_start_date (date). Ontop unions the TriplesMaps in SQL; where
-- integer and text columns meet, PostgreSQL aborts with
--     ERROR: UNION types text and integer cannot be matched
-- while the endpoint stays "healthy"; only join chains fail, and the failed
-- statement leaves the pooled connection aborted ("current transaction is aborted").
-- A "::text" in the mapping does not help (Ontop optimises the cast away).
--
-- The keys are stored generated varchar columns of the tables themselves
-- (the epa_tri pattern), not columns of views (v_charity, v_partb,
-- v_arhistory, v_classification, v_area_of_operation): the primary key and the
-- statistics stay visible to Ontop and PostgreSQL. Ontop 5.4.0, same database:
-- verify check 18 hits the 300 s timeout with key views and takes 220-226 s
-- with the columns; the IRIs are identical. See MODELING.md §8.
DROP VIEW IF EXISTS v_charity CASCADE;
DROP VIEW IF EXISTS v_partb CASCADE;
DROP VIEW IF EXISTS v_arhistory CASCADE;
DROP VIEW IF EXISTS v_classification CASCADE;
DROP VIEW IF EXISTS v_area_of_operation CASCADE;

-- Immutable ISO rendering of a date (to_char is only STABLE in general; with a
-- fixed numeric pattern the result depends on no setting). Equal to
-- CAST(date AS varchar) under DateStyle ISO.
CREATE OR REPLACE FUNCTION ccew_iso_date(d date) RETURNS varchar
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT CAST(to_char(d, 'YYYY-MM-DD') AS varchar) $$;

ALTER TABLE charity
    ADD COLUMN regno  varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    ADD COLUMN linkno varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED;
ALTER TABLE charity_annual_return_partb
    ADD COLUMN regno varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    ADD COLUMN cyc   varchar GENERATED ALWAYS AS (CAST(ar_cycle_reference AS varchar)) STORED,
    ADD COLUMN ord   varchar GENERATED ALWAYS AS (CAST(fin_period_order_number AS varchar)) STORED;
ALTER TABLE charity_annual_return_history
    ADD COLUMN regno  varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    ADD COLUMN cyc    varchar GENERATED ALWAYS AS (CAST(ar_cycle_reference AS varchar)) STORED,
    ADD COLUMN pstart varchar GENERATED ALWAYS AS (ccew_iso_date(fin_period_start_date)) STORED;
ALTER TABLE charity_classification
    ADD COLUMN regno  varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    ADD COLUMN linkno varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED;
ALTER TABLE charity_area_of_operation
    ADD COLUMN regno  varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    ADD COLUMN linkno varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED;

-- Indexes. Aggregates over template IRIs are expensive (as in ted/ocds):
-- the join and grouping columns need indexes.
CREATE INDEX ix_charity_regno       ON charity (registered_charity_number);
CREATE INDEX ix_charity_status      ON charity (charity_registration_status);
CREATE INDEX ix_charity_companyno   ON charity (charity_company_registration_number)
    WHERE charity_company_registration_number IS NOT NULL;
CREATE INDEX ix_arb_regno           ON charity_annual_return_partb (registered_charity_number);
-- Unique/plain indexes on the varchar keys.
CREATE UNIQUE INDEX ux_charity_key  ON charity (regno, linkno);
CREATE UNIQUE INDEX ux_arb_key      ON charity_annual_return_partb (regno, cyc, ord);
CREATE INDEX ix_arh_key             ON charity_annual_return_history (regno, cyc, pstart);
CREATE INDEX ix_cls_key             ON charity_classification (regno, linkno);
CREATE INDEX ix_aoo_key             ON charity_area_of_operation (regno, linkno);
CREATE INDEX ix_arh_regno           ON charity_annual_return_history (registered_charity_number);
CREATE INDEX ix_cls_regno           ON charity_classification (registered_charity_number, linked_charity_number);
CREATE INDEX ix_cls_code            ON charity_classification (classification_type, classification_code);
CREATE INDEX ix_aoo_regno           ON charity_area_of_operation (registered_charity_number, linked_charity_number);
CREATE INDEX ix_aoo_area            ON charity_area_of_operation (geographic_area_type, geographic_area_description);
