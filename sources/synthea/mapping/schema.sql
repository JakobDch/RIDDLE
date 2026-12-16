-- Synthea: relational target schema for Ontop
-- Source: synthea_sample_data_csv_latest.zip (18 CSVs, 256 columns).
-- The CSVs are already flat and normalised -> 1:1 mapping.
--
-- Domain: outpatient/inpatient care and billing. The claims tables make this
-- the only healthcare dataset in the benchmark with an administrative and
-- financial side, not just clinical facts.
--
-- Column names keep the Synthea originals (English uppercase).

CREATE TABLE syn_patients (
    id                  VARCHAR(60) NOT NULL PRIMARY KEY,
    birthdate           DATE,
    deathdate           DATE,
    ssn                 VARCHAR(40),
    drivers             VARCHAR(40),
    passport            VARCHAR(40),
    prefix              VARCHAR(20),
    first               VARCHAR(120),
    middle              VARCHAR(120),
    last                VARCHAR(120),
    suffix              VARCHAR(20),
    maiden              VARCHAR(120),
    marital             VARCHAR(20),
    race                VARCHAR(60),
    ethnicity           VARCHAR(60),
    gender              VARCHAR(20),
    birthplace          TEXT,
    address             TEXT,
    city                VARCHAR(120),
    state               VARCHAR(80),
    county              VARCHAR(120),
    fips                VARCHAR(20),
    zip                 VARCHAR(20),
    lat                 DOUBLE PRECISION,
    lon                 DOUBLE PRECISION,
    healthcare_expenses DOUBLE PRECISION,
    healthcare_coverage DOUBLE PRECISION,
    income              DOUBLE PRECISION
);

CREATE TABLE syn_organizations (
    id          VARCHAR(60) NOT NULL PRIMARY KEY,
    name        TEXT,
    address     TEXT,
    city        VARCHAR(120),
    state       VARCHAR(80),
    zip         VARCHAR(20),
    lat         DOUBLE PRECISION,
    lon         DOUBLE PRECISION,
    phone       VARCHAR(60),
    revenue     DOUBLE PRECISION,
    utilization DOUBLE PRECISION
);

CREATE TABLE syn_providers (
    id           VARCHAR(60) NOT NULL PRIMARY KEY,
    organization VARCHAR(60),
    name         TEXT,
    gender       VARCHAR(20),
    speciality   VARCHAR(200),
    address      TEXT,
    city         VARCHAR(120),
    state        VARCHAR(80),
    zip          VARCHAR(20),
    lat          DOUBLE PRECISION,
    lon          DOUBLE PRECISION,
    encounters   INTEGER,
    procedures   INTEGER
);

CREATE TABLE syn_payers (
    id                     VARCHAR(60) NOT NULL PRIMARY KEY,
    name                   TEXT,
    ownership              VARCHAR(60),
    address                TEXT,
    city                   VARCHAR(120),
    state_headquartered    VARCHAR(80),
    zip                    VARCHAR(20),
    phone                  VARCHAR(60),
    amount_covered         DOUBLE PRECISION,
    amount_uncovered       DOUBLE PRECISION,
    revenue                DOUBLE PRECISION,
    covered_encounters     INTEGER,
    uncovered_encounters   INTEGER,
    covered_medications    INTEGER,
    uncovered_medications  INTEGER,
    covered_procedures     INTEGER,
    uncovered_procedures   INTEGER,
    covered_immunizations  INTEGER,
    uncovered_immunizations INTEGER,
    unique_customers       INTEGER,
    qols_avg               DOUBLE PRECISION,
    member_months          INTEGER
);

CREATE TABLE syn_encounters (
    id                  VARCHAR(60) NOT NULL PRIMARY KEY,
    start               TIMESTAMPTZ,
    stop                TIMESTAMPTZ,
    patient             VARCHAR(60),
    organization        VARCHAR(60),
    provider            VARCHAR(60),
    payer               VARCHAR(60),
    encounterclass      VARCHAR(60),
    code                VARCHAR(60),
    description         TEXT,
    base_encounter_cost DOUBLE PRECISION,
    total_claim_cost    DOUBLE PRECISION,
    payer_coverage      DOUBLE PRECISION,
    reasoncode          VARCHAR(60),
    reasondescription   TEXT
);

CREATE INDEX idx_syn_enc_patient ON syn_encounters (patient);
CREATE INDEX idx_syn_enc_org     ON syn_encounters (organization);
CREATE INDEX idx_syn_enc_payer   ON syn_encounters (payer);

CREATE TABLE syn_conditions (
    start       DATE,
    stop        DATE,
    patient     VARCHAR(60),
    encounter   VARCHAR(60),
    system      TEXT,
    code        VARCHAR(60),
    description TEXT
);
CREATE INDEX idx_syn_cond_patient ON syn_conditions (patient);
CREATE INDEX idx_syn_cond_code    ON syn_conditions (code);

CREATE TABLE syn_medications (
    start             TIMESTAMPTZ,
    stop              TIMESTAMPTZ,
    patient           VARCHAR(60),
    payer             VARCHAR(60),
    encounter         VARCHAR(60),
    code              VARCHAR(60),
    description       TEXT,
    base_cost         DOUBLE PRECISION,
    payer_coverage    DOUBLE PRECISION,
    dispenses         INTEGER,
    totalcost         DOUBLE PRECISION,
    reasoncode        VARCHAR(60),
    reasondescription TEXT,
    -- row_seq: position of the row among the rows with
    -- the same (patient, code, start); 1 for all unique rows. Order:
    -- stop, dispenses, totalcost. Carries the IRI suffix /{row_seq} for repetitions.
    row_seq     SMALLINT NOT NULL DEFAULT 1
);
CREATE INDEX idx_syn_med_patient ON syn_medications (patient);

CREATE TABLE syn_procedures (
    start             TIMESTAMPTZ,
    stop              TIMESTAMPTZ,
    patient           VARCHAR(60),
    encounter         VARCHAR(60),
    system            TEXT,
    code              VARCHAR(60),
    description       TEXT,
    base_cost         DOUBLE PRECISION,
    reasoncode        VARCHAR(60),
    reasondescription TEXT
);
CREATE INDEX idx_syn_proc_patient ON syn_procedures (patient);

CREATE TABLE syn_observations (
    date        TIMESTAMPTZ,
    patient     VARCHAR(60),
    encounter   VARCHAR(60),
    category    VARCHAR(80),
    code        VARCHAR(60),
    description TEXT,
    value       TEXT,
    units       VARCHAR(60),
    type        VARCHAR(40),
    -- row_seq: position of the row among the rows with
    -- the same (patient, code, date); 1 for all unique rows. Order:
    -- value, encounter. Carries the IRI suffix /{row_seq} for repetitions.
    row_seq     SMALLINT NOT NULL DEFAULT 1
);
CREATE INDEX idx_syn_obs_patient ON syn_observations (patient);
CREATE INDEX idx_syn_obs_code    ON syn_observations (code);

CREATE TABLE syn_immunizations (
    date        TIMESTAMPTZ,
    patient     VARCHAR(60),
    encounter   VARCHAR(60),
    code        VARCHAR(60),
    description TEXT,
    base_cost   DOUBLE PRECISION
);

CREATE TABLE syn_allergies (
    start        DATE,
    stop         DATE,
    patient      VARCHAR(60),
    encounter    VARCHAR(60),
    code         VARCHAR(60),
    system       TEXT,
    description  TEXT,
    type         VARCHAR(40),
    category     VARCHAR(40),
    reaction1    VARCHAR(60),
    description1 TEXT,
    severity1    VARCHAR(40),
    reaction2    VARCHAR(60),
    description2 TEXT,
    severity2    VARCHAR(40)
);

CREATE TABLE syn_careplans (
    id                VARCHAR(60) NOT NULL PRIMARY KEY,
    start             DATE,
    stop              DATE,
    patient           VARCHAR(60),
    encounter         VARCHAR(60),
    code              VARCHAR(60),
    description       TEXT,
    reasoncode        VARCHAR(60),
    reasondescription TEXT
);

CREATE TABLE syn_devices (
    start       TIMESTAMPTZ,
    stop        TIMESTAMPTZ,
    patient     VARCHAR(60),
    encounter   VARCHAR(60),
    code        VARCHAR(60),
    description TEXT,
    udi         TEXT
);

CREATE TABLE syn_supplies (
    date        DATE,
    patient     VARCHAR(60),
    encounter   VARCHAR(60),
    code        VARCHAR(60),
    description TEXT,
    quantity    DOUBLE PRECISION,
    -- row_seq: position of the row among the rows with
    -- the same (patient, code, date); 1 for all unique rows. Order:
    -- quantity, encounter (the repetitions are identical). Carries the IRI suffix /{row_seq} for repetitions.
    row_seq     SMALLINT NOT NULL DEFAULT 1
);

-- `id` is not unique here: one imaging study has several series/instances,
-- each on its own row. The key is (id, series_uid, instance_uid).
CREATE TABLE syn_imaging_studies (
    id                   VARCHAR(60) NOT NULL,
    date                 TIMESTAMPTZ,
    patient              VARCHAR(60),
    encounter            VARCHAR(60),
    series_uid           VARCHAR(120),
    bodysite_code        VARCHAR(60),
    bodysite_description TEXT,
    modality_code        VARCHAR(60),
    modality_description TEXT,
    instance_uid         VARCHAR(120),
    sop_code             VARCHAR(120),
    sop_description      TEXT,
    procedure_code       VARCHAR(60),
    PRIMARY KEY (id, series_uid, instance_uid)
);

CREATE TABLE syn_payer_transitions (
    patient         VARCHAR(60),
    memberid        VARCHAR(60),
    start_date      TIMESTAMPTZ,
    end_date        TIMESTAMPTZ,
    payer           VARCHAR(60),
    secondary_payer VARCHAR(60),
    plan_ownership  VARCHAR(40),
    owner_name      TEXT
);

-- Billing side
CREATE TABLE syn_claims (
    id                           VARCHAR(60) NOT NULL PRIMARY KEY,
    patientid                    VARCHAR(60),
    providerid                   VARCHAR(60),
    primarypatientinsuranceid    VARCHAR(60),
    secondarypatientinsuranceid  VARCHAR(60),
    departmentid                 VARCHAR(60),
    patientdepartmentid          VARCHAR(60),
    diagnosis1                   VARCHAR(60),
    diagnosis2                   VARCHAR(60),
    diagnosis3                   VARCHAR(60),
    diagnosis4                   VARCHAR(60),
    diagnosis5                   VARCHAR(60),
    diagnosis6                   VARCHAR(60),
    diagnosis7                   VARCHAR(60),
    diagnosis8                   VARCHAR(60),
    referringproviderid          VARCHAR(60),
    appointmentid                VARCHAR(60),
    currentillnessdate           TIMESTAMPTZ,
    servicedate                  TIMESTAMPTZ,
    supervisingproviderid        VARCHAR(60),
    status1                      VARCHAR(40),
    status2                      VARCHAR(40),
    statusp                      VARCHAR(40),
    outstanding1                 DOUBLE PRECISION,
    outstanding2                 DOUBLE PRECISION,
    outstandingp                 DOUBLE PRECISION,
    lastbilleddate1              TIMESTAMPTZ,
    lastbilleddate2              TIMESTAMPTZ,
    lastbilleddatep              TIMESTAMPTZ,
    healthcareclaimtypeid1       VARCHAR(40),
    healthcareclaimtypeid2       VARCHAR(40)
);

CREATE INDEX idx_syn_claims_patient ON syn_claims (patientid);

CREATE TABLE syn_claims_transactions (
    id                    VARCHAR(60) NOT NULL PRIMARY KEY,
    claimid               VARCHAR(60),
    chargeid              VARCHAR(60),
    patientid             VARCHAR(60),
    type                  VARCHAR(40),
    amount                DOUBLE PRECISION,
    method                VARCHAR(40),
    fromdate              TIMESTAMPTZ,
    todate                TIMESTAMPTZ,
    placeofservice        VARCHAR(60),
    procedurecode         VARCHAR(60),
    modifier1             VARCHAR(40),
    modifier2             VARCHAR(40),
    diagnosisref1         VARCHAR(40),
    diagnosisref2         VARCHAR(40),
    diagnosisref3         VARCHAR(40),
    diagnosisref4         VARCHAR(40),
    units                 DOUBLE PRECISION,
    departmentid          VARCHAR(60),
    notes                 TEXT,
    unitamount            DOUBLE PRECISION,
    transferoutid         VARCHAR(60),
    transfertype          VARCHAR(40),
    payments              DOUBLE PRECISION,
    adjustments           DOUBLE PRECISION,
    transfers             DOUBLE PRECISION,
    outstanding           DOUBLE PRECISION,
    appointmentid         VARCHAR(60),
    linenote              TEXT,
    patientinsuranceid    VARCHAR(60),
    feescheduleid         VARCHAR(60),
    providerid            VARCHAR(60),
    supervisingproviderid VARCHAR(60)
);

CREATE INDEX idx_syn_ctx_claim   ON syn_claims_transactions (claimid);
CREATE INDEX idx_syn_ctx_patient ON syn_claims_transactions (patientid);

-- After loading: row_seq for repeated event keys
-- UPDATE syn_observations x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
--   (PARTITION BY patient, code, date ORDER BY value NULLS LAST, encounter NULLS LAST, ctid) AS rn
--   FROM syn_observations) s WHERE x.ctid = s.c;
-- UPDATE syn_medications x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
--   (PARTITION BY patient, code, start ORDER BY stop NULLS LAST, dispenses NULLS LAST,
--    totalcost NULLS LAST, ctid) AS rn FROM syn_medications) s WHERE x.ctid = s.c;
-- UPDATE syn_supplies x SET row_seq = s.rn FROM (SELECT ctid AS c, row_number() OVER
--   (PARTITION BY patient, code, date ORDER BY quantity NULLS LAST, encounter NULLS LAST, ctid) AS rn
--   FROM syn_supplies) s WHERE x.ctid = s.c;
