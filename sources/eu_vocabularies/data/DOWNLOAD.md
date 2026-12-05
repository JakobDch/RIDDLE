# Download

All four files come from the EU Publications Office (EU Vocabularies, CC BY 4.0).
op.europa.eu portal pages are rendered by JavaScript, so the stable download route is
the CELLAR item of the versioned distribution. Unversioned "stable" distribution URLs
can redirect to old revisions: always check the version in the dataset metadata
(`http://publications.europa.eu/resource/dataset/{cpv|nuts|country|eurovoc}`, RDF).

| File in `data/` | Vocabulary, distribution, version | Source URL | Size (B) | SHA-256 | Triples |
|---|---|---|---:|---|---:|
| `cpv-skos-core.rdf` | CPV 2008 main vocabulary, SKOS core, 20260520-0 (no supplementary vocabulary) | https://publications.europa.eu/resource/cellar/5a2097dc-5453-11f1-b3e2-01aa75ed71a1.0001.03/DOC_1 | 30,596,928 | `d0ad0d33441ed60e61805b83e18f9d3e497ed498b1fc8f012f9a91809238b6f9` | 264,759 |
| `countries-skos.rdf` | Country authority table, SKOS core, 20260617-0 (`owl:versionInfo` in the file) | https://publications.europa.eu/resource/distribution/country/rdf/skos_core/countries-skos.rdf (unversioned URL; check the version) | 3,055,474 | `d9eb83c4fb2a63ba0443e9e358035d829d0a809a91ef778508c4018d4ba01723` | 40,018 |
| `nuts-skos-ap-eu-20260701-0.rdf` | NUTS, SKOS-AP-EU, 20260701-0 (all NUTS versions 1999–2024 in one file) | https://publications.europa.eu/resource/cellar/7d2cf5d6-755e-11f1-bf5e-01aa75ed71a1.0001.01/DOC_1 | 114,545,496 | `f1cab7f9e35851616e916bf127e273b1a801a7f310380e2b7fc080284931d635` | 929,293 |
| `eurovoc-skos-core-20260708-0.zip` | EuroVoc, SKOS core (concepts), 20260708-0; one member `eurovoc_in_skos_core_concepts.rdf` (60,691,531 B) | https://publications.europa.eu/resource/cellar/1d2b5de9-7b74-11f1-bf5e-01aa75ed71a1.0001.04/DOC_1 | 8,769,552 | `26288b340e5f885dc37527691960455497084276144d6814e82642d47dd82057` | 524,093 |

Retrieved: CPV and countries 2026-07-27, NUTS and EuroVoc 2026-11-04.

## Choice of distribution

- NUTS: the release is published as SKOS-AP-EU, SKOS-XL and GC (Genericode); there is
  no plain SKOS-core manifestation. SKOS-AP-EU is the richest form: one concept per code
  (`http://data.europa.eu/nuts/code/{code}`, version-independent IRI), membership in the
  version schemes `http://data.europa.eu/nuts/scheme/{1999,2003,…,2021,2024}` and in
  `http://data.europa.eu/nuts`, `owl:versionInfo` per valid version, `adms:status`
  CURRENT/DEPRECATED, `dct:replaces`/`dct:isReplacedBy`, levels, typologies and links
  to GISCO geometries. `skos:prefLabel` carries the code and the name ("DE11 Stuttgart",
  no language tag); the bare name is a `skos:altLabel`.
- EuroVoc: the release has eight ZIP items (DOC_1..DOC_8 of manifestation
  `.0001.01`, alignments and other formats), a SKOS-AP-ACT, a SKOS-core, a Turtle, an
  IMMC and a DTD manifestation. Only the SKOS-core item is loaded: it holds all
  7,536 concepts and 129 concept schemes (domains, microthesauri) with `skos:prefLabel`,
  `altLabel`, `definition`, `scopeNote`, `broader`/`narrower`, `related`,
  `inScheme`/`topConceptOf` and `notation`, which is all a question about the subject of
  a legal act needs. The alignment files (EuroVoc to other thesauri) are not loaded.
- CPV: SKOS core of the main vocabulary only (9,454 codes); the supplementary
  vocabulary (alphanumeric codes such as "AA01") is not in this distribution.

## CELLAR lookup

Items of a version can be listed via the CELLAR SPARQL endpoint
(`https://publications.europa.eu/webapi/rdf/sparql`):

```sparql
PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT ?man ?type ?item WHERE {
  ?exp cdm:expression_belongs_to_work <http://publications.europa.eu/resource/cellar/{work-id}> .
  ?man cdm:manifestation_manifests_expression ?exp .
  OPTIONAL { ?man cdm:manifestation_type ?type }
  OPTIONAL { ?item cdm:item_belongs_to_manifestation ?man } }
```

Loading into Fuseki: `../mapping/load_fuseki.py`; into PostgreSQL: `../mapping/load_eu_vocabularies_pg.py` (both check the SHA-256 values above).
