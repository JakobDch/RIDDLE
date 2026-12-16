# chinook — Modelling

## Source

Chinook (digital media shop), Postgres port. 11 tables, 64 columns,
15,607 rows. Licence MIT.

## The hierarchy case

`employee.reports_to` is a genuine self-reference, three levels deep in the
data:

```
Level 1: Andrew Adams (General Manager)
Level 2: Nancy Edwards, Michael Mitchell
Level 3: Jane Peacock, Margaret Park, Steve Johnson, Robert King, Laura Callahan
```

No other dataset of the benchmark has this query type. In addition there is an
M:N case (`playlist_track`, 8,715 assignments) and an anti-join case: 4 of the
18 playlists are empty, and `reports_to` is NULL
for the General Manager; this gap makes the root findable.

## Ontology: own vocabulary instead of the Music Ontology

The Music Ontology (`mo:`) is the obvious candidate for the domain and covers
track, record, MusicArtist, genre and release well
(92 classes, 130 ObjectProperties, 35 DatatypeProperties). Technically it works with
Ontop: after removing 8 `owl:imports` it runs without error and returns 3,503 `mo:Track`.

It is not used, for two reasons:

1. No licence. The namespace `http://purl.org/ontology/mo/` returns 503. The GitHub repository
`motools/musicontology` has no licence field (`license: null` via the
GitHub API), no LICENSE file and no note in the README. The "License" hits
inside the file are a property for describing music licences (`mo:licence`),
not the licence of the ontology. Without a licence statement,
statutory copyright applies, i.e. all rights reserved.

2. Namespace not served. With a 503 the terms are not dereferenceable. For
a published, reproducible benchmark that is a problem regardless of the
licence.

Instead, the dataset uses an own vocabulary (10 classes, 10 ObjectProperties,
23 DatatypeProperties) with `rdfs:seeAlso` to `mo:` and schema.org. The
reference remains documented and machine-readable, without a licence or
availability risk. The same pattern is used for the FHIR alignment in
`../synthea` and the schema.org alignment in `../adventureworks`.

W3C org is imported (W3C Software and Document License, also used in
`../adventureworks`). `ch:reportsTo` is declared as
`rdfs:subPropertyOf org:reportsTo`, so that the hierarchy is also queryable via
the W3C vocabulary; both return 7 edges.

## Ontop does not evaluate transitive property paths

The obvious query for this dataset

```sparql
?e ch:reportsTo+ ?boss     # "who reports indirectly to X?"
```

is rejected by Ontop:

```
OntopUnsupportedInputQueryException: Unsupported arbitrary length path
```

This is a limit of the VKG approach as implemented in Ontop: paths of arbitrary length would have to be translated into
recursive SQL, which the SPARQL→SQL translation does not provide. A native triple
store evaluates such paths, the VKG does not.

Transitive questions are answered via the VKG
with a fixed depth. With three hierarchy levels an expansion over two steps
suffices (as in the verification, 5 hits == SQL). Benchmark queries therefore
contain no property paths of variable length. This applies to every recursive
structure in the benchmark, including the four-level bill of materials in
`../adventureworks`.

## Further observations

- `ch:hasTrack` has no `rdfs:domain`. The property comes
  from two sources: `invoice_line` (2,240) and `playlist_track` (8,715), 10,955
  together. Two domains would be a conjunction in OWL: every InvoiceLine would
  also be a playlist.
- `playlist_track` gets no class of its own. A pure M:N table, therefore
  mapped as an edge instead of as a reified resource. Unlike in
  `adventureworks`, where link tables with additional attributes (quantity,
  price) need classes of their own.
- IRI segments are prefix-free through the `/id/` separator, so that e.g.
  `.../address/` does not also match `.../addresstype/1` (cf. `../adventureworks`).

## Verification

`mapping/verify_sparql.py`, endpoint `http://127.0.0.1:18103/sparql`, 31 checks:

```
Track 3,503 · InvoiceLine 2,240 · Employee 8 · Customer 59
hasTrack 10,955 (invoice_line + playlist_track)
reportsTo 7 edges · root 1 · org:reportsTo 7 (inferred)
Playlists with tracks 14 · empty playlists 4
Revenue USA 523.06 == SQL
artists sold across 5 joins: 165 == SQL
```

## Notes

- Leakage. Chinook is a textbook classic; LLMs know the schema well. Answers
  to benchmark questions must come from the data, not from remembered examples.

## Reproduction

```bash
psql -d chinook -f chinook_postgres.sql
python mapping/verify_sparql.py      # 31 checks
```

## Modelling rationale kept out of the ontology

The ontology itself carries neutral definitions only. The notes below record modelling rationale that is kept out of the served ontology so that it is not visible to a system under evaluation. Subject IRIs are given in full.

- `https://chinook.example.org/ontology#hasTrack` (`endpoints/chinook/chinook_all.ttl`): no domain, because both InvoiceLine and Playlist reference tracks.
