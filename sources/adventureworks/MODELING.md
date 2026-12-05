# AdventureWorks — modelling

## Source

Microsoft AdventureWorks OLTP (a fictitious bicycle manufacturer), 2025 release
(build 17.0.1000.3), loaded with the Postgres port of
lorint/AdventureWorks-for-Postgres. 68 tables, 456 columns, 759,239 rows
in five domain schemas (plus 2 materialized views of the port). Licence MIT (the
port) on top of the official Microsoft dataset. Release and loaded scope:
[README.md](README.md).

## Role in the benchmark

AdventureWorks is the largest dataset that can be split by domain: 71 foreign
keys lie within schemas, 20 cross schemas. The five domain schemas are largely
self-contained and can act as separate federation parties (human resources,
manufacturing, purchasing and sales of one company, each with an endpoint of its
own).

## Ontology: an own vocabulary with close reuse

No published ontology for AdventureWorks exists; a search across the
OBDA/VKG literature, Ontop material, benchmark papers and GitHub returned no
hits. Northwind — considerably simpler, one schema, ~13 tables — has an
OpenLink ontology, which is licensed GPL v2 and therefore unsuitable for a
permissively published benchmark; it also does not cover the parts specific to
AdventureWorks.

Candidates checked and not used as a backbone:

| Candidate | Licence | Why not |
|---|---|---|
| GoodRelations | CC BY 3.0 | models offers, not orders; 37 classes; ~15–20 % coverage |
| schema.org | CC BY-SA 3.0 | ShareAlike would propagate into a derived TBox; loosely typed, no OWL 2 QL → Ontop gains no reasoning |
| GS1 Web Vocabulary | Apache 2.0 | 557 properties, predominantly food/CPG (allergens, nutritional values); 1.27 MB for a handful of terms |
| IOF SupplyChain / ProductionPlanning | MIT | the only candidate with `PurchaseOrder` and `ProductionOrder`, but built on BFO: every business entity needs a reified role individual, and BFO is OWL 2 DL rather than QL |
| MSDL | — | the artefact returns 404, the repository does not exist |
| ISA-95 | — | no openly licensed OWL file; the standard itself is subject to a fee |

The union of everything reusable covers about 40–50 %, and only the simple
parts. Recursive bills of material, routing sequences, territory hierarchies
and inventory movements are covered by none of them.

Imported (both W3C Software and Document License):

- W3C org (13 classes) for human resources. `org:Post` + `org:Membership` +
  `org:memberDuring` fit onto Employee / EmployeeDepartmentHistory /
  Department, `org:reportsTo` carries the hierarchy. A W3C Recommendation.
- W3C vCard (75 classes) for the Person schema, which is at its core a
  contact-data model, including the type distinctions that
  AdventureWorks keeps in `*Type` tables of its own.

Both work with Ontop: they use no `owl:imports`, and the `unionOf` and
`maxCardinality` axioms they contain are ignored by Ontop with a warning.

schema.org is linked only via `rdfs:seeAlso` (alignment without import), so
that the ShareAlike licence does not apply. The same pattern is used for the FHIR
alignment in `../synthea`.

Own ontology: 54 classes, 32 object properties, 85 datatype properties.

## Modelling decisions

1. IRI identity across role tables.
`person`, `vendor`, `store`, `employee` and `salesperson` share the
`businessentityid`: they are the same entities in different roles. All
role tables therefore build their subject IRI from one shared segment
(`businessentity/id/{id}`), so that `?x a aw:BusinessEntity` returns 20,777
entities rather than the sum of the role tables. The data confirm the
inheritance exactly: 19,972 + 104 + 701 = 20,777.

2. `/id/` separator in IRI templates.
Ontop matches subject templates over prefixes, so `.../address/{id}` would also
match `.../addresstype/1`. The schema has 12 such table-name prefix pairs
(`product`/`productmodel`, `salesorder`/`salesorderline`,
`workorder`/`workorderrouting` …). Every template puts an `/id/` separator
before the key; the generator checks for prefix collisions.

3. No self-references from global column rules. The generator suppresses
object references whose target is the table's own key column (e.g.
`person.addresstype` would otherwise receive an `aw:hasAddressType` onto
itself, and the `rdfs:domain aw:Address` of that property would type every
AddressType as an Address).

4. `hasStartDate`/`hasEndDate` without `rdfs:range`. HumanResources stores
validity periods as `DATE`, all other history tables
(billofmaterials, productcosthistory, workorder, salesterritoryhistory,
specialoffer) as `TIMESTAMP`. The schema mirrors the source, so the properties
carry no range instead of unifying the data. `syn:hasStart`/`hasStop` in
`../synthea` follow the same rule.

5. `aw:Customer` without a superclass. A customer references either
a person (19,119) or a store (1,336), and the two overlap.
Modelled as a subclass of both, every customer would be a person and a store.

6. Loading. The Postgres port expects a Ruby preprocessing script;
`mapping/prepare_csvs.py` takes its place. It handles two different file
formats in the same zip (14 of 69 CSVs in bcp format), XML columns with raw
line breaks and literal tabs, `"` as the CSV quote character in fields full
of `xmlns="…"`, NUL bytes in `Document.csv`, and line breaks inside the review
texts of `ProductReview.csv` (the port hard-codes those 4 rows with 2013 dates;
the loader reads the release file, dated 2024). All tables load without errors.

7. One "modified" date per entity. `person.businessentity`,
`person`, `employee`, `vendor`, `store` and `salesperson` all carry a
`modifieddate` and share the subject `businessentity/id/{id}`. Mapping all of
them would give one entity up to six unrelated row-maintenance dates, and
Ontop 5.4 under-counts the untyped aggregate `COUNT { ?s aw:hasModifiedDate ?o }`
over such a union. Only the date of `person.businessentity` is mapped on that
subject.

## Verification

`mapping/verify_sparql.py`, endpoint `http://127.0.0.1:18101/sparql`.
47 checks, 47 OK, 0 FAIL.

```
BusinessEntity 20,777 (inheritance exact)   Person 19,972
SalesOrderLine 121,317                      WorkOrder 72,591
TransactionHistoryEntry 113,443             org:OrganizationalUnit 16 (inferred)
Bill of material recursive: level 0..4 = 103 / 1,548 / 993 / 31 / 4
Revenue per territory: North America 89,228,792 == SQL
across schemas (sales→production→purchasing): 76 products == SQL
```

## Mapping scope

61 of the 68 tables are mapped (link tables without attributes of their own
attach their relation to an existing subject; `transactionhistoryarchive` and
`transactionhistory` form one class, ids disjoint). Not mapped:

| Left out | Reason |
|---|---|
| `person.password` | password hash and salt |
| `production.document`, `productdocument`, `productphoto`, `productproductphoto`, `illustration`, `productmodelillustration` | binary content (documents, photos, drawings) and their link tables |
| XML columns `person.additionalcontactinfo`, `person.demographics`, `store.demographics`, `productmodel.catalogdescription`, `productmodel.instructions`, `jobcandidate.resume`; `address.spatiallocation` | nested XML documents and a geography value |
| `rowguid` (all tables), `emailaddress.emailaddressid` | technical identifiers |
| `person.namestyle`, `employee.currentflag`, `salesterritory.costytd`, `salesterritory.costlastyear` | constant in the data (single value) |
| `modifieddate` of `person`, `employee`, `vendor`, `store`, `salesperson` | shared subject, see decision 7 |
| `employee.organizationlevel`, `document.documentlevel` | computed by SQL Server, dropped by the port; derivable from the hierarchy path |

Re-computed in the mapping (computed columns the port drops): sales and
purchase order line totals, stocked quantities, purchase order total due,
customer account number (`AW` + 8-digit customer id), sales order number
(`SO` + order id). The same list is kept as a comment in
`mapping/generate_r2rml.py`.

## Limitations
- `org:Membership` is used only partly: `EmployeeDepartmentAssignment`
  is declared as a subclass, but `org:memberDuring` (the validity period as a
  resource of its own) is not mapped; start and end hang directly off the
  assignment.
- Model knowledge. The AdventureWorks schemas are widely published, and
  language models may know them. Answers must come from the data, not from
  model memory.

## Reproduction

```bash
python mapping/prepare_csvs.py <AdventureWorks-oltp-install-script.zip> <outdir>
psql -d adventureworks -f <outdir>/install.sql     # from within outdir
python mapping/generate_r2rml.py                   # R2RML from the schema
python mapping/verify_sparql.py                    # 47 checks
```

## Modelling rationale behind ontology definitions

- `https://adventureworks.example.org/ontology#Customer`: a buying party.
  Not a subclass of Person or Store: in the data a customer references either
  a person (19,119) or a store (1,336), and the two overlap. Modelling it as a
  subclass of both would make every customer a person and a store.
