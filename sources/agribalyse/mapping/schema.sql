-- Agribalyse 3.2 (ADEME), relational target schema for Ontop.
-- Source: three open CSV distributions from data.gouv.fr (Etalab LO 2.0)
--   synthese              14,956 lines x 32 cols  (product x impact category)
--   detail_par_etape      14,963 lines x 131 cols (product x category x life cycle stage)
--   detail_par_ingredient  8,882 lines x 24 cols  (product x ingredient x category)
--
-- The wide tables are a cross product: 20 indicators x 6 life cycle stages
-- produce 120 of the 131 columns. They are unpivoted into long form
-- (product, category, stage, value), which avoids about 100 near-identical
-- ontology properties and makes the data structurally comparable to ../uslci
-- and ../traci (same domain, different method, different language).
--
-- Column names keep the French originals where they are carried over 1:1.

-- Product = one food item with its LCA result
CREATE TABLE agb_product (
    code_agb                     VARCHAR(40)   NOT NULL PRIMARY KEY,
    code_ciqual                  VARCHAR(40),
    groupe_aliment               TEXT,          -- food group (FR)
    sous_groupe_aliment          TEXT,          -- food sub-group (FR)
    nom_produit_francais         TEXT,          -- product name (FR)
    lci_name                     TEXT,          -- process name (English), anchor to LCI data
    code_saison                  VARCHAR(20),
    code_avion                   VARCHAR(20),   -- air-freighted
    livraison                    TEXT,
    approche_emballage           TEXT,
    preparation                  TEXT,
    dqr                          DOUBLE PRECISION,  -- data quality rating (1..5)
    score_unique_ef              DOUBLE PRECISION,  -- aggregated single score
    -- DQR components from the stage file
    dqr_global                   DOUBLE PRECISION,  -- DQR at full precision
    dqr_p                        DOUBLE PRECISION,  -- precision
    dqr_tir                      DOUBLE PRECISION,  -- time representativeness
    dqr_gr                       DOUBLE PRECISION,  -- geographical representativeness
    dqr_ter                      DOUBLE PRECISION   -- technological representativeness
);

CREATE INDEX idx_agb_product_group ON agb_product (groupe_aliment);
CREATE INDEX idx_agb_product_lci   ON agb_product (lci_name);

-- Impact categories of the EF method (unpivoted from the wide columns)
CREATE TABLE agb_impact_category (
    category_code                VARCHAR(60)   NOT NULL PRIMARY KEY,  -- slug
    name_fr                      TEXT,          -- original French column header
    name_en                      TEXT,          -- EF method English name
    unit                         VARCHAR(60)    -- kg CO2 eq, mol H+ eq, ...
);

-- Total impact per product and category
CREATE TABLE agb_product_impact (
    code_agb                     VARCHAR(40)   NOT NULL,
    category_code                VARCHAR(60)   NOT NULL,
    value                        DOUBLE PRECISION,
    PRIMARY KEY (code_agb, category_code)
);

CREATE INDEX idx_agb_impact_cat ON agb_product_impact (category_code);

-- Life cycle stages (unpivoted from detail_par_etape)
CREATE TABLE agb_stage (
    stage_code                   VARCHAR(60)   NOT NULL PRIMARY KEY,
    name_fr                      TEXT,
    name_en                      TEXT
);

CREATE TABLE agb_product_stage_impact (
    code_agb                     VARCHAR(40)   NOT NULL,
    category_code                VARCHAR(60)   NOT NULL,
    stage_code                   VARCHAR(60)   NOT NULL,
    value                        DOUBLE PRECISION,
    PRIMARY KEY (code_agb, category_code, stage_code)
);

CREATE INDEX idx_agb_stage_impact_cat   ON agb_product_stage_impact (category_code);
CREATE INDEX idx_agb_stage_impact_stage ON agb_product_stage_impact (stage_code);

-- Ingredients (from detail_par_ingredient)
CREATE TABLE agb_ingredient (
    code_agb                     VARCHAR(40)   NOT NULL,
    ingredient_seq               INTEGER       NOT NULL,
    ingredient_name              TEXT,
    lci_name                     TEXT,
    score_unique_ef              DOUBLE PRECISION,
    PRIMARY KEY (code_agb, ingredient_seq)
);

CREATE TABLE agb_ingredient_impact (
    code_agb                     VARCHAR(40)   NOT NULL,
    ingredient_seq               INTEGER       NOT NULL,
    category_code                VARCHAR(60)   NOT NULL,
    value                        DOUBLE PRECISION,
    PRIMARY KEY (code_agb, ingredient_seq, category_code)
);
