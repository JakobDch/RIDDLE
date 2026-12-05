-- DVF: the built units (locaux) as rows of their own
-- The source has no identifier for a built unit (house, flat, outbuilding,
-- commercial premises): a unit appears once per land-use row of its parcel, so
-- the rows of dvf_disposition repeat it. The count per mutation
-- (dvf_mutation.n_locaux, load_dvf.unit_stats) removes the repetition; these
-- tables state the units themselves, so that a question about them ("how many
-- houses and flats with more than three rooms were sold") need not count rows.
--
-- These two tables state the units with the same rule as load_dvf.unit_stats:
--   unit key      (mutation, disposition number, parcel, type, built area, rooms,
--                  volume, lots 1-5)
--   land-use row  (land-use code, special land-use code, land area)
--   Per unit key the largest multiplicity across the land-use rows counts: the
--   n-th row of every land-use row of a key is the n-th unit of that key.
--
--   dvf_built_unit              one row per unit       -> dvf:BuiltUnit
--   dvf_disposition_built_unit  source row -> its unit -> dvf:concernsBuiltUnit
--
-- Derived tables: rerun this file after every reload of dvf_disposition.
-- Check at the end: units per mutation = dvf_mutation.n_locaux.
--   psql -v ON_ERROR_STOP=1 -d dvf -f built_units.sql
BEGIN;

DROP TABLE IF EXISTS dvf_disposition_built_unit;
DROP TABLE IF EXISTS dvf_built_unit;

CREATE TABLE dvf_disposition_built_unit AS
WITH lots AS (
    SELECT ligne_id,
           string_agg(lot_seq::text || ':' || lot_numero, '|' ORDER BY lot_seq) AS lots
    FROM dvf_disposition_lot
    GROUP BY ligne_id
), r AS (
    SELECT d.ligne_id, d.id_mutation, d.numero_disposition, d.id_parcelle, d.code_type_local,
           d.surface_reelle_bati, d.nombre_pieces_principales, t.numero_volume, l.lots,
           row_number() OVER (
               PARTITION BY d.id_mutation, d.numero_disposition, d.id_parcelle, d.code_type_local,
                            d.surface_reelle_bati, d.nombre_pieces_principales, t.numero_volume, l.lots,
                            d.code_nature_culture, t.code_nature_culture_speciale, d.surface_terrain
               ORDER BY d.ligne_id) AS copy_no
    FROM dvf_disposition d
    LEFT JOIN dvf_disposition_detail t ON t.ligne_id = d.ligne_id
    LEFT JOIN lots l ON l.ligne_id = d.ligne_id
    WHERE d.code_type_local IS NOT NULL
), u AS (
    SELECT r.*,
           dense_rank() OVER (
               PARTITION BY id_mutation
               ORDER BY numero_disposition, id_parcelle, code_type_local, surface_reelle_bati,
                        nombre_pieces_principales, numero_volume, lots, copy_no) AS unit_no
    FROM r
)
SELECT ligne_id,
       id_mutation || '-' || unit_no AS unit_id,
       id_mutation, id_parcelle, code_type_local, surface_reelle_bati, nombre_pieces_principales
FROM u;

CREATE TABLE dvf_built_unit AS
SELECT DISTINCT ON (unit_id)
       unit_id, id_mutation, id_parcelle, code_type_local, surface_reelle_bati, nombre_pieces_principales
FROM dvf_disposition_built_unit
ORDER BY unit_id, ligne_id;

ALTER TABLE dvf_built_unit ALTER COLUMN unit_id SET NOT NULL;
ALTER TABLE dvf_built_unit ADD PRIMARY KEY (unit_id);
ALTER TABLE dvf_built_unit ALTER COLUMN id_mutation SET NOT NULL;
ALTER TABLE dvf_built_unit ALTER COLUMN code_type_local SET NOT NULL;
ALTER TABLE dvf_built_unit
    ADD CONSTRAINT dvf_built_unit_mutation_fk FOREIGN KEY (id_mutation) REFERENCES dvf_mutation (id_mutation);
CREATE INDEX idx_dvf_unit_mutation  ON dvf_built_unit (id_mutation);
CREATE INDEX idx_dvf_unit_parcelle  ON dvf_built_unit (id_parcelle);
CREATE INDEX idx_dvf_unit_typelocal ON dvf_built_unit (code_type_local);

ALTER TABLE dvf_disposition_built_unit
    DROP COLUMN id_mutation, DROP COLUMN id_parcelle, DROP COLUMN code_type_local,
    DROP COLUMN surface_reelle_bati, DROP COLUMN nombre_pieces_principales;
ALTER TABLE dvf_disposition_built_unit ALTER COLUMN unit_id SET NOT NULL;
ALTER TABLE dvf_disposition_built_unit ADD PRIMARY KEY (ligne_id);
ALTER TABLE dvf_disposition_built_unit
    ADD CONSTRAINT dvf_disposition_built_unit_unit_fk FOREIGN KEY (unit_id) REFERENCES dvf_built_unit (unit_id);
CREATE INDEX idx_dvf_disp_unit ON dvf_disposition_built_unit (unit_id);

ANALYZE dvf_built_unit;
ANALYZE dvf_disposition_built_unit;

COMMIT;

-- Checks (read only)
SELECT 'built units' AS what, count(*) AS n FROM dvf_built_unit
UNION ALL SELECT 'rows with a unit', count(*) FROM dvf_disposition_built_unit
UNION ALL SELECT 'sum of dvf_mutation.n_locaux', sum(n_locaux) FROM dvf_mutation
UNION ALL SELECT 'mutations whose unit count differs from n_locaux', count(*)
          FROM dvf_mutation m
          LEFT JOIN (SELECT id_mutation, count(*) AS n FROM dvf_built_unit GROUP BY id_mutation) b USING (id_mutation)
          WHERE m.n_locaux <> coalesce(b.n, 0);
