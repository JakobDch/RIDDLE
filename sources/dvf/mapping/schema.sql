-- DVF — Demandes de valeurs foncieres geolocalisees (FR, DGFiP / Etalab)
--
-- Column names are the original names of the source (valeur_fonciere,
-- code_commune, id_parcelle ...); translation happens only in the ontology
-- and R2RML.
--
-- A mutation (= one notarial transaction, id_mutation) appears in the source
-- as n rows (dispositions x parcels x local units), and valeur_fonciere is
-- repeated on every row. Measured (year 2023, 3,817,426 rows):
--   distinct mutations .............. 1,361,455   (2.80 rows per mutation)
--   mutations with >1 price .................. 0   (price is constant per mutation)
--   SUM(valeur_fonciere) over rows .......... 2,359,728,802,232 EUR
--   SUM over mutations ........................ 316,081,704,649 EUR
--   ratio ............................................. 7.47x
--
-- The row structure is kept: "price of a mutation" and "sum of the rows" are
-- two readings of the same question.
--   * dvf_mutation      = one row per mutation (price once)
--   * dvf_disposition   = the raw rows (price repeated)
-- Both are mapped; MODELING.md documents the difference.

DROP TABLE IF EXISTS dvf_disposition_lot    CASCADE;
DROP TABLE IF EXISTS dvf_disposition_detail CASCADE;
DROP TABLE IF EXISTS dvf_disposition   CASCADE;
DROP TABLE IF EXISTS dvf_mutation      CASCADE;
DROP TABLE IF EXISTS dvf_nature_mutation CASCADE;
DROP TABLE IF EXISTS dvf_type_local    CASCADE;
DROP TABLE IF EXISTS dvf_departement   CASCADE;

-- Code lists (mapped as SKOS concept schemes)
CREATE TABLE dvf_nature_mutation (
    nature_mutation  text PRIMARY KEY,   -- Vente, Echange, Adjudication, ...
    label_fr         text NOT NULL,
    label_en         text NOT NULL
);

CREATE TABLE dvf_type_local (
    code_type_local  text PRIMARY KEY,   -- 1..4
    type_local       text NOT NULL,      -- Maison, Appartement, ...
    label_en         text NOT NULL
);

-- Département -> NUTS3. Static bridge, source: GISCO NUTS 2021.
-- FR-NUTS3 == département (1:1), hence exactly 101 rows for all of FR.
CREATE TABLE dvf_departement (
    code_departement text PRIMARY KEY,   -- '01'..'95', '2A','2B', '971'..'974'
    nuts3_code       text NOT NULL,      -- FR101 ... (NUTS 2021)
    nuts3_name       text NOT NULL,
    nuts1_code       text NOT NULL
);

-- The mutation: one transaction, one price.
CREATE TABLE dvf_mutation (
    id_mutation        text PRIMARY KEY,
    date_mutation      date NOT NULL,
    nature_mutation    text,
    valeur_fonciere    numeric(14,2),    -- once, not per row
    -- Context of the mutation (derived from the first row; a mutation can
    -- in theory touch several communes -> n_communes counts that)
    code_departement   text,
    code_commune       text,
    nom_commune        text,
    code_postal        text,
    annee              smallint NOT NULL,   -- year of the source file
    -- Counts that make the row repetition measurable
    n_lignes           integer NOT NULL,    -- how many raw rows
    n_parcelles        integer NOT NULL,
    n_locaux           integer NOT NULL,    -- local units, not local-unit rows (see below)
    n_communes         integer NOT NULL,
    surface_terrain_totale  numeric(14,2), -- sum over distinct parcels
    surface_reelle_bati_totale numeric(14,2) -- once per local unit (see below)
    -- In the source a local unit appears once per land-use row (nature_culture)
    -- of its parcel. n_locaux / surface_reelle_bati_totale therefore count, per
    -- local-unit key (disposition, parcel, type, area, rooms, volume, lots),
    -- the largest multiplicity across the land-use rows, not the rows
    -- (see load_dvf.unit_stats).
);

-- The raw row ("disposition"): price repeated on every row.
CREATE TABLE dvf_disposition (
    ligne_id           bigserial PRIMARY KEY,  -- source has no row key
    id_mutation        text NOT NULL,
    numero_disposition text,
    date_mutation      date,
    nature_mutation    text,
    valeur_fonciere    numeric(14,2),   -- repeated per row, as in the source
    code_postal        text,
    code_commune       text,
    nom_commune        text,
    code_departement   text,
    id_parcelle        text,            -- 14-character cadastral key
    nombre_lots        integer,
    code_type_local    text,
    type_local         text,
    surface_reelle_bati numeric(12,2),
    nombre_pieces_principales integer,
    code_nature_culture text,
    nature_culture     text,
    surface_terrain    numeric(14,2),
    longitude          double precision,
    latitude           double precision,
    annee              smallint NOT NULL
);

-- Further source columns per raw row, key ligne_id. Side tables instead of
-- extra columns: they can be loaded without rewriting the 7.3-million-row
-- table; a full reload fills them identically.
CREATE TABLE dvf_disposition_detail (
    ligne_id                     bigint PRIMARY KEY,   -- = dvf_disposition.ligne_id
    adresse_numero               text,
    adresse_suffixe              text,
    adresse_nom_voie             text,
    adresse_code_voie            text,                 -- FANTOIR/RIVOLI
    ancien_code_commune          text,
    ancien_nom_commune           text,
    ancien_id_parcelle           text,
    numero_volume                text,
    code_nature_culture_speciale text,
    nature_culture_speciale      text
);

-- Co-ownership lots: lot1..lot5_numero/_surface_carrez, one row per lot.
-- The lot list belongs to disposition x parcel and repeats on every
-- local-unit row of that parcel.
CREATE TABLE dvf_disposition_lot (
    ligne_id        bigint   NOT NULL,
    lot_seq         smallint NOT NULL,
    id_parcelle     text     NOT NULL,
    lot_numero      text     NOT NULL,
    surface_carrez  numeric(12,2),
    PRIMARY KEY (ligne_id, lot_seq)
);
CREATE INDEX idx_dvf_lot_parcel ON dvf_disposition_lot (id_parcelle, lot_numero);

-- Indexes. Aggregates over template IRIs are expensive otherwise.
CREATE INDEX idx_dvf_disp_mutation  ON dvf_disposition (id_mutation);
CREATE INDEX idx_dvf_disp_dep       ON dvf_disposition (code_departement);
CREATE INDEX idx_dvf_disp_parcelle  ON dvf_disposition (id_parcelle);
CREATE INDEX idx_dvf_disp_typelocal ON dvf_disposition (code_type_local);
CREATE INDEX idx_dvf_disp_annee     ON dvf_disposition (annee);
CREATE INDEX idx_dvf_disp_geo       ON dvf_disposition (longitude, latitude)
    WHERE longitude IS NOT NULL;

CREATE INDEX idx_dvf_mut_dep     ON dvf_mutation (code_departement);
CREATE INDEX idx_dvf_mut_annee   ON dvf_mutation (annee);
CREATE INDEX idx_dvf_mut_nature  ON dvf_mutation (nature_mutation);
CREATE INDEX idx_dvf_mut_date    ON dvf_mutation (date_mutation);
CREATE INDEX idx_dvf_mut_commune ON dvf_mutation (code_commune);
