-- eurlex (EUR-Lex / Cellar): relational target schema for Ontop.
-- Source: SPARQL snapshot of the Cellar endpoint of the EU Publications
-- Office (data/fetch_cellar.py, snapshot date in data/snapshot_info.txt).
-- Extract: the 6 legal bases (CELEX) from the TED notices
-- + 1 citation hop (cdm:work_cites_work) in both directions.
--
-- The SQL schema keeps the terms of the source (CDM terminology: work,
-- resource_type, celex, ecli, eurovoc). The IRI columns (*_iri) carry the
-- published ELI/Cellar IRIs; there is no own namespace for works.
--
-- work_iri is the subject: the ELI IRI (cdm:resource_legal_eli) where
-- available, otherwise the Cellar work IRI. Court decisions (ECLI present) are
-- in a separate table; the split follows the two identifier systems of the EU
-- (ELI for legislation, ECLI for case law). CELEX sector 6 works without ECLI
-- (INFO_JUDICIAL: OJ notices about proceedings) are publications, not
-- decisions, and go to legal_act.
--
-- No full texts: Art. 2(2)(b) of Decision 2011/833/EU excludes documents
-- with third-party rights. Instance data are metadata, citation network and titles.

-- A non-decision work: legislation (DIR, REG, DEC, TREATY, ...)
-- as well as citing/cited preparatory and communication works of the source
-- (SWD, COMMUNIC, PROP_REG, INFO_JUDICIAL, ...)
CREATE TABLE legal_act (
    work_iri        VARCHAR(200) NOT NULL PRIMARY KEY,  -- ELI IRI, else Cellar IRI
    cellar_iri      VARCHAR(200) NOT NULL,              -- Cellar work IRI
    eli_iri         VARCHAR(200),                       -- cdm:resource_legal_eli
    celex           VARCHAR(40),                        -- cdm:resource_legal_id_celex
    resource_type   VARCHAR(40),                        -- code of the resource-type authority table (DIR, REG, ...)
    date_document   DATE,                               -- cdm:work_date_document
    in_force        BOOLEAN,                            -- cdm:resource_legal_in-force
    is_seed         BOOLEAN NOT NULL DEFAULT FALSE      -- one of the 6 TED legal bases?
);

CREATE INDEX idx_legal_act_celex ON legal_act (celex);
CREATE INDEX idx_legal_act_type  ON legal_act (resource_type);

-- CJEU case law (CELEX sector 6): judgments, orders, Advocate General opinions
CREATE TABLE case_law (
    work_iri        VARCHAR(200) NOT NULL PRIMARY KEY,  -- = Cellar IRI (no ELI IRI)
    cellar_iri      VARCHAR(200) NOT NULL,
    celex           VARCHAR(40),
    ecli            VARCHAR(60),                        -- cdm:case-law_ecli
    resource_type   VARCHAR(40),                        -- JUDG, ORDER, OPIN_AG, ...
    date_document   DATE
);

CREATE INDEX idx_case_law_ecli ON case_law (ecli);

-- English expression (FRBR): carries the title; Cellar expression IRI
CREATE TABLE expression (
    expr_iri        VARCHAR(200) NOT NULL PRIMARY KEY,  -- Cellar expression IRI
    work_iri        VARCHAR(200) NOT NULL,              -- -> legal_act or case_law
    lang            VARCHAR(10)  NOT NULL,              -- 'en' (snapshot EN only)
    title           TEXT
);

CREATE INDEX idx_expression_work ON expression (work_iri);

-- Citation network legislation -> legislation (cdm:work_cites_work,
-- induced subgraph over the universe)
CREATE TABLE work_cites_work (
    citing_iri      VARCHAR(200) NOT NULL,
    cited_iri       VARCHAR(200) NOT NULL,
    PRIMARY KEY (citing_iri, cited_iri)
);

CREATE INDEX idx_wcw_cited ON work_cites_work (cited_iri);

-- Case law cites legislation
CREATE TABLE case_cites_act (
    case_iri        VARCHAR(200) NOT NULL,
    act_iri         VARCHAR(200) NOT NULL,
    PRIMARY KEY (case_iri, act_iri)
);

CREATE INDEX idx_cca_act ON case_cites_act (act_iri);

-- Typed legal relations (cdm:resource_legal_<rel_type>_resource_legal) with at
-- least one end in the universe; the other end is a universe work
-- (legal_act / case_law) or an outside work (outside_work). 16 types:
-- amends, repeals, implicitly_repeals, replaces, derogates, does_deletion_of,
-- does_insertion_of, does_replacement_of, does_repeal_of, based_on, adopts,
-- proposes_to_amend, contains_ep_opinion_on, contains_cor_opinion_on,
-- contains_eesc_opinion_on, influences. Relations snapshot: see
-- data/snapshot_info.txt (relations_snapshot_date).
CREATE TABLE act_relation (
    source_iri      VARCHAR(200) NOT NULL,
    rel_type        VARCHAR(30)  NOT NULL,
    target_iri      VARCHAR(200) NOT NULL,
    PRIMARY KEY (source_iri, rel_type, target_iri)
);

CREATE INDEX idx_rel_type ON act_relation (rel_type);
CREATE INDEX idx_rel_target ON act_relation (target_iri);

-- Works outside the universe at the other end of a typed relation: identifier,
-- CELEX, resource type and English title only (no date, in-force status,
-- citations or EuroVoc). work_iri as in legal_act (ELI IRI, else Cellar IRI).
CREATE TABLE outside_work (
    work_iri        VARCHAR(200) NOT NULL PRIMARY KEY,
    cellar_iri      VARCHAR(200) NOT NULL,
    eli_iri         VARCHAR(200),
    celex           VARCHAR(40),
    resource_type   VARCHAR(40),                        -- smallest code if several (27 works)
    expr_iri        VARCHAR(200),                       -- English expression
    title           TEXT
);

-- EuroVoc subject indexing (cdm:work_is_about_concept_eurovoc);
-- eurovoc_iri links to ../eu_vocabularies
CREATE TABLE act_eurovoc (
    work_iri        VARCHAR(200) NOT NULL,
    eurovoc_iri     VARCHAR(200) NOT NULL,
    PRIMARY KEY (work_iri, eurovoc_iri)
);

CREATE INDEX idx_eurovoc_concept ON act_eurovoc (eurovoc_iri);
