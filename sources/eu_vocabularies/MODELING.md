# EU Vocabularies — modelling (native store and Ontop variant)

## Two variants of the same graph

| Variant | Role | Engine | Content |
|---|---|---|---|
| Native | catalogue endpoint and federation member | Apache Jena Fuseki (TDB2, dataset `/euvoc`) | the four source files, loaded as RDF (`mapping/load_fuseki.py`) |
| Ontop VKG | relational variant (not in the catalogue) | Ontop 5.4.0 over PostgreSQL | the same triples, from relational tables through R2RML |

Both expose exactly the same graph: 1,758,163 triples, 158,191 distinct subjects,
20,753 `skos:Concept`, 158 `skos:ConceptScheme` (equality evidence below). The Ontop
variant makes the source usable relationally (PostgreSQL + R2RML via Ontop) like every
other source; the catalogue and the federation use the native store, which also supports
SPARQL features Ontop lacks (property paths of variable length, see below).

## Why there is no domain modelling

The source files are already RDF in the official vocabularies of the Publications
Office: SKOS and SKOS-XL for the concepts and labels, Dublin Core, XKOS for the NUTS
levels and correspondence tables, DCAT/LOCN for the GISCO geometry distributions of
NUTS regions, ADMS for the NUTS status, and the authority/euvoc/NUTS namespaces of the
Publications Office. Re-modelling them into tables of our own design and mapping them
back would only add a source of error, so the relational form is a lossless statement
store and the mapping reproduces the published triples one to one.

## Relational schema (`mapping/schema.sql`)

| Table | Rows | One row per |
|---|---:|---|
| `rdf_type` | 158,190 | `rdf:type` statement (`subject`, `class_iri`) |
| `iri_statement` | 327,539 | statement with an IRI or blank-node object (`subject`, `predicate`, `object`) |
| `literal_statement` | 1,272,434 | statement with a literal object (`subject`, `predicate`, `value`, `datatype` or `lang`) |

Every table also records the source vocabulary (`cpv`, `countries`, `nuts`,
`eurovoc`) and whether subject/object are blank nodes. `value` is the lexical form as
published; plain literals carry `xsd:string`, language-tagged literals their tag (134
languages, all lower case and without subtags in the sources). The loader
(`mapping/load_eu_vocabularies_pg.py`) parses the four files with rdflib, checks the
SHA-256 values of `data/DOWNLOAD.md` and the per-file triple counts, and writes the
rows with `COPY` (about 2.5 min, 469 MB database including indexes).

The tables have no primary or unique keys: subjects repeat across rows and
predicates, and the loader writes each triple once. This also keeps Ontop from
deriving functional dependencies from keys, a precondition under which Ontop
undercounts aggregates over predicates produced by several TriplesMaps.

Blank nodes: the country authority table describes 1,224 legacy codes as blank
nodes (`at:MappedCode` with `at:legacy-code`, `dc:source`, `at:affected-table`, reached
through `at:op-mapped-code`; 5,620 triples touch them). They stay blank nodes: the loader
labels each with the SHA-1 of its outgoing statements (unique for all 1,224) and the
mapping emits them with `rr:termType rr:BlankNode`, without skolemisation. The
native store holds them as blank nodes as well (4,396 triples with a blank subject in
both variants).

## Mapping (`endpoints/eu_vocabularies/eu_vocabularies.r2rml.ttl`, generated)

R2RML fixes predicate, datatype and language of an object map as constants; the
sources use 106 predicates besides `rdf:type`, up to 30 datatypes per predicate
(`skos:notation`: `xsd:string` and 29 notation types of the country table such as
`euvoc:ISO_3166_1_ALPHA_2`, `euvoc:TED`) and up to 134 languages (`skos:altLabel`). `mapping/generate_r2rml.py` therefore writes one TriplesMap per
combination that occurs in the tables — 517 TriplesMaps:

- 10 for `rdf:type` (one per class, `rr:class`),
- 41 for IRI or blank-node objects (one per predicate and node kind),
- 466 for literals (one per predicate and datatype, or predicate and language).

Each TriplesMap has a single predicate-object map over an `rr:sqlQuery` that selects
its rows; integer, positive-integer, boolean and date literals are cast to the
corresponding SQL type so that the column type agrees with `rr:datatype` (the lexical
forms in the sources are canonical, so the cast does not change them). Every object
map carries `rr:datatype` or `rr:language`. Subjects and IRI objects are full IRIs
from columns (`rr:column`, no templates).

A predicate with several languages or datatypes is produced by several TriplesMaps on
the same subjects — a pattern under which Ontop can undercount `COUNT`
aggregates. Here the rows of the TriplesMaps are disjoint (different
tag or datatype) and the tables have no keys; `mapping/verify_sparql.py` checks the
untyped and the typed `COUNT(*)` of every predicate and the count of every
(predicate, language) and (predicate, datatype) combination against SQL: all equal.

## Ontology (`endpoints/eu_vocabularies/eu_vocabularies.ttl`, generated)

`mapping/build_ontology.py` declares every class and property that occurs in the data
(10 classes, 38 object, 50 datatype and 13 annotation properties), with labels and
definitions copied from the official vocabularies (SKOS,
SKOS-XL, DCMI terms and elements, DCAT, XKOS, ADMS, LOCN, LexInfo). The axioms of those
files are not carried over: `skos:prefLabel rdfs:subPropertyOf
rdfs:label`, `skos:broader owl:inverseOf skos:narrower`, `skos:topConceptOf
rdfs:subPropertyOf skos:inScheme`, domains and ranges would let Ontop infer triples the
publisher did not state (e.g. 450,000 extra `rdfs:label` values), and the variant must
return the published graph only. Properties with IRI and literal objects (`dct:format`,
`dct:creator`) are annotation properties. The authority/euvoc/NUTS terms have no
machine-readable ontology at their namespace and are declared without definitions.

## Equality with the native store

Ontop 5.4.0 (heap `-Xmx200m`) over PostgreSQL 16 against the native store;
`verify_sparql.py` runs 696 checks.

| Check | Native (Fuseki) | Ontop variant |
|---|---:|---:|
| triples, `COUNT(*) { ?s ?p ?o }` | 1,758,163 | 1,758,163 |
| distinct subjects | 158,191 | 158,191 |
| (predicate, datatype, language, node kinds) groups | 509 groups, all counts equal to the source files | same 509 groups (via the source files and the per-combination checks) |
| class counts (10 classes) | equal | equal |
| untyped and typed `COUNT(*)` per predicate (106) | equal | equal |
| full dump vs. source files | — | 1,752,543 triples without blank nodes identical as RDF terms (datatype, language, lexical form); the 5,620 blank-node triples isomorphic |
| 200 random triples of the Ontop dump, `ASK` | 200/200 present | 200/200 |
| 200 random triples of the native store (random `OFFSET`), `ASK` | — | 200/200 present (199 as exact terms in the dump, 1 blank node) |

## Differences that remain (engine behaviour, not data)

- Variable-length property paths (`skos:broader+`, `skos:broader*`) are not
  supported by Ontop 5.4.0; the native store evaluates them. No block of the benchmark
  uses them; fixed-length paths (`skos:broader/skos:broader`) work in both.
- String ordering (`MIN`, `MAX`, `ORDER BY` on strings) is computed in PostgreSQL by
  Ontop. With the default `en_US.utf8` collation it ignores punctuation and spaces at the
  first level, unlike SPARQL's code-point order; the database is therefore created with
  `LC_COLLATE 'C'` (code-point order for UTF-8) and `LC_CTYPE 'en_US.utf8'` (so `UCASE`
  still upper-cases non-ASCII letters). Measured with the name lookup of all 3,381 NUTS
  regions (`MIN` over the non-upper-case `skos:altLabel`s): with `en_US.utf8`, 9 names
  differed from the native store (e.g. BE100, UKM27: "&" vs "and" variants ordered
  differently); with `C`, all names are identical.
- Comparisons between language-tagged literals (`?n != UCASE(?n)` on `"…"@en`) are a
  type error in Ontop (the filter drops the row) while Fuseki compares the lexical forms.
  Plain (untagged) literals behave the same in both. This concerns lookups over all
  labels. Of the 4,036 NUTS `skos:altLabel` values one is tagged (`"Δωδεκάνησος"@en`,
  EL421); the regions of the benchmark's NUTS name lookups have untagged names only.

## Deployment

Database `euvoc` (created with `LC_COLLATE 'C'`, loaded with
`load_eu_vocabularies_pg.py --port 55432`, about 490 MB), Ontop container
`eu_vocabularies-ontop` with ontology, mapping and properties from
`endpoints/eu_vocabularies/` (network alias `eu-vocabularies-ontop`,
`127.0.0.1:18181`, heap `-Xmx200m`, ~390–460 MB resident; the native store needs
~530 MB). The catalogue and the federation use the native store,
`http://euvoc-fuseki:3030/euvoc/sparql` (`127.0.0.1:18180` on the host).
