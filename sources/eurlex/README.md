# eurlex — EU legal acts + citation network (EUR-Lex/Cellar)

Metadata and citation extract of the Cellar repository of the EU Publications
Office: the 6 legal bases of the TED notices plus one citation hop in both
directions. 34,738 rows in 8 tables (1,887 works, 341 of them CJEU
decisions with ECLI, plus 2,713 works outside the extract that are only the
other end of a typed legal relation).

The dataset closes the chain procurement → law → case law:
TED notice —`legal_basis` (CELEX)→ directive —`eli:cites`/`eli:amends`→
legal acts —cited by→ CJEU judgment (ECLI); EuroVoc concepts bind to
[`eu_vocabularies`](../eu_vocabularies/).

## Contents

| Artefact | Content |
|---|---|
| `data/` | `fetch_cellar.py` (Cellar SPARQL; writes the 8 CSVs) and `snapshot_info.txt`: works, citations, titles, EuroVoc retrieved 2026-08-07; `act_relation.csv` + `outside_work.csv` retrieved 2026-11-04 |
| `endpoints/eurlex/eurlex_all.ttl` | ontology: official ELI ontology v1.5, unmodified + the extension `eurlex-ext` (17 terms, namespace `elix:`) |
| `endpoints/eurlex/eurlex.r2rml.ttl` | R2RML mapping (29 TriplesMaps) |
| `mapping/` | `schema.sql` (8 tables), `load_eurlex.py`, `verify_sparql.py` (52 checks); modelling notes in [MODELING.md](MODELING.md) |

Endpoint: container `eurlex-ontop` (Ontop 5.4.0), `127.0.0.1:18131`, database
`eurlex`.

## Tables

| Table | Rows | Content |
|---|---:|---|
| `legal_act` | 1,546 | legislation + other works (DIR, REG, DEC, TREATY, SWD, COMMUNIC, …) |
| `case_law` | 341 | CJEU decisions with ECLI (JUDG 186, OPIN_AG 104, ORDER 50, OPIN_JUR 1) |
| `expression` | 1,855 | English FRBR expression (title), genuine Cellar expression IRIs |
| `work_cites_work` | 10,105 | citations act→act (induced subgraph) |
| `case_cites_act` | 879 | citations judgment→act |
| `act_relation` | 5,529 | 16 typed Cellar relations with at least one end in the extract: 820 between two works of the extract, 2,565 to and 2,144 from outside works — see below |
| `outside_work` | 2,713 | works outside the extract at the other end of a typed relation: IRI, CELEX (2,619), resource type, English title (2,687) |
| `act_eurovoc` | 11,770 | EuroVoc indexing (1,711 distinct concepts) |

## Why this dataset

- Subjects are the published ELI IRIs
  (`http://data.europa.eu/eli/dir/2014/24/oj`) or Cellar IRIs, not an
  invented namespace; the IRIs dereference to the original texts.
- There are two identifier systems (CELEX via `eli:id_local`, ECLI via
  `elix:ecli`); the separation of legislation and case law follows ELI vs. ECLI.
- The citation network supports graph questions: most-cited act, repeal chains
  (`eli:repeals` including inferred implicit repeals), legal bases
  (`eli:based_on`).
- Federation anchors are TED (`legal_basis` = CELEX), `eu_vocabularies`
  (EuroVoc IRIs), as well as the resource-type and language authority tables.
- Ontology reuse: 14 ELI terms directly, own extension 17 terms
  (class for CJEU decisions, ECLI, Cellar IRI, class for outside works, and
  13 Cellar relation types that ELI 1.5 does not name).

## Notes

- Licence: Decision 2011/833/EU (source citation mandatory), see
  [ATTRIBUTION.md](ATTRIBUTION.md). Full texts are not included (third-party
  rights, Art. 2(2)(b)).
- CELEX literals in Cellar are typed `^^xsd:string`; plain literals do not
  match (this also applies to questions put to this VKG: `eli:id_local`).
- CELEX sector 6 contains, besides decisions, OJ notices about
  proceedings (INFO_JUDICIAL, without ECLI); these are placed in `legal_act`.
- Citation edges judgment→judgment and act→judgment (873 edges) are
  not loaded; the scope is the network around the legal acts.
- The ELI union domains are not OWL 2 QL; Ontop discards them at startup
  with a warning, so they do not type any resource.

## Column coverage and data caveats

- Source → database: the snapshot CSVs are loaded completely (row counts equal).
- `legal_act.cellar_iri` → `elix:cellarIri` (xsd:anyURI) for the 699 acts whose
  subject is an ELI IRI; for all other works the subject already is the Cellar IRI.
- Unmapped columns: `legal_act.eli_iri` (equal to `work_iri` where present),
  `legal_act.is_seed` (selection flag of the snapshot: one of the six TED legal bases),
  `case_law.cellar_iri` (equal to `work_iri`).
- Data caveats: the snapshot is the six TED legal bases plus one citation hop, so
  citation counts ("most cited act") are counts within this subgraph, not in EUR-Lex.
  This applies to citations only (and to `based_on` in-edges): the typed relations of
  the extract's works are complete in both directions, with works outside the extract
  as `elix:ReferencedLegalResource` (see "Typed relations" below).
  `eli:in_force` is known for 477 of 1,546 acts (435 in force, 42 not in force); an act
  without `eli:in_force` is of unknown status, not "not in force". 32 works have no
  English expression and therefore no title.
- The `rdfs:comment`s of `elix:CaseLaw` and `elix:ecli` state only their
  meaning. `endpoints/eurlex/eurlex_all.ttl` is an rdflib merge of `eli.owl` (RDF/XML)
  and `eurlex-ext.ttl` with `owl:imports` removed; a textual merge of RDF/XML and Turtle
  does not work.

## Typed relations

- `fetch_cellar.py --relations-only` (Cellar, retrieved 2026-11-04) fetches 16 relation
  types for the 1,887 works without restricting the other end: 5,529 rows, 820 between
  two works of the extract, 2,565 to and 2,144 from 2,713 outside works (`based_on`
  in-edges from outside not fetched). Per type: [MODELING.md](MODELING.md).
- Outside works (`outside_work`, `elix:ReferencedLegalResource`) carry CELEX
  (`eli:id_local`) and English title only; they are not `eli:LegalResource`
  and have no `eli:type_document`, date or in-force status, so counts of works by class,
  document type, date or in-force status remain counts over the extract.
- Relation properties of the extension: `elix:replaces`, `elix:derogates`,
  `elix:does_deletion_of`, `elix:does_insertion_of`, `elix:does_replacement_of`,
  `elix:does_repeal_of` (subproperties of `eli:changes`); `elix:adopts`,
  `elix:proposes_to_amend`, `elix:contains_ep_opinion_on`,
  `elix:contains_cor_opinion_on`, `elix:contains_eesc_opinion_on`, `elix:influences`
  (procedure, no ELI superproperty).
- Example: Directive 2014/24 has `eli:amends` 12, `eli:repeals` 4 (2 explicit + 2
  implicit), `eli:changes` 14; 16 of the 59 directives of the extract have a repeal link.
- Snapshot dates differ: `eli:in_force` flags are from 2026-08-07, the repeal links
  from 2026-11-04.
