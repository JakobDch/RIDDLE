-- EIA-860 (US power plant register) — relational target schema for Ontop
--
-- Source: U.S. Energy Information Administration, Form EIA-860 (public domain).
--
-- The modelling counterpart to `mastr`: the same domain (a generating-unit
-- register kept by an agency), but:
--
--   mastr (DE)                        eia860 (US)
--   flat: one unit per row            three levels Utility -> Plant -> Generator
--   one operator per unit             ownership shares with percentage (Owner)
--   German column names               English column names
--   status as a column                status also as a sheet of its own
--                                     (Operable / Proposed / Retired)
--   no environmental equipment        EnviroEquip (flue gas treatment)
--
-- `eia860_owner` is the fourth form of the ownership fact in the benchmark:
--   npd  = normalised + historised (field_licensee_hst)
--   nsta = wide repeating group (CURRLIC1..20)
--   bsee = normalised with percentage and period
--   eia860 = normalised with percentage, but per generator instead of per field
--
-- The SQL schema keeps the original columns of the source. The Excel headers
-- ("Nameplate Capacity (MW)", "Can Bypass Heat Recovery Steam Generator?") are
-- only normalised (lower case, special characters -> _), not renamed by
-- meaning; the translation is in the ontology via rdfs:label / skos:notation.
--
-- The Excel files have the header in row 2 (row 1 is a title row); the loader
-- parses the structure explicitly.

-- 1. Utility — top level (no counterpart in mastr)
CREATE TABLE eia860_utility (
    utility_id              INTEGER      NOT NULL PRIMARY KEY,
    utility_name            TEXT,
    street_address          TEXT,
    city                    TEXT,
    state                   TEXT,
    zip                     TEXT,
    owner_of_plants         TEXT,          -- Y/N role flags
    operator_of_plants      TEXT,
    asset_manager_of_plants TEXT,
    other_relationships     TEXT,
    entity_type             TEXT
);

-- 2. Plant — middle level
CREATE TABLE eia860_plant (
    plant_code              INTEGER      NOT NULL PRIMARY KEY,
    utility_id              INTEGER,
    utility_name            TEXT,
    plant_name              TEXT,
    street_address          TEXT,
    city                    TEXT,
    state                   TEXT,
    zip                     TEXT,
    county                  TEXT,
    latitude                DOUBLE PRECISION,
    longitude               DOUBLE PRECISION,
    nerc_region             TEXT,
    balancing_authority_code TEXT,
    balancing_authority_name TEXT,
    name_of_water_source    TEXT,
    primary_purpose_naics   TEXT,
    regulatory_status       TEXT,
    sector                  TEXT,
    sector_name             TEXT,
    ferc_cogeneration_status TEXT,
    ferc_small_power_producer_status TEXT,
    ferc_exempt_wholesale_generator_status TEXT,
    ash_impoundment         TEXT,
    ash_impoundment_lined   TEXT,
    ash_impoundment_status  TEXT,
    transmission_owner      TEXT,
    transmission_owner_id   TEXT,
    grid_voltage_kv         DOUBLE PRECISION,
    grid_voltage_2_kv       DOUBLE PRECISION,
    grid_voltage_3_kv       DOUBLE PRECISION,
    energy_storage          TEXT,
    natural_gas_ldc_name    TEXT,
    natural_gas_pipeline_1  TEXT,
    natural_gas_storage     TEXT,
    liquefied_natural_gas_storage TEXT,
    -- remaining plant-sheet columns
    ferc_cogeneration_docket          TEXT,
    ferc_small_power_producer_docket  TEXT,
    ferc_exempt_wholesale_generator_docket TEXT,
    transmission_owner_state          TEXT,
    natural_gas_pipeline_2            TEXT,
    natural_gas_pipeline_3            TEXT,
    pipeline_notes                    TEXT
);

-- 3. Generator — bottom level, the counterpart of the MaStR unit
-- The source spreads generators over three Excel sheets by lifecycle. They are
-- loaded into one table, distinguished by `lifecycle`, so "how many
-- generators are there?" stays ambiguous (operable only? planned too?
-- retired too?).
CREATE TABLE eia860_generator (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    lifecycle               TEXT         NOT NULL,  -- OPERABLE|PROPOSED|RETIRED
    utility_id              INTEGER,
    utility_name            TEXT,
    plant_name              TEXT,
    state                   TEXT,
    county                  TEXT,
    technology              TEXT,
    prime_mover             TEXT,
    unit_code               TEXT,
    ownership               TEXT,          -- S=single, J=joint  -> join to owner
    status                  TEXT,
    -- Three capacity figures for the same unit.
    -- mastr carries only gross/net capacity, no summer/winter.
    nameplate_capacity_mw   DOUBLE PRECISION,
    summer_capacity_mw      DOUBLE PRECISION,
    winter_capacity_mw      DOUBLE PRECISION,
    minimum_load_mw         DOUBLE PRECISION,
    nameplate_power_factor  DOUBLE PRECISION,
    operating_month         INTEGER,
    operating_year          INTEGER,
    planned_retirement_month INTEGER,
    planned_retirement_year  INTEGER,
    synchronized_to_grid    TEXT,
    associated_with_chp     TEXT,
    sector                  TEXT,
    sector_name             TEXT,
    -- Up to six energy sources per generator (repeating group of the source).
    energy_source_1         TEXT,
    energy_source_2         TEXT,
    energy_source_3         TEXT,
    energy_source_4         TEXT,
    energy_source_5         TEXT,
    energy_source_6         TEXT,
    multiple_fuels          TEXT,
    cofire_fuels            TEXT,
    carbon_capture          TEXT,
    solid_fuel_gasification TEXT,
    planned_new_prime_mover TEXT,
    planned_energy_source_1 TEXT,
    planned_new_nameplate_capacity_mw DOUBLE PRECISION,
    -- sheet-specific dates
    retirement_month        INTEGER,       -- RETIRED only: actual retirement
    retirement_year         INTEGER,
    current_month           INTEGER,       -- PROPOSED only: currently planned start of operation
    current_year            INTEGER,
    effective_month         INTEGER,       -- PROPOSED only: status effective since
    effective_year          INTEGER,
    -- remaining generator-sheet columns
    duct_burners                      TEXT,
    can_bypass_hrsg                   TEXT,
    rto_iso_lmp_node                  TEXT,
    rto_iso_location_wholesale        TEXT,
    uprate_derate_completed           TEXT,
    uprate_derate_month               INTEGER,
    uprate_derate_year                INTEGER,
    topping_bottoming                 TEXT,
    startup_source_1                  TEXT,
    startup_source_2                  TEXT,
    startup_source_3                  TEXT,
    startup_source_4                  TEXT,
    turbines_or_buoys                 INTEGER,
    time_cold_shutdown_full_load      TEXT,
    fluidized_bed_tech                TEXT,
    pulverized_coal_tech              TEXT,
    stoker_tech                       TEXT,
    other_combustion_tech             TEXT,
    subcritical_tech                  TEXT,
    supercritical_tech                TEXT,
    ultrasupercritical_tech           TEXT,
    planned_summer_uprate_mw          DOUBLE PRECISION,
    planned_winter_uprate_mw          DOUBLE PRECISION,
    planned_uprate_month              INTEGER,
    planned_uprate_year               INTEGER,
    planned_summer_derate_mw          DOUBLE PRECISION,
    planned_winter_derate_mw          DOUBLE PRECISION,
    planned_derate_month              INTEGER,
    planned_derate_year               INTEGER,
    planned_repower_month             INTEGER,
    planned_repower_year              INTEGER,
    other_planned_modifications       TEXT,
    other_modifications_month         INTEGER,
    other_modifications_year          INTEGER,
    switch_oil_gas                    TEXT,
    previously_canceled               TEXT,
    PRIMARY KEY (plant_code, generator_id, lifecycle)
);

-- 4. Owner — ownership shares with percentage per generator
-- No counterpart in mastr (there is exactly one operator there).
CREATE TABLE eia860_owner (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    ownership_id            TEXT         NOT NULL,
    utility_id              INTEGER,
    utility_name            TEXT,
    plant_name              TEXT,
    state                   TEXT,
    status                  TEXT,
    owner_name              TEXT,
    owner_street_address    TEXT,
    owner_city              TEXT,
    owner_state             TEXT,
    owner_zip               TEXT,
    percent_owned           DOUBLE PRECISION,
    PRIMARY KEY (plant_code, generator_id, ownership_id)
);

-- 5. Technology-specific sheets (wind / solar / storage)
-- Technical details of the generator. mastr has separate tables per
-- technology (wind_raw, solar_raw, ...); here they are additional sheets to
-- the shared generator.
CREATE TABLE eia860_wind (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    lifecycle               TEXT         NOT NULL,  -- sheet: OPERABLE|PROPOSED|RETIRED
    utility_id              INTEGER,
    state                   TEXT,
    county                  TEXT,
    status                  TEXT,
    technology              TEXT,
    nameplate_capacity_mw   DOUBLE PRECISION,
    number_of_turbines      INTEGER,
    predominant_turbine_manufacturer TEXT,
    predominant_turbine_model TEXT,
    turbine_hub_height_ft   DOUBLE PRECISION,
    design_wind_speed_mph   DOUBLE PRECISION,
    -- further columns of the sheet
    wind_quality_class                INTEGER,
    PRIMARY KEY (plant_code, generator_id)
);

CREATE TABLE eia860_solar (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    lifecycle               TEXT         NOT NULL,  -- sheet: OPERABLE|PROPOSED|RETIRED
    utility_id              INTEGER,
    state                   TEXT,
    county                  TEXT,
    status                  TEXT,
    technology              TEXT,
    nameplate_capacity_mw   DOUBLE PRECISION,
    single_axis_tracking    TEXT,
    dual_axis_tracking      TEXT,
    fixed_tilt              TEXT,
    crystalline_silicon     TEXT,
    thin_film_cdte          TEXT,
    -- further columns of the sheet
    lenses_mirrors                    TEXT,
    bifacial                          TEXT,
    east_west_fixed_tilt              TEXT,
    parabolic_trough                  TEXT,
    linear_fresnel                    TEXT,
    power_tower                       TEXT,
    dish_engine                       TEXT,
    other_solar_technology            TEXT,
    azimuth_angle                     DOUBLE PRECISION,
    tilt_angle                        DOUBLE PRECISION,
    dc_net_capacity_mw                DOUBLE PRECISION,
    thin_film_asi                     TEXT,
    thin_film_cigs                    TEXT,
    thin_film_other                   TEXT,
    other_materials                   TEXT,
    net_metering                      TEXT,
    net_metering_dc_capacity_mw       DOUBLE PRECISION,
    virtual_net_metering              TEXT,
    virtual_net_metering_dc_capacity_mw DOUBLE PRECISION,
    PRIMARY KEY (plant_code, generator_id)
);

CREATE TABLE eia860_storage (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    lifecycle               TEXT         NOT NULL,  -- sheet: OPERABLE|PROPOSED|RETIRED
    utility_id              INTEGER,
    state                   TEXT,
    status                  TEXT,
    technology              TEXT,
    nameplate_capacity_mw   DOUBLE PRECISION,
    nameplate_energy_capacity_mwh DOUBLE PRECISION,
    storage_technology_1    TEXT,
    -- further columns of the sheet
    max_charge_rate_mw                DOUBLE PRECISION,
    max_discharge_rate_mw             DOUBLE PRECISION,
    storage_technology_2              TEXT,
    storage_technology_3              TEXT,
    storage_technology_4              TEXT,
    nameplate_reactive_power_rating   DOUBLE PRECISION,
    storage_enclosure_type            TEXT,
    arbitrage                         TEXT,
    frequency_regulation              TEXT,
    load_following                    TEXT,
    ramping_spinning_reserve          TEXT,
    co_located_renewable_firming      TEXT,
    td_deferral                       TEXT,
    system_peak_shaving               TEXT,
    load_management                   TEXT,
    voltage_reactive_power_support    TEXT,
    backup_power                      TEXT,
    excess_wind_solar_generation      TEXT,
    ac_coupled                        TEXT,
    dc_coupled                        TEXT,
    dc_tightly_coupled                TEXT,
    independent                       TEXT,
    direct_support_another_unit       TEXT,
    direct_support_plant_id_1         INTEGER,
    direct_support_gen_id_1           TEXT,
    direct_support_plant_id_2         INTEGER,
    direct_support_gen_id_2           TEXT,
    direct_support_plant_id_3         INTEGER,
    direct_support_gen_id_3           TEXT,
    support_td_asset                  TEXT,
    PRIMARY KEY (plant_code, generator_id)
);

-- 6. Boilers (Schedule 6B/6C) — no counterpart in mastr; linked to generators via eia860_boiler_generator
CREATE TABLE eia860_enviro_equip (
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    utility_id              INTEGER,
    plant_name              TEXT,
    state                   TEXT,
    boiler_status           TEXT,
    type_of_boiler          TEXT,
    new_source_review       TEXT,
    -- remaining columns of 'Emission Standards & Strategies'
    -- and the sheet 'Boiler Info & Design Parameters' (same 4,490 boilers,
    -- identical key set; Boiler Status / Type of Boiler / Steam Plant Type
    -- are equal in both sheets and loaded once)
    new_source_review_permit          TEXT,
    new_source_review_month           INTEGER,
    new_source_review_year            INTEGER,
    regulation_sulfur                 TEXT,
    standard_sulfur_rate              DOUBLE PRECISION,
    standard_sulfur_percent_scrubbed  DOUBLE PRECISION,
    unit_sulfur                       TEXT,
    period_sulfur                     TEXT,
    compliance_year_sulfur            INTEGER,
    regulation_nitrogen               TEXT,
    standard_nitrogen_rate            DOUBLE PRECISION,
    unit_nitrogen                     TEXT,
    period_nitrogen                   TEXT,
    compliance_year_nitrogen          INTEGER,
    regulation_particulate            TEXT,
    standard_particulate_rate         DOUBLE PRECISION,
    unit_particulate                  TEXT,
    period_particulate                TEXT,
    compliance_year_particulate       INTEGER,
    regulation_mercury                TEXT,
    compliance_year_mercury           INTEGER,
    so2_existing_strategy_1           TEXT,
    so2_existing_strategy_2           TEXT,
    so2_existing_strategy_3           TEXT,
    so2_proposed_strategy_1           TEXT,
    so2_proposed_strategy_2           TEXT,
    so2_proposed_strategy_3           TEXT,
    nox_existing_strategy_1           TEXT,
    nox_existing_strategy_2           TEXT,
    nox_existing_strategy_3           TEXT,
    nox_proposed_strategy_1           TEXT,
    nox_proposed_strategy_2           TEXT,
    nox_proposed_strategy_3           TEXT,
    mercury_existing_strategy_1       TEXT,
    mercury_existing_strategy_2       TEXT,
    mercury_existing_strategy_3       TEXT,
    mercury_proposed_strategy_1       TEXT,
    mercury_proposed_strategy_2       TEXT,
    mercury_proposed_strategy_3       TEXT,
    steam_plant_type                  INTEGER,
    hrsg                              TEXT,
    inservice_month                   INTEGER,
    inservice_year                    INTEGER,
    retirement_month                  INTEGER,
    retirement_year                   INTEGER,
    firing_type_1                     TEXT,
    firing_type_2                     TEXT,
    firing_type_3                     TEXT,
    max_steam_flow_klb_per_hr         DOUBLE PRECISION,
    firing_rate_coal                  DOUBLE PRECISION,
    firing_rate_petroleum             DOUBLE PRECISION,
    firing_rate_gas                   DOUBLE PRECISION,
    firing_rate_other                 DOUBLE PRECISION,
    waste_heat_input_mmbtu_per_hr     DOUBLE PRECISION,
    primary_fuel_1                    TEXT,
    primary_fuel_2                    TEXT,
    primary_fuel_3                    TEXT,
    primary_fuel_4                    TEXT,
    turndown_ratio                    DOUBLE PRECISION,
    efficiency_100_load               DOUBLE PRECISION,
    efficiency_50_load                DOUBLE PRECISION,
    air_flow_100_load_cfm             DOUBLE PRECISION,
    wet_dry_bottom                    TEXT,
    fly_ash_reinjection               TEXT,
    PRIMARY KEY (plant_code, boiler_id)
);

-- 7. Code list energy sources (plain text for energy_source_1..6)
CREATE TABLE eia860_energy_source (
    code                    TEXT         NOT NULL PRIMARY KEY,
    description             TEXT         NOT NULL
);

-- 8. Fuel switching (3_5_Multifuel, all three lifecycle sheets)
-- One row per generator that can burn more than one fuel. Plant/utility names,
-- state, county, status, technology, prime mover, sector, capacities, dates,
-- Energy Source 1/2, Multiple Fuels?, Cofire Fuels? and Switch Between Oil and
-- Natural Gas? repeat the generator record (0 differences) and are not loaded.
CREATE TABLE eia860_multifuel (
    plant_code              INTEGER      NOT NULL,
    generator_id            TEXT         NOT NULL,
    lifecycle               TEXT         NOT NULL,  -- sheet: OPERABLE|PROPOSED|RETIRED
    utility_id              INTEGER,
    cofire_energy_source_1            TEXT,
    cofire_energy_source_2            TEXT,
    cofire_energy_source_3            TEXT,
    cofire_energy_source_4            TEXT,
    cofire_energy_source_5            TEXT,
    cofire_energy_source_6            TEXT,
    switch_when_operating             TEXT,
    net_summer_capacity_gas_mw        DOUBLE PRECISION,
    net_winter_capacity_gas_mw        DOUBLE PRECISION,
    net_summer_capacity_oil_mw        DOUBLE PRECISION,
    net_winter_capacity_oil_mw        DOUBLE PRECISION,
    time_to_switch_gas_to_oil         TEXT,
    time_to_switch_oil_to_gas         TEXT,
    factors_limit_switching           TEXT,
    storage_limits                    TEXT,
    air_permit_limits                 TEXT,
    other_limits                      TEXT,
    PRIMARY KEY (plant_code, generator_id)
);

-- 9. Boiler associations (6_1_EnviroAssoc, Schedule 6A)
-- Plant/utility names are copies and not loaded; utility_id is kept for the
-- partition views (it differs from the plant's operator in 6 rows).
CREATE TABLE eia860_boiler_generator (            -- 6_1 sheet "Boiler Generator"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    generator_id            TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, generator_id)
);

CREATE TABLE eia860_boiler_cooling (            -- 6_1 sheet "Boiler Cooling"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    cooling_id              TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, cooling_id)
);

CREATE TABLE eia860_boiler_pm (            -- 6_1 sheet "Boiler Particulate Matter"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    pm_control_id           TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, pm_control_id)
);

CREATE TABLE eia860_boiler_so2 (            -- 6_1 sheet "Boiler SO2"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    so2_control_id          TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, so2_control_id)
);

CREATE TABLE eia860_boiler_nox (            -- 6_1 sheet "Boiler NOx"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    nox_control_id          TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, nox_control_id)
);

CREATE TABLE eia860_boiler_mercury (            -- 6_1 sheet "Boiler Mercury"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    mercury_control_id      TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, mercury_control_id)
);

CREATE TABLE eia860_boiler_stack_flue (            -- 6_1 sheet "Boiler Stack Flue"
    plant_code              INTEGER      NOT NULL,
    boiler_id               TEXT         NOT NULL,
    stack_flue_id           TEXT         NOT NULL,
    utility_id              INTEGER,
    steam_plant_type        INTEGER,
    PRIMARY KEY (plant_code, boiler_id, stack_flue_id)
);

-- One row per piece of emission control equipment. The sheet has no key of its
-- own (25 rows name no control ID), so `seq` numbers the rows of a plant in
-- source order.
CREATE TABLE eia860_emission_control_equipment (
    plant_code              INTEGER      NOT NULL,
    seq                     INTEGER      NOT NULL,
    utility_id              INTEGER,
    equipment_type                    TEXT,
    pm_control_id                     TEXT,
    so2_control_id                    TEXT,
    nox_control_id                    TEXT,
    mercury_control_id                TEXT,
    acid_gas_control                  TEXT,
    status                            TEXT,
    inservice_month                   INTEGER,
    inservice_year                    INTEGER,
    retirement_month                  INTEGER,
    retirement_year                   INTEGER,
    total_cost_thousand_usd           DOUBLE PRECISION,
    steam_plant_type                  INTEGER,
    PRIMARY KEY (plant_code, seq)
);

-- 10. Environmental equipment design (6_2_EnviroEquip)
-- Plant/utility names and state are copies of the plant record (0 differences).
CREATE TABLE eia860_cooling (                 -- sheet "Cooling" (Schedule 6D)
    plant_code              INTEGER      NOT NULL,
    cooling_id              TEXT         NOT NULL,
    utility_id              INTEGER,
    cooling_status                    TEXT,
    inservice_month                   INTEGER,
    inservice_year                    INTEGER,
    cooling_type_1                    TEXT,
    cooling_type_2                    TEXT,
    cooling_type_3                    TEXT,
    cooling_type_4                    TEXT,
    percent_dry_cooling               DOUBLE PRECISION,
    cooling_water_source              TEXT,
    cooling_water_discharge           TEXT,
    water_source_code                 TEXT,
    water_type_code                   TEXT,
    intake_rate_100_gpm               DOUBLE PRECISION,
    chlorine_inservice_month          INTEGER,
    chlorine_inservice_year           INTEGER,
    pond_inservice_month              INTEGER,
    pond_inservice_year               INTEGER,
    pond_surface_area_acres           DOUBLE PRECISION,
    pond_volume_acre_ft               DOUBLE PRECISION,
    tower_inservice_month             INTEGER,
    tower_inservice_year              INTEGER,
    tower_type_1                      TEXT,
    tower_type_2                      TEXT,
    tower_type_3                      TEXT,
    tower_type_4                      TEXT,
    tower_water_rate_gpm              DOUBLE PRECISION,
    power_requirement_mw              DOUBLE PRECISION,
    cost_total_thousand_usd           DOUBLE PRECISION,
    cost_ponds_thousand_usd           DOUBLE PRECISION,
    cost_towers_thousand_usd          DOUBLE PRECISION,
    cost_chlorine_thousand_usd        DOUBLE PRECISION,
    intake_distance_shore_ft          DOUBLE PRECISION,
    outlet_distance_shore_ft          DOUBLE PRECISION,
    intake_distance_surface_ft        DOUBLE PRECISION,
    outlet_distance_surface_ft        DOUBLE PRECISION,
    steam_plant_type                  INTEGER,
    PRIMARY KEY (plant_code, cooling_id)
);

CREATE TABLE eia860_fgp (                     -- sheet "FGP" (Schedule 6E)
    plant_code              INTEGER      NOT NULL,
    pm_control_id           TEXT         NOT NULL,
    utility_id              INTEGER,
    collector_type_1                  TEXT,
    collector_type_2                  TEXT,
    collector_type_3                  TEXT,
    fuel_spec_ash_coal                DOUBLE PRECISION,
    fuel_spec_ash_petroleum           DOUBLE PRECISION,
    fuel_spec_sulfur_coal             DOUBLE PRECISION,
    fuel_spec_sulfur_petroleum        DOUBLE PRECISION,
    collection_efficiency             DOUBLE PRECISION,
    emission_rate_lb_per_hr           DOUBLE PRECISION,
    gas_exit_rate_cfm                 DOUBLE PRECISION,
    gas_exit_temperature_f            DOUBLE PRECISION,
    steam_plant_type                  INTEGER,
    PRIMARY KEY (plant_code, pm_control_id)
);

CREATE TABLE eia860_fgd (                     -- sheet "FGD" (Schedule 6F)
    plant_code              INTEGER      NOT NULL,
    so2_control_id          TEXT         NOT NULL,
    utility_id              INTEGER,
    so2_type_1                        TEXT,
    so2_type_2                        TEXT,
    so2_type_3                        TEXT,
    so2_type_4                        TEXT,
    sorbent_type_1                    TEXT,
    sorbent_type_2                    TEXT,
    sorbent_type_3                    TEXT,
    sorbent_type_4                    TEXT,
    byproduct_recovery                TEXT,
    pond_landfill_acre_ft_per_yr      DOUBLE PRECISION,
    sludge_pond                       TEXT,
    sludge_pond_lined                 TEXT,
    flue_gas_bypass                   TEXT,
    spec_coal_ash                     DOUBLE PRECISION,
    spec_coal_sulfur                  DOUBLE PRECISION,
    fgd_trains_total                  INTEGER,
    fgd_trains_100                    INTEGER,
    removal_efficiency_sulfur         DOUBLE PRECISION,
    sulfur_emission_rate_lb_per_hr    DOUBLE PRECISION,
    flue_gas_exit_rate_cfm            DOUBLE PRECISION,
    flue_gas_exit_temperature_f       DOUBLE PRECISION,
    flue_gas_entering_fgd_pct         DOUBLE PRECISION,
    cost_structure_thousand_usd       DOUBLE PRECISION,
    cost_disposal_thousand_usd        DOUBLE PRECISION,
    cost_other_thousand_usd           DOUBLE PRECISION,
    cost_total_thousand_usd           DOUBLE PRECISION,
    steam_plant_type                  INTEGER,
    PRIMARY KEY (plant_code, so2_control_id)
);

-- Sheet "Stack Flue" (Schedule 6G): 2,399 rows, 2,397 keys. Of two rows with
-- the same (plant, stack) the one with more filled cells is kept (4054/'2':
-- a blank duplicate; 10671/'1-2': the rows differ only in the summer/winter
-- exit temperatures, the first row is kept).
CREATE TABLE eia860_stack_flue (
    plant_code              INTEGER      NOT NULL,
    stack_flue_id           TEXT         NOT NULL,
    utility_id              INTEGER,
    inservice_month                   INTEGER,
    inservice_year                    INTEGER,
    stack_flue_status                 TEXT,
    stack_height_ft                   DOUBLE PRECISION,
    area_at_top_sqft                  DOUBLE PRECISION,
    exit_rate_100_cfm                 DOUBLE PRECISION,
    exit_rate_50_cfm                  DOUBLE PRECISION,
    exit_temperature_100_f            DOUBLE PRECISION,
    exit_temperature_50_f             DOUBLE PRECISION,
    exit_velocity_100_fps             DOUBLE PRECISION,
    exit_velocity_50_fps              DOUBLE PRECISION,
    exit_temperature_summer_f         DOUBLE PRECISION,
    exit_temperature_winter_f         DOUBLE PRECISION,
    exit_temperature_measured_estimated TEXT,
    steam_plant_type                  INTEGER,
    PRIMARY KEY (plant_code, stack_flue_id)
);

CREATE INDEX ix_eia_gen_plant  ON eia860_generator (plant_code);
CREATE INDEX ix_eia_gen_util   ON eia860_generator (utility_id);
CREATE INDEX ix_eia_gen_tech   ON eia860_generator (technology);
CREATE INDEX ix_eia_gen_life   ON eia860_generator (lifecycle);
CREATE INDEX ix_eia_own_plant  ON eia860_owner (plant_code);
CREATE INDEX ix_eia_own_name   ON eia860_owner (owner_name);
CREATE INDEX ix_eia_plant_util ON eia860_plant (utility_id);
CREATE INDEX ix_eia_bg_gen      ON eia860_boiler_generator (plant_code, generator_id);
CREATE INDEX ix_eia_mf_gen      ON eia860_multifuel (plant_code, generator_id);
