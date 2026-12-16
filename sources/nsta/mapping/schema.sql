-- NSTA (UK North Sea Transition Authority): relational target schema for Ontop
-- Source: ArcGIS REST layers of the NSTA Open Data (see data/fetch_nsta.py).
--
-- The SQL schema keeps the original columns of the source (10-character
-- shapefile names such as LICORGGRP, TDMDDEPF); nothing in "TDMDDEPF" tells a
-- system that feet are meant. Translation happens only in the ontology
-- (rdfs:label) and in the R2RML.
--
-- Not normalised: nsta_field.CURRLIC1..20 / EQUITY1..20 stay a repeating group,
-- while npd models the same fact normalised and historised (field_licensee_hst).
-- The R2RML resolves the group via UNION into 20 uniform triples.
--
-- Date fields: ArcGIS delivers epoch milliseconds (BIGINT). The loader
-- converts to DATE; the raw column is kept as *_MS where the conversion
-- would be lossy.

-- Wellbores: two CRS variants of the same wellbore
-- The source lists every wellbore in ED50 and WGS84. Both are loaded,
-- distinguished by the column crs, so "Where is wellbore X?" has two
-- equivalent, numerically different answers.
CREATE TABLE nsta_wellbore (
    crs             VARCHAR(10)  NOT NULL,   -- 'WGS84' | 'ED50'
    objectid        INTEGER      NOT NULL,
    wellregno       VARCHAR(60),             -- registration no. (business key)
    wellorigin      VARCHAR(60),
    originstat      VARCHAR(60),
    parentwell      VARCHAR(60),
    name            VARCHAR(120),            -- operator's wellbore name
    wellalias       VARCHAR(200),
    wellsuffix      VARCHAR(20),
    slotno          VARCHAR(20),
    multilat        VARCHAR(10),
    designated      VARCHAR(10),
    spuddate        DATE,
    datetdreac      DATE,
    completedate    DATE,
    releasedat      DATE,
    origintent      VARCHAR(80),
    currwellin      VARCHAR(80),
    devtype         VARCHAR(80),
    complestat      VARCHAR(80),
    wellopstat      VARCHAR(80),
    wellbrstat      VARCHAR(80),
    targetfld       VARCHAR(120),            -- field name (join to nsta_field)
    primarytar      VARCHAR(40),
    prospect        VARCHAR(120),
    lictype         VARCHAR(40),
    licno           VARCHAR(40),             -- licence at the spud location
    tdlicno         VARCHAR(40),             -- licence at total depth (may be != licno)
    -- Four operator roles; npd has only one (wlbDrillingOperator).
    subareaop       VARCHAR(200),            -- operator at the spud location
    subopprev       VARCHAR(400),
    subopgrp        VARCHAR(200),            -- corporate group -> join axis to npd/bsee
    tdoperator      VARCHAR(200),            -- operator at total depth
    tdopprev        VARCHAR(400),
    tdopgrp         VARCHAR(200),
    reswop          VARCHAR(200),            -- responsible for the wellbore
    reswopprev      VARCHAR(400),
    reswopgrp       VARCHAR(200),
    reswopres       VARCHAR(200),
    resdop          VARCHAR(200),            -- responsible for the data report
    resdopprev      VARCHAR(400),
    resdopgrp       VARCHAR(200),
    resdopreas      VARCHAR(200),
    deviattyp       VARCHAR(80),
    datumtype       VARCHAR(80),
    -- Every depth in feet and metres, temperature in C and F;
    -- npd is metric only.
    datelev_f       DOUBLE PRECISION,
    datelev_m       DOUBLE PRECISION,
    tdmddepf        DOUBLE PRECISION,        -- total depth, measured depth (ft)
    tdmddepm        DOUBLE PRECISION,        -- the same total depth (m)
    tdtvdssf        DOUBLE PRECISION,
    tdtvdssm        DOUBLE PRECISION,
    tddatdep_f      DOUBLE PRECISION,
    tddatdep_m      DOUBLE PRECISION,
    stmddepf        DOUBLE PRECISION,
    stmddepm        DOUBLE PRECISION,
    sttvdssf        DOUBLE PRECISION,
    sttvdssm        DOUBLE PRECISION,
    grndelev_f      DOUBLE PRECISION,
    grndelev_m      DOUBLE PRECISION,
    watdep_f        DOUBLE PRECISION,        -- water depth (ft)
    watdep_m        DOUBLE PRECISION,        -- water depth (m)
    mxtdtempc       DOUBLE PRECISION,        -- max. temperature (Celsius)
    mxtdtempf       DOUBLE PRECISION,        -- the same temperature (Fahrenheit)
    mntdtempc       DOUBLE PRECISION,
    mntdtempf       DOUBLE PRECISION,
    td_age          VARCHAR(120),
    sdtrktype       VARCHAR(80),
    parentrole      VARCHAR(80),
    fluidtypes      VARCHAR(120),
    flowclass       VARCHAR(120),
    otherclass      VARCHAR(120),
    wellconven      VARCHAR(80),
    uncweltyp       VARCHAR(80),
    tempclass       VARCHAR(80),
    pressclass      VARCHAR(80),
    platform        VARCHAR(40),
    facility        VARCHAR(200),
    factype         VARCHAR(80),
    facstatus       VARCHAR(80),
    fixmobile       VARCHAR(40),
    topholexdd      VARCHAR(40),             -- source delivers coordinates as text
    topholeydd      VARCHAR(40),
    botholexdd      VARCHAR(40),
    botholeydd      VARCHAR(40),
    topholedtm      VARCHAR(40),
    botholedtm      VARCHAR(40),
    countrycod      VARCHAR(20),
    open_data       VARCHAR(10),
    PRIMARY KEY (crs, objectid)
);

-- Fields: with the repeating group CURRLIC1..20 / EQUITY1..20
CREATE TABLE nsta_field (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    fieldname       VARCHAR(120) NOT NULL,
    name_short      VARCHAR(120),
    fieldtype       VARCHAR(80),
    status          VARCHAR(120),
    stat_code       VARCHAR(40),
    disc_date       VARCHAR(20),             -- source format 'YYYY/MM', kept as text
    prod_date       VARCHAR(20),
    disc_well       VARCHAR(120),
    depth_m         DOUBLE PRECISION,
    det_status      VARCHAR(120),
    orig_op         VARCHAR(200),
    curr_oper       VARCHAR(200),            -- corporate group of the operator
    orig_lic        VARCHAR(80),
    orig_lic_2      VARCHAR(80),
    orig_lic_3      VARCHAR(80),
    orig_lic_4      VARCHAR(80),
    orig_lic_5      VARCHAR(80),
    -- interests stored wide (repeating group), as in the source
    currlic         VARCHAR(200), equity   DOUBLE PRECISION,
    currlic2        VARCHAR(200), equity2  DOUBLE PRECISION,
    currlic3        VARCHAR(200), equity3  DOUBLE PRECISION,
    currlic4        VARCHAR(200), equity4  DOUBLE PRECISION,
    currlic5        VARCHAR(200), equity5  DOUBLE PRECISION,
    currlic6        VARCHAR(200), equity6  DOUBLE PRECISION,
    currlic7        VARCHAR(200), equity7  DOUBLE PRECISION,
    currlic8        VARCHAR(200), equity8  DOUBLE PRECISION,
    currlic9        VARCHAR(200), equity9  DOUBLE PRECISION,
    currlic10       VARCHAR(200), equity10 DOUBLE PRECISION,
    currlic11       VARCHAR(200), equity11 DOUBLE PRECISION,
    currlic12       VARCHAR(200), equity12 DOUBLE PRECISION,
    currlic13       VARCHAR(200), equity13 DOUBLE PRECISION,
    currlic14       VARCHAR(200), equity14 DOUBLE PRECISION,
    currlic15       VARCHAR(200), equity15 DOUBLE PRECISION,
    currlic16       VARCHAR(200), equity16 DOUBLE PRECISION,
    currlic17       VARCHAR(200), equity17 DOUBLE PRECISION,
    currlic18       VARCHAR(200), equity18 DOUBLE PRECISION,
    currlic19       VARCHAR(200), equity19 DOUBLE PRECISION,
    currlic20       VARCHAR(200), equity20 DOUBLE PRECISION
);

-- Field production (monthly): quantities in several units per quantity
-- Oil is given as mass (t), volume (m3) and as mbd; gas as mass,
-- ksm3 and mmscf, so "How much did field X produce?" is underspecified.
CREATE TABLE nsta_field_production (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    fieldname       VARCHAR(120) NOT NULL,
    fieldarea       VARCHAR(40),
    location        VARCHAR(40),
    orggrpnm        VARCHAR(200),            -- reporting corporate group
    unitname        VARCHAR(120),
    unittypcod      VARCHAR(20),
    unittypdes      VARCHAR(200),
    periodyrmn      VARCHAR(20),             -- 'YYYYMM'
    periodyr        INTEGER,
    periodmnth      INTEGER,
    periodmnnm      VARCHAR(40),
    perioddate      DATE,
    oilprodmas      DOUBLE PRECISION,        -- oil as mass
    oilprodm3       DOUBLE PRECISION,        -- the same oil as volume
    oilprodmbd      DOUBLE PRECISION,        -- the same oil as mbd
    oilprddens      DOUBLE PRECISION,
    agasprodma      DOUBLE PRECISION,
    agasproksm      DOUBLE PRECISION,
    agaspromms      DOUBLE PRECISION,
    agasproden      DOUBLE PRECISION,
    dgasprodma      DOUBLE PRECISION,
    dgasproksm      DOUBLE PRECISION,
    dgaspromms      DOUBLE PRECISION,
    dgasproden      DOUBLE PRECISION,
    gcondmass       DOUBLE PRECISION,
    gcondvol        DOUBLE PRECISION,
    gcondmbd        DOUBLE PRECISION,
    gcondden        DOUBLE PRECISION,
    gasinjcv        DOUBLE PRECISION,
    gasinjvol       DOUBLE PRECISION,
    gaspipcv        DOUBLE PRECISION,
    gaspipvol       DOUBLE PRECISION,
    gaspipvolm      DOUBLE PRECISION,
    gaspipdens      DOUBLE PRECISION,
    gasflarvol      DOUBLE PRECISION,        -- flaring
    gasflarden      DOUBLE PRECISION,
    gasflarnh       DOUBLE PRECISION,
    gasventvol      DOUBLE PRECISION,        -- venting
    gasventden      DOUBLE PRECISION,
    gasventnh       DOUBLE PRECISION,
    injwatvol       DOUBLE PRECISION,
    injwatmbd       DOUBLE PRECISION,
    watprodvol      DOUBLE PRECISION,
    watprodmbd      DOUBLE PRECISION,
    reinjwatvo      DOUBLE PRECISION
);

-- Licences
-- LICORG/FIELDS/SUBOPORG are comma-separated multi-values in one column.
-- They are kept as raw text (as in the source) and also resolved
-- into nsta_licence_party / nsta_licence_field so that the graph is
-- navigable. Both views are intended.
CREATE TABLE nsta_licence (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    datapid         BIGINT,
    licref          VARCHAR(40)  NOT NULL,   -- 'P246' — business key
    licno           INTEGER,
    licprefix       VARCHAR(20),
    lictype         VARCHAR(80),
    licstatus       VARCHAR(80),
    location        VARCHAR(40),
    blockref        VARCHAR(4000),           -- multi-value
    fields          VARCHAR(4000),           -- multi-value
    licorg          VARCHAR(4000),           -- multi-value (licensees)
    licorggrp       VARCHAR(4000),           -- multi-value (corporate groups)
    suboporg        VARCHAR(4000),
    subopgrps       VARCHAR(4000),
    regions         VARCHAR(400),
    licstartdt      DATE,
    licenddt        DATE,
    licexpdt        DATE,
    agreed_km2      DOUBLE PRECISION,
    calc_km2        DOUBLE PRECISION,
    ph_a_start      DATE, ph_a_end  DATE,
    ph_b_start      DATE, ph_b_end  DATE,
    ph_c_start      DATE, ph_c_end  DATE,
    cur_phase       VARCHAR(40),
    tm_1_start      DATE, tm_1_end  DATE,
    tm_2_start      DATE, tm_2_end  DATE,
    tm_3_start      DATE, tm_3_end  DATE,
    cur_term        VARCHAR(40),
    no_extns        INTEGER,
    hastm1          VARCHAR(10),
    rndtype         VARCHAR(80),
    rndno           VARCHAR(40),
    rndstartdt      DATE,
    rndenddt        DATE,
    admorg          VARCHAR(200),
    admhistnme      VARCHAR(400),
    admprvnams      VARCHAR(1000),
    admorgno        VARCHAR(60),             -- Companies House no. -> link to GLEIF
    admorggrp       VARCHAR(200),
    url             VARCHAR(600),
    open_data       VARCHAR(10)
);

-- resolution of the multi-values (produced by the loader, source stays unchanged)
-- No group column. LICORGGRP/SUBOPGRPS are de-duplicated
-- in the source (each group listed once), so a name cannot be paired with its
-- group by list position (it would be wrong in 131 of 698 lists). The group lists are kept
-- as published in nsta_licence_group.
CREATE TABLE nsta_licence_party (
    licref          VARCHAR(40)  NOT NULL,
    seq             INTEGER      NOT NULL,
    role            VARCHAR(20)  NOT NULL,   -- 'LICENSEE' | 'OPERATOR'
    org_name        VARCHAR(400),
    PRIMARY KEY (licref, role, seq)
);

-- Group lists of the licence (LICORGGRP -> LICENSEE, SUBOPGRPS -> OPERATOR),
-- one row per listed group, in source order. Not paired with org_name.
CREATE TABLE nsta_licence_group (
    licref          VARCHAR(40)  NOT NULL,
    seq             INTEGER      NOT NULL,
    role            VARCHAR(20)  NOT NULL,   -- 'LICENSEE' | 'OPERATOR'
    org_group       VARCHAR(400) NOT NULL,
    PRIMARY KEY (licref, role, seq)
);

CREATE TABLE nsta_licence_field (
    licref          VARCHAR(40)  NOT NULL,
    seq             INTEGER      NOT NULL,
    fieldname       VARCHAR(200) NOT NULL,
    PRIMARY KEY (licref, seq)
);

-- Licence blocks: quadrant/block instead of area (UK licensing)
CREATE TABLE nsta_licence_block (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    licblockid      BIGINT,
    quadno          VARCHAR(20),
    blockno         INTEGER,
    blocksuffi      VARCHAR(20),
    blockref        VARCHAR(40),             -- '3/27b'
    blckstrtdt      DATE,
    agreed_km2      DOUBLE PRECISION,
    calc_km2        DOUBLE PRECISION,
    lictype         VARCHAR(40),
    licno           INTEGER,
    licref          VARCHAR(40),
    licstartdt      DATE,
    initenddt       DATE,
    secenddt        DATE,
    licenddt        DATE,
    licstatus       VARCHAR(80),
    rndtype         VARCHAR(80),
    rndno           VARCHAR(40),
    location        VARCHAR(40),
    licsubtype      VARCHAR(80),
    origidatum      VARCHAR(40),
    admorg          VARCHAR(200),
    admorggrp       VARCHAR(200),
    licorg          VARCHAR(2000),
    licorggrp       VARCHAR(2000),
    oporg           VARCHAR(2000),
    oporggrp        VARCHAR(2000),
    region          VARCHAR(80),
    rndstartdt      DATE,
    rndenddt        DATE,
    open_data       VARCHAR(10)
);

-- Relinquishments: a table of their own
-- npd models the same fact as an event history (licence_phase_hst).
CREATE TABLE nsta_relinquishment (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    rel_id          VARCHAR(120),            -- 'P1437_44/13a_20110331'
    reldate         DATE,
    blockref        VARCHAR(40),
    quadno          VARCHAR(20),
    blockno         INTEGER,
    blocksuff       VARCHAR(20),
    licref          VARCHAR(40),
    lictype         VARCHAR(40),
    licno           INTEGER,
    rndtype         VARCHAR(80),
    rndno           VARCHAR(40),
    admorg          VARCHAR(200),
    admorggrp       VARCHAR(200),
    -- multi-values: measured maximum 638 characters (LICORG)
    licorg          VARCHAR(2000),
    licorggrp       VARCHAR(2000),
    subareaorg      VARCHAR(2000),
    sareaorgrp      VARCHAR(2000),
    location        VARCHAR(40),
    origdatum       VARCHAR(40),
    relreport       VARCHAR(600),
    blckstrtdt      DATE,
    rel_check       VARCHAR(40),
    link            VARCHAR(600),
    open_data       VARCHAR(10)
);

-- CO2 storage licences (not present in npd)
CREATE TABLE nsta_carbon_storage_licence (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    licref          VARCHAR(40),
    licname         VARCHAR(120),
    lictype         VARCHAR(80),
    licstatus       VARCHAR(80),
    rndno           VARCHAR(40),
    explo_opr       VARCHAR(200),
    part_org_1      VARCHAR(200),
    part_org_2      VARCHAR(200),
    part_org_3      VARCHAR(200),
    part_org_4      VARCHAR(200),
    licawrdpro      VARCHAR(200),
    licstartdt      DATE,
    licdocurl       VARCHAR(600),
    pubregurl       VARCHAR(600),
    pmit_aprv       VARCHAR(80),
    pmit_st_dt      DATE,
    pmitdocurl      VARCHAR(600),
    store_opr       VARCHAR(200)
);

-- Pipelines: active and removed (decommissioning)
CREATE TABLE nsta_pipeline (
    removed         BOOLEAN      NOT NULL,   -- FALSE = in service, TRUE = removed
    objectid        INTEGER      NOT NULL,
    feature_id      VARCHAR(80),
    nstapipno       VARCHAR(120),
    pipe_name       VARCHAR(400),
    inf_type        VARCHAR(80),
    rep_group       VARCHAR(300),            -- reporting corporate group
    rep_owner       VARCHAR(300),
    rep_opertr      VARCHAR(300),
    rep_holder      VARCHAR(300),
    fluid           VARCHAR(120),
    pipe_sys        VARCHAR(200),
    descriptio      VARCHAR(1000),
    status          VARCHAR(80),
    diametermm      DOUBLE PRECISION,
    length_m        DOUBLE PRECISION,
    int_diam        DOUBLE PRECISION,
    mx_op_pres      DOUBLE PRECISION,
    thickness       DOUBLE PRECISION,
    insul_type      VARCHAR(120),
    bundle          VARCHAR(120),
    crs_code        VARCHAR(40),
    crs_name        VARCHAR(120),
    start_date      DATE,
    end_date        DATE,
    end_reas        VARCHAR(300),            -- reason for decommissioning
    untrenched      VARCHAR(40),
    exposed         VARCHAR(40),
    upd_date        DATE,
    legacy_id       VARCHAR(80),
    PRIMARY KEY (removed, objectid)
);

-- Subsea points (infrastructure)
CREATE TABLE nsta_subsea_point (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    feature_id      VARCHAR(80),
    name            VARCHAR(400),
    inf_type        VARCHAR(80),
    rep_group       VARCHAR(300),
    descriptio      VARCHAR(1000),
    status          VARCHAR(80),
    comments        VARCHAR(1000),
    crs_code        VARCHAR(40),
    crs_name        VARCHAR(120),
    orig_x_lon      DOUBLE PRECISION,
    orig_y_lat      DOUBLE PRECISION,
    point_desc      VARCHAR(400),
    protect_by      VARCHAR(300),
    start_date      DATE,
    end_date        DATE,
    end_reas        VARCHAR(300),
    legacy_id       VARCHAR(80)
);

-- Surface installations (platforms, FPSOs, buoys, terminals, ...)
-- Layers "UKCS offshore infrastructure surface points WGS84" (current) and
-- "..._surface_points_removed_(WGS84)" (removed), snapshot 2026-11-04.
-- removed = record comes from the removed layer. longitude_wgs84 /
-- latitude_wgs84 come from the point geometry (outSR 4326); orig_x_lon /
-- orig_y_lat are the reported coordinates in the source CRS (crs_name).
CREATE TABLE nsta_surface_installation (
    removed         BOOLEAN      NOT NULL,
    objectid        INTEGER      NOT NULL,
    feature_id      VARCHAR(80),
    name            VARCHAR(400),
    inf_type        VARCHAR(80),
    rep_group       VARCHAR(300),
    descriptio      VARCHAR(1000),
    pipe_sys        VARCHAR(400),
    point_desc      VARCHAR(400),
    crs_code        VARCHAR(40),
    crs_name        VARCHAR(120),
    orig_x_lon      DOUBLE PRECISION,
    orig_y_lat      DOUBLE PRECISION,
    longitude_wgs84 DOUBLE PRECISION,
    latitude_wgs84  DOUBLE PRECISION,
    status          VARCHAR(80),
    comments        VARCHAR(1000),
    start_date      DATE,
    end_date        DATE,
    end_reas        VARCHAR(300),
    legacy_id       VARCHAR(80),
    PRIMARY KEY (removed, objectid)
);

-- Unlicensed blocks: negative holdings, basis for anti-join questions
CREATE TABLE nsta_unlicensed_block (
    objectid        INTEGER      NOT NULL PRIMARY KEY,
    quadno          VARCHAR(20),
    blockno         VARCHAR(20),
    blocksuffi      VARCHAR(20),
    blockref        VARCHAR(40),
    calc_km2        DOUBLE PRECISION,
    location        VARCHAR(40)
);

CREATE INDEX ix_nsta_wb_field   ON nsta_wellbore (targetfld);
CREATE INDEX ix_nsta_wb_licno   ON nsta_wellbore (licno);
CREATE INDEX ix_nsta_wb_grp     ON nsta_wellbore (subopgrp);
CREATE INDEX ix_nsta_prod_fld   ON nsta_field_production (fieldname);
CREATE INDEX ix_nsta_prod_yr    ON nsta_field_production (periodyr);
CREATE INDEX ix_nsta_blk_licref ON nsta_licence_block (licref);
CREATE INDEX ix_nsta_rel_licref ON nsta_relinquishment (licref);
CREATE INDEX ix_nsta_lp_licref  ON nsta_licence_party (licref);
CREATE INDEX ix_nsta_lg_licref  ON nsta_licence_group (licref);
