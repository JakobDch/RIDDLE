-- IRS Form 990 e-File (MeF-XML) + Exempt Organizations Business Master File.
-- Sources:
--   990 filings: https://apps.irs.gov/pub/epostcard/990/xml/2024/2024_TEOS_XML_{01A..12A}.zip
--                (the twelve IRS processing batches of 2024, 4.4 GB, 728,719 filings)
--                + index_2024.csv (filing catalogue, 728,719 rows)
--   EO BMF     : https://www.irs.gov/pub/irs-soi/eo{1..4}.csv (1,983,563 organisations)
-- Licence: US Government Work / Public Domain, 17 U.S.C. 105 (see ATTRIBUTION.md)
--
-- The column names of the 990 table are the original MeF XML element names
-- (CYTotalRevenueAmt etc.), those of the BMF table the original CSV headers.
-- So every column can be looked up in the IRS schema or in the Master
-- Concordance File of the Nonprofit Open Data Collective.
--
-- Personal data: Form990PartVIISectionAGrp (officer/key employee names and
-- compensation) is not loaded. See README.md.

DROP VIEW  IF EXISTS v_filing;
DROP VIEW  IF EXISTS v_bmf;
DROP TABLE IF EXISTS irs990_filing CASCADE;
DROP TABLE IF EXISTS irs990_index CASCADE;
DROP TABLE IF EXISTS eo_bmf CASCADE;
DROP TABLE IF EXISTS ntee_code CASCADE;
DROP TABLE IF EXISTS subsection_code CASCADE;
DROP TABLE IF EXISTS financial_position CASCADE;

-- EO BMF: the organisation master table (1,983,563 rows), original columns
-- of the IRS CSV.
CREATE TABLE eo_bmf (
    ein              char(9) PRIMARY KEY,
    name             text,
    ico              text,          -- "in care of"
    street           text,
    city             text,
    state            char(2),
    zip              text,
    group_code       text,          -- "GROUP"
    subsection       text,          -- IRC 501(c) subsection
    affiliation      text,
    classification   text,
    ruling           text,          -- YYYYMM of the ruling
    deductibility    text,
    foundation       text,
    activity         text,
    organization     text,
    status           text,
    tax_period       text,
    asset_cd         text,
    income_cd        text,
    filing_req_cd    text,
    pf_filing_req_cd text,
    acct_pd          text,
    asset_amt        numeric(20,0),
    income_amt       numeric(20,0),
    revenue_amt      numeric(20,0),
    ntee_cd          text,
    sort_name        text
);

-- Filing catalogue from index_2024.csv (728,719 rows): the IRS list of all
-- filings published for the year, with its own form type, DLN and submission
-- date; anti-join "listed, but no loaded return" (empty once all twelve 2024
-- batches are loaded).
CREATE TABLE irs990_index (
    return_id     text,
    filing_type   text,
    ein           char(9),
    tax_period    text,
    sub_date      text,
    taxpayer_name text,
    return_type   text,
    dln           text,
    object_id     text PRIMARY KEY,
    xml_batch_id  text
);

-- The 990 filings from the MeF XML, core-field subset (see README
-- "Core-field subset and what is not extracted"): across its versions the
-- MeF schema has ~10,000 XPaths. Loaded is the core that is stable across the
-- current versions and populated to 100 % in the full 990s (or as stated in
-- the README):
--   ReturnHeader : EIN, name, period, type, returnVersion, address
--   Part I/VIII-XI: revenue, expenses, assets, liabilities,
--                  contributions, personnel expenses, grants
--   Description  : mission, formation year, domicile, website
CREATE TABLE irs990_filing (
    object_id                     text PRIMARY KEY,   -- key of the IRS catalogue
    ein                           char(9) NOT NULL,
    return_type_cd                text,               -- 990 / 990EZ / 990PF / 990T
    return_version                text,               -- e.g. '2022v5.0'
    return_ts                     timestamp,
    tax_period_begin_dt           date,
    tax_period_end_dt             date,
    business_name                 text,
    address_line1                 text,
    city_nm                       text,
    state_abbreviation_cd         char(2),
    zip_cd                        text,
    -- Part I: summary (all populated to 100 % for ReturnTypeCd=990)
    cy_total_revenue_amt          numeric(20,0),
    cy_total_expenses_amt         numeric(20,0),
    cy_contributions_grants_amt   numeric(20,0),
    cy_program_service_revenue_amt numeric(20,0),
    cy_investment_income_amt      numeric(20,0),
    cy_other_revenue_amt          numeric(20,0),
    cy_grants_and_similar_paid_amt numeric(20,0),
    cy_salaries_comp_emp_bnft_paid_amt numeric(20,0),
    -- Balance sheet
    total_assets_boy_amt          numeric(20,0),
    total_assets_eoy_amt          numeric(20,0),
    total_liabilities_boy_amt     numeric(20,0),
    total_liabilities_eoy_amt     numeric(20,0),
    net_assets_eoy_amt            numeric(20,0),
    gross_receipts_amt            numeric(20,0),
    -- Descriptive fields
    total_employee_cnt            integer,
    total_volunteers_cnt          integer,
    mission_desc                  text,
    activity_or_mission_desc      text,
    formation_yr                  integer,
    legal_domicile_state_cd       char(2),
    website_address_txt           text,
    is_501c3                      boolean,
    organization_501c_type_txt    text
);

-- NTEE code list (National Taxonomy of Exempt Entities). The BMF supplies
-- only the code; the meaning of the major group (1 letter) is defined by
-- NCCS/Urban Institute. Modelled as SKOS concepts.
CREATE TABLE ntee_code (
    ntee_letter char(1) PRIMARY KEY,
    ntee_label  text NOT NULL
);

INSERT INTO ntee_code (ntee_letter, ntee_label) VALUES
 ('A','Arts, Culture and Humanities'),
 ('B','Education'),
 ('C','Environment'),
 ('D','Animal-Related'),
 ('E','Health Care'),
 ('F','Mental Health and Crisis Intervention'),
 ('G','Voluntary Health Associations and Medical Disciplines'),
 ('H','Medical Research'),
 ('I','Crime and Legal-Related'),
 ('J','Employment'),
 ('K','Food, Agriculture and Nutrition'),
 ('L','Housing and Shelter'),
 ('M','Public Safety, Disaster Preparedness and Relief'),
 ('N','Recreation and Sports'),
 ('O','Youth Development'),
 ('P','Human Services'),
 ('Q','International, Foreign Affairs and National Security'),
 ('R','Civil Rights, Social Action and Advocacy'),
 ('S','Community Improvement and Capacity Building'),
 ('T','Philanthropy, Voluntarism and Grantmaking Foundations'),
 ('U','Science and Technology'),
 ('V','Social Science'),
 ('W','Public and Societal Benefit'),
 ('X','Religion-Related'),
 ('Y','Mutual and Membership Benefit'),
 ('Z','Unknown');

-- IRC 501(c) subsections. The BMF column SUBSECTION is a number; its meaning
-- is defined in the Internal Revenue Code.
CREATE TABLE subsection_code (
    subsection text PRIMARY KEY,
    label      text NOT NULL
);

INSERT INTO subsection_code (subsection, label) VALUES
 ('01','Corporation organized under Act of Congress'),
 ('02','Title-holding corporation'),
 ('03','Charitable, religious, educational, scientific organization (501(c)(3))'),
 ('04','Civic league or social welfare organization'),
 ('05','Labor, agricultural or horticultural organization'),
 ('06','Business league, chamber of commerce'),
 ('07','Social or recreational club'),
 ('08','Fraternal beneficiary society'),
 ('09','Voluntary employees beneficiary association'),
 ('10','Domestic fraternal society'),
 ('11','Teachers retirement fund'),
 ('12','Benevolent life insurance association'),
 ('13','Cemetery company'),
 ('14','Credit union'),
 ('15','Mutual insurance company'),
 ('16','Corporation financing crop operations'),
 ('17','Supplemental unemployment compensation trust'),
 ('18','Employee funded pension trust'),
 ('19','Post or organization of war veterans'),
 ('20','Legal services organization'),
 ('21','Black lung benefit trust'),
 ('22','Withdrawal liability payment fund'),
 ('23','Veterans association founded prior to 1880'),
 ('24','Trust described in section 4049 of ERISA'),
 ('25','Title holding corporation for pensions'),
 ('26','State-sponsored high risk health insurance organization'),
 ('27','State-sponsored workers compensation reinsurance'),
 ('29','CO-OP health insurance issuer'),
 ('40','Apostolic and religious organization'),
 ('50','Cooperative hospital service organization'),
 ('60','Farmers cooperative'),
 ('70','Shipowners mutual protection association'),
 ('71','Political organization'),
 ('81','Qualified state-sponsored tuition program'),
 ('92','4947(a)(2) trust'),
 ('93','Non-exempt charitable trust');

-- Code list of the financial positions (analogous to uk_charity: sofa_position).
-- A table, because Ontop does not pass through column names from inline
-- VALUES with derived aliases.
CREATE TABLE financial_position (
    pos text PRIMARY KEY,
    lbl text NOT NULL,
    grp text NOT NULL
);

INSERT INTO financial_position (pos, lbl, grp) VALUES
 ('cy_total_revenue_amt',               'Total revenue (current year)',            'revenue'),
 ('cy_contributions_grants_amt',        'Contributions and grants received',        'revenue'),
 ('cy_program_service_revenue_amt',     'Program service revenue',                  'revenue'),
 ('cy_investment_income_amt',           'Investment income',                        'revenue'),
 ('cy_other_revenue_amt',               'Other revenue',                            'revenue'),
 ('gross_receipts_amt',                 'Gross receipts',                           'revenue'),
 ('cy_total_expenses_amt',              'Total expenses (current year)',            'expense'),
 ('cy_grants_and_similar_paid_amt',     'Grants and similar amounts paid',          'expense'),
 ('cy_salaries_comp_emp_bnft_paid_amt', 'Salaries, compensation and employee benefits', 'expense'),
 ('total_assets_boy_amt',               'Total assets, beginning of year',          'assets'),
 ('total_assets_eoy_amt',               'Total assets, end of year',                'assets'),
 ('total_liabilities_boy_amt',          'Total liabilities, beginning of year',     'liabilities'),
 ('total_liabilities_eoy_amt',          'Total liabilities, end of year',           'liabilities'),
 ('net_assets_eoy_amt',                 'Net assets or fund balances, end of year', 'equity');

-- Views with text keys (same reason as in uk_charity/eu_fts): Ontop unions
-- TriplesMaps via SQL UNION; where integer meets text, PostgreSQL aborts.
-- Casts in the mapping are optimised away, view columns are not.
CREATE VIEW v_filing AS
SELECT CAST(ein AS varchar) AS ein_txt, f.*
FROM irs990_filing f;

CREATE VIEW v_bmf AS
SELECT CAST(ein AS varchar) AS ein_txt,
       upper(substring(COALESCE(ntee_cd,'') FROM 1 FOR 1)) AS ntee_letter,
       b.*
FROM eo_bmf b;

-- Indexes
CREATE INDEX ix_bmf_state    ON eo_bmf (state);
CREATE INDEX ix_bmf_ntee     ON eo_bmf (ntee_cd);
CREATE INDEX ix_bmf_subsec   ON eo_bmf (subsection);
CREATE INDEX ix_bmf_name     ON eo_bmf (name);
CREATE INDEX ix_filing_ein   ON irs990_filing (ein);
CREATE INDEX ix_filing_type  ON irs990_filing (return_type_cd);
CREATE INDEX ix_filing_ver   ON irs990_filing (return_version);
CREATE INDEX ix_index_ein    ON irs990_index (ein);
CREATE INDEX ix_index_rtype  ON irs990_index (return_type);
-- The views join on CAST(ein AS varchar); without these expression indexes
-- every organisation lookup scans all 1.98 million BMF rows (once per row of
-- the outer join) and exceeds a 5-minute statement timeout.
CREATE INDEX ix_bmf_ein_txt    ON eo_bmf ((CAST(CAST(ein AS varchar) AS text)));
CREATE INDEX ix_filing_ein_txt ON irs990_filing ((CAST(CAST(ein AS varchar) AS text)));
