-- EPA TRI (US Toxics Release Inventory): relational target schema for Ontop.
-- Source: U.S. EPA, TRI Basic Data Files (Form R / Form A), years 2021-2023,
-- all of the US. Public domain (17 U.S.C. §105 / EPA Data License).
--
-- The dataset is the modelling counterpart to `eea_industrial` (E-PRTR/IED):
-- the same fact (a facility releases a pollutant into a medium or transfers
-- it off-site) is represented differently in the two jurisdictions:
--
--   eea_industrial (EU)                epa_tri (US)
--   normalised multi-table DB          one flat 122-column annual file
--   INSPIRE hierarchy (4 levels)       Facility -> Form (no hierarchy)
--   pollutant code list (without CAS)  CAS number + SRS ID per chemical
--   kg/year, one unit system           pounds or grams (`unit of measure`)
--   medium as a column value           medium as a column (5.1 fugitive air,
--                                      5.2 stack air, ... = wide format)
--   transfer with recipient address    transfer as M-code amount column
--
-- The SQL schema keeps the original columns of the source. The numbered TRI
-- headers ("51. 5.1 - FUGITIVE AIR") are normalised only technically (lower
-- case, section number as prefix s5_1_...), not renamed by meaning; labels
-- come from the ontology. The wide format is unpivoted in the R2RML
-- (CROSS JOIN LATERAL (VALUES ...)), not here.

-- tri_form: the original file, one row per form (facility x chemical x
-- year), all 122 columns of the Basic Data File. The key DOC_CTRL_NUM
-- (document control number of the submission) is unique per year for each
-- (facility, chemical). The original header is given as a comment.
CREATE TABLE tri_form (
    year                        INTEGER NOT NULL,   -- "1. YEAR"
    trifd                       TEXT    NOT NULL,   -- "2. TRIFD" (TRI Facility ID)
    frs_id                      BIGINT,             -- "3. FRS ID" (Facility Registry Service)
    facility_name               TEXT,               -- "4. FACILITY NAME"
    street_address              TEXT,               -- "5. STREET ADDRESS"
    city                        TEXT,               -- "6. CITY"
    county                      TEXT,               -- "7. COUNTY"
    st                          TEXT,               -- "8. ST"
    zip                         TEXT,               -- "9. ZIP"
    bia                         TEXT,               -- "10. BIA" (Bureau of Indian Affairs code)
    tribe                       TEXT,               -- "11. TRIBE"
    latitude                    DOUBLE PRECISION,   -- "12. LATITUDE"
    longitude                   DOUBLE PRECISION,   -- "13. LONGITUDE"
    horizontal_datum            TEXT,               -- "14. HORIZONTAL DATUM"
    parent_co_name              TEXT,               -- "15. PARENT CO NAME"
    parent_co_db_num            TEXT,               -- "16. PARENT CO DB NUM" (D&B DUNS)
    standard_parent_co_name     TEXT,               -- "17. STANDARD PARENT CO NAME"
    foreign_parent_co_name      TEXT,               -- "18. FOREIGN PARENT CO NAME"
    foreign_parent_co_db_num    TEXT,               -- "19. FOREIGN PARENT CO DB NUM"
    standard_foreign_parent_co_name TEXT,           -- "20. STANDARD FOREIGN PARENT CO NAME"
    federal_facility            TEXT,               -- "21. FEDERAL FACILITY" (YES/NO)
    industry_sector_code        TEXT,               -- "22. INDUSTRY SECTOR CODE"
    industry_sector             TEXT,               -- "23. INDUSTRY SECTOR"
    primary_sic                 TEXT,               -- "24. PRIMARY SIC"
    sic_2                       TEXT,               -- "25. SIC 2"
    sic_3                       TEXT,               -- "26. SIC 3"
    sic_4                       TEXT,               -- "27. SIC 4"
    sic_5                       TEXT,               -- "28. SIC 5"
    sic_6                       TEXT,               -- "29. SIC 6"
    primary_naics               TEXT,               -- "30. PRIMARY NAICS"
    naics_2                     TEXT,               -- "31. NAICS 2"
    naics_3                     TEXT,               -- "32. NAICS 3"
    naics_4                     TEXT,               -- "33. NAICS 4"
    naics_5                     TEXT,               -- "34. NAICS 5"
    naics_6                     TEXT,               -- "35. NAICS 6"
    doc_ctrl_num                TEXT    NOT NULL,   -- "36. DOC_CTRL_NUM"
    chemical                    TEXT,               -- "37. CHEMICAL"
    elemental_metal_included    TEXT,               -- "38. ELEMENTAL METAL INCLUDED"
    tri_chemical_compound_id    TEXT    NOT NULL,   -- "39. TRI CHEMICAL/COMPOUND ID"
    cas_num                     TEXT,               -- "40. CAS#" (categories carry N codes)
    srs_id                      TEXT,               -- "41. SRS ID" (EPA Substance Registry)
    clean_air_act_chemical      TEXT,               -- "42. CLEAN AIR ACT CHEMICAL" (YES/NO)
    classification              TEXT,               -- "43. CLASSIFICATION" (TRI/PBT/DIOXIN)
    metal                       TEXT,               -- "44. METAL" (YES/NO)
    metal_category              TEXT,               -- "45. METAL CATEGORY"
    carcinogen                  TEXT,               -- "46. CARCINOGEN" (YES/NO)
    pbt                         TEXT,               -- "47. PBT" (YES/NO)
    pfas                        TEXT,               -- "48. PFAS" (YES/NO)
    form_type                   TEXT,               -- "49. FORM TYPE" (R or A)
    unit_of_measure             TEXT,               -- "50. UNIT OF MEASURE" (Pounds|Grams)
    -- Section 5: on-site releases (wide format per medium).
    -- 5.4 is the sum of 5.4.1+5.4.2, 5.5.1 of 5.5.1A+5.5.1B, 5.5.3 of
    -- 5.5.3A+5.5.3B. The R2RML unpivots only the leaves; the sums stay form
    -- properties.
    s5_1_fugitive_air           DOUBLE PRECISION,   -- "51. 5.1 - FUGITIVE AIR"
    s5_2_stack_air              DOUBLE PRECISION,   -- "52. 5.2 - STACK AIR"
    s5_3_water                  DOUBLE PRECISION,   -- "53. 5.3 - WATER"
    s5_4_underground            DOUBLE PRECISION,   -- "54. 5.4 - UNDERGROUND"
    s5_4_1_underground_cl_i     DOUBLE PRECISION,   -- "55. 5.4.1 - UNDERGROUND CL I"
    s5_4_2_underground_c_ii_v   DOUBLE PRECISION,   -- "56. 5.4.2 - UNDERGROUND C II-V"
    s5_5_1_landfills            DOUBLE PRECISION,   -- "57. 5.5.1 - LANDFILLS"
    s5_5_1a_rcra_c_landfill     DOUBLE PRECISION,   -- "58. 5.5.1A - RCRA C LANDFILL"
    s5_5_1b_other_landfills     DOUBLE PRECISION,   -- "59. 5.5.1B - OTHER LANDFILLS"
    s5_5_2_land_treatment       DOUBLE PRECISION,   -- "60. 5.5.2 - LAND TREATMENT"
    s5_5_3_surface_impndmnt     DOUBLE PRECISION,   -- "61. 5.5.3 - SURFACE IMPNDMNT"
    s5_5_3a_rcra_surface_im     DOUBLE PRECISION,   -- "62. 5.5.3A - RCRA SURFACE IM"
    s5_5_3b_other_surface_i     DOUBLE PRECISION,   -- "63. 5.5.3B - OTHER SURFACE I"
    s5_5_4_other_disposal       DOUBLE PRECISION,   -- "64. 5.5.4 - OTHER DISPOSAL"
    on_site_release_total       DOUBLE PRECISION,   -- "65. ON-SITE RELEASE TOTAL"
    -- Section 6: off-site transfers (POTW + M codes, wide format)
    s6_1_potw_trns_rlse         DOUBLE PRECISION,   -- "66. 6.1 - POTW - TRNS RLSE"
    s6_1_potw_trns_trt          DOUBLE PRECISION,   -- "67. 6.1 - POTW - TRNS TRT"
    potw_total_transfers        DOUBLE PRECISION,   -- "68. POTW - TOTAL TRANSFERS"
    s6_2_m10                    DOUBLE PRECISION,   -- "69. 6.2 - M10" (storage only)
    s6_2_m41                    DOUBLE PRECISION,   -- "70. 6.2 - M41" (solidification)
    s6_2_m62                    DOUBLE PRECISION,   -- "71. 6.2 - M62" (wastewater treatment)
    s6_2_m40_metal              DOUBLE PRECISION,   -- "72. 6.2 - M40 METAL"
    s6_2_m61_metal              DOUBLE PRECISION,   -- "73. 6.2 - M61 METAL"
    s6_2_m71                    DOUBLE PRECISION,   -- "74. 6.2 - M71" (underground injection)
    s6_2_m81                    DOUBLE PRECISION,   -- "75. 6.2 - M81"
    s6_2_m82                    DOUBLE PRECISION,   -- "76. 6.2 - M82"
    s6_2_m72                    DOUBLE PRECISION,   -- "77. 6.2 - M72" (landfill)
    s6_2_m63                    DOUBLE PRECISION,   -- "78. 6.2 - M63" (surface impoundment)
    s6_2_m66                    DOUBLE PRECISION,   -- "79. 6.2 - M66"
    s6_2_m67                    DOUBLE PRECISION,   -- "80. 6.2 - M67"
    s6_2_m64                    DOUBLE PRECISION,   -- "81. 6.2 - M64" (other landfills)
    s6_2_m65                    DOUBLE PRECISION,   -- "82. 6.2 - M65"
    s6_2_m73                    DOUBLE PRECISION,   -- "83. 6.2 - M73" (land treatment)
    s6_2_m79                    DOUBLE PRECISION,   -- "84. 6.2 - M79"
    s6_2_m90                    DOUBLE PRECISION,   -- "85. 6.2 - M90" (other off-site mgmt)
    s6_2_m94                    DOUBLE PRECISION,   -- "86. 6.2 - M94" (transfer to waste broker)
    s6_2_m99                    DOUBLE PRECISION,   -- "87. 6.2 - M99" (unknown)
    off_site_release_total      DOUBLE PRECISION,   -- "88. OFF-SITE RELEASE TOTAL"
    s6_2_m20                    DOUBLE PRECISION,   -- "89. 6.2 - M20" (solvents/organics recovery)
    s6_2_m24                    DOUBLE PRECISION,   -- "90. 6.2 - M24" (metals recovery)
    s6_2_m26                    DOUBLE PRECISION,   -- "91. 6.2 - M26" (other reuse)
    s6_2_m28                    DOUBLE PRECISION,   -- "92. 6.2 - M28" (acid regeneration)
    s6_2_m93                    DOUBLE PRECISION,   -- "93. 6.2 - M93" (recycling waste broker)
    off_site_recycled_total     DOUBLE PRECISION,   -- "94. OFF-SITE RECYCLED TOTAL"
    s6_2_m56                    DOUBLE PRECISION,   -- "95. 6.2 - M56" (energy recovery)
    s6_2_m92                    DOUBLE PRECISION,   -- "96. 6.2 - M92" (energy recovery broker)
    off_site_energy_recovery_t  DOUBLE PRECISION,   -- "97. OFF-SITE ENERGY RECOVERY T"
    s6_2_m40_non_metal          DOUBLE PRECISION,   -- "98. 6.2 - M40 NON-METAL"
    s6_2_m50                    DOUBLE PRECISION,   -- "99. 6.2 - M50" (incineration/thermal)
    s6_2_m54                    DOUBLE PRECISION,   -- "100. 6.2 - M54" (incineration/insignificant fuel)
    s6_2_m61_non_metal          DOUBLE PRECISION,   -- "101. 6.2 - M61 NON-METAL"
    s6_2_m69                    DOUBLE PRECISION,   -- "102. 6.2 - M69" (other waste treatment)
    s6_2_m95                    DOUBLE PRECISION,   -- "103. 6.2 - M95" (treatment waste broker)
    off_site_treated_total      DOUBLE PRECISION,   -- "104. OFF-SITE TREATED TOTAL"
    s6_2_unclassified           DOUBLE PRECISION,   -- "105. 6.2 - UNCLASSIFIED"
    s6_2_total_transfer         DOUBLE PRECISION,   -- "106. 6.2 - TOTAL TRANSFER"
    total_releases              DOUBLE PRECISION,   -- "107. TOTAL RELEASES"
    -- Section 8: source reduction and waste management
    s8_1_releases               DOUBLE PRECISION,   -- "108. 8.1 - RELEASES"
    s8_1a_on_site_contained     DOUBLE PRECISION,   -- "109. 8.1A - ON-SITE CONTAINED"
    s8_1b_on_site_other         DOUBLE PRECISION,   -- "110. 8.1B - ON-SITE OTHER"
    s8_1c_off_site_contain      DOUBLE PRECISION,   -- "111. 8.1C - OFF-SITE CONTAIN"
    s8_1d_off_site_other_r      DOUBLE PRECISION,   -- "112. 8.1D - OFF-SITE OTHER R"
    s8_2_energy_recover_on      DOUBLE PRECISION,   -- "113. 8.2 - ENERGY RECOVER ON"
    s8_3_energy_recover_of      DOUBLE PRECISION,   -- "114. 8.3 - ENERGY RECOVER OF"
    s8_4_recycling_on_site      DOUBLE PRECISION,   -- "115. 8.4 - RECYCLING ON SITE"
    s8_5_recycling_off_sit      DOUBLE PRECISION,   -- "116. 8.5 - RECYCLING OFF SIT"
    s8_6_treatment_on_site      DOUBLE PRECISION,   -- "117. 8.6 - TREATMENT ON SITE"
    s8_7_treatment_off_site     DOUBLE PRECISION,   -- "118. 8.7 - TREATMENT OFF SITE"
    production_wste_8_1_8_7     DOUBLE PRECISION,   -- "119. PRODUCTION WSTE (8.1-8.7)"
    s8_8_one_time_release       DOUBLE PRECISION,   -- "120. 8.8 - ONE-TIME RELEASE"
    prod_ratio_or_activity      TEXT,               -- "121. PROD_RATIO_OR_ ACTIVITY"
    s8_9_production_ratio       DOUBLE PRECISION,   -- "122. 8.9 - PRODUCTION RATIO"
    -- varchar copy of `year` for the IRI templates (see the end of this file)
    year_key                    VARCHAR GENERATED ALWAYS AS (CAST(year AS varchar)) STORED,
    PRIMARY KEY (year, doc_ctrl_num, tri_chemical_compound_id)
);

-- tri_facility: derived master data, one row per TRIFD, attributes from the
-- facility's most recent reporting year. The source has no separate facility
-- file; the master data are repeated in every form row (in eea_industrial
-- the facility is an INSPIRE entity with its own ID hierarchy).
CREATE TABLE tri_facility (
    trifd                       TEXT    NOT NULL PRIMARY KEY,
    last_reported_year          INTEGER,            -- year the attributes come from
    frs_id                      BIGINT,             -- "3. FRS ID"
    facility_name               TEXT,
    street_address              TEXT,
    city                        TEXT,
    county                      TEXT,
    st                          TEXT,
    zip                         TEXT,
    bia                         TEXT,
    tribe                       TEXT,
    latitude                    DOUBLE PRECISION,
    longitude                   DOUBLE PRECISION,
    parent_co_name              TEXT,
    parent_co_db_num            TEXT,               -- D&B DUNS of the parent company
    standard_parent_co_name     TEXT,
    foreign_parent_co_name      TEXT,
    foreign_parent_co_db_num    TEXT,
    standard_foreign_parent_co_name TEXT,
    federal_facility            TEXT,
    industry_sector_code        TEXT,
    industry_sector             TEXT,
    primary_sic                 TEXT,
    primary_naics               TEXT,
    -- same snapshot rule: most recent reporting year
    horizontal_datum            TEXT,               -- empty 2021-2023
    sic_2 TEXT, sic_3 TEXT, sic_4 TEXT, sic_5 TEXT, sic_6 TEXT,   -- empty 2021-2023
    naics_2 TEXT, naics_3 TEXT, naics_4 TEXT, naics_5 TEXT, naics_6 TEXT
);

-- tri_chemical: derived chemical register, one row per TRI CHEMICAL/COMPOUND
-- ID. E-PRTR identifies pollutants via a 91-entry code list without CAS; TRI
-- is CAS-centred (plus SRS ID). `cas_normalized` is the join key to
-- uslci.lci_flow.cas:
--   - TRI delivers CAS with hyphens ("7439-92-1"); categories carry
--     N codes ("N420") -> normalized NULL.
--   - uslci carries CAS mixed (with hyphens, without, "n.a.", leading
--     zeros), so both sides are normalised to digits without leading zeros.
CREATE TABLE tri_chemical (
    tri_chemical_compound_id    TEXT    NOT NULL PRIMARY KEY,  -- "39. TRI CHEMICAL/COMPOUND ID"
    chemical                    TEXT,               -- "37. CHEMICAL"
    cas_num                     TEXT,               -- "40. CAS#" (original format)
    cas_normalized              TEXT,               -- derived: digits without '-' and leading 0
    srs_id                      TEXT,               -- "41. SRS ID"
    clean_air_act_chemical      TEXT,
    classification              TEXT,
    metal                       TEXT,
    metal_category              TEXT,
    carcinogen                  TEXT,
    pbt                         TEXT,
    pfas                        TEXT
);

-- CAMD-EIA crosswalk: EPA bridge for power plant IDs (ORIS/CAMD) <-> EIA
-- (github.com/USEPA/camd-eia-crosswalk, MIT (c) 2020 U.S. EPA). Connects TRI (via FRS ID, table camd_frs_ids) with `eia860`
-- (plant_code = EIA_PLANT_ID). Original column names of the CSV kept.
CREATE TABLE camd_eia_crosswalk (
    sequence_number             INTEGER NOT NULL PRIMARY KEY,  -- "SEQUENCE_NUMBER"
    camd_state                  TEXT,
    camd_facility_name          TEXT,
    camd_plant_id               INTEGER,            -- ORIS code
    camd_unit_id                TEXT,
    camd_generator_id           TEXT,
    camd_nameplate_capacity     DOUBLE PRECISION,
    camd_fuel_type              TEXT,
    camd_latitude               DOUBLE PRECISION,
    camd_longitude              DOUBLE PRECISION,
    camd_status                 TEXT,
    camd_status_date            TEXT,
    camd_retire_year            INTEGER,
    mod_camd_unit_id            TEXT,
    mod_camd_generator_id       TEXT,
    eia_state                   TEXT,
    eia_plant_name              TEXT,
    eia_plant_id                INTEGER,            -- = eia860.eia860_plant.plant_code
    eia_generator_id            TEXT,
    eia_nameplate_capacity      DOUBLE PRECISION,
    eia_boiler_id               TEXT,
    eia_unit_type               TEXT,
    eia_fuel_type               TEXT,
    eia_latitude                DOUBLE PRECISION,
    eia_longitude               DOUBLE PRECISION,
    eia_retire_year             INTEGER,
    plant_id_change_flag        TEXT,
    mod_eia_plant_id            TEXT,
    mod_eia_boiler_id           TEXT,
    mod_eia_generator_id_boiler TEXT,
    mod_eia_generator_id_gen    TEXT,
    match_type_gen              TEXT,
    match_type_boiler           TEXT,
    -- varchar copies of the integer ids for the IRI templates (see the end of this file)
    sequence_key                VARCHAR GENERATED ALWAYS AS (CAST(sequence_number AS varchar)) STORED,
    camd_plant_key              VARCHAR GENERATED ALWAYS AS (CAST(camd_plant_id   AS varchar)) STORED,
    eia_plant_key               VARCHAR GENERATED ALWAYS AS (CAST(eia_plant_id    AS varchar)) STORED
);

-- FRS IDs per CAMD plant (data/FRS_ids.csv of the same repo), the link
-- TRI.frs_id -> ORIS -> EIA.
CREATE TABLE camd_frs_ids (
    camd_plant_id               INTEGER NOT NULL PRIMARY KEY,  -- "CAMD_PLANT_ID"
    frs_id                      BIGINT              -- "FRS_ID"
);

CREATE INDEX ix_tri_form_trifd    ON tri_form (trifd);
CREATE INDEX ix_tri_form_chem     ON tri_form (tri_chemical_compound_id);
CREATE INDEX ix_tri_form_year     ON tri_form (year);
CREATE INDEX ix_tri_form_frs      ON tri_form (frs_id);
-- Aggregate queries usually filter on unit and/or year; Ontop resolves the 57
-- LATERAL branches at runtime, so pre-filters on tri_form matter (see README).
CREATE INDEX ix_tri_form_unit     ON tri_form (unit_of_measure);
CREATE INDEX ix_tri_form_yr_unit  ON tri_form (year, unit_of_measure);
CREATE INDEX ix_tri_fac_frs       ON tri_facility (frs_id);
CREATE INDEX ix_tri_fac_st        ON tri_facility (st);
CREATE INDEX ix_tri_chem_cas      ON tri_chemical (cas_normalized);
CREATE INDEX ix_xwalk_eia         ON camd_eia_crosswalk (eia_plant_id);
CREATE INDEX ix_xwalk_camd        ON camd_eia_crosswalk (camd_plant_id);
CREATE INDEX ix_camd_frs          ON camd_frs_ids (frs_id);

-- Varchar key columns for the IRI templates.
-- Ontop answers an open-predicate query (?s ?p ?o) with one SQL UNION over all
-- TriplesMaps. Where an integer column used in an IRI template (year,
-- camd_plant_id, eia_plant_id, sequence_number) meets a text column or an
-- untyped NULL already resolved to text in that UNION, PostgreSQL aborts with
-- "UNION types text and integer cannot be matched" (and the pooled connection
-- stays in an aborted transaction for the next query). A ::text cast inside
-- the R2RML is optimised away by Ontop; persistent varchar columns are needed
-- (cf. uk_charity, MODELING.md section 8). Here they are stored generated
-- columns of the base tables (year_key, sequence_key, camd_plant_key,
-- eia_plant_key), not view columns: a view hides the primary key from Ontop
-- and the column statistics from PostgreSQL, which makes form-level queries
-- considerably slower. The R2RML uses the *_key columns in every IRI
-- template and the integer columns for the integer literals. integer ->
-- varchar gives the same digits (no leading zeros), so the IRIs equal those
-- built from the integer columns.
-- The unique indexes let Ontop recognise the varchar keys as keys.
CREATE UNIQUE INDEX ux_tri_form_key   ON tri_form (year_key, doc_ctrl_num, tri_chemical_compound_id);
CREATE UNIQUE INDEX ux_xwalk_seq_key  ON camd_eia_crosswalk (sequence_key);
