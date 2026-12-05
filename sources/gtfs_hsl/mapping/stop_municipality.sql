-- HSL: the municipality of a stop.
-- The feed has no field for the municipality of a stop. It is in the stop code:
-- HSL puts one or two letters for the municipality in front of the four digits
-- (H0016, E1234, Ka0101). This script puts that convention into the data, so a
-- question about the stops "in Helsinki" or "in Kauniainen" can be answered
-- from the graph.
--
--   stop_code_municipality  letters of the stop code -> municipality
--   stop_municipality       stop -> municipality       -> gtfsx:municipality
--
-- Where the names come from: every stop point was placed in the municipality whose
-- area contains its coordinates (Statistics Finland, municipal boundaries
-- 1:1,000,000, WFS layer tilastointialueet:kunta1000k at geo.stat.fi, retrieved
-- 2026-11-13); per letter prefix the municipality that holds its stops is named.
-- Share of the stop points of a prefix that lie in the named municipality:
--   H 99.1 %, E 98.8 %, V 99.9 %, Ki 100 %, Si 99.6 %, Tu 94.5 %, So 97.8 %,
--   Ke 99.4 %, Jä 99.2 %, Pn 100 %, Ka 100 %, Mä 100 %, Po 100 %, Nu 100 %,
--   As 100 %, Hy 100 %, Ri 100 %, La 2 of 4 (the other two in Orimattila).
-- The rest lie at a boundary (generalised geometry, piers) or are stops HSL numbers
-- with a neighbouring municipality. The municipality given is HSL's own assignment
-- by the stop code, not the result of the spatial join.
-- A stop has a municipality when it has a stop code: the 8,262 stop points; the 122
-- stations have no code and none.
--   psql -v ON_ERROR_STOP=1 -d gtfs_hsl -f stop_municipality.sql
BEGIN;

DROP VIEW IF EXISTS stop_municipality;
DROP TABLE IF EXISTS stop_code_municipality;

CREATE TABLE stop_code_municipality (
    prefix          text PRIMARY KEY,   -- the letters in front of the digits of a stop code
    municipality    text NOT NULL,      -- Finnish name
    municipality_sv text NOT NULL       -- Swedish name
);

INSERT INTO stop_code_municipality (prefix, municipality, municipality_sv) VALUES
    ('H',  'Helsinki',    'Helsingfors'),
    ('E',  'Espoo',       'Esbo'),
    ('V',  'Vantaa',      'Vanda'),
    ('Ka', 'Kauniainen',  'Grankulla'),
    ('Ki', 'Kirkkonummi', 'Kyrkslätt'),
    ('Si', 'Sipoo',       'Sibbo'),
    ('So', 'Siuntio',     'Sjundeå'),
    ('Tu', 'Tuusula',     'Tusby'),
    ('Ke', 'Kerava',      'Kervo'),
    ('Jä', 'Järvenpää',   'Träskända'),
    ('Pn', 'Pornainen',   'Borgnäs'),
    ('Mä', 'Mäntsälä',    'Mäntsälä'),
    ('Po', 'Porvoo',      'Borgå'),
    ('Nu', 'Nurmijärvi',  'Nurmijärvi'),
    ('As', 'Askola',      'Askola'),
    ('La', 'Lahti',       'Lahtis'),
    ('Hy', 'Hyvinkää',    'Hyvinge'),
    ('Ri', 'Riihimäki',   'Riihimäki');

CREATE VIEW stop_municipality AS
SELECT s.stop_id, m.municipality
FROM stops s
JOIN stop_code_municipality m ON m.prefix = substring(s.stop_code from '^[^0-9]*')
WHERE s.stop_code IS NOT NULL;

COMMIT;

-- Checks (read only)
SELECT 'stops with a code' AS what, count(*)::text AS n FROM stops WHERE stop_code IS NOT NULL
UNION ALL SELECT 'stops with a municipality', count(*)::text FROM stop_municipality
UNION ALL SELECT 'Helsinki / Espoo / Kauniainen',
                 (SELECT count(*) FROM stop_municipality WHERE municipality = 'Helsinki')::text || ' / ' ||
                 (SELECT count(*) FROM stop_municipality WHERE municipality = 'Espoo')::text || ' / ' ||
                 (SELECT count(*) FROM stop_municipality WHERE municipality = 'Kauniainen')::text;
