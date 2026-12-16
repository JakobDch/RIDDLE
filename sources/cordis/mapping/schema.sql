-- cordis (CORDIS Horizon Europe), relational target schema for Ontop.
-- Source: CORDIS bulk of the EU Publications Office (data/fetch_cordis.py,
-- state in data/snapshot_info.txt). Framework programme Horizon Europe (2021-2027).
--
-- The SQL schema keeps the column names of the source (organisationID,
-- nutsCode, ecMaxContribution, euroSciVocCode, ...). PostgreSQL folds unquoted
-- identifiers to lower case, so the columns are lowercase here
-- (organisationid, nutscode, ...) and are referenced like that in the R2RML
-- file.
--
-- Licence filter: the column `objective` (project abstract) is material
-- supplied by beneficiaries and does not fall under the CC BY 4.0 grant of
-- the CORDIS legal notice. It is dropped when the CSVs are produced and does
-- not exist in this schema. Short structured fields (title, acronym,
-- keywords) are kept.
--
-- Numbers: the source delivers an EU decimal comma ("2073781,25"); the loader
-- normalises to a point, the type here is NUMERIC.

-- A funded project (grant agreement). id = grant agreement number.
CREATE TABLE project (
    id                  VARCHAR(20)  NOT NULL PRIMARY KEY,  -- grant agreement no.
    acronym             VARCHAR(200),
    status              VARCHAR(20),          -- SIGNED | CLOSED | TERMINATED
    title               TEXT,
    startdate           DATE,
    enddate             DATE,
    totalcost           NUMERIC(18,2),        -- total cost of the project
    ecmaxcontribution   NUMERIC(18,2),        -- max. EU contribution
    ecsignaturedate     DATE,
    frameworkprogramme  VARCHAR(40),          -- 'HORIZON' throughout
    mastercall          VARCHAR(120),
    subcall             VARCHAR(120),
    fundingscheme       VARCHAR(120),         -- HORIZON-RIA, HORIZON-ERC, ...
    legalbasis          VARCHAR(40),          -- HORIZON.x.y (programme part)
    topics              VARCHAR(120),         -- topic code of the call
    grantdoi            VARCHAR(60),          -- 10.3030/<id>, hard project ID
    rcn                 VARCHAR(20),          -- internal CORDIS number
    keywords            TEXT                  -- short keyword list
);

CREATE INDEX idx_project_status  ON project (status);
CREATE INDEX idx_project_scheme  ON project (fundingscheme);
CREATE INDEX idx_project_lb      ON project (legalbasis);

-- Participation of an organisation in a project.
-- A row is a participation, not an organisation. The same
-- organisation (organisationid = PIC) occurs in many projects; the
-- organisation entity is built in the mapping via the PIC.
CREATE TABLE organization (
    projectid           VARCHAR(20)  NOT NULL,
    organisationid      VARCHAR(20)  NOT NULL,   -- PIC
    vatnumber           VARCHAR(40),
    name                TEXT,
    shortname           TEXT,
    sme                 BOOLEAN,
    activitytype        VARCHAR(10),             -- HES REC PRC PUB OTH
    street              TEXT,
    postcode            VARCHAR(60),
    city                TEXT,
    country             VARCHAR(20),             -- ISO-2; 2 rows carry two
                                             -- countries "DE;HU" (source artefact)
    nutscode            VARCHAR(30),             -- NUTS code; 17 rows carry
                                             -- two codes "DE217;HU312"
    latitude            NUMERIC(12,7),
    longitude           NUMERIC(12,7),
    organizationurl     TEXT,
    rcn                 VARCHAR(20),
    "order"             INTEGER,                 -- order in the consortium
    role                VARCHAR(40),             -- coordinator participant ...
    eccontribution      NUMERIC(18,2),
    netecontribution    NUMERIC(18,2),
    totalcost           NUMERIC(18,2),
    endofparticipation  BOOLEAN,
    active              BOOLEAN
);

CREATE INDEX idx_org_project ON organization (projectid);
CREATE INDEX idx_org_pic     ON organization (organisationid);
CREATE INDEX idx_org_role    ON organization (role);
CREATE INDEX idx_org_nuts    ON organization (nutscode);
CREATE INDEX idx_org_country ON organization (country);

-- euroSciVoc concept. The code is a materialised path ("/23/53/373");
-- broadercode carries the SKOS hierarchy. conceptiri is the official IRI
-- of the concept (http://data.europa.eu/8mn/euroscivoc/<uuid>), resolved
-- via skos:notation against the EURIO knowledge graph, so the VKG mints
-- no concept IRIs of its own.
CREATE TABLE euroscivoc_concept (
    euroscivoccode      VARCHAR(80)  NOT NULL PRIMARY KEY,
    notation            VARCHAR(20)  NOT NULL,   -- last path segment
    title               TEXT,
    broadercode         VARCHAR(80),             -- '' for the 6 roots
    depth               INTEGER,
    conceptiri          VARCHAR(120) NOT NULL
);

CREATE INDEX idx_esv_broader ON euroscivoc_concept (broadercode);
CREATE INDEX idx_esv_nota    ON euroscivoc_concept (notation);

-- Subject indexing project -> euroSciVoc concept
CREATE TABLE project_euroscivoc (
    projectid           VARCHAR(20) NOT NULL,
    euroscivoccode      VARCHAR(80) NOT NULL
);

CREATE INDEX idx_pesv_project ON project_euroscivoc (projectid);
CREATE INDEX idx_pesv_code    ON project_euroscivoc (euroscivoccode);

-- Legal basis / programme part (HORIZON.2.5 = "Climate, Energy and Mobility")
CREATE TABLE legal_basis (
    projectid           VARCHAR(20) NOT NULL,
    legalbasis          VARCHAR(40) NOT NULL,
    title               TEXT,
    uniqueprogrammepart BOOLEAN
);

CREATE INDEX idx_lb_project ON legal_basis (projectid);
CREATE INDEX idx_lb_code    ON legal_basis (legalbasis);

-- Topic of the call under which the project was funded
CREATE TABLE topic (
    projectid           VARCHAR(20)  NOT NULL,
    topic               VARCHAR(120) NOT NULL,
    title               TEXT
);

CREATE INDEX idx_topic_project ON topic (projectid);
CREATE INDEX idx_topic_code    ON topic (topic);

-- Outgoing links (project website, deliverable download, ...)
CREATE TABLE web_link (
    id                  VARCHAR(60) NOT NULL,
    projectid           VARCHAR(20) NOT NULL,
    physurl             TEXT,
    type                VARCHAR(60),   -- projectDeliverable | projectWebsite | ...
    source              VARCHAR(40),
    availablelanguages  VARCHAR(60),
    status              VARCHAR(40)
);

CREATE INDEX idx_wl_project ON web_link (projectid);

-- Publication from a project. doi is cleaned: CORDIS partly enters bare
-- project IDs in this column; only values with the prefix "10." are kept,
-- otherwise NULL (to avoid broken doi.org IRIs).
CREATE TABLE project_publication (
    id                  VARCHAR(60) NOT NULL PRIMARY KEY,
    projectid           VARCHAR(20) NOT NULL,
    title               TEXT,
    ispublishedas       VARCHAR(60),   -- Peer reviewed articles | ...
    authors             TEXT,
    journaltitle        TEXT,
    journalnumber       TEXT,
    publishedpages      VARCHAR(200),
    publishedyear       INTEGER,
    publisher           TEXT,
    issn                VARCHAR(120),
    isbn                VARCHAR(120),
    doi                 VARCHAR(250),
    rcn                 VARCHAR(20)
);

CREATE INDEX idx_pub_project ON project_publication (projectid);
CREATE INDEX idx_pub_doi     ON project_publication (doi);
CREATE INDEX idx_pub_kind    ON project_publication (ispublishedas);

-- Deliverable of a project (source: projectDeliverables.csv from
-- cordis-HORIZONprojectDeliverables-csv.zip, fetched 2026-11-04, file date
-- 2026-10-05). The column `description` (short description supplied by the
-- consortium) is beneficiary material and is dropped in the fetch script, like
-- `objective`. The CSV has no title and no id column; rcn is unique and is the key.
CREATE TABLE deliverable (
    rcn                 INTEGER      NOT NULL PRIMARY KEY,  -- CORDIS Record Control Number
    projectid           VARCHAR(20)  NOT NULL,
    projectacronym      VARCHAR(200),          -- copy of project.acronym
    deliverabletype     VARCHAR(60),           -- 'Documents, reports', 'Data Management Plan', ...
    url                 TEXT,                  -- download link (Participant Portal)
    contentupdatedate   TIMESTAMP,             -- last content update at CORDIS
    collection          VARCHAR(40)            -- constant 'Project deliverable'
);

CREATE INDEX idx_deliv_project ON deliverable (projectid);
CREATE INDEX idx_deliv_type    ON deliverable (deliverabletype);

-- Deliverable type codes as given in the CORDIS field documentation
-- (documentation.zip/DET_fields_description.pdf, "Collection deliverable"):
-- Other (O); Documents, reports (R); Demonstrators, pilots, prototypes (D);
-- Websites, patent fillings, videos etc. (DEC); Open Research Data Pilot (ORDP);
-- Ethics requirements (E); Security (SECURITY); Data management plan (DMP);
-- Data sets, microdata etc. (DATA). label = spelling in the CSV (differs from
-- the documentation in case or comma for DMP, DATA, E); ORDP and SECURITY do
-- not occur in the file.
CREATE TABLE deliverable_type (
    code                VARCHAR(10)  NOT NULL PRIMARY KEY,
    label               VARCHAR(60)  NOT NULL UNIQUE
);

INSERT INTO deliverable_type (code, label) VALUES
    ('O',        'Other'),
    ('R',        'Documents, reports'),
    ('D',        'Demonstrators, pilots, prototypes'),
    ('DEC',      'Websites, patent fillings, videos etc.'),
    ('ORDP',     'Open Research Data Pilot'),
    ('E',        'Ethics Requirements'),
    ('SECURITY', 'Security'),
    ('DMP',      'Data Management Plan'),
    ('DATA',     'Data sets, microdata, etc');
