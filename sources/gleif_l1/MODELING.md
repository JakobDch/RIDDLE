# GLEIF L1 — modelling (ontology + R2RML)

The mapping is verified on the full LEI Level 1 golden copy of 2026-11-04 08:00 UTC
(3,484,093 records).

## The official GLEIF ontology

GLEIF publishes OWL models of its own that cover almost all CSV fields. They are used
instead of an own model, because:

1. the target representation is that of the register operator;
2. nearly every populated field has a property, including transliterated names, ASCII
   address variants and the entity types `Fund`/`Branch`/`SoleProprietor`;
3. the data are CC0 and the ontology is free to use.

Used: `gleif-Base`, `gleif-L1`, `gleif-EntityLegalForm`, `gleif-RegistrationAuthority`,
`gleif-Geocoding` (together 1,634 triples, 44 classes, 48 object properties, 59 datatype properties).

## Own extension: `gleif-ext`

The official ontology is dated to CDF 2.1, whereas the golden copy is available as
CDF 3.1. `gleif-ext.ttl` adds only what is missing, as an extension that leaves the
core unchanged:

| Area | Addition |
|---|---|
| ConformityFlag (new in 3.1) | `hasConformityFlag` |
| LegalEntityEvents (new in 3.1) | Classes `LegalEntityEvent`, `AffectedField` + 10 properties |
| Raw values of the categories | `hasEntityCategory`, `hasEntitySubCategory`, `hasEntityCreationDate` |

Namespace: `https://www.gleif.org/ontology/L1-ext/`

## Relational schema (`mapping/schema.sql`)

The 338-column CSV unrolls repeatable CDF elements into numbered columns
(`OtherEntityName.1..5`, `LegalEntityEvent.1..5`, …); consolidated, 81 logical fields
remain. Normalised into 7 tables:

| Table | Content |
|---|---|
| `lei_entity` | Core table, one row per LEI (incl. `ra_id`/`ra_entity_id` = federation bridge) |
| `lei_address` | all 4 address types, distinguished by `addr_kind` |
| `lei_other_name` | further and transliterated names |
| `lei_event` / `lei_event_field` | Life-cycle events + affected fields |
| `lei_successor` | Succession on merger or conversion |
| `lei_other_validation_authority` | further validation authorities |

Column widths are checked against all 3,484,093 rows of the golden copy: the longest
`lei_event.group_id` has 128 characters (column width 200).

Loaded rows (golden copy 2026-11-04): `lei_entity` 3,484,093, `lei_address` 7,227,561
(LEGAL and HEADQUARTERS 3,484,093 each, OTHER 91,662, TRANSLITERATED_OTHER 167,713),
`lei_other_name` 665,559, `lei_event` 1,314,529, `lei_event_field` 48,538,
`lei_successor` 53,701, `lei_other_validation_authority` 322,706. The loader streams the
zipped CSV and writes with `COPY` in batches of 50,000 records in one transaction. It
loads `AddressNumber`, `AddressNumberWithinBuilding` and `MailRouting` of the OTHER
addresses (103 addresses). Not loaded: `OtherValidationAuthority.{1..5}.
OtherValidationAuthorityID` (131 values). `Entity.AssociatedEntity.*` and
`Entity.EntityExpiration*` are empty in the whole golden copy.

## R2RML (`endpoints/gleif_l1/gleif_l1.r2rml.ttl`)

50 TriplesMaps. Design decisions:

- The federation bridge `ra_id`/`ra_entity_id` is materialised as a
  `BusinessRegistryIdentifier` instance of its own (not as a literal), so that the join
  to `npd`/`mastr` is navigable in SPARQL. The register number is kept unmodified
  (including spaces such as `914 096 650`); normalisation belongs in the bridge table,
  not in the mapping.
- Entity types are assigned via separate TriplesMaps instead of `rr:template` over
  `entity_category`: a template would also produce invalid class IRIs such as `.../L1/GENERAL`.
- Countries/regions: GLEIF references the OMG LCC ontology (`lcc-cr:Country` etc.).
  It is not included; the class IRIs are only instantiated, which suffices for Ontop
  since no reasoning over LCC is required.

### Entity, register entry and LEI registration

The properties follow the domains and ranges of the official L1 ontology
(`hasRegisteredAuthority`: `BusinessRegistryIdentifier` → `BusinessRegistry`;
`hasRegistrationIdentifier`: → a `RegistryIdentifier`). Putting them directly on the
entity would, by domain reasoning, type every legal entity as a
`BusinessRegistryIdentifier`. The mapping therefore uses:

- `entity gleif-L1:hasRegistrationIdentifier registryid/{lei}`: the register entry
  (`BusinessRegistryIdentifier` with `hasEntityID` = national register number and
  `hasRegisteredAuthority` / `isRegisteredIn` = the registration authority `ra/{ra_id}`);
- `registration/{lei} gleif-L1:identifiesAndRecords entity/{lei}`: the LEI registry entry
  (initial registration date, status, managing LOU, …) reaches the entity this way;
- the validation authority and the other validation authorities as identifiers of their
  own, the name types (previous, alternative-language, trading, transliterated names) and
  the address variants on their CDF properties, the legal-name and address languages, and
  `hasAssociatedEntity` / `hasAssociatedEntityName` (`<#AssociatedEntityMap>`,
  `<#AssociatedEntityNameMap>`).

The associated-entity maps produce no triples: `Entity.AssociatedEntity.*` is empty in the
full golden copy of 2026-11-04 (0 of 3,484,093 records).

### Additional address lines: one stacked map

The three columns `additional_line_1/2/3` share the predicate
`gleif-base:hasAdditionalAddressLine`. With three predicate-object maps, Ontop 5.4.0's
untyped `COUNT(*)` over that predicate keeps only one value per address. The three columns
are therefore stacked in one `rr:sqlQuery` (`UNION ALL`, non-null values) in
`<#AddressAdditionalLineMap>` with a single POM. On the full register: untyped and typed
`COUNT(*)` 2,899,069 = SQL distinct (address, line) pairs (2,203,686 + 577,939 + 118,877
non-null values = 2,900,502 rows, 1,433 repeated lines).

## Verification against Ontop 5.4.0

`mapping/verify_sparql.py` on the full golden copy of 2026-11-04: 28 checks
(SPARQL counts against the SQL truth), among them:

| Check | SPARQL = SQL |
|---|---:|
| Legal entities incl. inherited LOUs | 3,484,134 |
| of which records from `lei_entity` | 3,484,093 |
| Funds / sole proprietors | 252,397 / 132,697 |
| Addresses | 7,227,561 |
| Register entries (bridge) / with authority and number | 3,484,093 / 3,186,628 |
| Validation identifiers / other validation identifiers | 3,183,237 / 322,706 |
| Previous legal names | 284,534 |
| Life-cycle events | 1,314,529 |
| Managing LOUs | 41 |
| Active legal entities / LAPSED | 3,216,922 / 1,216,879 |
| Associated entity / name | 0 / 0 |
| `hasAdditionalAddressLine`, untyped and typed `COUNT(*)` | 2,899,069 |
| `hasEntityCreationDate` untyped / typed `a LegalEntity` | 2,883,958 / 2,883,958 |
| `hasEntityCategory` typed `a LegalEntity` / `a SoleProprietor` | 3,484,093 / 132,697 |
| `hasLegalName` typed `a Fund` | 252,397 |

The last three rows check that typed and untyped aggregates agree although
`<#EntityMap>` and the `EntityType*Map`s put classes on the same `entity/{lei}` IRI
(`SoleProprietor ⊑ LegalEntity`); Ontop 5.4.0 can miscount aggregates over such subjects.

The bridge to `npd`: the SPARQL query for Norwegian register numbers
(`RA000472` = Brønnøysundregistrene) returns hits in the format `914 096 650`, the
values that `npd.cmpOrgNumberBrReg` carries as `914096650`.

### Ontop pitfalls

1. `rr:column` without `rr:datatype` fails with `UnknownDatatypeException`, because Ontop
   cannot infer the type and `ontop.inferDefaultDatatype` is off by default.
   The mapping sets `rr:datatype` explicitly, including for `rdfs:label`.
2. Ontology and mapping have to be type-consistent: Ontop raises
   `MappingOntologyMismatchException` if a property is declared as `xsd:dateTime` in the
   ontology while the mapping delivers `xsd:string`. Date columns are therefore loaded as
   `TIMESTAMPTZ`.
3. OWL inheritance applies: `LocalOperatingUnit ⊑ LegalEntity`, so
   `?e a gleif-L1:LegalEntity` returns 3,484,134 instead of 3,484,093 instances (41 LOUs).
   Gold answers over `LegalEntity` include the LOUs.
4. `rr:template` in an object map makes an IRI unless `rr:termType rr:Literal` (R2RML
   default). The string templates of the `rdfs:label` maps (address, registration,
   registry identifier) therefore carry `rr:termType rr:Literal ; rr:datatype xsd:string`.
   The event label (`{event_type} ({effective_date})`) is built in SQL in its own
   `<#EventLabelMap>`, because Ontop 5.4 renders a `timestamptz` inside a literal
   template as `… || TO_JSON(col)#>>'{}' || …`, which PostgreSQL rejects ("operator does
   not exist: text #>> unknown") for every query that touches `rdfs:label`; `#>>` cannot
   be used in the `rr:sqlQuery` either (Ontop's SQL parser rejects it, the endpoint then
   does not start).

The `Axiom does not belong to OWL 2 QL` warnings on start-up concern cardinality axioms
outside OWL 2 QL, which Ontop ignores.

## Reproduction

```bash
# 1. Create the Postgres DB and load the data
docker exec <pg> psql -U <user> -d postgres -c "CREATE DATABASE gleif;"
python load_gleif_l1.py --zip <golden-copy.csv.zip>   # streams the CSV into the 7 tables
                                 # (GLEIF_PGHOST/GLEIF_PGPORT/GLEIF_PGDB; drops the
                                 #  partition views p_gleif_l1_* -> rebuild them:
                                 #  python ../../partitions/build_partitions.py gleif_l1)

# 2. Ontop accepts only one -ontology: use the merged
#    endpoints/gleif_l1/gleif_l1_all.ttl

# 3. Start Ontop
docker run -d --name gleif-ontop --network <net> -p 127.0.0.1:18090:8080 \
  -v <workdir>:/opt/ontop/input -v <jdbc>:/opt/ontop/jdbc \
  -e ONTOP_MAPPING_FILE=/opt/ontop/input/gleif_l1.r2rml.ttl \
  -e ONTOP_ONTOLOGY_FILE=/opt/ontop/input/gleif_l1_all.ttl \
  -e ONTOP_PROPERTIES_FILE=/opt/ontop/input/gleif_l1.properties \
  ontop/ontop:5.4.0
```

`endpoints/gleif_l1/gleif_l1.properties` contains the JDBC template (adjust the host).

## Modelling rationale per term

The ontology carries neutral definitions; the rationale is documented here so that it is not visible to a system under evaluation. Subject IRIs are given in full.

- `https://www.gleif.org/ontology/L1-ext/` (`gleif-ext.ttl`): Extends the official GLEIF ontologies with fields of LEI-CDF version 3.1 that are not modelled there: ConformityFlag and the LegalEntityEvents structure. Extension only; no intervention in the conceptual core.
- `https://www.gleif.org/ontology/L1-ext/hasConformityFlag` (`gleif-ext.ttl`): Indicates whether the LEI record conforms to the GLEIF conformity rules. Allowed values: CONFORMING, NON_CONFORMING, NOT_APPLICABLE. New in LEI-CDF 3.1.
- `https://www.gleif.org/ontology/L1-ext/LegalEntityEvent` (`gleif-ext.ttl`): An event in the lifecycle of a legal entity that changes the LEI reference data - such as a name change, relocation, merger, liquidation or insolvency. New in LEI-CDF 3.1.
- `https://www.gleif.org/ontology/L1-ext/AffectedField` (`gleif-ext.ttl`): A data field changed by a LegalEntityEvent.
- `https://www.gleif.org/ontology/L1-ext/hasEventEffectiveDate` (`gleif-ext.ttl`): Date on which the event became legally effective.
- `https://www.gleif.org/ontology/L1-ext/hasEventRecordedDate` (`gleif-ext.ttl`): Date on which the event was recorded in the LEI system.
- `https://www.gleif.org/ontology/L1-ext/hasEventGroupId` (`gleif-ext.ttl`): Groups events of several legal entities that belong to a joint transaction (e.g. both sides of a merger).
- `https://www.gleif.org/ontology/L1-ext/hasEventValidationReference` (`gleif-ext.ttl`): Source reference (often a URL) for validating the event.
- `https://www.gleif.org/ontology/L1-ext/hasAffectedFieldXPath` (`gleif-ext.ttl`): XPath of the affected field in the LEI-CDF XML schema.
- `https://www.gleif.org/ontology/L1-ext/hasEntityCategory` (`gleif-ext.ttl`): Raw value of the CDF category: GENERAL, FUND, SOLE_PROPRIETOR, BRANCH, RESIDENT_GOVERNMENT_ENTITY, INTERNATIONAL_ORGANIZATION. Complements the class modelling (gleif-L1:Fund, gleif-L1:Branch, ...) of the official ontology.
- `https://www.gleif.org/ontology/L1-ext/hasEntityCreationDate` (`gleif-ext.ttl`): Founding date of the legal entity according to the register entry.
