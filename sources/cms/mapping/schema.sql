-- CMS (US Medicare), relational target schema for Ontop.
-- Source: Centers for Medicare & Medicaid Services, data.cms.gov
-- Licence: US federal agency -> https://www.usa.gov/government-works (PD)
--
-- The real-world counterpart to `synthea`:
--
--   synthea                          cms
--   -----------------------------    --------------------------------------
--   synthetically generated          reported
--   patient-centred                  provider-/billing-centred
--   single case (one encounter)      aggregate (all cases of a provider)
--   cost per claim                   cost per provider and year
--   no owner                         ownership chain with percentage
--
-- "What does treatment X cost?" refers in synthea to a single case, in cms to
-- a provider aggregate, the same pattern as bsee (lease/platform) versus
-- npd/nsta (field).
--
-- Data protection: all tables are aggregated or concern organisations. CMS
-- suppresses cells with <11 cases; there is no personal reference to
-- patients. The source owner tables contain natural persons (first/last name
-- of individual owners), published deliberately by the agency; load_cms.py
-- sets these name columns to NULL for individual owners.

-- 1. Hospital enrollments (master data)
CREATE TABLE cms_enrollment (
    enrollment_id           TEXT         NOT NULL PRIMARY KEY,
    associate_id            TEXT,
    organization_name       TEXT,
    doing_business_as_name  TEXT,
    npi                     TEXT,          -- National Provider Identifier
    ccn                     TEXT,          -- CMS Certification Number (join key)
    enrollment_state        TEXT,
    provider_type_code      TEXT,
    provider_type_text      TEXT,
    incorporation_date      DATE,
    incorporation_state     TEXT,
    organization_type_structure TEXT,
    proprietary_nonprofit   TEXT,
    address_line_1          TEXT,
    city                    TEXT,
    state                   TEXT,
    zip_code                TEXT,
    practice_location_type  TEXT,
    -- The source encodes the hospital type as 13 separate Y/N columns, not
    -- as one field. A hospital can carry several (acute and psychiatric), so
    -- "What kind of hospital is X?" is ambiguous.
    subgroup_general        TEXT,
    subgroup_acute_care     TEXT,
    subgroup_alcohol_drug   TEXT,
    subgroup_childrens      TEXT,
    subgroup_long_term      TEXT,
    subgroup_psychiatric    TEXT,
    subgroup_rehabilitation TEXT,
    subgroup_short_term     TEXT,
    subgroup_swing_bed      TEXT,
    subgroup_psych_unit     TEXT,
    subgroup_rehab_unit     TEXT,
    subgroup_specialty      TEXT,
    subgroup_other          TEXT,
    -- further source columns
    multiple_npi_flag       TEXT,
    organization_other_type_text TEXT,
    address_line_2          TEXT,
    location_other_type_text TEXT,
    subgroup_other_text     TEXT,
    reh_conversion_flag     TEXT,
    reh_conversion_date     DATE,
    cah_or_hospital_ccn     TEXT
);

-- 2. Owners, normalised, with percentage and owner type
-- Variants of the ownership pattern in the benchmark:
--   npd    = normalised + historised
--   nsta   = wide repeating group (CURRLIC1..20)
--   bsee   = normalised with percentage and period
--   eia860 = normalised with percentage per generator
--   cms    = normalised with percentage and 15 type flags per owner
--
-- The owner type is encoded as 15 separate Y/N columns (Corporation, LLC,
-- Holding, Investment Firm, Private Equity, REIT, ...), and an owner can carry
-- several, so "Does hospital X belong to a private equity investor?" is not a
-- question about one field.
CREATE TABLE cms_owner (
    enrollment_id           TEXT         NOT NULL,
    owner_associate_id      TEXT         NOT NULL,
    seq                     INTEGER      NOT NULL,
    associate_id            TEXT,
    organization_name       TEXT,
    owner_type              TEXT,          -- I=Individual, O=Organization
    role_code               TEXT,
    role_text               TEXT,
    association_date        DATE,
    -- natural persons (see data protection note above)
    owner_first_name        TEXT,
    owner_last_name         TEXT,
    owner_title             TEXT,
    owner_organization_name TEXT,
    owner_dba_name          TEXT,
    owner_city              TEXT,
    owner_state             TEXT,
    owner_zip               TEXT,
    percentage_ownership    DOUBLE PRECISION,
    -- 15 type flags instead of one type column
    created_for_acquisition TEXT,
    is_corporation          TEXT,
    is_llc                  TEXT,
    is_medical_provider     TEXT,
    is_management_services  TEXT,
    is_medical_staffing     TEXT,
    is_holding_company      TEXT,
    is_investment_firm      TEXT,
    is_financial_institution TEXT,
    is_consulting_firm      TEXT,
    is_for_profit           TEXT,
    is_non_profit           TEXT,
    is_private_equity       TEXT,
    is_reit                 TEXT,
    is_chain_home_office    TEXT,
    owned_by_another        TEXT,
    -- further source columns
    owner_middle_name       TEXT,
    owner_address_line_1    TEXT,
    owner_address_line_2    TEXT,
    other_type              TEXT,          -- 16th type flag "OTHER"
    other_type_text         TEXT,
    PRIMARY KEY (enrollment_id, owner_associate_id, seq)
);

-- 3. Changes of ownership (buyer/seller)
-- Functionally the same as bsee_assignment (lease transfer) and npd's
-- licence_transfer_hst: a transfer process.
CREATE TABLE cms_change_of_ownership (
    seq                     INTEGER      NOT NULL PRIMARY KEY,
    buyer_enrollment_id     TEXT,
    buyer_organization_name TEXT,
    buyer_ccn               TEXT,
    buyer_npi               TEXT,
    buyer_state             TEXT,
    buyer_provider_type     TEXT,
    seller_enrollment_id    TEXT,
    seller_organization_name TEXT,
    seller_ccn              TEXT,
    seller_npi              TEXT,
    seller_state            TEXT,
    seller_provider_type    TEXT,
    transaction_type        TEXT,          -- source: CHOW TYPE TEXT
    transaction_date        DATE,          -- source: EFFECTIVE DATE
    -- further source columns
    chow_type_code          TEXT,
    buyer_provider_type_code TEXT,
    buyer_multiple_npi_flag TEXT,
    buyer_associate_id      TEXT,
    buyer_dba_name          TEXT,
    seller_provider_type_code TEXT,
    seller_multiple_npi_flag TEXT,
    seller_associate_id     TEXT,
    seller_dba_name         TEXT
);

-- 4. Inpatient care: costs and case counts per provider
-- In synthea every amount hangs on one claim, here on a provider year.
--
-- Three amount columns for the same process:
--    Tot_Submtd_Cvrd_Chrg = what the hospital charges (list price)
--    Tot_Pymt_Amt         = what was actually paid (incl. co-payment)
--    Tot_Mdcr_Pymt_Amt    = what Medicare paid of it
-- The three differ by factors, so "What does X cost?" is underspecified, as
-- with the three capacities in eia860.
-- All data years 2013-2024 (one source file per year):
-- key (ccn, data_year). The years 2013-2016 have no disease-burden
-- columns in the source (32 instead of 57 columns) -> NULL there.
CREATE TABLE cms_inpatient_provider (
    ccn                     TEXT         NOT NULL,
    data_year               INTEGER      NOT NULL,   -- data year of the source file
    organization_name       TEXT,
    street                  TEXT,
    city                    TEXT,
    zip5                    TEXT,
    state_abbrev            TEXT,
    state_fips              TEXT,
    ruca                    TEXT,
    ruca_desc               TEXT,
    tot_benes               INTEGER,
    tot_submtd_cvrd_chrg    DOUBLE PRECISION,
    tot_pymt_amt            DOUBLE PRECISION,
    tot_mdcr_pymt_amt       DOUBLE PRECISION,
    tot_dschrgs             INTEGER,
    tot_cvrd_days           INTEGER,
    tot_days                INTEGER,
    bene_avg_age            DOUBLE PRECISION,
    bene_feml_cnt           INTEGER,
    bene_male_cnt           INTEGER,
    bene_dual_cnt           INTEGER,
    bene_avg_risk_scre      DOUBLE PRECISION,
    -- disease-burden shares (share 0..1 of the beneficiaries)
    cc_diabetes_pct         DOUBLE PRECISION,
    cc_hypertension_pct     DOUBLE PRECISION,
    cc_copd_pct             DOUBLE PRECISION,
    cc_depression_pct       DOUBLE PRECISION,
    cc_ckd_pct              DOUBLE PRECISION,
    -- further source columns (counts < 11 are empty in the source)
    bene_age_lt_65_cnt      INTEGER,
    bene_age_65_74_cnt      INTEGER,
    bene_age_75_84_cnt      INTEGER,
    bene_age_gt_84_cnt      INTEGER,
    bene_race_wht_cnt       INTEGER,
    bene_race_black_cnt     INTEGER,
    bene_race_api_cnt       INTEGER,
    bene_race_hspnc_cnt     INTEGER,
    bene_race_natind_cnt    INTEGER,
    bene_race_othr_cnt      INTEGER,
    bene_ndual_cnt          INTEGER,
    cc_adhd_othcd_pct       DOUBLE PRECISION,
    cc_alcohol_drug_pct     DOUBLE PRECISION,
    cc_tobacco_pct          DOUBLE PRECISION,
    cc_alz_nonalzdem_pct    DOUBLE PRECISION,
    cc_anxiety_pct          DOUBLE PRECISION,
    cc_bipolar_pct          DOUBLE PRECISION,
    cc_mood_pct             DOUBLE PRECISION,
    cc_pd_pct               DOUBLE PRECISION,
    cc_ptsd_pct             DOUBLE PRECISION,
    cc_schizo_othpsy_pct    DOUBLE PRECISION,
    cc_asthma_pct           DOUBLE PRECISION,
    cc_afib_pct             DOUBLE PRECISION,
    cc_cancer6_pct          DOUBLE PRECISION,
    cc_hf_nonihd_pct        DOUBLE PRECISION,
    cc_hyperlipidemia_pct   DOUBLE PRECISION,
    cc_ischemicheart_pct    DOUBLE PRECISION,
    cc_osteoporosis_pct     DOUBLE PRECISION,
    cc_parkinson_pct        DOUBLE PRECISION,
    cc_arthritis_pct        DOUBLE PRECISION,
    cc_stroke_tia_pct       DOUBLE PRECISION,
    PRIMARY KEY (ccn, data_year)
);

-- 5. Owners of the enrollments involved in changes of ownership
-- Source: HOSPITAL_CHOW_OWNERS ("Hospital Change of Ownership - Owner
-- Information"), same release as HOSPITAL_CHOW. One row per
-- (enrollment, owner, role); enrollment_id is the buyer or seller
-- enrollment of a change. associate_id / organization_name are
-- copies of the buyer/seller details in cms_change_of_ownership.
-- No PE/REIT/chain-home-office/owned-by-another flag in this file.
CREATE TABLE cms_chow_owner (
    enrollment_id           TEXT         NOT NULL,
    owner_associate_id      TEXT         NOT NULL,
    role_code               TEXT         NOT NULL,
    associate_id            TEXT,
    organization_name       TEXT,
    owner_type              TEXT,          -- I=Individual, O=Organization
    role_text               TEXT,
    association_date        DATE,
    owner_first_name        TEXT,
    owner_middle_name       TEXT,
    owner_last_name         TEXT,
    owner_title             TEXT,
    owner_organization_name TEXT,
    owner_dba_name          TEXT,
    owner_address_line_1    TEXT,
    owner_address_line_2    TEXT,
    owner_city              TEXT,
    owner_state             TEXT,
    owner_zip               TEXT,
    percentage_ownership    DOUBLE PRECISION,
    created_for_acquisition TEXT,
    is_corporation          TEXT,
    is_llc                  TEXT,
    is_medical_provider     TEXT,
    is_management_services  TEXT,
    is_medical_staffing     TEXT,
    is_holding_company      TEXT,
    is_investment_firm      TEXT,
    is_financial_institution TEXT,
    is_consulting_firm      TEXT,
    is_for_profit           TEXT,
    is_non_profit           TEXT,
    other_type              TEXT,
    other_type_text         TEXT,
    PRIMARY KEY (enrollment_id, owner_associate_id, role_code)
);

CREATE INDEX ix_cms_own_enr   ON cms_owner (enrollment_id);
CREATE INDEX ix_cms_own_name  ON cms_owner (owner_organization_name);
CREATE INDEX ix_cms_own_pe    ON cms_owner (is_private_equity);
CREATE INDEX ix_cms_enr_ccn   ON cms_enrollment (ccn);
CREATE INDEX ix_cms_enr_state ON cms_enrollment (state);
CREATE INDEX ix_cms_chow_byr  ON cms_change_of_ownership (buyer_enrollment_id);
CREATE INDEX ix_cms_chow_sel  ON cms_change_of_ownership (seller_enrollment_id);
CREATE INDEX ix_cms_inp_year  ON cms_inpatient_provider (data_year);
CREATE INDEX ix_cms_cho_own   ON cms_chow_owner (owner_associate_id);
