-- uspto: PostgreSQL schema for the PatentsView CPC slice (H01M + B60L)
-- The column names are those of the source (PatentsView g_* tables), so
-- every line in the mapping can be checked against the data dictionary. Only
-- the table names are stripped of the g_ prefix.
--
-- PG folds identifiers to lower case -> everything here is already lower
-- case, and every rr:column in the R2RML uses the same spelling.

-- 1. Patents (g_patent, filtered to the slice patent set)
CREATE TABLE patent (
    patent_id     varchar(20) PRIMARY KEY,
    patent_type   varchar(100),
    patent_date   date,
    patent_title  text,
    wipo_kind     varchar(10),
    num_claims    integer,
    withdrawn     boolean
);

-- 2. Assignees (g_assignee_disambiguated)
-- A row is an assignment (patent x assignee position), not an
-- organisation. The organisation arises in the mapping via assignee_id.
--
-- assignee_type is numeric in the source, but with a leading "1" for
-- partial rights ("12" = US company with part interest) -> varchar, not integer.
CREATE TABLE assignee (
    patent_id          varchar(20) NOT NULL,
    assignee_sequence  integer     NOT NULL,
    assignee_id        varchar(36),
    name_first         varchar(96),
    name_last          varchar(96),
    organization       varchar(256),
    assignee_type      varchar(8),
    location_id        varchar(128),
    -- persistent, already typed helper columns: Ontop optimises away a
    -- ::text in the SELECT, hence materialised.
    -- name_first/name_last are NULL in every row (person names, personal
    -- data: used only transiently to derive is_individual,
    -- see load_uspto.py); assignee_label is NULL for natural persons.
    assignee_label     varchar(256),   -- organisation (NULL for natural persons)
    is_individual      boolean,
    PRIMARY KEY (patent_id, assignee_sequence)
);

-- 2a. Assignee locations (g_location_disambiguated, data/filter_locations.py)
-- Only the locations used by organisation assignee rows (4,212 of the 4,328
-- location ids in `assignee`); locations used only by natural persons are not
-- loaded (personal data). All 9 source columns, empty strings -> NULL.
-- No foreign key from assignee.location_id: individual rows keep their id
-- (opaque, unmapped) but have no row here.
CREATE TABLE location (
    location_id       varchar(128) PRIMARY KEY,
    disambig_city     varchar(128),
    disambig_state    varchar(8),
    disambig_country  varchar(8),
    latitude          double precision,
    longitude         double precision,
    county            varchar(128),
    state_fips        varchar(4),
    county_fips       varchar(8)
);

-- 3. CPC assignments (g_cpc_current)
-- Contains all CPC assignments of the slice patents, not only H01M/B60L
-- (rationale in data/filter_cpc_slice.py).
CREATE TABLE patent_cpc (
    patent_id     varchar(20) NOT NULL,
    cpc_sequence  integer     NOT NULL,
    cpc_section   varchar(10),
    cpc_class     varchar(20),
    cpc_subclass  varchar(20),
    cpc_group     varchar(32),
    cpc_type      varchar(36),
    PRIMARY KEY (patent_id, cpc_sequence)
);

-- 4. CPC concepts (derived from the four code columns)
CREATE TABLE cpc_concept (
    cpc_code      varchar(32) PRIMARY KEY,
    cpc_level     varchar(10) NOT NULL,   -- section | class | subclass | group
    broader_code  varchar(32)             -- NULL only for the sections
);

-- 4a. CPC titles (official CPC Title List 2026.08, data/filter_cpc_titles.py)
-- One row per slice concept whose symbol is in the 2026.08 title list
-- (53,034 of 53,785). title_depth is the dot level of a group (0 = main
-- group); NULL for sections, classes and subclasses. Subgroup titles are
-- verbatim continuations of the next-higher group's title.
CREATE TABLE cpc_title (
    cpc_code      varchar(32) PRIMARY KEY REFERENCES cpc_concept (cpc_code),
    cpc_title     text        NOT NULL,
    title_depth   smallint,
    cpc_version   varchar(10) NOT NULL
);

-- 5. Citation graph (g_us_patent_citation, data/filter_citations.py)
-- Rows whose citing patent is in the slice; citation_patent_id may lie outside
-- the slice (citation target only). Filled by load_uspto.py (or additively
-- by load_uspto.py --add-citations). Source column record_name (name of the first-named
-- inventor of the cited patent, a natural person) is not loaded.
CREATE TABLE patent_citation (
    patent_id          varchar(20) NOT NULL,   -- citing patent (in the slice)
    citation_sequence  bigint      NOT NULL,
    citation_patent_id varchar(20) NOT NULL,   -- cited patent
    citation_date      date,
    wipo_kind          varchar(10),
    citation_category  varchar(64),
    PRIMARY KEY (patent_id, citation_sequence)
);

-- Distinct (citing, cited) pairs for pv:cites, materialised by load_uspto.py
-- (1,758,979 of 1,761,188 rows: a patent can list the same patent twice).
-- Mapped as SELECT DISTINCT, the pairs get a second DISTINCT with
-- CAST(... AS TEXT) from Ontop (no index use: 1-hop 2.5 s, "most cited" 10 s);
-- a table with a primary key is answered from the indexes (0.02-1 s).
CREATE TABLE patent_cites (
    patent_id          varchar(20) NOT NULL,
    citation_patent_id varchar(20) NOT NULL,
    PRIMARY KEY (patent_id, citation_patent_id)
);

-- Indexes
-- Aggregates over template IRIs are expensive, so the join and grouping
-- columns get indexes.
CREATE INDEX idx_assignee_patent    ON assignee (patent_id);
CREATE INDEX idx_assignee_id        ON assignee (assignee_id);
CREATE INDEX idx_assignee_label     ON assignee (assignee_label);
CREATE INDEX idx_patent_cpc_patent  ON patent_cpc (patent_id);
CREATE INDEX idx_patent_cpc_sub     ON patent_cpc (cpc_subclass);
CREATE INDEX idx_patent_cpc_group   ON patent_cpc (cpc_group);
CREATE INDEX idx_cpc_broader        ON cpc_concept (broader_code);
CREATE INDEX idx_cpc_level          ON cpc_concept (cpc_level);
CREATE INDEX idx_patent_date        ON patent (patent_date);
CREATE INDEX idx_assignee_location  ON assignee (location_id);
CREATE INDEX idx_citation_cited     ON patent_citation (citation_patent_id);
CREATE INDEX idx_cites_cited        ON patent_cites (citation_patent_id);
