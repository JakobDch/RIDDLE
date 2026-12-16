-- EEA Industrial Reporting Database (E-PRTR + IED/LCP) — relational target schema
--
-- Source: European Environment Agency, "Industrial Reporting under the
-- Industrial Emissions Directive 2010/75/EU and European Pollutant Release and
-- Transfer Register Regulation (EC) No 166/2006", Version 16.0 (Feb. 2026).
-- Licence CC BY 4.0 (see ATTRIBUTION.md).
--
-- The European counterpart to the US registers (eia860, TRI): the same fact
-- "facility emits pollutant" in a different legal framework:
--
--   eia860 (US)                        eea_industrial (EU)
--   three levels Utility/Plant/Gen     four levels Site/Facility/
--                                        Installation/InstallationPart
--   Plant Code (integer ID)            INSPIRE ID (URI-like string)
--   no code lists                      Eionet SKOS code lists (Pollutant,
--                                        Medium, WasteTreatment, Activity)
--   capacity in MW                     release quantities in kg/year
--   no compliance data                 permits, BAT, inspections
--   one reporting year per file        time series 2007-2024 in one table
--
-- The SQL schema keeps the original column names of the source (CSV headers
-- or Access field names), normalised to lower case with special characters
-- -> _. The English terminology is in the ontology (rdfs:label /
-- skos:notation).
--
-- Two sources:
--    - "User friendly .csv files.zip" (16 CSVs): the thematic time series.
--      They carry only countryName, no countryCode and no NUTS region.
--    - Access DB `Industrial_dataset_v_16_2026_02_16.accdb` (2 GB) with the
--      normalised master tables. Four tables are extracted from it with
--      mdbtools (1_ProductionSite, 2_ProductionFacility, 2c_Function,
--      3g_CompetentAuthorityInspections); they provide countryCode,
--      NUTSRegionSourceCode, NACE code, parent company and the site level,
--      which the country SKOS join and the NUTS join to
--      `mastr`/`eu_vocabularies` need.
--
-- No natural key is unique (v16): F5_2 has 1,316 keys with duplicates, F6_1
-- 163, F4_2 279 (partly CONFIDENTIAL rows, partly several IED chapters per
-- installation). Hence surrogate keys `*_id BIGSERIAL` everywhere; the
-- natural columns are kept in full.

-- 1. Site — top INSPIRE level (from the Access DB, 1_ProductionSite)
CREATE TABLE eea_site (
    site_inspire_id             TEXT NOT NULL PRIMARY KEY,
    file_id_eureg               TEXT,
    productionsite_thematicid   TEXT,
    productionsite_thematicidscheme TEXT,
    pointgeometrylat            DOUBLE PRECISION,
    pointgeometrylon            DOUBLE PRECISION,
    name_of_feature             TEXT,
    country_code                TEXT           -- ISO-2 -> countries-SKOS-IRI
);

-- 2. Facility — the E-PRTR reporting unit (from the Access DB)
-- The only table carrying NUTSRegionSourceCode and countryCode, the two join
-- axes to other datasets (eu_vocabularies, mastr).
CREATE TABLE eea_facility (
    facility_inspire_id         TEXT NOT NULL PRIMARY KEY,
    parent_site_inspire_id      TEXT,
    file_id_eureg               TEXT,
    productionfacility_thematicid TEXT,
    productionfacility_thematicidscheme TEXT,
    parent_company_name         TEXT,
    parent_company_url          TEXT,
    parentcompany_confidentialityreasoncode TEXT,
    name_of_feature             TEXT,          -- facility name
    facilityname_confidentialityreasoncode TEXT,
    facility_type               TEXT,          -- EPRTR | NONEPRTR
    pointgeometrylat            DOUBLE PRECISION,
    pointgeometrylon            DOUBLE PRECISION,
    street_name                 TEXT,
    building_number             TEXT,
    city                        TEXT,
    postal_code                 TEXT,
    country_code                TEXT,          -- ISO-2, only present here
    addressdetails_confidentialityreasoncode TEXT,
    main_activity_code          TEXT,          -- E-PRTR Annex I, e.g. "1(c)"
    main_activity_name          TEXT,
    date_of_start_of_operation  TEXT,
    rbd_source_code             TEXT,          -- river basin district (WFD)
    rbd_source_name             TEXT,
    nuts_region_source_code     TEXT,          -- only in the Access DB
    nuts_region_source_name     TEXT
);

-- NACE economic activity per facility (Access 2c_Function).
-- Separate table because a facility can carry several functions.
CREATE TABLE eea_facility_function (
    function_id                 BIGINT NOT NULL PRIMARY KEY,
    facility_inspire_id         TEXT NOT NULL,
    nace_main_economic_activity_code TEXT,     -- -> skos:notation
    nace_main_economic_activity_name TEXT
);

-- 3. Releases — pollutant per facility, year and medium
-- Air (F1_4) and water (F2_4) are two files with identical structure in the
-- source, distinguished only by the column TargetRelease. They are loaded into
-- one table; the medium is kept as a code value and mapped to the Eionet
-- MediumCodeValue IRI. "How much does facility X emit?" is therefore
-- underspecified (air? water? both?), like eia860's three capacity figures.
CREATE TABLE eea_pollutant_release (
    release_id                  BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    eprtr_sector_code           TEXT,
    eprtr_sector_name           TEXT,
    eprtr_annexi_main_activity  TEXT,
    facility_inspire_id         TEXT,
    facility_name               TEXT,
    city                        TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    address_confidentiality_reason TEXT,
    target_release              TEXT,          -- AIR | WATER -> MediumCodeValue
    pollutant                   TEXT,          -- prefLabel of the Eionet code list
    pollutant_code              TEXT,          -- derived Eionet notation
    releases                    NUMERIC,       -- kg/year
    confidentiality_reason      TEXT,
    -- From Access 2f_PollutantRelease (see load_eea_industrial.py):
    -- Access key (NULL where no unique Access row matches the CSV row) and the
    -- method by which the quantity was determined (M / C / E).
    pollutant_release_id        BIGINT,
    method_code                 TEXT,          -- M | C | E | CONFIDENTIAL
    method_name                 TEXT,
    method_further_details      TEXT
);
-- target_release: AIR and WATER rows come from the CSVs F1_4/F2_4, LAND rows
-- from Access 2f_PollutantRelease.

-- Method classification of a release (Access 2f1, several per release).
CREATE TABLE eea_release_method_classification (
    method_classification_id    BIGINT NOT NULL PRIMARY KEY,
    pollutant_release_id        BIGINT,        -- -> eea_pollutant_release.pollutant_release_id
    method_classification_code  TEXT,          -- CEN-ISO | PER | NRB | ETS | OTH ...
    method_classification_name  TEXT,
    further_details             TEXT
);

-- Off-site transfer of pollutants in waste water (F3_2). Not a release: the
-- substance leaves the facility but is treated elsewhere. In the source a
-- separate file with its own quantity column (`transfers` instead of
-- `Releases`).
CREATE TABLE eea_pollutant_transfer (
    transfer_id                 BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    eprtr_sector_code           TEXT,
    eprtr_sector_name           TEXT,
    eprtr_annexi_main_activity  TEXT,
    facility_inspire_id         TEXT,
    facility_name               TEXT,
    city                        TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    address_confidentiality_reason TEXT,
    pollutant                   TEXT,
    pollutant_code              TEXT,
    transfers                   NUMERIC,       -- kg/year
    confidentiality_reason      TEXT
);

-- Waste transfer (F4_2): a third kind of quantity with a third unit (tonnes).
-- Classification HW/NONHW and treatment Disposal/Recovery are both
-- Eionet code lists.
CREATE TABLE eea_waste_transfer (
    waste_transfer_id           BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    eprtr_sector_code           TEXT,
    eprtr_sector_name           TEXT,
    eprtr_annexi_main_activity  TEXT,
    facility_inspire_id         TEXT,
    facility_name               TEXT,
    city                        TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    address_confidentiality_reason TEXT,
    waste_treatment             TEXT,          -- Disposal | Recovery
    waste_treatment_code        TEXT,          -- D | R (Eionet notation)
    waste_classification        TEXT,          -- HW | NONHW
    waste_transfers             NUMERIC,       -- tonnes, not kg
    confidentiality_reason      TEXT
);

-- 4. IED installation — third INSPIRE level, compliance level (F6_1)
-- Permit, BAT conclusions, inspection dates, baseline report; US registers
-- have no counterpart.
CREATE TABLE eea_installation (
    installation_row_id         BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    parent_facility_inspire_id  TEXT,
    eprtr_annexi_main_activity  TEXT,
    installation_inspire_id     TEXT,
    installation_name           TEXT,
    installation_name_confidentiality_reason TEXT,
    city_of_facility            TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    address_confidentiality_reason TEXT,
    installation_status         TEXT,          -- functional | disused | ...
    ied_annexi_main_activity    TEXT,          -- e.g. "4.1(b)"
    ied_main_activity_name      TEXT,
    baseline_report_indicator   TEXT,
    site_visit_number           INTEGER,       -- inspections in the year
    site_visit_url              TEXT,
    date_of_start_of_operation  TEXT,
    public_emission_monitoring  TEXT,
    public_emission_monitoring_url TEXT,
    permit_granted              TEXT,          -- Yes | No
    date_of_granting            TEXT,
    permit_reconsidered         TEXT,
    permit_updated              TEXT,
    date_of_last_update         TEXT,
    permit_url                  TEXT,
    relevant_chapter            TEXT,          -- multi-value, comma-separated
    bat_conclusion              TEXT,
    bat_ael                     TEXT,
    bat_ael_stricter_condition  TEXT
);

-- Facility details per reporting year (Access 2a): status, employees,
-- operating hours, stack height.
CREATE TABLE eea_facility_detail (
    facility_detail_id          BIGINT NOT NULL PRIMARY KEY,
    facility_inspire_id         TEXT,          -- master spelling (see loader)
    reporting_year              INTEGER,
    status                      TEXT,          -- functional | disused | decommissioned | notRegulated
    remarks                     TEXT,
    number_of_operating_hours   INTEGER,
    number_of_employees         INTEGER,
    stack_height_class          TEXT,
    representative_stack_height_m INTEGER,
    confidentiality_reason_code TEXT
);

-- eSPIRS and EU ETS identifiers of installations (Access 3f1 / 3f2),
-- one row per installation, reporting year and identifier.
CREATE TABLE eea_espirs_identifier (
    espirs_identifier_id        BIGINT NOT NULL PRIMARY KEY,
    installation_inspire_id     TEXT,
    reporting_year              INTEGER,
    espirs_identifier           TEXT
);

CREATE TABLE eea_ets_identifier (
    ets_identifier_id           BIGINT NOT NULL PRIMARY KEY,
    installation_inspire_id     TEXT,
    reporting_year              INTEGER,
    ets_identifier              TEXT
);

-- Competent authority per installation (Access 3g).
CREATE TABLE eea_competent_authority_inspection (
    competent_authority_inspections_id BIGINT NOT NULL PRIMARY KEY,
    installation_inspire_id     TEXT,
    organisation_name           TEXT,
    telephone_no                TEXT,
    street_name                 TEXT,
    building_number             TEXT,
    city                        TEXT,
    postal_code                 TEXT
);

-- 5. InstallationPart — fourth INSPIRE level: LCPs and incineration plants
-- F5_2 is an entity-attribute-value table: `featureType` says what the value
-- means (fuel type, pollutant or plant characteristic), `unit` in what it was
-- measured. Four units (MW/TJ/hours/tonnes) in one value column, split in the
-- mapping via CROSS JOIN LATERAL into three classes (EnergyInput /
-- EmissionToAir / PlantCharacteristic).
CREATE TABLE eea_lcp_feature (
    lcp_feature_id              BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    lcp_inspire_id              TEXT,
    installation_part_name      TEXT,
    installation_part_name_confidentiality_reason TEXT,
    city_of_facility            TEXT,
    address_confidentiality_reason TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    feature_type                TEXT,          -- Coal | NOX | LCPCharacteristics ...
    unit                        TEXT,          -- MW | TJ | hours | tonnes
    feature_value               NUMERIC,
    confidentiality_reason      TEXT
);

-- Waste (co-)incineration plants (F7_1): the second type of
-- InstallationPart, with permitted capacities.
CREATE TABLE eea_waste_incineration_part (
    wi_part_id                  BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    installation_part_inspire_id TEXT,
    installation_part_name      TEXT,
    installation_part_name_confidentiality_reason TEXT,
    city_of_facility            TEXT,
    address_confidentiality_reason TEXT,
    longitude                   DOUBLE PRECISION,
    latitude                    DOUBLE PRECISION,
    total_nominal_capacity_any_waste NUMERIC,
    permitted_capacity_hazardous NUMERIC,
    permitted_capacity_non_hazardous NUMERIC,
    parent_facility_inspire_id  TEXT,
    eprtr_annexi_main_activity  TEXT,
    parent_installation_inspire_id TEXT,
    ied_annexi_main_activity    TEXT
);

-- 6. National aggregates — the same figure at another level
-- The source ships the totals itself (F1_1/F2_1/F3_1/F4_1/F5_1). "How much
-- CO2 did Germany emit in 2023?" can thus be answered as a precomputed
-- aggregate or as a sum over the facilities; the two need not agree
-- (confidentiality thresholds).
CREATE TABLE eea_national_release (
    national_release_id         BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    target_release              TEXT,          -- AIR | WATER (from the file)
    pollutant                   TEXT,
    pollutant_code              TEXT,
    releases                    NUMERIC
);

-- National totals of transfers (F3_1), waste transfers (F4_1, tonnes) and
-- LCP energy input / emissions / capacity (F5_1, EAV with unit), loaded
-- alongside eea_national_release. The sector / Annex I aggregates
-- F1_2, F1_3, F2_2, F2_3 are not loaded (derivable from the facility rows).
CREATE TABLE eea_national_transfer (
    national_transfer_id        BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    pollutant                   TEXT,
    pollutant_code              TEXT,
    transfers                   NUMERIC        -- kg/year
);

CREATE TABLE eea_national_waste_transfer (
    national_waste_transfer_id  BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    waste_treatment             TEXT,          -- Disposal | Recovery
    waste_treatment_code        TEXT,          -- D | R
    waste_classification        TEXT,          -- HW | NONHW
    waste_transfers             NUMERIC        -- tonnes/year
);

CREATE TABLE eea_national_lcp (
    national_lcp_id             BIGSERIAL PRIMARY KEY,
    publication_date            TEXT,
    country_name                TEXT,
    reporting_year              INTEGER,
    feature_type                TEXT,          -- fuel | SO2/NOX/DUST | Installed capacity
    unit                        TEXT,          -- TJ | tonnes | MW
    feature_value               NUMERIC
);

-- 7. CAS crosswalk — the bridge to uslci/traci/TRI
-- Built from Annex II of Regulation (EC) 166/2006 (EUR-Lex CELEX 32006R0166).
-- The Eionet code list contains no CAS numbers. 91 pollutants of Annex II, 58
-- of them with a CAS number; the rest are substance groups ("Zinc and
-- compounds") that have no CAS. This is the key join to `uslci.lci_flow.cas`.
CREATE TABLE eea_pollutant_cas (
    eprtr_pollutant_code        TEXT NOT NULL PRIMARY KEY,
    annex2_no                   INTEGER,
    pollutant_name_annex2       TEXT,
    cas_number                  TEXT,          -- normalised
    cas_number_as_published     TEXT           -- as printed in the Official Journal
);

CREATE INDEX ix_eea_rel_fac    ON eea_pollutant_release (facility_inspire_id);
CREATE INDEX ix_eea_rel_year   ON eea_pollutant_release (reporting_year);
CREATE INDEX ix_eea_rel_pol    ON eea_pollutant_release (pollutant_code);
CREATE INDEX ix_eea_rel_medium ON eea_pollutant_release (target_release);
CREATE INDEX ix_eea_tra_fac    ON eea_pollutant_transfer (facility_inspire_id);
CREATE INDEX ix_eea_wt_fac     ON eea_waste_transfer (facility_inspire_id);
CREATE INDEX ix_eea_wt_year    ON eea_waste_transfer (reporting_year);
CREATE INDEX ix_eea_inst_fac   ON eea_installation (parent_facility_inspire_id);
CREATE INDEX ix_eea_inst_iid   ON eea_installation (installation_inspire_id);
CREATE INDEX ix_eea_inst_year  ON eea_installation (reporting_year);
CREATE INDEX ix_eea_lcp_id     ON eea_lcp_feature (lcp_inspire_id);
CREATE INDEX ix_eea_lcp_ft     ON eea_lcp_feature (feature_type);
CREATE INDEX ix_eea_fac_nuts   ON eea_facility (nuts_region_source_code);
CREATE INDEX ix_eea_fac_cc     ON eea_facility (country_code);
CREATE INDEX ix_eea_fac_site   ON eea_facility (parent_site_inspire_id);
CREATE INDEX ix_eea_func_fac   ON eea_facility_function (facility_inspire_id);
CREATE INDEX ix_eea_cai_inst   ON eea_competent_authority_inspection (installation_inspire_id);
CREATE INDEX ix_eea_wip_fac    ON eea_waste_incineration_part (parent_facility_inspire_id);
CREATE INDEX ix_eea_rel_prid   ON eea_pollutant_release (pollutant_release_id);
CREATE INDEX ix_eea_rmc_prid   ON eea_release_method_classification (pollutant_release_id);
CREATE INDEX ix_eea_fdet_fac   ON eea_facility_detail (facility_inspire_id);
CREATE INDEX ix_eea_espirs_inst ON eea_espirs_identifier (installation_inspire_id);
CREATE INDEX ix_eea_ets_inst   ON eea_ets_identifier (installation_inspire_id);
