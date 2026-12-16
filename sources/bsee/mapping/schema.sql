-- BSEE (US Outer Continental Shelf), relational target schema for Ontop.
-- Source: https://www.data.bsee.gov/Main/RawData.aspx (delimited ASCII, PD).
--
-- Same domain as npd/nsta (offshore hydrocarbons), but a different legal and
-- data model:
--
--   npd/nsta                        bsee
--   -------------------------       ---------------------------------------
--   Licence (concession)            Lease (lease contract with royalty duty)
--   NPDID / OBJECTID (opaque)       API_WELL_NUMBER (hierarchically coded)
--   production per field            production per lease
--   area or quadrant/block          Planning Area + Block (grid)
--   no decommissioning              P50/P70/P90 cost estimates
--   no incidents                    Incident Investigations
--
-- "How much did field X produce?" cannot be answered directly in bsee,
-- because production hangs on the lease.
--
-- There is no identifier join to npd/nsta (different region). Matching runs
-- via group brands (13 % against npd, 32 % against nsta).

-- 1. Companies, with a key (unlike nsta)
CREATE TABLE bsee_company (
    mms_company_num  VARCHAR(20)  NOT NULL PRIMARY KEY,
    bus_asc_name     VARCHAR(300),
    sort_name        VARCHAR(300),
    search_name      VARCHAR(300),
    mms_start_date   DATE,
    mms_term_date    DATE,
    duns_number      VARCHAR(30),   -- DUNS, not LEI (empty in the source)
    termination_code VARCHAR(20),
    term_actn_eff_dt DATE,
    term_remark      VARCHAR(1000),
    division_name    VARCHAR(300),
    line_1_address   VARCHAR(300),
    line_2_address   VARCHAR(300),
    city_name        VARCHAR(120),
    postal_st_code   VARCHAR(20),
    zip_code         VARCHAR(30),
    country_name     VARCHAR(120),
    pac_region_code  VARCHAR(10),
    gom_region_code  VARCHAR(10),
    alaska_rgn_code  VARCHAR(10),
    atl_region_code  VARCHAR(10),
    is_active        BOOLEAN NOT NULL
);

-- One row per name state of a company (renamings end a state with TERMINATION_CODE "C").
CREATE TABLE bsee_company_name (
    mms_company_num  VARCHAR(20)  NOT NULL,
    seq              INTEGER      NOT NULL,
    bus_asc_name     VARCHAR(300),
    start_date       DATE,
    end_date         DATE,
    termination_code VARCHAR(20),
    PRIMARY KEY (mms_company_num, seq)
);

-- 2. Boreholes. The key API_WELL_NUMBER is not an opaque counter: the digits
-- encode state, county or OCS region and a serial number, so "boreholes in
-- region X" can be answered without a join (unlike npd's wlbNpdidWellbore).
CREATE TABLE bsee_borehole (
    api_well_number   VARCHAR(20)  NOT NULL PRIMARY KEY,
    well_name         VARCHAR(200),
    well_name_suffix  VARCHAR(60),
    company_name      VARCHAR(300),   -- plain text, no FK (the source has none here)
    botm_lease_number VARCHAR(20),
    botm_area_code    VARCHAR(20),
    botm_block_number VARCHAR(20),
    surf_lease_number VARCHAR(20),
    well_spud_date    DATE,
    total_depth_date  DATE,
    borehole_stat_dt  DATE,
    well_type_code    VARCHAR(10),    -- D=Development E=Exploration ...
    borehole_stat_cd  VARCHAR(10),    -- PA=Plugged&Abandoned ST=Sidetrack ...
    casing_cut_code   VARCHAR(10),
    undwtr_comp_stub  VARCHAR(10),
    bh_total_md       DOUBLE PRECISION,
    well_bore_tvd     DOUBLE PRECISION,
    well_td_ss        DOUBLE PRECISION,
    rkb_elevation     DOUBLE PRECISION,
    well_bp_st_kickoff_md DOUBLE PRECISION,
    water_depth       DOUBLE PRECISION,
    surf_latitude     DOUBLE PRECISION,
    surf_longitude    DOUBLE PRECISION,
    botm_latitude     DOUBLE PRECISION,
    botm_longitude    DOUBLE PRECISION,
    region_code       VARCHAR(10),
    -- from the API list (APIRawData/mv_api_list_all.txt): same 57,454 keys, all
    -- shared columns identical; these three columns are not in the borehole file
    botm_fld_name_cd  VARCHAR(20),
    surf_area_code    VARCHAR(20),
    surf_block_number VARCHAR(20)
);

-- 3. Lease (lease contract), the counterpart of the licence
CREATE TABLE bsee_lease_area_block (
    lease_number      VARCHAR(20)  NOT NULL,
    area_code         VARCHAR(20)  NOT NULL,
    block_num         VARCHAR(20)  NOT NULL,
    lease_status_cd   VARCHAR(20),
    lease_eff_date    DATE,
    lease_expir_date  DATE,
    blk_max_wtr_dpth  DOUBLE PRECISION,
    PRIMARY KEY (lease_number, area_code, block_num)
);

-- Interests in the lease, normalised. Three modelling variants of the same fact:
--   npd  = normalised + historised
--   nsta = wide repeating group (CURRLIC1..20)
--   bsee = normalised with percentage and period
CREATE TABLE bsee_lease_owner (
    lease_number     VARCHAR(20)  NOT NULL,
    mms_company_num  VARCHAR(20)  NOT NULL,
    bus_asc_name     VARCHAR(300),
    seq              INTEGER      NOT NULL,
    asgn_status_code VARCHAR(20),
    owner_aliquot_cd VARCHAR(40),
    assignment_pct   DOUBLE PRECISION,
    owner_group_code VARCHAR(20),
    assgn_aprv_date  DATE,
    mms_strt_date    DATE,
    assgn_term_date  DATE,
    assgn_eff_date   DATE,
    PRIMARY KEY (lease_number, mms_company_num, seq)
);

-- Transfers (assignor -> assignee). npd has licence_transfer_hst.
CREATE TABLE bsee_assignment (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    lease_number     VARCHAR(20),
    area             VARCHAR(20),
    block            VARCHAR(20),
    date_received    DATE,
    date_returned    DATE,
    approved_date    DATE,
    assignment_type  VARCHAR(60),
    assignor_name    VARCHAR(300),
    assignee_name    VARCHAR(300),
    returned_remark  VARCHAR(1000)
);

-- 4. Production per lease, not per field
-- 15 source rows carry no LEASE_NUMBER (2024-03 .. 2026-05); they are kept,
-- seq (source row number) is the key.
CREATE TABLE bsee_production (
    lease_number      VARCHAR(20),
    prod_year         INTEGER      NOT NULL,
    prod_month        INTEGER      NOT NULL,
    lease_oil_prod    DOUBLE PRECISION,
    lease_gwg_prod    DOUBLE PRECISION,   -- Gas-well gas
    lease_condn_prod  DOUBLE PRECISION,
    lease_owg_prod    DOUBLE PRECISION,   -- Oil-well gas
    lease_wtr_prod    DOUBLE PRECISION,
    lease_prod_comp   VARCHAR(20),
    seq               INTEGER      NOT NULL PRIMARY KEY
);

-- Production per platform, the third aggregation level of the same quantity.
-- npd/nsta only have field or unit, so "How much was produced?" has three
-- reference levels across the federation: field, lease and platform.
CREATE TABLE bsee_prod_by_platform (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    complex_id_num   VARCHAR(20),
    structure_number VARCHAR(20),
    area_code        VARCHAR(20),
    block_number     VARCHAR(20),
    lease_number     VARCHAR(20),
    structure_name   VARCHAR(200),
    install_date     DATE,
    removal_date     DATE,
    pf_operator      VARCHAR(300),
    pf_operator_num  VARCHAR(20),
    production_date  DATE,
    producing_wells  INTEGER,
    bopd             DOUBLE PRECISION,   -- Barrel Oil per Day
    mcfpd            DOUBLE PRECISION,   -- Mcf Gas per Day
    boepd            DOUBLE PRECISION,   -- Barrel Oil Equivalent per Day
    bwpd             DOUBLE PRECISION,
    region_code      VARCHAR(10)
);

-- 5. Platforms, with INSTALL_DATE and REMOVAL_DATE
CREATE TABLE bsee_platform (
    structure_number VARCHAR(20)  NOT NULL,
    complex_id_num   VARCHAR(20)  NOT NULL,
    structure_name   VARCHAR(200),
    struc_type_code  VARCHAR(20),
    area_code        VARCHAR(20),
    block_number     VARCHAR(20),
    field_name_code  VARCHAR(20),
    bus_asc_name     VARCHAR(300),
    lease_number     VARCHAR(20),
    maj_struc_flag   VARCHAR(10),
    install_date     DATE,
    removal_date     DATE,             -- removal (npd does not have this)
    district_code    VARCHAR(20),
    heliport_flag    VARCHAR(10),
    water_depth      DOUBLE PRECISION,
    latitude         DOUBLE PRECISION,
    longitude        DOUBLE PRECISION,
    attended_8_hr_fl VARCHAR(10),
    manned_24_hr_fl  VARCHAR(10),
    ste_clrnce_date  DATE,             -- site clearance after removal
    PRIMARY KEY (structure_number, complex_id_num)
);

-- 6. Decommissioning costs (no counterpart in npd and nsta).
-- P50/P70/P90 are percentiles of a cost distribution, so "the decommissioning
-- costs" is underspecified without a percentile.
-- 14 proposed wells carry no API_WELL_NUMBER; they are kept and numbered after
-- all rows with an API number, so the seq of the keyed rows does not depend on them.
CREATE TABLE bsee_decom_cost_well (
    api_well_number  VARCHAR(20),
    seq              INTEGER      NOT NULL PRIMARY KEY,
    kind             VARCHAR(10)  NOT NULL,   -- 'SPUD' | 'PROP'
    well_name        VARCHAR(200),
    botm_lease_num   VARCHAR(20),
    botm_area_code   VARCHAR(20),
    botm_block_num   VARCHAR(20),
    surf_lease_num   VARCHAR(20),
    borehole_stat_cd VARCHAR(20),
    well_inst_dcom_p50 DOUBLE PRECISION,
    well_inst_dcom_p70 DOUBLE PRECISION,
    well_inst_dcom_p90 DOUBLE PRECISION,
    well_inst_dcom_indtr DOUBLE PRECISION,   -- deterministic estimate
    effective_date   DATE
);

CREATE TABLE bsee_decom_cost_platform (
    auth_type_code   VARCHAR(20),
    auth_number      VARCHAR(40),
    complex_id_num   VARCHAR(20),
    structure_number VARCHAR(20),
    seq              INTEGER      NOT NULL PRIMARY KEY,
    kind             VARCHAR(10)  NOT NULL,
    area_code        VARCHAR(20),
    block_number     VARCHAR(20),
    structure_name   VARCHAR(200),
    plt_removal_dcom_p50 DOUBLE PRECISION,
    plt_removal_dcom_p70 DOUBLE PRECISION,
    plt_removal_dcom_p90 DOUBLE PRECISION,
    plt_removal_dcom_indtr DOUBLE PRECISION,     -- deterministic estimate
    plt_site_clrnc_dcom_p50 DOUBLE PRECISION,
    plt_site_clrnc_dcom_p70 DOUBLE PRECISION,
    plt_site_clrnc_dcom_p90 DOUBLE PRECISION,
    plt_site_clrnc_dcom_indtr DOUBLE PRECISION,  -- deterministic estimate
    effective_date   DATE
);

-- One row per authorization: lease, right-of-way or right-of-use and
-- easement (exactly one of the three numbers is set).
CREATE TABLE bsee_decom_cost_estimate (
    lease_number     VARCHAR(20),
    row_number_      VARCHAR(20),
    rue_number       VARCHAR(20),
    seq              INTEGER      NOT NULL PRIMARY KEY,
    lease_status_cd  VARCHAR(20),
    blk_max_wtr_dpth DOUBLE PRECISION,             -- metres (per BSEE field definition)
    pa_adjustment_fl VARCHAR(1),                   -- 'Y' | 'N'
    well_inst_dcom_count  INTEGER,
    well_prp_dcom_count   INTEGER,
    ptfrm_inst_dcom_count INTEGER,
    ptfrm_prp_dcom_count  INTEGER,
    ptfrm_inst_site_clrnce_count INTEGER,
    ptfrm_prp_site_clrnce_count  INTEGER,
    ppl_inst_dcom_count   INTEGER,
    ppl_prp_dcom_count    INTEGER,
    area_code        VARCHAR(20),
    block_number     VARCHAR(20),
    updated_date     DATE
);

-- 7. Pipeline segments (permits)
CREATE TABLE bsee_pipeline_segment (
    segment_num      VARCHAR(20)  NOT NULL PRIMARY KEY,
    orig_id_name     VARCHAR(200),
    orig_ar_code     VARCHAR(20),
    orig_blk_num     VARCHAR(20),
    orig_lse_num     VARCHAR(20),
    dest_id_name     VARCHAR(200),
    dest_ar_code     VARCHAR(20),
    dest_blk_num     VARCHAR(20),
    dest_lse_num     VARCHAR(20),
    approved_date    DATE,
    status_code      VARCHAR(20),
    ppl_size_code    VARCHAR(20),
    row_number_      VARCHAR(40),
    prod_code        VARCHAR(40),
    facil_operator   VARCHAR(20),
    facil_operator_name VARCHAR(300),
    seg_length       DOUBLE PRECISION,   -- feet (federal portion of the segment)
    max_wtr_dpth     DOUBLE PRECISION,
    maop_prss        DOUBLE PRECISION,
    row_status_code  VARCHAR(20),
    authcode         VARCHAR(10),
    bidir_flag       VARCHAR(1),
    init_hs_dt       DATE,
    aban_aprov_dt    DATE,
    aban_date        DATE,
    out_of_service_date DATE,
    temp_cess_date   DATE,
    flush_and_fill_date DATE
);

-- 8. Incidents (safety oversight, no counterpart in npd/nsta)
CREATE TABLE bsee_incident (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    date_occurred    DATE,
    military_time    VARCHAR(10),
    lease_number     VARCHAR(20),
    area_block       VARCHAR(60),
    accident_type    VARCHAR(400),
    panel_district   VARCHAR(60),
    status           VARCHAR(60)
);

-- 9. Well completions (APIRawData/mv_api_wellcomps_all.txt)
-- One row per completion record of a borehole; no natural key (only all nine
-- source columns together are unique), seq = source row number.
CREATE TABLE bsee_completion (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    api_well_number  VARCHAR(20)  NOT NULL,
    completion_date  DATE,
    prod_interval_cd VARCHAR(10),
    comp_status_cd   VARCHAR(10),
    squeezed_date    DATE,
    lease_number     VARCHAR(20),
    comp_unit_code   VARCHAR(5),
    unit_number      VARCHAR(20),
    region_code      VARCHAR(10)
);

-- 10. Applications for permit to drill (APDRawData)
-- mv_apddata_all: one row per application with received and approval date
-- (received 1998 ..); seq = source row number (API_WELL_NUMBER repeats, is
-- empty or 'CANCELED').
CREATE TABLE bsee_apd (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    api_well_number  VARCHAR(20),
    mms_company_num  VARCHAR(20),
    bus_asc_name     VARCHAR(300),
    botm_area_code   VARCHAR(20),
    botm_block_num   VARCHAR(20),
    botm_lease_num   VARCHAR(20),
    district_code    VARCHAR(20),
    apd_received_dt  DATE,
    surf_area_code   VARCHAR(20),
    surf_block_num   VARCHAR(20),
    surf_lease_num   VARCHAR(20),
    well_name        VARCHAR(200),
    well_name_sfix   VARCHAR(60),
    water_depth      DOUBLE PRECISION,
    rig_id_num       VARCHAR(20),
    rig_name         VARCHAR(200),
    surf_latitude    DOUBLE PRECISION,
    surf_longitude   DOUBLE PRECISION,
    apd_aprv_date    DATE,
    region_code      VARCHAR(10)
);

-- mv_apd_main_all: one row per electronic APD submission (original or
-- revision, 2004 ..), key SN_APD. 78 SN_APD occur twice in the source and
-- differ only in BUS_ASC_NAME (two name states of the same company number);
-- the first row is kept.
CREATE TABLE bsee_apd_submission (
    sn_apd           VARCHAR(20)  NOT NULL PRIMARY KEY,
    api_well_number  VARCHAR(20),
    mms_company_num  VARCHAR(20),
    bus_asc_name     VARCHAR(300),
    kickoff_point_md DOUBLE PRECISION,
    well_name        VARCHAR(200),
    well_nm_bp_sfix  VARCHAR(10),
    well_nm_st_sfix  VARCHAR(10),
    water_depth      DOUBLE PRECISION,
    permit_type      VARCHAR(60),
    prp_rkb_elev     DOUBLE PRECISION,
    mineral_code     VARCHAR(5),
    req_spud_date    DATE,
    subsea_bop_flag  VARCHAR(1),
    well_type_code   VARCHAR(10),
    drive_depth      DOUBLE PRECISION,
    drive_size       DOUBLE PRECISION,
    surf_area_code   VARCHAR(20),
    surf_block_number VARCHAR(20),
    surf_lease_number VARCHAR(20),
    surf_latitude    DOUBLE PRECISION,
    surf_longitude   DOUBLE PRECISION,
    botm_area_code   VARCHAR(20),
    botm_block_number VARCHAR(20),
    botm_lease_number VARCHAR(20),
    rig_anchor_flag  VARCHAR(1),
    rig_name         VARCHAR(200),
    rig_type_code    VARCHAR(60),
    rig_id_num       VARCHAR(20),
    rig_func_code    VARCHAR(5),
    construction_yr  INTEGER,
    shipyard_name    VARCHAR(120),
    refurbished_yr   INTEGER,
    rated_wtr_depth  DOUBLE PRECISION,
    rate_dril_depth  DOUBLE PRECISION,
    apd_sub_status_dt DATE,
    apd_status_dt    DATE,
    region_code      VARCHAR(10)
);

-- 11. Platform INCs and removal disposition (PlatStrucRawData)
-- Incidents of non-compliance issued at platform inspections. 14,629 rows are
-- identical to another row; all are kept (BSEE's own per-platform INC count,
-- mv_platstruc_inccount, counts them), seq = source row number.
CREATE TABLE bsee_platform_inc (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    complex_id_num   VARCHAR(20),
    structure_number VARCHAR(20),
    structure_name   VARCHAR(200),
    inc_number       VARCHAR(20),
    inc_enfrc_code   VARCHAR(5),
    mms_company_num  VARCHAR(20),
    company_name     VARCHAR(300),
    inc_issue_date   DATE,
    insp_date        DATE
);

CREATE TABLE bsee_platform_removal (
    complex_id_num      VARCHAR(20)  NOT NULL,
    structure_number    VARCHAR(20)  NOT NULL,
    removal_disposition VARCHAR(60),
    PRIMARY KEY (complex_id_num, structure_number)
);

-- 12. Pipeline decommissioning costs and cost totals (DecomCostEstRawData)
CREATE TABLE bsee_decom_cost_pipeline (
    kind             VARCHAR(10)  NOT NULL,   -- 'INST' | 'PROP'
    segment_num      VARCHAR(20)  NOT NULL,
    auth_type_code   VARCHAR(20),
    auth_number      VARCHAR(40),
    orig_lse_num     VARCHAR(20),
    orig_ar_code     VARCHAR(20),
    orig_blk_num     VARCHAR(20),
    orig_id_name     VARCHAR(200),
    segment_dcom_p50 DOUBLE PRECISION,
    segment_dcom_p70 DOUBLE PRECISION,
    segment_dcom_p90 DOUBLE PRECISION,
    segment_dcom_indtr DOUBLE PRECISION,
    status_code      VARCHAR(20),
    ppl_size_code    VARCHAR(20),
    prod_code        VARCHAR(40),
    dest_lse_num     VARCHAR(20),
    dest_ar_code     VARCHAR(20),
    dest_blk_num     VARCHAR(20),
    dest_id_name     VARCHAR(200),
    effective_date   DATE,
    PRIMARY KEY (kind, segment_num)
);

-- Cost totals per authorization and item type, as published (TYPE text kept).
CREATE TABLE bsee_decom_cost_total (
    seq              INTEGER      NOT NULL PRIMARY KEY,
    auth_type_code   VARCHAR(20),
    auth_number      VARCHAR(40),
    item_type        VARCHAR(60),
    item_count       INTEGER,
    p50_cost         DOUBLE PRECISION,
    p70_cost         DOUBLE PRECISION,
    p90_cost         DOUBLE PRECISION,
    dtr_cost         DOUBLE PRECISION
);

CREATE INDEX ix_bsee_comp_api  ON bsee_completion (api_well_number);
CREATE INDEX ix_bsee_apd_api   ON bsee_apd (api_well_number);
CREATE INDEX ix_bsee_apds_api  ON bsee_apd_submission (api_well_number);
CREATE INDEX ix_bsee_inc_plat  ON bsee_platform_inc (complex_id_num, structure_number);

CREATE INDEX ix_bsee_bh_lease  ON bsee_borehole (botm_lease_number);
CREATE INDEX ix_bsee_bh_comp   ON bsee_borehole (company_name);
CREATE INDEX ix_bsee_prod_ls   ON bsee_production (lease_number);
CREATE INDEX ix_bsee_prod_yr   ON bsee_production (prod_year);
CREATE INDEX ix_bsee_lo_lease  ON bsee_lease_owner (lease_number);
CREATE INDEX ix_bsee_plat_ls   ON bsee_platform (lease_number);
CREATE INDEX ix_bsee_pbp_ls    ON bsee_prod_by_platform (lease_number);
