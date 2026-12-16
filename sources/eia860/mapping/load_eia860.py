# -*- coding: utf-8 -*-
"""Loads EIA-860 into PostgreSQL.

The Excel files have the header in row 2; row 1 is a title row ("Annual
Electric Generator Report ..."). Reading with `header=0` yields column names
such as "Unnamed: 3", so the loader parses the structure explicitly.

Excel columns are mapped to DB columns via the exact header texts. A column
missing in a release year stays NULL (the forms change between years).

Every data sheet of the release is read:
the remaining columns of the loaded sheets, 3_5_Multifuel, all eight sheets of
6_1_EnviroAssoc and all six sheets of 6_2_EnviroEquip. Columns that only repeat
the utility, plant or generator record are not loaded (listed in MODELING.md).

Usage:
    python load_eia860.py                   # rebuild everything in schema public
    python load_eia860.py --schema stage    # build into another schema (the
                                            # database may carry partition views
                                            # that DROP ... CASCADE would remove)
"""
import argparse, collections, io, os, sys, zipfile
import openpyxl
import psycopg2
from psycopg2.extras import execute_batch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEAR = os.environ.get("EIA860_YEAR", "2023")
ZIP = os.path.join(BASE, "data", f"eia860_{YEAR}.zip")
DSN = dict(host="127.0.0.1", port=55432, dbname="eia860",
           user="riddle", password="riddle")

TABLES = ["eia860_stack_flue", "eia860_fgd", "eia860_fgp", "eia860_cooling",
          "eia860_emission_control_equipment", "eia860_boiler_stack_flue",
          "eia860_boiler_mercury", "eia860_boiler_nox", "eia860_boiler_so2",
          "eia860_boiler_pm", "eia860_boiler_cooling", "eia860_boiler_generator",
          "eia860_multifuel",
          "eia860_energy_source", "eia860_enviro_equip", "eia860_storage", "eia860_solar",
          "eia860_wind", "eia860_owner", "eia860_generator",
          "eia860_plant", "eia860_utility"]

HEADER_ROW = 2          # header row (row 1 is a title row)

# Energy source codes (Energy Source 1..6) with plain text from the code list
# of the EIA-860 instructions; only the codes occurring in the 2023 release.
ENERGY_SOURCES = [
    ("AB", "Agricultural by-products"),
    ("BFG", "Blast furnace gas"),
    ("BIT", "Bituminous coal"),
    ("BLQ", "Black liquor"),
    ("DFO", "Distillate fuel oil"),
    ("GEO", "Geothermal"),
    ("H2", "Hydrogen"),
    ("JF", "Jet fuel"),
    ("KER", "Kerosene"),
    ("LFG", "Landfill gas"),
    ("LIG", "Lignite coal"),
    ("MSW", "Municipal solid waste"),
    ("MWH", "Electricity used for energy storage"),
    ("NG", "Natural gas"),
    ("NUC", "Nuclear"),
    ("OBG", "Other biomass gas"),
    ("OBL", "Other biomass liquids"),
    ("OBS", "Other biomass solids"),
    ("OG", "Other gas"),
    ("OTH", "Other"),
    ("PC", "Petroleum coke"),
    ("PG", "Gaseous propane"),
    ("PUR", "Purchased steam"),
    ("RC", "Refined coal"),
    ("RFO", "Residual fuel oil"),
    ("SGC", "Coal-derived synthesis gas"),
    ("SLW", "Sludge waste"),
    ("SGP", "Synthesis gas from petroleum coke"),
    ("SUB", "Subbituminous coal"),
    ("SUN", "Solar"),
    ("TDF", "Tire-derived fuels"),
    ("WAT", "Water"),
    ("WC", "Waste coal"),
    ("WDL", "Wood waste liquids"),
    ("WDS", "Wood and wood waste solids"),
    ("WH", "Waste heat"),
    ("WND", "Wind"),
    ("WO", "Waste oil"),
]


# Further columns: (db column, source header, cast)
PLANT_ADD = [
    ('ferc_cogeneration_docket', 'FERC Cogeneration Docket Number', None),
    ('ferc_small_power_producer_docket', 'FERC Small Power Producer Docket Number', None),
    ('ferc_exempt_wholesale_generator_docket', 'FERC Exempt Wholesale Generator Docket Number', None),
    ('transmission_owner_state', 'Transmission or Distribution System Owner State', None),
    ('natural_gas_pipeline_2', 'Natural Gas Pipeline Name 2', None),
    ('natural_gas_pipeline_3', 'Natural Gas Pipeline Name 3', None),
    ('pipeline_notes', 'Pipeline Notes', None),
]

GEN_ADD = [
    ('duct_burners', 'Duct Burners', None),
    ('can_bypass_hrsg', 'Can Bypass Heat Recovery Steam Generator?', None),
    ('rto_iso_lmp_node', 'RTO/ISO LMP Node Designation', None),
    ('rto_iso_location_wholesale', 'RTO/ISO Location Designation for Reporting Wholesale Sales Data to FERC', None),
    ('uprate_derate_completed', 'Uprate or Derate Completed During Year', None),
    ('uprate_derate_month', 'Month Uprate or Derate Completed', int),
    ('uprate_derate_year', 'Year Uprate or Derate Completed', int),
    ('topping_bottoming', 'Topping or Bottoming', None),
    ('startup_source_1', 'Startup Source 1', None),
    ('startup_source_2', 'Startup Source 2', None),
    ('startup_source_3', 'Startup Source 3', None),
    ('startup_source_4', 'Startup Source 4', None),
    ('turbines_or_buoys', 'Turbines or Hydrokinetic Buoys', int),
    ('time_cold_shutdown_full_load', 'Time from Cold Shutdown to Full Load', None),
    ('fluidized_bed_tech', 'Fluidized Bed Technology?', None),
    ('pulverized_coal_tech', 'Pulverized Coal Technology?', None),
    ('stoker_tech', 'Stoker Technology?', None),
    ('other_combustion_tech', 'Other Combustion Technology?', None),
    ('subcritical_tech', 'Subcritical Technology?', None),
    ('supercritical_tech', 'Supercritical Technology?', None),
    ('ultrasupercritical_tech', 'Ultrasupercritical Technology?', None),
    ('planned_summer_uprate_mw', 'Planned Net Summer Capacity Uprate (MW)', float),
    ('planned_winter_uprate_mw', 'Planned Net Winter Capacity Uprate (MW)', float),
    ('planned_uprate_month', 'Planned Uprate Month', int),
    ('planned_uprate_year', 'Planned Uprate Year', int),
    ('planned_summer_derate_mw', 'Planned Net Summer Capacity Derate (MW)', float),
    ('planned_winter_derate_mw', 'Planned Net Winter Capacity Derate (MW)', float),
    ('planned_derate_month', 'Planned Derate Month', int),
    ('planned_derate_year', 'Planned Derate Year', int),
    ('planned_repower_month', 'Planned Repower Month', int),
    ('planned_repower_year', 'Planned Repower Year', int),
    ('other_planned_modifications', 'Other Planned Modifications?', None),
    ('other_modifications_month', 'Other Modifications Month', int),
    ('other_modifications_year', 'Other Modifications Year', int),
    ('switch_oil_gas', 'Switch Between Oil and Natural Gas?', None),
    ('previously_canceled', 'Previously Canceled', None),
]

WIND_ADD = [
    ('wind_quality_class', 'Wind Quality Class', int),
]

SOLAR_ADD = [
    ('lenses_mirrors', 'Lenses / Mirrors?', None),
    ('bifacial', 'Bifacial?', None),
    ('east_west_fixed_tilt', 'East West Fixed Tilt?', None),
    ('parabolic_trough', 'Parabolic Trough?', None),
    ('linear_fresnel', 'Linear Fresnel?', None),
    ('power_tower', 'Power Tower?', None),
    ('dish_engine', 'Dish Engine?', None),
    ('other_solar_technology', 'Other Solar Technology?', None),
    ('azimuth_angle', 'Azimuth Angle', float),
    ('tilt_angle', 'Tilt Angle', float),
    ('dc_net_capacity_mw', 'DC Net Capacity (MW)', float),
    ('thin_film_asi', 'Thin-Film (A-Si)?', None),
    ('thin_film_cigs', 'Thin-Film (CIGS)?', None),
    ('thin_film_other', 'Thin-Film (Other)?', None),
    ('other_materials', 'Other Materials?', None),
    ('net_metering', 'Net Metering Agreement?', None),
    ('net_metering_dc_capacity_mw', 'Net Metering DC Capacity (MW)', float),
    ('virtual_net_metering', 'Virtual Net Metering Agreement?', None),
    ('virtual_net_metering_dc_capacity_mw', 'Virtual Net Metering DC Capacity (MW)', float),
]

STOR_ADD = [
    ('max_charge_rate_mw', 'Maximum Charge Rate (MW)', float),
    ('max_discharge_rate_mw', 'Maximum Discharge Rate (MW)', float),
    ('storage_technology_2', 'Storage Technology 2', None),
    ('storage_technology_3', 'Storage Technology 3', None),
    ('storage_technology_4', 'Storage Technology 4', None),
    ('nameplate_reactive_power_rating', 'Nameplate Reactive Power Rating', float),
    ('storage_enclosure_type', 'Storage Enclosure Type', None),
    ('arbitrage', 'Arbitrage', None),
    ('frequency_regulation', 'Frequency Regulation', None),
    ('load_following', 'Load Following', None),
    ('ramping_spinning_reserve', 'Ramping / Spinning Reserve', None),
    ('co_located_renewable_firming', 'Co-Located Renewable Firming', None),
    ('td_deferral', 'Transmission and Distribution Deferral', None),
    ('system_peak_shaving', 'System Peak Shaving', None),
    ('load_management', 'Load Management', None),
    ('voltage_reactive_power_support', 'Voltage or Reactive Power Support', None),
    ('backup_power', 'Backup Power', None),
    ('excess_wind_solar_generation', 'Excess Wind and Solar Generation', None),
    ('ac_coupled', 'AC Coupled', None),
    ('dc_coupled', 'DC Coupled', None),
    ('dc_tightly_coupled', 'DC Tightly Coupled', None),
    ('independent', 'Independent', None),
    ('direct_support_another_unit', 'Direct Support of Another Unit', None),
    ('direct_support_plant_id_1', 'Direct Support Plant ID 1', int),
    ('direct_support_gen_id_1', 'Direct Support Gen ID 1', None),
    ('direct_support_plant_id_2', 'Direct Support Plant ID 2', int),
    ('direct_support_gen_id_2', 'Direct Support Gen ID 2', None),
    ('direct_support_plant_id_3', 'Direct Support Plant ID 3', int),
    ('direct_support_gen_id_3', 'Direct Support Gen ID 3', None),
    ('support_td_asset', 'Support T&D Asset', None),
]

BOILER_ES_ADD = [
    ('new_source_review_permit', 'New Source Review Permit', None),
    ('new_source_review_month', 'New Source Review Month', int),
    ('new_source_review_year', 'New Source Review Year', int),
    ('regulation_sulfur', 'Regulation Sulfur', None),
    ('standard_sulfur_rate', 'Standard Sulfur Rate', float),
    ('standard_sulfur_percent_scrubbed', 'Standard Sulfur Percent Scrubbed', float),
    ('unit_sulfur', 'Unit Sulfur', None),
    ('period_sulfur', 'Period Sulfur', None),
    ('compliance_year_sulfur', 'Compliance Year Sulfur', int),
    ('regulation_nitrogen', 'Regulation Nitrogen', None),
    ('standard_nitrogen_rate', 'Standard Nitrogen Rate', float),
    ('unit_nitrogen', 'Unit Nitrogen', None),
    ('period_nitrogen', 'Period Nitrogen', None),
    ('compliance_year_nitrogen', 'Compliance Year Nitrogen', int),
    ('regulation_particulate', 'Regulation Particulate', None),
    ('standard_particulate_rate', 'Standard Particulate Rate', float),
    ('unit_particulate', 'Unit Particulate', None),
    ('period_particulate', 'Period Particulate', None),
    ('compliance_year_particulate', 'Compliance Year Particulate', int),
    ('regulation_mercury', 'Regulation Mercury', None),
    ('compliance_year_mercury', 'Compliance Year Mercury', int),
    ('so2_existing_strategy_1', 'Sulfur Dioxide Control Existing Strategy 1', None),
    ('so2_existing_strategy_2', 'Sulfur Dioxide Control Existing Strategy 2', None),
    ('so2_existing_strategy_3', 'Sulfur Dioxide Control Existing Strategy 3', None),
    ('so2_proposed_strategy_1', 'Sulfur Dioxide Control Proposed Strategy 1', None),
    ('so2_proposed_strategy_2', 'Sulfur Dioxide Control Proposed Strategy 2', None),
    ('so2_proposed_strategy_3', 'Sulfur Dioxide Control Proposed Strategy 3', None),
    ('nox_existing_strategy_1', 'Nitrogen Oxide Control Existing Strategy 1', None),
    ('nox_existing_strategy_2', 'Nitrogen Oxide Control Existing Strategy 2', None),
    ('nox_existing_strategy_3', 'Nitrogen Oxide Control Existing Strategy 3', None),
    ('nox_proposed_strategy_1', 'Nitrogen Oxide Control Proposed Strategy 1', None),
    ('nox_proposed_strategy_2', 'Nitrogen Oxide Control Proposed Strategy 2', None),
    ('nox_proposed_strategy_3', 'Nitrogen Oxide Control Proposed Strategy 3', None),
    ('mercury_existing_strategy_1', 'Mercury Control Existing Strategy 1', None),
    ('mercury_existing_strategy_2', 'Mercury Control Existing Strategy 2', None),
    ('mercury_existing_strategy_3', 'Mercury Control Existing Strategy 3', None),
    ('mercury_proposed_strategy_1', 'Mercury Control Proposed Strategy 1', None),
    ('mercury_proposed_strategy_2', 'Mercury Control Proposed Strategy 2', None),
    ('mercury_proposed_strategy_3', 'Mercury Control Proposed Strategy 3', None),
    ('steam_plant_type', 'Steam Plant Type', int),
]

BOILER_INFO = [
    ('hrsg', 'HRSG', None),
    ('inservice_month', 'Inservice Month', int),
    ('inservice_year', 'Inservice Year', int),
    ('retirement_month', 'Retirement Month', int),
    ('retirement_year', 'Retirement Year', int),
    ('firing_type_1', 'Firing Type 1', None),
    ('firing_type_2', 'Firing Type 2', None),
    ('firing_type_3', 'Firing Type 3', None),
    ('max_steam_flow_klb_per_hr', 'Max Steam Flow (Thousand Pounds per Hour)', float),
    ('firing_rate_coal', 'Firing Rate Using Coal (0.1 Tons per Hour)', float),
    ('firing_rate_petroleum', 'Firing Rate Using Petroleum (0.1 Barrels per Hour)', float),
    ('firing_rate_gas', 'Firing Rate Using Gas (0.1 MCF per Hour)', float),
    ('firing_rate_other', 'Firing Rate Using Other Fuels', float),
    ('waste_heat_input_mmbtu_per_hr', 'Waste Heat Input (Million BTU per Hour)', float),
    ('primary_fuel_1', 'Primary Fuel 1', None),
    ('primary_fuel_2', 'Primary Fuel 2', None),
    ('primary_fuel_3', 'Primary Fuel 3', None),
    ('primary_fuel_4', 'Primary Fuel 4', None),
    ('turndown_ratio', 'Turndown Ratio', float),
    ('efficiency_100_load', 'Efficiency 100% Load', float),
    ('efficiency_50_load', 'Efficiency 50% Load', float),
    ('air_flow_100_load_cfm', 'Air Flow 100% Load (Cubic Feet per Minute)', float),
    ('wet_dry_bottom', 'Wet Dry Bottom', None),
    ('fly_ash_reinjection', 'Fly Ash Reinjection', None),
]

MULTIFUEL = [
    ('cofire_energy_source_1', 'Cofire Energy Source 1', None),
    ('cofire_energy_source_2', 'Cofire Energy Source 2', None),
    ('cofire_energy_source_3', 'Cofire Energy Source 3', None),
    ('cofire_energy_source_4', 'Cofire Energy Source 4', None),
    ('cofire_energy_source_5', 'Cofire Energy Source 5', None),
    ('cofire_energy_source_6', 'Cofire Energy Source 6', None),
    ('switch_when_operating', 'Switch When Operating?', None),
    ('net_summer_capacity_gas_mw', 'Net Summer Capacity with Natural Gas (MW)', float),
    ('net_winter_capacity_gas_mw', 'Net Winter Capacity with Natural Gas (MW)', float),
    ('net_summer_capacity_oil_mw', 'Net Summer Capacity with Oil (MW)', float),
    ('net_winter_capacity_oil_mw', 'Net Winter Capacity with Oil (MW)', float),
    ('time_to_switch_gas_to_oil', 'Time to Switch From Gas to Oil', None),
    ('time_to_switch_oil_to_gas', 'Time to Switch From Oil to Gas', None),
    ('factors_limit_switching', 'Factors that Limit Switching?', None),
    ('storage_limits', 'Storage Limits?', None),
    ('air_permit_limits', 'Air Permit Limits?', None),
    ('other_limits', 'Other Limits?', None),
]

COOLING = [
    ('cooling_status', 'Cooling Status', None),
    ('inservice_month', 'Inservice Month', int),
    ('inservice_year', 'Inservice Year', int),
    ('cooling_type_1', 'Cooling Type 1', None),
    ('cooling_type_2', 'Cooling Type 2', None),
    ('cooling_type_3', 'Cooling Type 3', None),
    ('cooling_type_4', 'Cooling Type 4', None),
    ('percent_dry_cooling', 'Percent Dry Cooling', float),
    ('cooling_water_source', 'Cooling Water Source', None),
    ('cooling_water_discharge', 'Cooling Water Discharge', None),
    ('water_source_code', 'Water Source Code', None),
    ('water_type_code', 'Water Type Code', None),
    ('intake_rate_100_gpm', 'Intake Rate at 100% (Gallons per Minute)', float),
    ('chlorine_inservice_month', 'Chlorine Inservice Month', int),
    ('chlorine_inservice_year', 'Chlorine Inservice Year', int),
    ('pond_inservice_month', 'Pond Inservice Month', int),
    ('pond_inservice_year', 'Pond Inservice Year', int),
    ('pond_surface_area_acres', 'Pond Surface Area (Acres)', float),
    ('pond_volume_acre_ft', 'Pond Volume (Acre Feet)', float),
    ('tower_inservice_month', 'Tower Inservice Month', int),
    ('tower_inservice_year', 'Tower Inservice Year', int),
    ('tower_type_1', 'Tower Type 1', None),
    ('tower_type_2', 'Tower Type 2', None),
    ('tower_type_3', 'Tower Type 3', None),
    ('tower_type_4', 'Tower Type 4', None),
    ('tower_water_rate_gpm', 'Tower Water Rate (Gallons per Minute)', float),
    ('power_requirement_mw', 'Power Requirement (MW)', float),
    ('cost_total_thousand_usd', 'Cost Total (Thousand Dollars)', float),
    ('cost_ponds_thousand_usd', 'Cost Ponds (Thousand Dollars)', float),
    ('cost_towers_thousand_usd', 'Cost Towers (Thousand Dollars)', float),
    ('cost_chlorine_thousand_usd', 'Cost Chlorine Equipment (Thousand Dollars)', float),
    ('intake_distance_shore_ft', 'Intake Distance Shore (Feet)', float),
    ('outlet_distance_shore_ft', 'Outlet Distance Shore (Feet)', float),
    ('intake_distance_surface_ft', 'Intake Distance Surface (Feet)', float),
    ('outlet_distance_surface_ft', 'Outlet Distance Surface (Feet)', float),
    ('steam_plant_type', 'Steam Plant Type', int),
]

FGP = [
    ('collector_type_1', 'Collector Type 1', None),
    ('collector_type_2', 'Collector Type 2', None),
    ('collector_type_3', 'Collector Type 3', None),
    ('fuel_spec_ash_coal', 'Fuel Specification Ash Coal', float),
    ('fuel_spec_ash_petroleum', 'Fuel Specification Ash Petroleum', float),
    ('fuel_spec_sulfur_coal', 'Fuel Specification Sulfur Coal', float),
    ('fuel_spec_sulfur_petroleum', 'Fuel Specification Sulfur Petroleum', float),
    ('collection_efficiency', 'Collection Efficiency', float),
    ('emission_rate_lb_per_hr', 'Emission Rate (Pounds per Hour)', float),
    ('gas_exit_rate_cfm', 'Gas Exit Rate (Cubic Feet per Minute)', float),
    ('gas_exit_temperature_f', 'Gas Exit Temperature (Fahrenheit)', float),
    ('steam_plant_type', 'Steam Plant Type', int),
]

FGD = [
    ('so2_type_1', 'SO2 Type 1', None),
    ('so2_type_2', 'SO2 Type 2', None),
    ('so2_type_3', 'SO2 Type 3', None),
    ('so2_type_4', 'SO2 Type 4', None),
    ('sorbent_type_1', 'Sorbent Type 1', None),
    ('sorbent_type_2', 'Sorbent Type 2', None),
    ('sorbent_type_3', 'Sorbent Type 3', None),
    ('sorbent_type_4', 'Sorbent Type 4', None),
    ('byproduct_recovery', 'Byproduct Recovery?', None),
    ('pond_landfill_acre_ft_per_yr', 'Pond Landfill Requirements (Acre Foot per Year)', float),
    ('sludge_pond', 'Sludge Pond', None),
    ('sludge_pond_lined', 'Sludge Pond Lined', None),
    ('flue_gas_bypass', 'Flue Gas Bypass FGD?', None),
    ('spec_coal_ash', 'Specifications of Coal Ash', float),
    ('spec_coal_sulfur', 'Specifications of Coal Sulfur', float),
    ('fgd_trains_total', 'FGD Trains Total', int),
    ('fgd_trains_100', 'FGD Trains 100%', int),
    ('removal_efficiency_sulfur', 'Removal Efficiency of Sulfur', float),
    ('sulfur_emission_rate_lb_per_hr', 'Sulfur Emission Rate (Pounds per Hour)', float),
    ('flue_gas_exit_rate_cfm', 'Flue Gas Exit Rate (Cubic Feet per Minute)', float),
    ('flue_gas_exit_temperature_f', 'Flue Gas Exit Temperature (Fahrenheit)', float),
    ('flue_gas_entering_fgd_pct', 'Flue Gas Entering FGD (Percent of Total)', float),
    ('cost_structure_thousand_usd', 'Cost Structure (Thousand Dollars)', float),
    ('cost_disposal_thousand_usd', 'Cost Disposal (Thousand Dollars)', float),
    ('cost_other_thousand_usd', 'Cost Other (Thousand Dollars)', float),
    ('cost_total_thousand_usd', 'Cost Total (Thousand Dollars)', float),
    ('steam_plant_type', 'Steam Plant Type', int),
]

STACK = [
    ('inservice_month', 'Inservice Month', int),
    ('inservice_year', 'Inservice Year', int),
    ('stack_flue_status', 'Stack Flue Status', None),
    ('stack_height_ft', 'Stack Height (Feet)', float),
    ('area_at_top_sqft', 'Area at Top (Square Feet)', float),
    ('exit_rate_100_cfm', 'Exit Rate 100% (Cubic Feet per Minute)', float),
    ('exit_rate_50_cfm', 'Exit Rate 50% (Cubic Feet per Minute)', float),
    ('exit_temperature_100_f', 'Exit Temperature 100% (Fahrenheit)', float),
    ('exit_temperature_50_f', 'Exit Temperature 50% (Fahrenheit)', float),
    ('exit_velocity_100_fps', 'Exit Velocity 100% (Feet per Second)', float),
    ('exit_velocity_50_fps', 'Exit Velocity 50% (Feet per Second)', float),
    ('exit_temperature_summer_f', 'Exit Temperature Summer (Fahrenheit)', float),
    ('exit_temperature_winter_f', 'Exit Temperature Winter (Fahrenheit)', float),
    ('exit_temperature_measured_estimated', 'Exit Temperature Measured or Estimated?', None),
    ('steam_plant_type', 'Steam Plant Type', int),
]

ECE = [
    ('equipment_type', 'Equipment Type', None),
    ('pm_control_id', 'Particulate Matter Control ID', None),
    ('so2_control_id', 'SO2 Control ID', None),
    ('nox_control_id', 'NOx Control ID', None),
    ('mercury_control_id', 'Mercury Control ID', None),
    ('acid_gas_control', 'Acid Gas Control?', None),
    ('status', 'Status', None),
    ('inservice_month', 'Inservice Month', int),
    ('inservice_year', 'Inservice Year', int),
    ('retirement_month', 'Retirement Month', int),
    ('retirement_year', 'Retirement Year', int),
    ('total_cost_thousand_usd', 'Total Cost (Thousand Dollars)', float),
    ('steam_plant_type', 'Steam Plant Type', int),
]


def sheet_rows(z, member, sheet=None):
    """Returns (header, iterator over data rows) of an Excel file."""
    wb = openpyxl.load_workbook(io.BytesIO(z.read(member)), read_only=True,
                                data_only=True)
    ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
    it = ws.iter_rows(min_row=HEADER_ROW, values_only=True)
    # whitespace collapsed: some 6_x headers carry a double blank
    # ("Particulate Matter Control  ID")
    header = [" ".join(str(h).split()) if h is not None else "" for h in next(it)]
    return wb, header, it


def pick(header):
    """Builds a function that reads a row by header text."""
    idx = {h: i for i, h in enumerate(header) if h}

    def get(row, name, cast=None):
        i = idx.get(name)
        if i is None or i >= len(row):
            return None
        v = row[i]
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if cast is None:
            return str(v).strip()
        try:
            if cast is int:
                return int(float(str(v).replace(",", "")))
            if cast is float:
                return float(str(v).replace(",", ""))
        except (TypeError, ValueError):
            CAST_FAIL[(name, str(v).strip())] += 1
            return None
        return v
    return get


CAST_FAIL = collections.Counter()   # (header, value) of non-numeric cells -> NULL


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", default="public",
                    help="target schema (created if missing); default public")
    args = ap.parse_args()
    z = zipfile.ZipFile(ZIP)
    names = {n.split("/")[-1]: n for n in z.namelist()}

    def find(prefix):
        for base, full in names.items():
            if base.startswith(prefix) and base.lower().endswith(".xlsx"):
                return full
        return None

    conn = psycopg2.connect(**DSN)
    conn.autocommit = False
    cur = conn.cursor()
    cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{args.schema}"')
    cur.execute(f'SET search_path TO "{args.schema}"')
    for t in TABLES:
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"),
                     encoding="utf-8").read())
    print("[OK] Schema created")
    n = {}
    execute_batch(cur, "INSERT INTO eia860_energy_source (code, description) "
                       "VALUES (%s, %s)", ENERGY_SOURCES)

    def ins(table, cols, data, page=2000):
        if not data:
            return
        execute_batch(cur, f"INSERT INTO {table} ({','.join(cols)}) VALUES "
                           f"({','.join(['%s']*len(cols))}) ON CONFLICT DO NOTHING",
                      data, page_size=page)
        n[table] = n.get(table, 0) + len(data)
        print(f"[OK] {table:24s} {len(data):>8,}")

    # 1. Utility
    wb, hdr, it = sheet_rows(z, find("1___Utility"))
    g = pick(hdr)
    rows, seen = [], set()
    for r in it:
        uid = g(r, "Utility ID", int)
        if uid is None or uid in seen:
            continue
        seen.add(uid)
        rows.append((uid, g(r, "Utility Name"), g(r, "Street Address"),
                     g(r, "City"), g(r, "State"), g(r, "Zip"),
                     g(r, "Owner of Plants Reported on Form?"),
                     g(r, "Operator of Plants Reported on Form?"),
                     g(r, "Asset Manager of Plants Reported on Form?"),
                     g(r, "Other Relationships with Plants Reported on Form?"),
                     g(r, "Entity Type")))
    wb.close()
    ins("eia860_utility",
        ["utility_id", "utility_name", "street_address", "city", "state", "zip",
         "owner_of_plants", "operator_of_plants", "asset_manager_of_plants",
         "other_relationships", "entity_type"], rows)

    # 2. Plant
    wb, hdr, it = sheet_rows(z, find("2___Plant"))
    g = pick(hdr)
    rows, seen = [], set()
    for r in it:
        pc = g(r, "Plant Code", int)
        if pc is None or pc in seen:
            continue
        seen.add(pc)
        rows.append((pc, g(r, "Utility ID", int), g(r, "Utility Name"),
                     g(r, "Plant Name"), g(r, "Street Address"), g(r, "City"),
                     g(r, "State"), g(r, "Zip"), g(r, "County"),
                     g(r, "Latitude", float), g(r, "Longitude", float),
                     g(r, "NERC Region"), g(r, "Balancing Authority Code"),
                     g(r, "Balancing Authority Name"), g(r, "Name of Water Source"),
                     g(r, "Primary Purpose (NAICS Code)"), g(r, "Regulatory Status"),
                     g(r, "Sector"), g(r, "Sector Name"),
                     g(r, "FERC Cogeneration Status"),
                     g(r, "FERC Small Power Producer Status"),
                     g(r, "FERC Exempt Wholesale Generator Status"),
                     g(r, "Ash Impoundment?"), g(r, "Ash Impoundment Lined?"),
                     g(r, "Ash Impoundment Status"),
                     g(r, "Transmission or Distribution System Owner"),
                     g(r, "Transmission or Distribution System Owner ID"),
                     g(r, "Grid Voltage (kV)", float),
                     g(r, "Grid Voltage 2 (kV)", float),
                     g(r, "Grid Voltage 3 (kV)", float),
                     g(r, "Energy Storage"), g(r, "Natural Gas LDC Name"),
                     g(r, "Natural Gas Pipeline Name 1"),
                     g(r, "Natural Gas Storage"),
                     g(r, "Liquefied Natural Gas Storage"))
                    + tuple(g(r, h, c) for _, h, c in PLANT_ADD))
    wb.close()
    ins("eia860_plant",
        ["plant_code", "utility_id", "utility_name", "plant_name",
         "street_address", "city", "state", "zip", "county", "latitude",
         "longitude", "nerc_region", "balancing_authority_code",
         "balancing_authority_name", "name_of_water_source",
         "primary_purpose_naics", "regulatory_status", "sector", "sector_name",
         "ferc_cogeneration_status", "ferc_small_power_producer_status",
         "ferc_exempt_wholesale_generator_status", "ash_impoundment",
         "ash_impoundment_lined", "ash_impoundment_status",
         "transmission_owner", "transmission_owner_id", "grid_voltage_kv",
         "grid_voltage_2_kv", "grid_voltage_3_kv", "energy_storage",
         "natural_gas_ldc_name", "natural_gas_pipeline_1",
         "natural_gas_storage", "liquefied_natural_gas_storage"]
        + [c for c, _, _ in PLANT_ADD], rows)

    # 3. Generator: three sheets into one table
    GCOLS = ["plant_code", "generator_id", "lifecycle", "utility_id",
             "utility_name", "plant_name", "state", "county", "technology",
             "prime_mover", "unit_code", "ownership", "status",
             "nameplate_capacity_mw", "summer_capacity_mw",
             "winter_capacity_mw", "minimum_load_mw", "nameplate_power_factor",
             "operating_month", "operating_year", "planned_retirement_month",
             "planned_retirement_year", "synchronized_to_grid",
             "associated_with_chp", "sector", "sector_name",
             "energy_source_1", "energy_source_2", "energy_source_3",
             "energy_source_4", "energy_source_5", "energy_source_6",
             "multiple_fuels", "cofire_fuels", "carbon_capture",
             "solid_fuel_gasification", "planned_new_prime_mover",
             "planned_energy_source_1", "planned_new_nameplate_capacity_mw",
             "retirement_month", "retirement_year", "current_month",
             "current_year", "effective_month", "effective_year"] \
        + [c for c, _, _ in GEN_ADD]
    rows, seen = [], set()
    for sheet, life in (("Operable", "OPERABLE"), ("Proposed", "PROPOSED"),
                        ("Retired and Canceled", "RETIRED")):
        wb, hdr, it = sheet_rows(z, find("3_1_Generator"), sheet)
        g = pick(hdr)
        for r in it:
            pc, gid = g(r, "Plant Code", int), g(r, "Generator ID")
            if pc is None or not gid:
                continue
            k = (pc, gid, life)
            if k in seen:
                continue
            seen.add(k)
            rows.append(k + (
                g(r, "Utility ID", int), g(r, "Utility Name"), g(r, "Plant Name"),
                g(r, "State"), g(r, "County"), g(r, "Technology"),
                g(r, "Prime Mover"), g(r, "Unit Code"), g(r, "Ownership"),
                g(r, "Status"),
                g(r, "Nameplate Capacity (MW)", float),
                g(r, "Summer Capacity (MW)", float),
                g(r, "Winter Capacity (MW)", float),
                g(r, "Minimum Load (MW)", float),
                g(r, "Nameplate Power Factor", float),
                g(r, "Operating Month", int), g(r, "Operating Year", int),
                g(r, "Planned Retirement Month", int),
                g(r, "Planned Retirement Year", int),
                g(r, "Synchronized to Transmission Grid"),
                g(r, "Associated with Combined Heat and Power System"),
                g(r, "Sector"), g(r, "Sector Name"),
                g(r, "Energy Source 1"), g(r, "Energy Source 2"),
                g(r, "Energy Source 3"), g(r, "Energy Source 4"),
                g(r, "Energy Source 5"), g(r, "Energy Source 6"),
                g(r, "Multiple Fuels?"), g(r, "Cofire Fuels?"),
                g(r, "Carbon Capture Technology?"),
                g(r, "Solid Fuel Gasification System?"),
                g(r, "Planned New Prime Mover"), g(r, "Planned Energy Source 1"),
                g(r, "Planned New Nameplate Capacity (MW)", float),
                # The sheets have different date columns: only
                # "Retired and Canceled" carries "Retirement Month/Year", only
                # "Proposed" carries "Current Month/Year" (currently planned
                # start of operation) and "Effective Month/Year" (since when the
                # status applies). If a column is missing, g() returns None.
                g(r, "Retirement Month", int), g(r, "Retirement Year", int),
                g(r, "Current Month", int), g(r, "Current Year", int),
                g(r, "Effective Month", int), g(r, "Effective Year", int))
                + tuple(g(r, h, c) for _, h, c in GEN_ADD))
        wb.close()
    ins("eia860_generator", GCOLS, rows)

    # 4. Owner
    wb, hdr, it = sheet_rows(z, find("4___Owner"))
    g = pick(hdr)
    rows, seen = [], set()
    for r in it:
        pc, gid = g(r, "Plant Code", int), g(r, "Generator ID")
        oid = g(r, "Ownership ID")
        if pc is None or not gid or not oid:
            continue
        k = (pc, gid, str(oid))
        if k in seen:
            continue
        seen.add(k)
        rows.append(k + (
            g(r, "Utility ID", int), g(r, "Utility Name"), g(r, "Plant Name"),
            g(r, "State"), g(r, "Status"), g(r, "Owner Name"),
            g(r, "Owner Street Address"), g(r, "Owner City"),
            g(r, "Owner State"), g(r, "Owner Zip"),
            g(r, "Percent Owned", float)))
    wb.close()
    ins("eia860_owner",
        ["plant_code", "generator_id", "ownership_id", "utility_id",
         "utility_name", "plant_name", "state", "status", "owner_name",
         "owner_street_address", "owner_city", "owner_state", "owner_zip",
         "percent_owned"], rows)

    # 5. Technology sheets
    # Like 3_1, every technology workbook has its own sheets per lifecycle
    # (Operable / Proposed / Retired and Canceled). All of them are read,
    # with `lifecycle` as the third field.
    LIFE = {"Operable": "OPERABLE", "Proposed": "PROPOSED",
            "Retired and Canceled": "RETIRED"}

    def tech(member, table, cols, mapping, extra=()):
        cols = cols[:2] + ["lifecycle"] + cols[2:] + [c for c, _, _ in extra]
        mapping = list(mapping) + [(h, c) for _, h, c in extra]
        sheets = openpyxl.load_workbook(io.BytesIO(z.read(member)),
                                        read_only=True).sheetnames
        rows, seen = [], set()
        for sheet in sheets:
            life = LIFE[sheet]
            wb, hdr, it = sheet_rows(z, member, sheet)
            g = pick(hdr)
            for r in it:
                pc, gid = g(r, "Plant Code", int), g(r, "Generator ID")
                if pc is None or not gid or (pc, gid) in seen:
                    continue
                seen.add((pc, gid))
                rows.append((pc, gid, life) + tuple(g(r, src, cast)
                                                    for src, cast in mapping))
            wb.close()
        ins(table, cols, rows)

    tech(find("3_2_Wind"), "eia860_wind",
         ["plant_code", "generator_id", "utility_id", "state", "county",
          "status", "technology", "nameplate_capacity_mw", "number_of_turbines",
          "predominant_turbine_manufacturer", "predominant_turbine_model",
          "turbine_hub_height_ft", "design_wind_speed_mph"],
         [("Utility ID", int), ("State", None), ("County", None),
          ("Status", None), ("Technology", None),
          ("Nameplate Capacity (MW)", float), ("Number of Turbines", int),
          ("Predominant Turbine Manufacturer", None),
          ("Predominant Turbine Model Number", None),
          ("Turbine Hub Height (Feet)", float),
          ("Design Wind Speed (mph)", float)], WIND_ADD)

    tech(find("3_3_Solar"), "eia860_solar",
         ["plant_code", "generator_id", "utility_id", "state", "county",
          "status", "technology", "nameplate_capacity_mw",
          "single_axis_tracking", "dual_axis_tracking", "fixed_tilt",
          "crystalline_silicon", "thin_film_cdte"],
         [("Utility ID", int), ("State", None), ("County", None),
          ("Status", None), ("Technology", None),
          ("Nameplate Capacity (MW)", float),
          ("Single-Axis Tracking?", None), ("Dual-Axis Tracking?", None),
          ("Fixed Tilt?", None), ("Crystalline Silicon?", None),
          ("Thin-Film (CdTe)?", None)], SOLAR_ADD)

    tech(find("3_4_Energy_Storage"), "eia860_storage",
         ["plant_code", "generator_id", "utility_id", "state", "status",
          "technology", "nameplate_capacity_mw",
          "nameplate_energy_capacity_mwh", "storage_technology_1"],
         [("Utility ID", int), ("State", None), ("Status", None),
          ("Technology", None), ("Nameplate Capacity (MW)", float),
          ("Nameplate Energy Capacity (MWh)", float),
          ("Storage Technology 1", None)], STOR_ADD)

    # 5b. Fuel switching (3_5_Multifuel)
    tech(find("3_5_Multifuel"), "eia860_multifuel",
         ["plant_code", "generator_id", "utility_id"],
         [("Utility ID", int)], MULTIFUEL)

    # 6. Environmental equipment
    # Sheet "Boiler Info & Design Parameters" has the same 4,490 boiler keys as
    # "Emission Standards & Strategies"; its columns are
    # joined onto the boiler row.
    env = find("6_2_EnviroEquip")
    wb, hdr, it = sheet_rows(z, env, "Boiler Info & Design Parameters")
    g = pick(hdr)
    info = {}
    for r in it:
        pc, bid = g(r, "Plant Code", int), g(r, "Boiler ID")
        if pc is None or not bid or (pc, bid) in info:
            continue
        info[(pc, bid)] = tuple(g(r, h, c) for _, h, c in BOILER_INFO)
    wb.close()
    wb, hdr, it = sheet_rows(z, env, "Emission Standards & Strategies")
    g = pick(hdr)
    rows, seen = [], set()
    for r in it:
        pc, bid = g(r, "Plant Code", int), g(r, "Boiler ID")
        if pc is None or not bid or (pc, bid) in seen:
            continue
        seen.add((pc, bid))
        rows.append((pc, bid, g(r, "Utility ID", int), g(r, "Plant Name"),
                     g(r, "State"), g(r, "Boiler Status"),
                     g(r, "Type of Boiler"), g(r, "New Source Review"))
                    + tuple(g(r, h, c) for _, h, c in BOILER_ES_ADD)
                    + info.get((pc, bid), (None,) * len(BOILER_INFO)))
    wb.close()
    missing = len(set(info) - {(x[0], x[1]) for x in rows})
    print(f"     boiler info rows without emission-standards row: {missing}")
    ins("eia860_enviro_equip",
        ["plant_code", "boiler_id", "utility_id", "plant_name", "state",
         "boiler_status", "type_of_boiler", "new_source_review"]
        + [c for c, _, _ in BOILER_ES_ADD] + [c for c, _, _ in BOILER_INFO], rows)

    # 7. Boiler associations (6_1_EnviroAssoc)
    assoc = find("6_1_EnviroAssoc")
    for sheet, table, hdr_id, col in (
            ("Boiler Generator", "eia860_boiler_generator", "Generator ID", "generator_id"),
            ("Boiler Cooling", "eia860_boiler_cooling", "Cooling ID", "cooling_id"),
            ("Boiler Particulate Matter", "eia860_boiler_pm", "Particulate Matter Control ID", "pm_control_id"),
            ("Boiler SO2", "eia860_boiler_so2", "SO2 Control ID", "so2_control_id"),
            ("Boiler NOx", "eia860_boiler_nox", "NOx Control ID", "nox_control_id"),
            ("Boiler Mercury", "eia860_boiler_mercury", "Mercury Control ID", "mercury_control_id"),
            ("Boiler Stack Flue", "eia860_boiler_stack_flue", "Stack / Flue ID", "stack_flue_id")):
        wb, hdr, it = sheet_rows(z, assoc, sheet)
        g = pick(hdr)
        rows, seen = [], set()
        for r in it:
            pc, bid, oid = g(r, "Plant Code", int), g(r, "Boiler ID"), g(r, hdr_id)
            if pc is None or not bid or not oid or (pc, bid, oid) in seen:
                continue                      # NOTE row at the end of each sheet
            seen.add((pc, bid, oid))
            rows.append((pc, bid, oid, g(r, "Utility ID", int),
                         g(r, "Steam Plant Type", int)))
        wb.close()
        ins(table, ["plant_code", "boiler_id", col, "utility_id",
                    "steam_plant_type"], rows)

    # Emissions control equipment: no key of its own -> seq per plant
    wb, hdr, it = sheet_rows(z, assoc, "Emissions Control Equipment")
    g = pick(hdr)
    rows, seq = [], collections.Counter()
    for r in it:
        pc = g(r, "Plant Code", int)
        if pc is None:
            continue
        seq[pc] += 1
        rows.append((pc, seq[pc], g(r, "Utility ID", int))
                    + tuple(g(r, h, c) for _, h, c in ECE))
    wb.close()
    ins("eia860_emission_control_equipment",
        ["plant_code", "seq", "utility_id"] + [c for c, _, _ in ECE], rows)

    # 8. Equipment design sheets (6_2_EnviroEquip)
    for sheet, table, hdr_id, col, spec in (
            ("Cooling", "eia860_cooling", "Cooling ID", "cooling_id", COOLING),
            ("FGP", "eia860_fgp", "Particulate Matter Control ID", "pm_control_id", FGP),
            ("FGD", "eia860_fgd", "SO2 Control ID", "so2_control_id", FGD),
            ("Stack Flue", "eia860_stack_flue", "Stack or Flue ID", "stack_flue_id", STACK)):
        wb, hdr, it = sheet_rows(z, env, sheet)
        g = pick(hdr)
        best = {}
        for r in it:
            pc, oid = g(r, "Plant Code", int), g(r, hdr_id)
            if pc is None or not oid:
                continue
            row = (pc, oid, g(r, "Utility ID", int)) + tuple(g(r, h, c) for _, h, c in spec)
            filled = sum(v is not None for v in row)
            # duplicate keys (Stack Flue: 2): keep the row with more filled
            # cells, the first one on a tie
            if (pc, oid) not in best or filled > best[(pc, oid)][0]:
                best[(pc, oid)] = (filled, row)
        wb.close()
        ins(table, ["plant_code", col, "utility_id"] + [c for c, _, _ in spec],
            [row for _, row in best.values()])

    conn.commit()
    print("-" * 70)
    print(f"{'TOTAL':26s} {sum(n.values()):>8,} rows in {len(n)} tables")
    print("non-numeric cells in numeric columns (loaded as NULL):")
    for (h, v), k in sorted(CAST_FAIL.items()):
        print(f"     {h!r:60s} {v!r:20s} {k:>6,}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
