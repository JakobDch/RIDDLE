-- EU Vocabularies (CPV, countries, NUTS, EuroVoc) — relational schema for Ontop
-- The four source files are RDF already (SKOS, SKOS-XL, Dublin Core, XKOS,
-- DCAT, LOCN, ADMS and the Publications Office authority/euvoc vocabularies).
-- The relational form is therefore a lossless statement store split by object
-- kind, so that the R2RML mapping can give every predicate its exact datatype
-- or language tag:
--
--   rdf_type           one row per rdf:type statement          (class IRI)
--   iri_statement      one row per statement with an IRI or blank-node object
--   literal_statement  one row per statement with a literal object
--                      (lexical form + datatype, or lexical form + language)
--
-- Every row is one RDF triple of the source files; the union of the three
-- tables is exactly the source graph (1,758,163 triples, see README).
--
-- Blank nodes: the country authority table describes 1,224 legacy codes as
-- blank nodes (class `at:MappedCode`, reached through `at:op-mapped-code`).
-- They stay blank nodes: the loader gives each one a stable label (`*_is_bnode`
-- = true) and the mapping emits them with rr:termType rr:BlankNode.
--
-- No primary keys or unique constraints on purpose: subjects repeat across
-- rows and predicates, and the loader already writes each triple once (RDF set
-- semantics). Indexes support the access paths of the mapping (by predicate /
-- class) and lookups by subject or object IRI.
--
-- Load: mapping/load_eu_vocabularies_pg.py (parses the files, COPY).

DROP TABLE IF EXISTS rdf_type;
DROP TABLE IF EXISTS iri_statement;
DROP TABLE IF EXISTS literal_statement;

-- rdf:type statements: subject is an IRI or a blank-node label
CREATE TABLE rdf_type (
    subject           TEXT    NOT NULL,
    subject_is_bnode  BOOLEAN NOT NULL,
    class_iri         TEXT    NOT NULL,
    vocabulary        TEXT    NOT NULL       -- cpv | countries | nuts | eurovoc
);

-- statements whose object is a resource (IRI or blank node), except rdf:type
CREATE TABLE iri_statement (
    subject           TEXT    NOT NULL,
    subject_is_bnode  BOOLEAN NOT NULL,
    predicate         TEXT    NOT NULL,
    object            TEXT    NOT NULL,
    object_is_bnode   BOOLEAN NOT NULL,
    vocabulary        TEXT    NOT NULL
);

-- statements whose object is a literal.
-- Exactly one of datatype / lang is set:
--   lang      language tag of an rdf:langString literal (lower case, e.g. 'de')
--   datatype  datatype IRI otherwise; plain literals carry xsd:string
-- `value` is the lexical form exactly as in the source file.
CREATE TABLE literal_statement (
    subject           TEXT    NOT NULL,
    subject_is_bnode  BOOLEAN NOT NULL,
    predicate         TEXT    NOT NULL,
    value             TEXT    NOT NULL,
    datatype          TEXT,
    lang              TEXT,
    vocabulary        TEXT    NOT NULL,
    CHECK ((datatype IS NULL) <> (lang IS NULL))
);

-- Indexes (created by the loader after COPY; listed here for reference)
-- @indexes
CREATE INDEX rdf_type_class_idx      ON rdf_type (class_iri, subject);
CREATE INDEX rdf_type_subject_idx    ON rdf_type (subject);
CREATE INDEX iri_statement_p_s_idx   ON iri_statement (predicate, subject);
CREATE INDEX iri_statement_p_o_idx   ON iri_statement (predicate, object);
CREATE INDEX iri_statement_s_idx     ON iri_statement (subject);
CREATE INDEX literal_statement_p_idx ON literal_statement (predicate, datatype, lang);
CREATE INDEX literal_statement_s_idx ON literal_statement (subject, predicate);
