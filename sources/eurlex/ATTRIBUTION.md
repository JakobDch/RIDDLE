# eurlex — attribution & license

- Source: Publications Office of the European Union, Cellar repository
  (SPARQL endpoint `https://publications.europa.eu/webapi/rdf/sparql`),
  the machine channel behind EUR-Lex. Snapshots (`data/snapshot_info.txt`):
  works, metadata, titles, citations and EuroVoc subjects 2026-08-07; typed
  legal relations and the works outside the extract at their other end
  (`act_relation.csv`, `outside_work.csv`) 2026-11-04.
- Content: work-level metadata + citation network only — CELEX/ELI/ECLI
  identifiers, document types, dates, in-force status, English titles, EuroVoc
  subjects, citations and 16 typed legal relations (amendment, repeal, legal
  basis, procedure, …). No full texts (see below).

## License — verified in the original (2026-08-07)

Commission Decision 2011/833/EU of 12 December 2011 on the reuse of
Commission documents (OJ L 330, 14.12.2011, p. 39). Original retrieved via the
Cellar REST API itself:
`http://publications.europa.eu/resource/celex/32011D0833`
(Accept: `application/xhtml+xml`, `Accept-Language: en`; retrieved 2026-08-07).
Verbatim:

> Article 4 (General principle): "All documents shall be available for
> reuse: (a) for commercial or non-commercial purposes under the conditions
> laid down in Article 6; (b) without charge, subject to the provisions laid
> down in Article 9; and (c) without the need to make an individual
> application, unless otherwise provided in Article 7."

> Article 6 (Conditions for reuse): "… (a) the obligation for the reuser
> to acknowledge the source of the documents; (b) the obligation not to
> distort the original meaning or message of the documents; (c) the
> non-liability of the Commission for any consequence stemming from the
> reuse."

> Article 2(1) (Scope): "This Decision applies to public documents
> produced by the Commission or by public and private entities on its behalf:
> (a) which have been published by the Commission or by the Publications
> Office on its behalf through publications, websites or dissemination
> tools; …"

- Attribution (required by Art. 6(2)(a)): "Contains information from
  EUR-Lex / the Cellar repository of the Publications Office of the European
  Union, reused under Commission Decision 2011/833/EU."
- Redistributable in the benchmark with this attribution.

## Why NO full texts

> Article 2(2): "This Decision shall not apply … (b) to documents for
> which the Commission is not in a position to allow their reuse in view of
> intellectual property rights of third parties".

Third-party rights can subsist in document content; the instance data
therefore carries **metadata, identifiers, titles and the citation graph
only**. The IRIs themselves dereference to the official texts.

## Ontology

The deployed ontology `endpoints/eurlex/eurlex_all.ttl` merges two parts:

- `eli.owl` — official ELI ontology v1.5 (European Legislation
  Identifier), retrieved 2026-08-07 from `http://data.europa.eu/eli/ontology`
  (307-redirect to
  `http://publications.europa.eu/resource/distribution/eli/owl/owl/eli.owl`),
  unmodified apart from a source-comment header. Published by the ELI
  Taskforce via the Publications Office → same reuse regime
  (Decision 2011/833/EU).
- `eurlex-ext.ttl` — own minimal extension (namespace `elix:`; 17 terms: a class
  for CJEU decisions, ECLI, Cellar IRI, a class for outside works and 13 Cellar
  relation types that ELI 1.5 does not name, e.g. `elix:implicitly_repeals`).

## Scope of the snapshot (empirically grounded)

Seeds = the six CELEX numbers that occur as BT-01 "Procedure Legal Basis" in
the TED notices (`../ted`, verified against the `ted` database):
`32014L0024` (1512×), `32014L0025` (179×), `32014L0023` (11×),
`32009L0081` (11×), `32007R1370` (8×), `32024R2509` (3×).
Universe = seeds + 1 citation hop (`cdm:work_cites_work`, both directions):
1,887 works (1,546 legislation/other works + 341 CJEU decisions with ECLI).
Citations are kept inside the universe; typed legal relations are not: every
relation of a universe work is kept whatever the other end (in-edges from
outside works for all types except `based_on`), and the 2,713 works outside the
universe at the other end carry identifier, CELEX and English title only
(see `MODELING.md`).

## Cellar API traps

- CELEX literals are typed `^^xsd:string`; plain literals in `VALUES` do
  not match.
- REST content negotiation needs `Accept-Language` — without it the CELEX
  redirect fails with "Invalid content type CONTENT_STREAM … without language".
- RDF/XML retrieval of a work returns the full FRBR tree (Directive
  2014/24/EU = 31.8 MB); the snapshot therefore uses paginated SPARQL SELECTs,
  not bulk REST.
- `cdm:resource_legal_in-force` comes back as `"1"`/`"0"` (xsd:boolean);
  the loader converts to PG BOOLEAN.

## Rebuild from the original source

```bash
python data/fetch_cellar.py     # -> data/*.csv (Cellar SPARQL snapshot)
# or, keeping the 2026-08-07 universe and refetching only the typed relations:
python data/fetch_cellar.py --relations-only
python mapping/load_eurlex.py   # -> PostgreSQL 'eurlex' (34,738 rows)
```
