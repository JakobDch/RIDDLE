-- UK Charity Commission: the seven further register tables
-- Source : Full Register Download, daily extract of 2026-11-04 (the five core
--          tables are the extract of 2026-08-07; the blob host keeps only the
--          current day). Licence OGL v3.0.
-- Loaded by load_uk_charity.py (full build: after schema.sql; or alone with
-- --supplementary-only, which leaves the five core tables untouched).
--
-- Column names are the source columns. Every table additionally carries
--   * stored generated varchar key columns (regno, linkno, ...) for the IRI
--     templates: Ontop unions TriplesMaps in SQL, and integer template columns
--     meet text columns there ("UNION types text and integer cannot be
--     matched"); a ::text cast in the mapping is optimised away. Generated
--     columns keep the primary key and the statistics visible (unlike views).
--   * in_snapshot: TRUE when the row belongs to the register state of
--     2026-08-07 that the core tables describe: the charity is present in
--     table charity and, for dated rows, the date is on or before 2026-08-07.
--     Set by the loader after the load. Only in_snapshot rows are mapped.
--
-- Personal data, checked column by column: none of the seven
-- tables has a column holding names of natural persons or contact details
-- (the trustee table, which has, stays excluded). Charity names and free-text
-- objects occasionally contain a benefactor's name, as charity.charity_name
-- does. See README.md "Personal data".

-- Immutable ISO rendering of a date (to_char is only STABLE in general; with a
-- fixed numeric pattern the result does not depend on any setting).
CREATE OR REPLACE FUNCTION ccew_iso_date(d date) RETURNS varchar
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT CAST(to_char(d, 'YYYY-MM-DD') AS varchar) $$;

-- IRI slug of a free-text code value (regulator, policy, report type).
CREATE OR REPLACE FUNCTION ccew_slug(t text) RETURNS varchar
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT CAST(btrim(regexp_replace(lower(t), '[^a-z0-9]+', '-', 'g'), '-') AS varchar) $$;

DROP TABLE IF EXISTS annual_return;
DROP TABLE IF EXISTS charity_annual_return_parta;
DROP TABLE IF EXISTS charity_event_history;
DROP TABLE IF EXISTS charity_governing_document;
DROP TABLE IF EXISTS charity_other_names;
DROP TABLE IF EXISTS charity_other_regulators;
DROP TABLE IF EXISTS charity_policy;
DROP TABLE IF EXISTS charity_published_report;

-- 1. Annual return Part A: 668,628 rows (2026-11-04), 50 columns.
--    Fundraising, government funding, trading subsidiary, trustee benefits,
--    employees by salary band, volunteers, and the two gross totals.
--    fin_period_order_number is a rolling slot (1 = latest of the last five
--    reporting periods); it shifts between extracts, so the stable identity of
--    a return is (registered_charity_number, ar_cycle_reference,
--    fin_period_start_date). ar_key (filled by the loader) = the Part B order
--    number of the same return where the 2026-08-07 Part B has it, otherwise
--    the ISO period start date.
CREATE TABLE charity_annual_return_parta (
    date_of_extract                           date,
    organisation_number                       integer,
    registered_charity_number                 integer NOT NULL,
    latest_fin_period_submitted_ind           boolean,
    fin_period_order_number                   integer NOT NULL,
    ar_cycle_reference                        text    NOT NULL,
    fin_period_start_date                     date    NOT NULL,
    fin_period_end_date                       date,
    ar_due_date                               date,
    ar_received_date                          date,
    total_gross_income                        numeric(18,2),
    total_gross_expenditure                   numeric(18,2),
    charity_raises_funds_from_public          boolean,
    charity_professional_fundraiser           boolean,
    charity_agreement_professional_fundraiser boolean,
    charity_commercial_participator           boolean,
    charity_agreement_commerical_participator boolean,
    grant_making_is_main_activity             boolean,
    charity_receives_govt_funding_contracts   boolean,
    count_govt_contracts                      integer,
    charity_receives_govt_funding_grants      boolean,
    count_govt_grants                         integer,
    income_from_government_contracts          numeric(18,2),
    income_from_government_grants             numeric(18,2),
    charity_has_trading_subsidiary            boolean,
    trustee_also_director_of_subsidiary       boolean,
    does_trustee_receive_any_benefit          boolean,
    trustee_payments_acting_as_trustee        boolean,
    trustee_receives_payments_services        boolean,
    trustee_receives_other_benefit            boolean,
    trustee_resigned_employment               boolean,
    employees_salary_over_60k                 boolean,
    count_salary_band_60001_70000             integer,
    count_salary_band_70001_80000             integer,
    count_salary_band_80001_90000             integer,
    count_salary_band_90001_100000            integer,
    count_salary_band_100001_110000           integer,
    count_salary_band_110001_120000           integer,
    count_salary_band_120001_130000           integer,
    count_salary_band_130001_140000           integer,
    count_salary_band_140001_150000           integer,
    count_salary_band_150001_200000           integer,
    count_salary_band_200001_250000           integer,
    count_salary_band_250001_300000           integer,
    count_salary_band_300001_350000           integer,
    count_salary_band_350001_400000           integer,
    count_salary_band_400001_450000           integer,
    count_salary_band_450001_500000           integer,
    count_salary_band_over_500000             integer,
    count_volunteers                          integer,
    regno       varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    cyc         varchar GENERATED ALWAYS AS (CAST(ar_cycle_reference AS varchar)) STORED,
    ar_key      varchar,
    in_snapshot boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_ara_pk PRIMARY KEY (registered_charity_number, ar_cycle_reference,
                                           fin_period_order_number),
    CONSTRAINT charity_ara_period_uq UNIQUE (registered_charity_number, ar_cycle_reference,
                                             fin_period_start_date)
);

-- 2. Register events: 700,828 rows. Registrations, removals (with reason),
--    asset transfers in/out (with the associated charity).
--    assoc_regno/assoc_linkno: the associated charity resolved through its
--    organisation_number in table charity (filled by the loader).
CREATE TABLE charity_event_history (
    date_of_extract                 date,
    organisation_number             integer,
    registered_charity_number       integer NOT NULL,
    linked_charity_number           integer NOT NULL,
    charity_name                    text,
    charity_event_order             integer NOT NULL,
    event_type                      text,
    date_of_event                   date,
    reason                          text,
    assoc_organisation_number       integer,
    assoc_registered_charity_number integer,
    assoc_charity_name              text,
    regno        varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    linkno       varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED,
    event_ord    varchar GENERATED ALWAYS AS (CAST(charity_event_order AS varchar)) STORED,
    assoc_regno  varchar,
    assoc_linkno varchar,
    in_snapshot  boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_evt_pk PRIMARY KEY (registered_charity_number, linked_charity_number,
                                           charity_event_order)
);

-- 3. Governing document: 399,015 rows, one per charity.
CREATE TABLE charity_governing_document (
    date_of_extract                date,
    organisation_number            integer,
    registered_charity_number      integer NOT NULL,
    linked_charity_number          integer NOT NULL,
    governing_document_description text,
    charitable_objects             text,
    area_of_benefit                text,
    regno       varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    linkno      varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED,
    in_snapshot boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_gov_pk PRIMARY KEY (registered_charity_number, linked_charity_number)
);

-- 4. Other names (working names, previous names): 175,326 rows.
CREATE TABLE charity_other_names (
    date_of_extract           date,
    organisation_number       integer,
    registered_charity_number integer NOT NULL,
    linked_charity_number     integer NOT NULL,
    charity_name_id           integer NOT NULL,
    charity_name_type         text,
    charity_name              text,
    regno       varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    linkno      varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED,
    in_snapshot boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_onm_pk PRIMARY KEY (charity_name_id)
);

-- 5. Other regulators: 11,938 rows (main charities only; no linked number).
CREATE TABLE charity_other_regulators (
    date_of_extract           date,
    organisation_number       integer,
    registered_charity_number integer NOT NULL,
    regulator_order           integer NOT NULL,
    regulator_name            text,
    regulator_web_url         text,
    regno         varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    regulator_key varchar GENERATED ALWAYS AS (ccew_slug(regulator_name)) STORED,
    in_snapshot   boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_reg_pk PRIMARY KEY (registered_charity_number, regulator_order)
);

-- 6. Policies: 1,445,402 rows, 20 policy names. 8 (charity, policy) pairs
--    occur twice in the source (RDF set semantics merges them).
CREATE TABLE charity_policy (
    date_of_extract           date,
    organisation_number       integer,
    registered_charity_number integer NOT NULL,
    linked_charity_number     integer NOT NULL,
    policy_name               text,
    regno       varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    linkno      varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED,
    policy_key  varchar GENERATED ALWAYS AS (ccew_slug(policy_name)) STORED,
    in_snapshot boolean NOT NULL DEFAULT false
);

-- 7. Published regulatory reports: 176 rows (one source line is split by a
--    line break inside report_location; the loader rejoins it).
CREATE TABLE charity_published_report (
    date_of_extract           date,
    organisation_number       integer,
    registered_charity_number integer NOT NULL,
    linked_charity_number     integer NOT NULL,
    report_name               text NOT NULL,
    report_location           text,
    date_published            date NOT NULL,
    regno       varchar GENERATED ALWAYS AS (CAST(registered_charity_number AS varchar)) STORED,
    linkno      varchar GENERATED ALWAYS AS (CAST(linked_charity_number AS varchar)) STORED,
    report_key  varchar GENERATED ALWAYS AS (ccew_slug(report_name)) STORED,
    date_key    varchar GENERATED ALWAYS AS (ccew_iso_date(date_published)) STORED,
    in_snapshot boolean NOT NULL DEFAULT false,
    CONSTRAINT charity_rep_pk PRIMARY KEY (registered_charity_number, linked_charity_number,
                                           report_name, date_published)
);

-- 8. annual_return (derived, filled by the loader): one row per annual return
--    of the 2026-08-07 state that has Part B or Part A. Shared return data
--    (charity, cycle, period, due and received date) come from Part B where it
--    exists, otherwise from Part A. Key (regno, cyc, ar_key) is the IRI key of
--    https://register-of-charities.charitycommission.gov.uk/data/annualreturn/{regno}/{cyc}/{ar_key};
--    for Part B returns ar_key is the Part B order number, so Part A and
--    Part B of one return share the IRI of the Part B return.
CREATE TABLE annual_return (
    regno                     varchar NOT NULL,
    cyc                       varchar NOT NULL,
    ar_key                    varchar NOT NULL,
    registered_charity_number integer NOT NULL,
    ar_cycle_reference        text    NOT NULL,
    fin_period_start_date     date,
    fin_period_end_date       date,
    ar_due_date               date,
    ar_received_date          date,
    has_part_a                boolean NOT NULL,
    has_part_b                boolean NOT NULL,
    CONSTRAINT annual_return_pk PRIMARY KEY (regno, cyc, ar_key)
);
