-- Open Food Facts -- relational target schema for Ontop
-- Source: openfoodfacts-products.jsonl.gz (ODbL), filtered by mapping/filter_off.py
--
-- Design rule (same as ../../uslci/mapping/schema.sql): faithful flattening of
-- the source, not a redesign. Every multi-valued OFF field ("*_tags", the
-- packagings array) becomes its own table instead of a repeating group, because
-- Ontop produces self-join explosions on denormalised collections (as observed
-- with ../../catena_x/).
--
-- Target system: PostgreSQL (Ontop reference).


-- The product itself = gs1:FoodBeverageTobaccoProduct
-- `code` is the GTIN/EAN barcode and the primary key of the whole dataset.
CREATE TABLE off_product (
    code                    VARCHAR(40)  NOT NULL PRIMARY KEY,  -- GTIN/EAN
    product_name            TEXT,
    lang                    VARCHAR(10),                        -- language of product_name
    brands                  TEXT,                               -- raw, comma separated
    quantity                TEXT,                               -- as printed, e.g. '500 g'
    product_quantity        NUMERIC,                            -- parsed value
    product_quantity_unit   VARCHAR(20),
    ingredients_text        TEXT,
    ingredients_n           INTEGER,
    manufacturing_places    TEXT,
    emb_codes               TEXT,                               -- official plant codes
    -- lengths based on the measured values, not on the expected letter:
    -- both fields carry 'not-applicable' (14) and 'unknown', ecoscore also 'a-plus'.
    nutriscore_grade        VARCHAR(20),
    nova_group              INTEGER,
    ecoscore_grade          VARCHAR(20),
    ecoscore_score          INTEGER,
    last_modified_t         BIGINT
);

CREATE INDEX idx_off_product_brands   ON off_product (brands);
CREATE INDEX idx_off_product_ecoscore ON off_product (ecoscore_grade);


-- Brand = gs1:Brand. Separate table so the same brand is one IRI across
-- products (OFF stores it as free text per product).
CREATE TABLE off_brand (
    brand_tag               VARCHAR(250) NOT NULL PRIMARY KEY,  -- normalised slug
    brand_name              TEXT                                -- display form
);

CREATE TABLE off_product_brand (
    code                    VARCHAR(40)  NOT NULL,
    brand_tag               VARCHAR(250) NOT NULL,
    PRIMARY KEY (code, brand_tag)
);


-- Packaging. Two levels, mirroring the GS1 chain
--   gs1:Product -packaging-> PackagingDetails -packagingMaterial-> PackagingMaterialDetails
-- One OFF `packagings[]` entry = one component (jar, lid, label...).
CREATE TABLE off_packaging (
    code                    VARCHAR(40)  NOT NULL,
    seq                     INTEGER      NOT NULL,   -- position in packagings[]
    material                TEXT,            -- OFF tag, e.g. 'en:glass'
    shape                   TEXT,            -- OFF tag, e.g. 'en:jar'
    recycling               TEXT,            -- OFF tag, e.g. 'en:recycle'
    number_of_units         NUMERIC,
    weight_measured         NUMERIC,                 -- grams, if weighed
    quantity_per_unit_value NUMERIC,
    quantity_per_unit_unit  VARCHAR(40),
    food_contact            INTEGER,
    PRIMARY KEY (code, seq)
);

CREATE INDEX idx_off_pack_material ON off_packaging (material);


-- Multi-valued tag tables. All follow the same shape (code, tag) so the R2RML
-- side stays uniform.
--
-- Tag columns are TEXT, not VARCHAR(n): the crowdsourced OFF taxonomies contain
-- extreme values (longest category tag measured: 1,277 characters; longest
-- recycling instruction: 709). Guessing a width here would truncate real data.
CREATE TABLE off_category (
    code                    VARCHAR(40)  NOT NULL,
    category_tag            TEXT         NOT NULL
);
-- PK on md5(tag) instead of the tag itself: the longest measured category tag
-- has 1,277 characters; a composite B-tree key on it approaches the
-- PostgreSQL index limit (~2,704 bytes) and would break with future data.
CREATE UNIQUE INDEX pk_off_category ON off_category (code, md5(category_tag));

CREATE TABLE off_label (
    code                    VARCHAR(40)  NOT NULL,
    label_tag               TEXT         NOT NULL
);
CREATE UNIQUE INDEX pk_off_label ON off_label (code, md5(label_tag));

CREATE TABLE off_origin (
    code                    VARCHAR(40)  NOT NULL,
    origin_tag              TEXT         NOT NULL
);
CREATE UNIQUE INDEX pk_off_origin ON off_origin (code, md5(origin_tag));

CREATE TABLE off_country (
    code                    VARCHAR(40)  NOT NULL,
    country_tag             TEXT         NOT NULL
);
CREATE UNIQUE INDEX pk_off_country ON off_country (code, md5(country_tag));

CREATE TABLE off_allergen (
    code                    VARCHAR(40)  NOT NULL,
    allergen_tag            TEXT         NOT NULL,
    is_trace                BOOLEAN      NOT NULL   -- FALSE = contains, TRUE = may contain
);
CREATE UNIQUE INDEX pk_off_allergen ON off_allergen (code, md5(allergen_tag), is_trace);

CREATE TABLE off_ingredient (
    code                    VARCHAR(40)  NOT NULL,
    ingredient_tag          TEXT         NOT NULL
);
CREATE UNIQUE INDEX pk_off_ingredient ON off_ingredient (code, md5(ingredient_tag));


-- LCA payload -- the ORIONT side.
--
-- off_lcia_result: one row per (product, life cycle stage, indicator).
-- This is the table that carries the DPP's environmental claim. `lc_stage` holds
-- the ORIONT LCStage individual name, or NULL where the source phase has no
-- ORIONT counterpart (packaging -- see ../MODELING.md).
CREATE TABLE off_lcia_result (
    code                    VARCHAR(40)  NOT NULL,
    indicator               VARCHAR(20)  NOT NULL,  -- 'co2' | 'ef'
    phase                   VARCHAR(40)  NOT NULL,  -- source phase name (agriculture, ...)
    lc_stage                VARCHAR(80),            -- ORIONT LCStage individual, NULL if none
    value                   NUMERIC,
    unit                    VARCHAR(40)  NOT NULL,
    PRIMARY KEY (code, indicator, phase)
);

CREATE INDEX idx_off_lcia_stage ON off_lcia_result (lc_stage);


-- The Agribalyse link. Kept as its own table because it is the join key to
-- ../agribalyse (Code AGB) and carries the exact/proxy distinction that makes
-- the "what is this product's footprint?" question ambiguous.
CREATE TABLE off_agribalyse_link (
    code                    VARCHAR(40)  NOT NULL PRIMARY KEY,
    agb_code                VARCHAR(20)  NOT NULL,  -- -> ../agribalyse 'Code AGB'
    is_proxy                BOOLEAN      NOT NULL,  -- TRUE = proxy, not an exact match
    name_fr                 TEXT,
    dqr                     NUMERIC                 -- data quality rating (1 best .. 5 worst)
);

CREATE INDEX idx_off_agb_code  ON off_agribalyse_link (agb_code);
CREATE INDEX idx_off_agb_proxy ON off_agribalyse_link (is_proxy);


-- Nutrition facts and Eco-Score adjustments.
--
-- Taken from the 2026-11-04 dump revision, newer than the tables above (see ../MODELING.md,
-- "Nutrition facts"), and only for the barcodes already in off_product
-- (load_nutrition.py; extract_nutrition.py streams the dump). The product set
-- is unchanged.
-- @@NUTRITION-BEGIN@@
CREATE TABLE off_nutrient (
    code                    VARCHAR(40)  NOT NULL,
    nutrient                VARCHAR(80)  NOT NULL,  -- OFF nutrient key, e.g. 'saturated-fat'
    value                   REAL         NOT NULL,  -- per 100 g or 100 ml (off_nutrition.basis)
    unit                    VARCHAR(10)  NOT NULL,  -- unit of `value`: g | kJ | kcal | % | % vol
    unit_code               VARCHAR(5),             -- UN/ECE Rec. 20: GRM | KJO | E14 | P1 | VP
    modifier                VARCHAR(2),             -- '<' | '>' | '~' (approximate), else NULL
    PRIMARY KEY (code, nutrient)
);
CREATE INDEX idx_off_nutrient_key ON off_nutrient (nutrient);

CREATE TABLE off_nutrition (
    code                    VARCHAR(40)  NOT NULL PRIMARY KEY,
    basis                   VARCHAR(10),            -- '100g' | '100ml'
    preparation             VARCHAR(20),            -- 'as_sold' | 'prepared'
    no_nutrition_facts      BOOLEAN                 -- TRUE = the package carries no nutrition table
);

CREATE TABLE off_ecoscore_adjustment (
    code                    VARCHAR(40)  NOT NULL PRIMARY KEY,
    status                  VARCHAR(20),            -- 'known' | 'unknown'
    origins_value           NUMERIC,                -- origins of ingredients, total bonus/malus ('world')
    origins_epi_value       NUMERIC,                -- part: environmental performance of origin countries
    origins_transportation_value NUMERIC,           -- part: transport ('world')
    packaging_value         NUMERIC,                -- packaging bonus/malus
    production_system_value NUMERIC,                -- production-system labels bonus
    threatened_species_value NUMERIC                -- threatened species (e.g. palm oil) malus
);
-- @@NUTRITION-END@@
