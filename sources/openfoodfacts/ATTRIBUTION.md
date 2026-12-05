# Attribution — `openfoodfacts`

## Data

Open Food Facts — collaborative, free and open database of food products
from around the world.

- Source: <https://world.openfoodfacts.org/data>
- Bulk file used: `openfoodfacts-products.jsonl.gz`
  (12,551,401,084 bytes, `Last-Modified: Wed, 29 Jul 2026 06:15:43 GMT`);
  nutrition facts and Eco-Score adjustments from the revision of
  `Last-Modified: Wed, 04 Nov 2026 05:29:09 GMT` (13,372,910,521 bytes, sha256
  `3e60ffdf…7879b0e6`), for the same products
- Licence: Open Database License (ODbL) v1.0 — <https://opendatacommons.org/licenses/odbl/1.0/>
  Individual contents are under the Database Contents License (DbCL) v1.0.
  Product images (not used here) are CC BY-SA.

### ODbL is share-alike — this differs from the rest of the benchmark

Every other dataset in this benchmark is under a permissive or public-domain
licence (CC0, CC BY, Apache-2.0, OGL, Etalab, NLOD). **ODbL is the only
copyleft licence in the collection.** Consequences that must be honoured when
this benchmark is published:

1. Share-alike. A *Derivative Database* built from this data must itself be
   offered under ODbL. The Postgres schema, the loaded tables and any RDF
   materialised from them are derivative databases.
2. Attribution. Any public use must credit Open Food Facts.
3. Keep open. If a derivative database is publicly used, the full database
   or an alteration file must be made available under ODbL.

**Practical rule for the Zenodo upload: the `openfoodfacts` folder must carry
its own ODbL notice and must NOT be folded into a collection-wide licence
statement.** The produced RDF/SQL is a derivative database of an ODbL source.

Note that ODbL covers the *database*; the individual facts are DbCL-licensed and
not themselves restricted.

## Ontologies

GS1 Web Vocabulary — used for the product-passport layer.

- Source: <https://ref.gs1.org/voc/> — file `gs1Voc.ttl` (merged into `endpoints/openfoodfacts/off_all.ttl`)
- Version 1.18, `dct:modified 2026-06-01` (retrieved 2026-07-29)
- Licence: Apache License 2.0 — with an IP disclaimer prepended by GS1 in
  the `schema:license` field: RF/RAND commitments on "Necessary Claims" are
  given only by participants of the relevant GS1 work groups, and GS1
  recommends that implementers conduct their own patent search. The Apache-2.0
  grant covers copyright in the vocabulary itself, which is what is used here.

ORIONT — used for the life-cycle/impact layer. See
`../_shared/oriont/MODELING.md` for licence and provenance; ORIONT comes from
the ORIENTING project (EU H2020) and is bundled locally because its ontology
IRI does not dereference.

## Not used, and why

LIRMM Food Ontology (`http://data.lirmm.fr/ontologies/food#`, CC BY 3.0) is
the vocabulary of Open Food Facts' own RDF export. It is not used:

- the namespace has not resolved for years — LOV records "The ontology is not
  available in the LIRMM server" as of 2019-11-04; the host accepts no
  connections (checked 2026-07-29);
- OFF itself labels the RDF export "an experiment, not actively maintained
  anymore";
- it has 6 classes / 51 properties, almost all nutrient values, and covers
  none of the DPP content (no packaging, no labels, no origin, no brand).

A VKG published against a dead namespace IRI would not be citable.
