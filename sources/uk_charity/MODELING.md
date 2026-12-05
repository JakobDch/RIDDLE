# Modelling decisions — uk_charity

## 1. Charity is a status, not a legal form

`ccew:Charity ⊑ org:FormalOrganization`, not `owl:equivalentClass`. A charity
within the meaning of the Charities Act 2011 is an organisation with an
additional legal status (exclusively charitable purposes + public benefit).
The legal form stands alongside it (`charity_type`: Trust, Charitable company,
CIO …).

Linked sub-charities (`linked_charity_number > 0`) are
`ccew:LinkedCharity ⊑ ccew:Charity, org:OrganizationalUnit` and point to the
main charity via `org:subOrganizationOf`. The type is assigned via two
separate TriplesMaps rather than a `CASE` alias, because Ontop does not reliably
propagate derived aliases.

## 2. The 37 SoFA positions: unpivot instead of 37 properties

Part B delivers 50 columns, 37 of them amounts. Two modellings are
possible:

- 37 datatype properties on the filing: simple, but the question "How
  high were the grants from X?" presupposes that the questioner knows the
  property name.
- Unpivot to `ccew:FinancialItem`: one node per reported position with
  amount (`fibo:hasAmount`), currency (`fibo:hasCurrency` → GBP) and SKOS
  position.

The mapping uses the unpivot. This produces 2,913,858 financial items and makes the
position itself queryable (`?i ccew:position ?p . ?p ccew:positionGroup
"expenditure"`). It is implemented via `CROSS JOIN LATERAL (VALUES …)`, not via
UNION, because Ontop fails on wide UNION unpivots.

`WHERE v.amt IS NOT NULL`: a position that has not been reported produces no
triple. Otherwise aggregates would be distorted by unreported zeros.

## 3. Two levels of detail side by side

`ccew:AnnualReturnPartB` (37 positions, only charities > 500k GBP) and
`ccew:AnnualReturnSummary` (2 gross totals, all charities) are both
`⊑ ccew:AnnualReturn`. The difference in detail stays visible instead of being
merged into a common class.

## 4. The GLEIF link is materialised as an identifier node

The registration number could hang on the charity node as a mere literal. The
federated join would then be a string equality across two endpoints.

Instead, as in `gleif_l1`, a dedicated
`gleif-L1:BusinessRegistryIdentifier` instance is generated with
`gleif-L1:hasEntityID` + `gleif-base:isRegisteredIn → .../ra/RA000589`.
The join is then a structural match in SPARQL:

```sparql
?charity ccew:gleifRegistryId [ gleif-L1:hasEntityID  ?n ;
                                gleif-base:isRegisteredIn <…/ra/RA000589> ] .
SERVICE <gleif_l1> {
  ?lei gleif-L1:hasRegistrationIdentifier [ gleif-L1:hasEntityID ?n ;
                                            gleif-base:isRegisteredIn <…/ra/RA000589> ] . }
```

Against the Golden Copy of 2026-08-07: 10,804 exact matches
(98.4 % of the 10,981 RA000589 LEIs), with resolution of linked charities
10,851 (98.8 %). Secondary anchor RA000585 (Companies House): 1,296.

Live data space (`gleif_l1` serves the golden copy of 2026-11-04): 11,061 `gleif_l1` records under RA000589 (11,059 with a registration number,
11,014 distinct numbers); 10,880 charity numbers / 10,925 LEIs match a main
charity, 9,913 of these charities are currently registered (SQL across both
databases).
Through FedX the join answers selective questions; a `COUNT` over the whole
link exceeds the federation's 600 s limit.

From the GLEIF ontology only three terms are vendored as a minimal excerpt
(`gleif-bridge.ttl`), not the full files: their OWL restrictions lie
outside OWL 2 QL and distort the counts through inheritance.

## 5. Registered office ≠ area of operation

`org:hasRegisteredSite` (contact address) and `ccew:operatesIn` (declared area
of operation) are kept separate. A charity with its registered office in London
may operate in Kenya; `org:` offers no suitable term for the area of operation,
hence an own term.

Address lines get their own datatype properties: `org:siteAddress` is an
object property (target: an address resource), and populating it with a string
makes Ontop abort with `MappingOntologyMismatchException`.

## 6. Code lists as SKOS, not as classes

34 classification codes (What/Who/How), 453 areas of operation and 37 SoFA
positions are `skos:Concept` subclasses with `skos:notation` /
`skos:prefLabel`. The assignment organisation → concept uses
`org:classification`, which is intended for this purpose; no own term is needed.

The position code list is a table (`sofa_position`), not an inline
`VALUES`: Ontop does not propagate column names from
`SELECT … FROM (VALUES …) AS p(…)` as soon as a derived alias is added, and
fails with `InvalidMappingSourceQueriesException`.

## 7. Keys and duplicates

- Part B: (regno, cycle, order); 60 charities report two accounting
  periods within one cycle (change of financial year).
- History: 5 duplicate rows in the source (all AR17) ⇒ 1,245,952 nodes instead of
  1,245,957 rows. RDF set semantics, documented in the schema, and
  `verify_sparql.py` compares against `COUNT(DISTINCT …)`.

## 8. Varchar key columns

All IRI templates build on varchar key columns (`regno`, `linkno`, `cyc`,
`ord`, `pstart`, `ar_key`, …), because Ontop internally unions the
TriplesMaps via SQL UNION. If `integer` and `text` columns meet in the process,
PostgreSQL aborts with
`ERROR: UNION types text and integer cannot be matched`.

A `::text` in the mapping is not enough: Ontop optimises the cast away and
unions the raw columns again. Only persistent `varchar` columns work.

The key columns are stored generated columns of the tables (`schema.sql` §7,
the same pattern as `epa_tri`) with unique indexes on `charity (regno, linkno)`
and `charity_annual_return_partb (regno, cyc, ord)`. `pstart` uses the immutable
function `ccew_iso_date` (equal to `CAST(date AS varchar)` under DateStyle ISO).
Views that compute the same keys hide keys and statistics from the planner;
measured on Ontop 5.4.0 against the same database, key views vs generated
columns, two runs each:

| Query | Views | Generated columns |
|---|---:|---:|
| verify check 18 (charity → return → financial item, grants > GBP 1 m) | timeout (300 s, both runs) | 220 s / 226 s, 2,091 = SQL |
| typed `?s a ccew:Charity ; org:classification ?k` COUNT | timeout (both) | timeout (both) |
| untyped `org:classification` COUNT (1,742,637) | 5.0 / 5.3 s | 4.7 / 4.7 s |
| Cardiff disability pattern (postcode + What/104 + income) | 13.6 / 14.1 s | 15.5 / 17.0 s |
| SUM of summary gross income | 7.3 / 7.9 s | 4.2 / 4.9 s |

Both variants produce identical IRIs. The typed classification count over all
1.74 million assignments exceeds the statement timeout; queries that restrict
the charity or the code run.

When the column types do not match, the endpoint starts cleanly and reports
itself as "healthy"; only the join chains fail, while single queries per class
work. A failed query also leaves the pool connection in an aborted transaction
("current transaction is aborted"), so that all subsequent queries on it report
errors.

## Mapping coverage

Source → database: all columns of the twelve loaded register files are loaded
(row counts equal to the source; the trustee table is not loaded, personal data).

Mapped columns beyond the core (selection):

| Column | Term |
|---|---|
| `charity.latest_acc_fin_period_start_date` / `_end_date` | `ccew:latestFinPeriodStartDate` / `EndDate` (period of `ccew:latestIncome` / `latestExpenditure`) |
| `charity.date_cio_dissolution_notice` | `ccew:cioDissolutionNoticeDate` |
| `charity_annual_return_history.date_accounts_received` | `ccew:accountsReceivedDate` |
| `charity_annual_return_history.suppression_ind` / `suppression_type` | `ccew:isSuppressed`, `ccew:suppressionType` |
| `charity_area_of_operation.welsh_ind` | `ccew:isWelshArea` on the area (consistent per area) |

Not mapped: `date_of_extract` and `organisation_number` of the dependent
tables (copies of the charity row; mapped once on the charity).

Pitfalls for queries:

- Latest income is not one year: `ccew:latestIncome` refers to the charity's latest
  financial period, which differs between charities (visible via
  `ccew:latestFinPeriodEndDate`).
- Main and linked charities: 40,226 of the 397,826 register rows are linked
  sub-charities (`ccew:LinkedCharity`) of a main charity.
- Annual return history: 1,161 (charity, AR cycle) pairs have more than one
  financial period; 5 (charity, cycle, period start) keys occur twice and merge into one
  summary node; 251,661 summaries carry no gross income; 3,863 are suppressed (870 of
  them still with a figure).
- Part B (37 positions) exists only for charities with income above GBP 500,000.

Ontology: the merged ontology `endpoints/uk_charity/uk_charity_all.ttl` combines
`uk-charity.ttl`, `w3c-org.ttl`, `fibo-subset.ttl` and `gleif-bridge.ttl` (built with
`sources/_shared/merge_ontology.py`, LF line endings).

Check 18 (charities with grants to institutions above GBP 1 million: charity →
annual return → financial item) completes in about 220 s. Its cost is the
`CROSS JOIN LATERAL` unpivot of the 37 SoFA columns, which Ontop cannot see through
(no keys, position IRI compared via `REPLACE` chains); it is evaluated twice over 2.9
million rows. Materialising the unpivot as a table `(regno, cyc, ord, pos, amt)` with
primary key would keep IRIs and values; the same holds for `irs990`
(`irs:FinancialItem`).

## Further register tables

The Full Register Download has 13 tables. Besides the five core tables, seven
others are loaded in full (`mapping/schema_supplementary.sql`,
`load_uk_charity.py --supplementary-only`); only the trustee table stays out
(personal data, see README). Row counts equal the raw files; one line of
`published_report` is split by a line break inside `report_location` and is
rejoined by the loader (176 rows).

Extract date: the download host keeps only the current daily extract, so the
seven tables are the extract of 2026-11-04, while the core tables are that of
2026-08-07. Each table has a column `in_snapshot` (set by the loader) and only
those rows are mapped: the charity is in table `charity`, and dated rows are on
or before 2026-08-07. Effect: 32,893 Part A returns received after 2026-08-07,
3,357 later events, 14 later reports and the rows of 1,192 charities registered
after 2026-08-07 are loaded but not mapped. Undated content (governing document,
other names, regulators, policies) is the state of 2026-11-04 for charities that
existed on 2026-08-07.

Part A on the annual return resources: Part A and Part B of one return are
one resource `annualreturn/{regno}/{cycle}/{key}`.
`fin_period_order_number` is not an identifier: it is a slot (1 = latest of the
last five reporting periods, with gaps for periods without a return) that
shifts with time even without new filings. 2,104 of the 76,376 returns present
in both extracts carry a different order number in the later one (example:
charity 245997, AR21 is slot 4 on 2026-08-07 and slot 5 on 2026-11-04). The
stable key is (charity, cycle, period start); within each extract it is
unique. The loader matches Part A to the 2026-08-07 Part B on that key: 76,381
returns have both parts and keep the Part B IRI (key = Part B order number);
559,354 returns with Part A only get the ISO period start as key
(`annualreturn/1234567/AR19/2018-04-01`); 2,827 Part B returns have no Part A
(they are outside the five-period window of the 2026-11-04 extract). The derived table
`annual_return` (638,562 rows) holds the data both parts share — charity,
cycle, period start/end, due and received date — from Part B where it exists,
otherwise from Part A; on the 76,381 shared returns the two extracts agree on
period end and due date and differ in 5 received dates and 3,834 "latest
submitted" flags (the later extract has newer returns). `<#AnnualReturnMap>`
maps these shared predicates once for all returns; `<#AnnualReturnPartBMap>`
keeps the class and the Part B fields (order number, employees, accounts
flags, latest-submitted flag); `<#AnnualReturnPartAMap>` adds
`ccew:AnnualReturnPartA` and 40 Part A fields. So no predicate on the return
IRI comes from two maps (Ontop 5.4.0 drops rows from aggregates when several
TriplesMaps assert classes or the same predicate on one subject IRI), and a return
with both parts is typed `AnnualReturnPartA` and `AnnualReturnPartB`. Part A's own order
number and latest flag are not mapped (rolling values of the later extract).

Part A figures are literal properties of the return: fundraising
(`raisesFundsFromPublic`, professional fundraiser, commercial participator,
agreements), `grantMakingIsMainActivity`, government contracts and grants
(flags, counts, income in GBP), trading subsidiary, six trustee-benefit flags,
`hasEmployeesPaidOver60000`, 17 salary bands (`employeesSalary60001To70000` …
`employeesSalaryOver500000`, number of employees per band) and
`countVolunteers`. `totalGrossIncome` / `totalGrossExpenditure` (literals, GBP)
repeat the gross totals the history table gives as `ccew:grossIncome` /
`grossExpenditure` resources on the `arsummary/…` node: of 572,655 Part A
returns also in the history, 571,416 have the same income and 571,420 the same
expenditure. 64,293 Part A returns of the 2026-08-07 state have no history row
(almost all cycles AR13–AR20 the history lacks for that charity), so the Part A
totals are the only gross totals for them. Part B and history are separate
nodes (§3).

Register events (`ccew:RegisterEvent ⊑ org:ChangeEvent`,
`event/{regno}-{linkno}/{order}`, 697,449): `eventOf` the charity (inverse
`hasRegisterEvent`), `eventType` (Standard registration 352,145, Removed 217,709,
Asset transfer out 49,045, CIO registration 44,042, Asset transfer in 27,491,
Re-registered 3,600, Previously excepted registration 3,417), `eventDate`,
`eventReason` (258,681, e.g. "Ceased to exist", "Amalgamated"), `eventOrder`,
and `associatedCharity` (116,634) for the other party of an asset transfer,
resolved through `assoc_organisation_number` against table `charity`. The
event's `charity_name`, `assoc_registered_charity_number` and
`assoc_charity_name` are not mapped (copies of the charity rows; 439 event
names differ from the 2026-08-07 name because of later renames). Note:
833 charities with status "Registered" on 2026-08-07 have "Removed" as their
last event up to that date.

Governing document (one per charity): `ccew:governingDocument`
(description), `ccew:charitableObjects` (up to 9,977 characters),
`ccew:areaOfBenefit` on the charity. Other names: `ccew:workingName`
(98,518) and `ccew:previousName` (76,063), one map each; 361 duplicate
(charity, type, name) rows merge. Other regulators: 8 `ccew:Regulator`
resources (`regulator/{slug}`, ⊑ `org:FormalOrganization`) with `rdfs:label`
and `ccew:regulatorWebsite` (6 have one), linked by `ccew:otherRegulator`
(11,920). Policies: 20 `ccew:CharityPolicy` concepts (`policy/{slug}`,
SKOS), `ccew:hasPolicy` (1,443,845 distinct pairs; 8 duplicate rows merge).
Published reports: 162 `ccew:PublishedReport`
(`report/{regno}-{linkno}/{type}/{date}`) with `reportAbout`, `reportType`,
`datePublished`, `reportLocation`. Template keys of all seven tables are stored
generated varchar columns (§8); slugs come from the immutable SQL function
`ccew_slug`, ISO dates from `ccew_iso_date`.

## Registered sites

`<#CharitySiteMap>` creates site data only where a postcode or the first
address line exists. The link `org:hasRegisteredSite` comes from its own map
`<#CharityRegisteredSiteMap>` with the same `WHERE` as the site map, because
`rdfs:range org:Site` would otherwise type an empty site node for every main
charity without an address (almost all of them removed charities):
`org:Site` = `hasRegisteredSite` = 171,440 = SQL, and no linked site lacks an
address property (`verify_sparql.py` checks 27–29).

## Verification

`mapping/verify_sparql.py` against the endpoint: all 111 checks pass. Checks 27–37: `org:Site` =
`hasRegisteredSite` = 171,440 and no site without address; Part A returns 635,735, of which
76,381 also Part B (same resource); typed `ccew:AnnualReturn` 1,884,514; untyped `COUNT(*)` =
SQL for every predicate mapped by more than one TriplesMap (`filedBy`, `cycleReference`,
period dates, `dueDate`, `receivedDate`, `hasAnnualReturn`, `rdfs:label`, `skos:prefLabel`); all
40 Part A properties (untyped `COUNT(*)` = SQL non-null; typed and untyped SUMs); every class
and property of events, governing document, other names (typed = untyped), regulators,
policies and reports; one sample against the source.
