-- BatteryPass-12K, relational target schema for Ontop.
-- Source: Adewumi, Karlsson, Alkhaled, Liwicki (Luleå University of Technology),
--         "BatteryPass-12K: The First Dataset for the Novel Digital Battery
--         Passport Conformance Task", arXiv:2604.26986 (2026).
--         Hugging Face: RECAT-LTU/batterypass12K, CC BY 4.0.
-- Content: 10,800 digital battery passports (JSON), synthetically varied by an
--         LLM from six real Global Battery Alliance (GBA) pilot passports of the
--         2024 Battery Passport MVP pilots. Half of the passports were made
--         non-conformant by injecting inconsistencies (invalid codes,
--         conflicting dates, unrealistic values, wrong array lengths, ...).
--
-- The only dataset with battery passport instances:
--   * complements `catena_x`, which carries the Catena-X BatteryPass aspect
--     model but no passport instances;
--   * `bp_country` links the free-text country names to the EU Vocabularies
--     country authority table (IRIs shared with `eu_vocabularies`, `dvf`, ...);
--   * the conformance label and the injected inconsistency types are kept as
--     data: "which passports are valid?" is answerable, and the raw (possibly
--     malformed) values are preserved next to the parsed ones.
--
-- Every field whose type varies across the JSON files (number vs. string vs.
-- null) is stored twice: `*_raw` (verbatim text) and a typed column that is
-- NULL where the raw value does not parse.

-- 1. Pilots: the six real GBA MVP pilots the passports derive from
CREATE TABLE bp_pilot (
    pilot_id            TEXT PRIMARY KEY,      -- 'Pilot 01' ... 'Pilot 09'
    pilot_year          INTEGER,
    source_url          TEXT,                  -- GBA pilot page
    programme           TEXT,                  -- 'GBA Battery Passport 2024 pilots' (not all pilots carry it)
    primary_company     TEXT,                  -- only Pilot 02
    n_passports         INTEGER                -- derived count
);

-- Pilot partners as listed on the GBA page (consortium members, not roles).
CREATE TABLE bp_pilot_partner (
    pilot_id            TEXT NOT NULL REFERENCES bp_pilot(pilot_id),
    seq                 INTEGER NOT NULL,
    partner_name        TEXT NOT NULL,
    PRIMARY KEY (pilot_id, seq)
);

-- 2. Organisations: every company name that occurs anywhere in the data
-- Names are brand names as printed by the pilots ('CATL', 'EVE Power', 'Smart
-- Automobile'); no LEI or register key exists in the source. The slug is the
-- IRI-safe form.
CREATE TABLE bp_organisation (
    org_name            TEXT PRIMARY KEY,
    org_slug            TEXT NOT NULL UNIQUE,
    n_as_battery_producer   INTEGER DEFAULT 0,
    n_as_cell_producer      INTEGER DEFAULT 0,
    n_as_ev_oem             INTEGER DEFAULT 0,
    n_as_assurer            INTEGER DEFAULT 0,
    n_as_pilot_partner      INTEGER DEFAULT 0
);

-- 3. Country lookup: free-text country names -> EU Vocabularies country IRI
CREATE TABLE bp_country (
    country_name        TEXT PRIMARY KEY,
    eu_country_code     TEXT NOT NULL          -- ISO 3166-1 alpha-3 as used by http://publications.europa.eu/resource/authority/country/{code}
);

-- 4. Passports: one row per JSON file
CREATE TABLE bp_passport (
    serial_number       TEXT PRIMARY KEY,      -- battery_information.battery_serial_number (= file name)
    pilot_id            TEXT NOT NULL REFERENCES bp_pilot(pilot_id),
    dataset_split       TEXT NOT NULL,         -- 'training' | 'validation'
    -- conformance label and provenance of the synthetic variation (from the
    -- metadata workbook shipped with the dataset)
    is_conformant       BOOLEAN NOT NULL,
    conformant_group    TEXT,                  -- e.g. 'change_2_fields' (conformant passports only)
    num_inconsistencies INTEGER,               -- 0 for conformant passports
    num_changed_fields  INTEGER,               -- fields altered from the pilot base passport
    -- battery_information
    battery_chemistry   TEXT,                  -- 'LFP', 'NCM' or an injected invalid code
    material_flow_aggregation TEXT,            -- 'individual battery' | 'batch of batteries'
    battery_model       TEXT,
    battery_cell_type   TEXT,                  -- 'prismatic' | 'blade'
    battery_status      TEXT,                  -- always 'Original' in this release
    tracing_period_start_raw TEXT,
    tracing_period_start DATE,
    tracing_period_end_raw   TEXT,
    tracing_period_end   DATE,
    manufacturing_date_raw TEXT,               -- month granularity, e.g. 'Jul 2024'
    manufacturing_month  DATE,                 -- first day of that month
    cells_per_battery   INTEGER,
    weight_kg           NUMERIC,
    lithium_carbonate_weight_note_kg NUMERIC,  -- Pilot 02 only: the '163 kg' note refers to lithium carbonate
    battery_producer    TEXT REFERENCES bp_organisation(org_name),
    battery_cell_producer TEXT REFERENCES bp_organisation(org_name),
    ev_oem              TEXT,                  -- 'not applicable' for stationary/unassigned batteries; FK only when an organisation
    country_of_battery_production TEXT,
    country_of_cell_production    TEXT,
    country_of_ev_production      TEXT,        -- may be 'not applicable'
    total_energy_kwh    NUMERIC,
    rated_capacity_ah   NUMERIC,
    energy_density_wh_per_kg NUMERIC,
    voltage_raw         TEXT,                  -- JSON array as printed (may have the wrong length)
    voltage_min_v       NUMERIC,
    voltage_nominal_v   NUMERIC,
    voltage_max_v       NUMERIC,
    temperature_raw     TEXT,
    temperature_min_c   NUMERIC,
    temperature_max_c   NUMERIC,
    expected_lifetime_raw TEXT,                -- '1200', '2000 cycles', '10', ...
    expected_lifetime_cycles INTEGER,          -- digits parsed from the raw value; the unit is not stated in the source
    traceability_score  TEXT,                  -- '2/3'
    traceability_level  TEXT,                  -- 'med'
    interoperability_score TEXT,
    interoperability_level TEXT,
    verification_score  TEXT,
    verification_level  TEXT,
    -- bill_of_materials
    raw_materials_count INTEGER,
    raw_materials_share_percent NUMERIC,
    recycled_materials_share_percent NUMERIC,
    materials_traceability_raw TEXT,           -- number, 'not applicable' or 'not disclosed'
    materials_traceability_percent NUMERIC,
    hazardous_components_traceability_percent NUMERIC,
    -- esg
    esg_summary_raw     TEXT                   -- the ESG summary table as scraped text (per pilot)
);

-- Injected inconsistency types of a non-conformant passport (0..n per passport):
-- linked_values, unrealistic_data, invalid_codes, conflicting_dates,
-- wrong_array_length, physical_vs_traced, ...
CREATE TABLE bp_inconsistency (
    serial_number       TEXT NOT NULL REFERENCES bp_passport(serial_number),
    inconsistency_type  TEXT NOT NULL,
    PRIMARY KEY (serial_number, inconsistency_type)
);

-- Which organisations assured data collection / data verification.
-- role: 'data_collection' | 'data_verification'. The source occasionally
-- carries the string 'no applicable' instead of a list; it is kept verbatim.
CREATE TABLE bp_assurance (
    serial_number       TEXT NOT NULL REFERENCES bp_passport(serial_number),
    assurance_role      TEXT NOT NULL,
    seq                 INTEGER NOT NULL,
    org_name            TEXT NOT NULL,
    PRIMARY KEY (serial_number, assurance_role, seq)
);

-- 5. Traced materials: the primary and secondary traced raw material
CREATE TABLE bp_traced_material (
    serial_number       TEXT NOT NULL REFERENCES bp_passport(serial_number),
    material_rank       TEXT NOT NULL,         -- 'primary' | 'secondary'
    material_name       TEXT,                  -- 'Lithium', 'Graphite', 'Nickel', 'Cobalt'
    physical_amount_raw TEXT,
    physical_amount_kg  NUMERIC,
    traced_amount_raw   TEXT,
    traced_amount_kg    NUMERIC,
    company_share_percent NUMERIC,             -- share of the pilot's own supplier (primary material of most pilots)
    origin_country      TEXT,
    esg_performance     TEXT,                  -- 'reported' | 'not reported'
    other_companies_share_raw TEXT,
    other_companies_share_percent NUMERIC,
    other_companies_traceability TEXT,
    PRIMARY KEY (serial_number, material_rank)
);

-- Supplier shares of a traced material (where the pilot published a breakdown).
CREATE TABLE bp_material_share (
    serial_number       TEXT NOT NULL,
    material_rank       TEXT NOT NULL,
    seq                 INTEGER NOT NULL,
    company_name        TEXT,                  -- 'not disclosed' / 'not traced' / NULL
    share_percent       NUMERIC,
    origin_country      TEXT,
    esg_performance     TEXT,
    traceability        TEXT,
    PRIMARY KEY (serial_number, material_rank, seq),
    FOREIGN KEY (serial_number, material_rank) REFERENCES bp_traced_material(serial_number, material_rank)
);

-- 6. Comments and disclaimers (per passport section)
CREATE TABLE bp_comment (
    serial_number       TEXT NOT NULL REFERENCES bp_passport(serial_number),
    section             TEXT NOT NULL,         -- 'battery_information' | 'bill_of_materials'
    seq                 INTEGER NOT NULL,
    comment_text        TEXT NOT NULL,
    PRIMARY KEY (serial_number, section, seq)
);

-- 7. View for the battery TriplesMap
-- Ontop 5.4.0 fails on ASK queries over an rr:sqlQuery with several LEFT JOINs
-- ("Was expecting a unique and known DB term type ... serial_number"), and
-- FedX uses ASK for source selection. In a view, the column types come from
-- the database metadata, and ASK works.
CREATE VIEW bp_battery_v AS
SELECT p.serial_number, p.battery_model, p.battery_chemistry,
       p.battery_cell_type, p.battery_status, p.material_flow_aggregation,
       p.cells_per_battery, p.weight_kg, p.lithium_carbonate_weight_note_kg,
       p.total_energy_kwh, p.rated_capacity_ah, p.energy_density_wh_per_kg,
       p.voltage_min_v, p.voltage_nominal_v, p.voltage_max_v, p.voltage_raw,
       p.temperature_min_c, p.temperature_max_c, p.temperature_raw,
       p.expected_lifetime_cycles, p.expected_lifetime_raw,
       p.manufacturing_month, p.manufacturing_date_raw, p.ev_oem,
       op.org_slug AS producer_slug,
       oc.org_slug AS cell_slug,
       oe.org_slug AS oem_slug,
       cb.eu_country_code AS battery_cc,
       cc.eu_country_code AS cell_cc,
       ce.eu_country_code AS ev_cc
FROM bp_passport p
LEFT JOIN bp_organisation op ON op.org_name = p.battery_producer
LEFT JOIN bp_organisation oc ON oc.org_name = p.battery_cell_producer
LEFT JOIN bp_organisation oe ON oe.org_name = p.ev_oem
LEFT JOIN bp_country cb ON cb.country_name = p.country_of_battery_production
LEFT JOIN bp_country cc ON cc.country_name = p.country_of_cell_production
LEFT JOIN bp_country ce ON ce.country_name = p.country_of_ev_production;

CREATE INDEX bp_passport_pilot_idx ON bp_passport(pilot_id);
CREATE INDEX bp_passport_producer_idx ON bp_passport(battery_producer);
CREATE INDEX bp_passport_conformant_idx ON bp_passport(is_conformant);
CREATE INDEX bp_traced_material_name_idx ON bp_traced_material(material_name);
