# eurlex — modelling notes

Ontology (`endpoints/eurlex/eurlex_all.ttl`): official ELI v1.5 (`eli.owl`,
unmodified) plus the extension `eurlex-ext.ttl` (namespace `elix:`). Mapping:
`endpoints/eurlex/eurlex.r2rml.ttl` (29 TriplesMaps). The general dataset description,
the column coverage and the data caveats are in [README.md](README.md).

## Subjects

- Works of the extract (1,887): the ELI IRI where Cellar has one
  (`cdm:resource_legal_eli`), otherwise the Cellar work IRI. Legislation and other
  non-decision works are `eli:LegalResource` (`legal_act`), CJEU decisions with an ECLI
  are `elix:CaseLaw` ⊑ `eli:LegalResource` (`case_law`). The two tables share no IRI,
  so the subclass does not produce the pattern under which Ontop miscounts aggregates
  over a class filled by several TriplesMaps (typed = untyped counts checked in
  `verify_sparql.py`).
- Outside works (2,713, table `outside_work`): same IRI rule. See below.

## Typed legal relations

`act_relation` holds every Cellar relation `cdm:resource_legal_<type>_resource_legal`
of 16 types that has at least one end among the 1,887 works of the extract (Cellar
snapshot 2026-11-04; the works themselves, their metadata, citations and EuroVoc
subjects are from the 2026-08-07 snapshot). The 16 types are all CDM relation types
with at least one edge between two works of the extract.

| `rel_type` | property | inside the extract | to outside works | from outside works |
|---|---|---:|---:|---:|
| `amends` | `eli:amends` ⊑ `eli:changes` | 60 | 152 | 584 |
| `repeals` | `eli:repeals` ⊑ `eli:changes` | 20 | 216 | 9 |
| `implicitly_repeals` | `elix:implicitly_repeals` ⊑ `eli:repeals` | 4 | 117 | 4 |
| `replaces` | `elix:replaces` ⊑ `eli:changes` | 3 | 16 | 0 |
| `derogates` | `elix:derogates` ⊑ `eli:changes` | 3 | 0 | 140 |
| `does_deletion_of` | `elix:does_deletion_of` ⊑ `eli:changes` | 3 | 7 | 38 |
| `does_insertion_of` | `elix:does_insertion_of` ⊑ `eli:changes` | 2 | 1 | 252 |
| `does_replacement_of` | `elix:does_replacement_of` ⊑ `eli:changes` | 3 | 3 | 179 |
| `does_repeal_of` | `elix:does_repeal_of` ⊑ `eli:changes` | 1 | 3 | 0 |
| `based_on` | `eli:based_on` | 498 | 1,704 | not fetched |
| `adopts` | `elix:adopts` | 77 | 137 | 37 |
| `proposes_to_amend` | `elix:proposes_to_amend` | 56 | 139 | 376 |
| `contains_ep_opinion_on` | `elix:contains_ep_opinion_on` | 31 | 27 | 86 |
| `contains_cor_opinion_on` | `elix:contains_cor_opinion_on` | 25 | 19 | 77 |
| `contains_eesc_opinion_on` | `elix:contains_eesc_opinion_on` | 12 | 7 | 211 |
| `influences` | `elix:influences` | 22 | 17 | 151 |
| total | | 820 | 2,565 | 2,144 |

- Kinds of change. ELI defines `eli:changes` as "amendment, replacement, repeal, or
  other types of change"; `eli:amends` and `eli:repeals` are its subproperties. The
  Cellar types `replaces`, `derogates` and the four consolidation-level types
  `does_deletion_of` / `does_insertion_of` / `does_replacement_of` / `does_repeal_of`
  have no ELI term and are direct subproperties of `eli:changes`, not of `eli:amends`
  or `eli:repeals`, so that `eli:amends` and `eli:repeals` keep exactly Cellar's
  `amends` and `repeals` (+ `implicitly_repeals`) links. A pair linked by several types
  (e.g. Directive 2014/24 amends and implicitly repeals Regulation 1177/2009) gives one
  `eli:changes` triple; Ontop answers with set semantics (1,616 `eli:changes` pairs from
  1,820 rows).
- Legislative procedure. `adopts`, `proposes_to_amend`, the three opinion types and
  `influences` link proposals, opinions and positions; they are own properties with no
  ELI superproperty and feed none of `eli:changes`, `eli:amends`, `eli:repeals`,
  `eli:based_on` or `eli:cites`.
- In-edges. Relations from works outside the extract to works of the extract are
  fetched for 15 types. `based_on` in-edges are not: on 2026-11-04 Cellar has 30,269 of
  them from 24,217 works (everything adopted on the treaty articles in the extract), more
  than ten times the extract; `eli:basis_for` / "acts based on X" therefore stays a count
  within the extract.
- Not fetched. CDM relation types with no edge between two works of the extract:
  `corrects` (801 in-edges from outside works), `completes`, `incorporates`,
  `related_to`, `extends_validity_of`, `extends_application`,
  `interpretes_authoritatively`, `implements` and a few with one edge.

## Outside works

Every work at the other end of a typed relation that is not among the 1,887 works of
the extract (2,713; 1,975 with an ELI IRI) is an `elix:ReferencedLegalResource` with
`eli:id_local` (CELEX, 2,619) and an English expression carrying `eli:title` and
`eli:language` (2,687).

- Not `eli:LegalResource`. The class is not a subclass of `eli:LegalResource`, the
  works carry no `eli:type_document` (its ELI domain is `eli:LegalResource`, so the
  property would type them), no `eli:date_document`, no `eli:in_force`, no citations and
  no EuroVoc subjects, and their expressions are not typed `eli:LegalExpression`.
  Hence `?x a eli:LegalResource` (1,887), every count by document type or date
  (e.g. the 59 directives) and every in-force count stay counts over the extract; an
  outside work appears only as the other end of a relation and via `eli:id_local` /
  title. They are `eli:Work` / `eli:Expression` by the ELI domains of
  `eli:is_realized_by` and `eli:title`.
- Unmapped columns. `outside_work.resource_type` (would need `eli:type_document`, see
  above; 27 works have several types in Cellar, the smallest code is stored) and
  `outside_work.cellar_iri` (`elix:cellarIri` has the domain `eli:LegalResource`).
- No outside IRI coincides with an IRI of the extract (checked in `fetch_cellar.py`).

## Checks

`mapping/verify_sparql.py` (52 checks, SQL vs. SPARQL): every relation
property against its rows, `eli:changes` and `eli:repeals` against distinct pairs,
Directive 2014/24 (amends 12, repeals 4, changes 14), the 16 repealed directives of the
extract, outside works neither `eli:LegalResource` nor typed by document type, untyped
`COUNT(*)` for every predicate given by more than one TriplesMap (`eli:id_local`,
`eli:date_document`, `eli:type_document`, `eli:is_realized_by`, `eli:title`,
`eli:language`, `eli:cites`), and typed vs untyped counts on `eli:LegalResource` and
`eli:Work`.
