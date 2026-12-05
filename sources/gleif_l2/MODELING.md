# GLEIF L2 — modelling (ontology + R2RML)

The mapping is verified with Ontop on the full Level 2 files of the 2026-11-04 08:00 UTC
publish (492,586 relationship records, 6,461,043 reporting exceptions) next to the full L1
golden copy of the same publish.

## Official L2 ontology + small extension for RepEx

The official `gleif-L2.ttl` (993 triples, 22 classes) models relationships between
legal entities in detail: `LegalEntityRelationship` with `hasSource`/`hasTarget`,
the navigable short form `hasParent`/`hasChild`, the special classes `DirectConsolidation`,
`UltimateConsolidation`, `InternationalBranchRelationship`, plus periods, qualifiers
(`hasAccountingStandard`) and quantifiers (`isQuantifiedBy`).

The ontology does not model reporting exceptions; it describes relationships, not
their absence. With 6.46 million entries RepEx is the larger part of the L2 data and
is needed for anti-join questions. `gleif-l2-ext.ttl` adds:

| Addition | Content |
|---|---|
| Classes | `ReportingException`, `ExceptionReason` |
| ObjectProperties | `hasReportingException`, `exceptionOf`, `hasExceptionReason` |
| DatatypeProperties | `hasExceptionCategory`, `hasReasonCode`, `hasReasonReference` |
| Raw-value properties | `hasRelationshipTypeCode`, `hasPeriodType`, `hasQuantifierUnits`, `hasMeasurementMethod` |

Namespace: `https://www.gleif.org/ontology/L2-ext/`

The raw-value properties close smaller gaps: for the fund relationships
(`IS_FUND-MANAGED_BY`, `IS_SUBFUND_OF`, `IS_FEEDER_TO`) the official ontology has
no dedicated class; they remain generic `LegalEntityRelationship`
instances and are distinguishable only via `hasRelationshipTypeCode`. This concerns
229,414 of the 492,586 relationships (47 %).

## Merging with Level 1

According to the ontology, `hasSource`/`hasTarget`/`hasParent`/`hasChild` point to
`gleif-base:Entity`. The entity IRIs are built here with the same template
as in the gleif_l1 mapping (`endpoints/gleif_l1/gleif_l1.r2rml.ttl`):

```
https://www.gleif.org/data/entity/{lei}
```

As a result, L1 and L2 merge in the federated graph without an additional bridge.
A legal entity from L1 directly carries its relationships from L2, and a relationship can
draw the names of both nodes from L1. Coverage (L1 and L2 of the 2026-11-04 publish):
492,586 of 492,586 relationships have their child in L1, 492,582 also their parent (four
parent LEIs are not in the L1 file); all 3,243,647 LEIs with a reporting exception are L1
records.

Direction convention (CDF): StartNode = child/subsidiary, EndNode = parent.
Thus `hasChild` → StartNode, `hasParent` → EndNode.

## Relational schema (`mapping/schema.sql`)

6 tables. Column widths fit all 492,586 RR rows of the 2026-11-04 publish:

| Table | Rows (loaded) | Content |
|---|---|---|
| `rr_relationship` | 492,586 | relationship + registration lifecycle |
| `rr_period` | 866,415 | three kinds of period, distinguished via `period_type` |
| `rr_qualifier` | 153,243 | accounting standard |
| `rr_quantifier` | 52,967 | size of the holding (so far only PERCENTAGE) |
| `repex_exception` | 6,461,043 | reporting exceptions (one per LEI and category) |
| `repex_reason` | 6,475,455 | the reasons for them (up to 5 per exception; 32 carry only a reference) |

The loader loads every exception by default (`REPEX_LIMIT=0`); `REPEX_LIMIT=<n>` loads only
the first n file rows, which are all direct-parent exceptions (for mapping tests only).

The kinds of period are separated: according to the ontology,
`RELATIONSHIP_PERIOD` hangs on the *relationship* (`hasRelationshipPeriod`), whereas
`ACCOUNTING_PERIOD` and `DOCUMENT_FILING_PERIOD` hang on the *record*
(`hasAccountingPeriod`, `hasDocumentFilingPeriod`). The mapping represents this via
three separate TriplesMaps with `WHERE period_type = ...`.

## R2RML (`endpoints/gleif_l2/gleif_l2.r2rml.ttl`)

19 TriplesMaps. Further decisions:

- Relationship types are assigned via separate TriplesMaps instead of `rr:template`, as
  in L1, because a template over `relationship_type` would generate invalid class IRIs
  and because there is no class for the fund types.
- `hasAccountingStandard` is set only for consolidation relationships: the property
  has `rdfs:domain AccountingConsolidation`; attaching it to a fund relationship would
  contradict the domain. The mapping therefore joins on `relationship_type IN (...)`.

## Verification against Ontop 5.4.0

`mapping/verify_sparql.py` against the endpoint `gleif_l2` (publish 2026-11-04),
structure checks:

| Check | SPARQL | SQL |
|---|---|---|
| relationships in total | 492,586 | 492,586 |
| of which DirectConsolidation | 127,477 | 127,477 |
| of which UltimateConsolidation | 133,705 | 133,705 |
| of which InternationalBranch | 1,990 | 1,990 |
| relationship records | 492,586 | 492,586 |
| periods | 866,415 | 866,415 |
| accounting standards (from the data) | 4 | 4 |
| reporting exceptions | 6,461,043 | 6,461,043 |
| exception reasons | 6,475,455 | 6,475,455 |
| relationships with a size of holding | 52,967 | 52,967 |

Merging: the merge section of `verify_sparql.py` needs an endpoint that serves
both mappings (the `gleif_l2` endpoint alone has no L1 names, so the script reports that
section as failed there). On an Ontop endpoint with the L1 and L2 mappings over the same
database, the query for relationships in which both nodes carry an L1 name returns hits,
e.g. US investment funds with their management company via `IS_FUND-MANAGED_BY` and their
umbrella fund via `IS_SUBFUND_OF`. L1 and L2 therefore form a navigable graph.

Anti-join: the distribution of reasons for missing parents is queryable. In the
full file (reasons; direct / ultimate accounting-consolidation parent):

| Reason | Direct | Ultimate |
|---|---:|---:|
| `NATURAL_PERSONS` | 1,216,491 | 1,217,710 |
| `NON_CONSOLIDATING` | 1,114,553 | 1,111,006 |
| `NO_KNOWN_PERSON` | 672,430 | 673,776 |
| `NO_LEI` | 126,370 | 120,899 |
| `NON_PUBLIC` | 109,673 | 108,486 |
| `CONSENT_NOT_OBTAINED` | 1,389 | 1,402 |
| `BINDING_LEGAL_COMMITMENTS` | 185 | 183 |
| `DETRIMENT_NOT_EXCLUDED` | 166 | 167 |
| `DISCLOSURE_DETRIMENTAL` | 150 | 154 |
| `LEGAL_OBSTACLES` | 116 | 117 |
| reference only, no reason code | 16 | 16 |
| exceptions | 3,234,164 | 3,226,879 |

### Ontop pitfall: predefined individuals

The official ontology contains predefined individuals: `gleif-L2` declares
`AccountingStandardIFRS`, `AccountingStandardUSGAAP` and
`AccountingStandardOtherAccountingStandard`. A count
`?a a gleif-L2:AccountingStandard` therefore returns 7 instead of the 4 generated from
the data. Queries that need the data instances only restrict to them via
`FILTER(STRSTARTS(STR(?a), ".../data/"))`.

The remaining pitfalls (explicit `rr:datatype`, type consistency ontology↔mapping,
OWL inheritance) apply as well, see `../gleif_l1/MODELING.md`.

## Reproduction

```bash
python load_gleif_l2.py            # REPEX_LIMIT=0 loads all 6.46 million
# merge mapping and ontology with L1, then Ontop as in gleif_l1/MODELING.md
python verify_sparql.py
```


## Modelling rationale per term

The ontology carries neutral definitions; the rationale and data-quality caveats are documented here so that they are not visible to a system under evaluation. Subject IRIs are given in full.

- `https://www.gleif.org/ontology/L2-ext/` (`gleif-l2-ext.ttl`): Extends the official GLEIF-L2 ontology with the Reporting Exceptions (RepEx): documented cases of missing parent relationships. Extension only, no intervention in the conceptual core.
- `https://www.gleif.org/ontology/L2-ext/ReportingException` (`gleif-l2-ext.ttl`): A legal entity's statement of why no relationship was reported for a particular relationship category (direct or ultimate consolidating parent company). The counterpart to gleif-base:LegalEntityRelationship.
- `https://www.gleif.org/ontology/L2-ext/ExceptionReason` (`gleif-l2-ext.ttl`): A single justification for a reporting exception, optionally with a supporting reference. A ReportingException can carry up to five reasons.
- `https://www.gleif.org/ontology/L2-ext/hasReportingException` (`gleif-l2-ext.ttl`): Links a legal entity to one of its reporting exceptions.
- `https://www.gleif.org/ontology/L2-ext/hasExceptionCategory` (`gleif-l2-ext.ttl`): Relationship category to which the exception applies: DIRECT_ACCOUNTING_CONSOLIDATION_PARENT or ULTIMATE_ACCOUNTING_CONSOLIDATION_PARENT.
- `https://www.gleif.org/ontology/L2-ext/hasReasonCode` (`gleif-l2-ext.ttl`): Reason code, e.g. NON_CONSOLIDATING (parent does not consolidate), NATURAL_PERSONS (owners are natural persons), NO_KNOWN_PERSON, NO_LEI (parent has no LEI), NON_PUBLIC, LEGAL_OBSTACLES, CONSENT_NOT_OBTAINED, BINDING_LEGAL_COMMITMENTS, DETRIMENT_NOT_EXCLUDED, DISCLOSURE_DETRIMENTAL.
- `https://www.gleif.org/ontology/L2-ext/hasReasonReference` (`gleif-l2-ext.ttl`): Supporting reference for the reason (often a URL).
- `https://www.gleif.org/ontology/L2-ext/hasRelationshipTypeCode` (`gleif-l2-ext.ttl`): Raw value of the CDF relationship type: IS_DIRECTLY_CONSOLIDATED_BY, IS_ULTIMATELY_CONSOLIDATED_BY, IS_INTERNATIONAL_BRANCH_OF, IS_FUND-MANAGED_BY, IS_SUBFUND_OF, IS_FEEDER_TO. Complements the class-based modelling.
- `https://www.gleif.org/ontology/L2-ext/hasPeriodType` (`gleif-l2-ext.ttl`): RELATIONSHIP_PERIOD | ACCOUNTING_PERIOD | DOCUMENT_FILING_PERIOD. The assignment also happens via the respective object property (hasRelationshipPeriod / hasAccountingPeriod / hasDocumentFilingPeriod); this raw value serves schema-near questions.
- `https://www.gleif.org/ontology/L2-ext/hasQuantifierUnits` (`gleif-l2-ext.ttl`): Unit of the ownership figure, so far exclusively PERCENTAGE. The ontology has isQuantifiedBy (xsd:decimal) but no unit property.
- `https://www.gleif.org/ontology/L2-ext/hasMeasurementMethod` (`gleif-l2-ext.ttl`): Measurement method of the ownership interest, so far ACCOUNTING_CONSOLIDATION.
