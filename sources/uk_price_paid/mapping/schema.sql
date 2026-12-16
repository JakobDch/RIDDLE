-- UK Price Paid Data (HM Land Registry, England + Wales)
-- The source file has no header. The column names follow the official field
-- names of the About page (transaction_id, price, date_of_transfer,
-- property_type, ppd_category_type ...).
--
-- Columns not loaded (licence)
-- The data are under OGL v3.0, but the OGL does not cover "third party rights
-- the Information Provider is not authorised to license". This applies to the
-- address fields: they come from Ordnance Survey AddressBase Premium, which
-- incorporates Royal Mail's PAF(R) database.
--
-- The downloads page lists eight columns as "Address Data":
--   Postcode, PAON, SAON, Street, Locality, Town/City, District, County
-- and permits their use only "for personal and/or non-commercial use"
-- or "to display for the purpose of providing residential property price
-- information services". For other uses: contact Royal Mail.
--
-- Per column (rationale in the README):
--   PAON      not loaded: precise to the address, core of the PAF derivation
--   SAON      not loaded: as PAON (flat/sub-unit)
--   Street    not loaded: as PAON
--   Locality  not loaded: as PAON
--   Town/City not loaded: falls under the same clause
--   District  not loaded: falls under the same clause
--   County    not loaded: falls under the same clause
--   Postcode  loaded only as outward code (postcode_district, e.g. "PL6").
--             The regional reference (NUTS/ITL) needs a geographic key; the
--             outward code is the coarsest form that still carries the join
--             and identifies no address (on average ~1,180 postcodes per
--             district). The full postcode unit is not stored in the
--             database, the repository or the RDF.
--
-- The regional information (Town/District/County) is not taken from the
-- source but derived via postcode_district -> LAD -> ITL3 -> NUTS3 from
-- the ONS lookups (ukpp_postcode_district table), so every place reference
-- in the graph comes from an OGL source without the PAF restriction.

DROP TABLE IF EXISTS ukpp_transaction        CASCADE;
DROP TABLE IF EXISTS ukpp_postcode_district  CASCADE;
DROP TABLE IF EXISTS ukpp_property_type      CASCADE;
DROP TABLE IF EXISTS ukpp_tenure             CASCADE;
DROP TABLE IF EXISTS ukpp_ppd_category       CASCADE;

-- Code lists (-> SKOS)
CREATE TABLE ukpp_property_type (
    code       char(1) PRIMARY KEY,   -- D S T F O
    label_en   text NOT NULL,
    definition text
);

CREATE TABLE ukpp_tenure (
    code       char(1) PRIMARY KEY,   -- F L
    label_en   text NOT NULL,
    definition text
);

-- The "does this count as a sale?" case: A vs. B.
CREATE TABLE ukpp_ppd_category (
    code       char(1) PRIMARY KEY,   -- A B
    label_en   text NOT NULL,
    definition text
);

-- Postcode district -> LAD -> ITL -> NUTS. From ONS NSPL + ONS ITL lookup,
-- aggregated at district level by the ONS query service (see
-- data/build_uk_geo_lookup.py).
CREATE TABLE ukpp_postcode_district (
    postcode_district text PRIMARY KEY,   -- outward code, e.g. 'PL6'
    lad_code          text NOT NULL,      -- GSS code, e.g. E06000026
    lad_name          text NOT NULL,
    itl3_code         text NOT NULL,      -- e.g. TLK41
    itl3_name         text NOT NULL,
    itl2_code         text,
    itl2_name         text,
    itl1_code         text,
    itl1_name         text,
    nuts3_code        text,               -- ITL mirrored: TLK41 -> UKK41
    nuts1_code        text,
    -- best-fit quality: districts do not respect LAD boundaries.
    -- lad_share < 1 means: the district spreads over several LADs.
    lad_share         numeric(6,4) NOT NULL,
    n_postcodes       integer NOT NULL
);

-- The transaction. One row is one property (unlike FR).
CREATE TABLE ukpp_transaction (
    transaction_id     uuid PRIMARY KEY,   -- {0E082196-...} from the source
    price              bigint NOT NULL,    -- deed price, GBP, integer
    date_of_transfer   date NOT NULL,
    postcode_district  text,               -- only the outward code (licence)
    property_type      char(1),            -- -> ukpp_property_type
    old_new            char(1),            -- Y = new build, N = existing
    duration           char(1),            -- -> ukpp_tenure
    ppd_category_type  char(1),            -- -> ukpp_ppd_category
    record_status      char(1),            -- A/C/D (monthly files)
    annee              smallint NOT NULL   -- year of the source file
);

-- Indexes (aggregates over template IRIs are expensive otherwise)
CREATE INDEX idx_ukpp_tx_district ON ukpp_transaction (postcode_district);
CREATE INDEX idx_ukpp_tx_date     ON ukpp_transaction (date_of_transfer);
CREATE INDEX idx_ukpp_tx_annee    ON ukpp_transaction (annee);
CREATE INDEX idx_ukpp_tx_cat      ON ukpp_transaction (ppd_category_type);
CREATE INDEX idx_ukpp_tx_ptype    ON ukpp_transaction (property_type);
CREATE INDEX idx_ukpp_tx_duration ON ukpp_transaction (duration);
CREATE INDEX idx_ukpp_pd_nuts3    ON ukpp_postcode_district (nuts3_code);
