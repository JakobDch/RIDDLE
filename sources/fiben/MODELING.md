# FIBEN — Modelling (Ontology + R2RML)

## Starting point: a schema derived from an ontology

FIBEN inverts the usual situation. Its relational schema was generated from
FIBO (Financial Industry Business Ontology) and the Financial Report Ontology, which is
visible in the column names: `HASLEGALNAME`, `ISDOMICILEDIN`, `ISCLASSIFIEDBY` are FIBO
properties written as SQL identifiers. The mapping is therefore recovered from the
schema rather than invented.

## Measured FIBO coverage

FIBO (prod quickstart, 132,590 triples, 2,717 classes, 1,004 properties) was downloaded
and matched against the FIBEN schema:

| | matched | total | |
|---|---|---|---|
| Tables → FIBO class | 18 | 152 | 12 % |
| Non-key columns → FIBO property | 40 | 68 | 59 % |

The gap is systematic. The 134 unmatched tables are XBRL disclosure concepts
(`AccountsPayableAndAccruedLiabilities`, `DeferredTaxAssetsAndLiabilities`,
`ShareBasedCompensation…`), i.e. US-GAAP reporting line items. FIBO models the
financial world (corporations, contracts, securities, holdings); XBRL models the
reporting of it. The two are complementary layers, so FIBO has no terms for these tables.

## Modelling approach

1. Reuse FIBO for 16 of the 18 classes and the type-compatible properties: `Corporation`,
   `Person`, `SecuritiesTransaction`, `Holding`, `ListedSecurity`, `MonetaryAmount`,
   `Address`, `Contract`, `Country`, `Currency`, … The tables `ASSET` and `DEBT` match the
   FIBO classes `Asset` and `Debt` by name only: their rows are reported line items
   (`Assets`, `AssetsCurrent`, `DebtCurrent`), so they belong to point 2.
2. Declare the 126 XBRL concept tables as subclasses of one
   `fiben:DisclosureConcept`, so they remain queryable as a group (530,024 distinct
   facts). The other 10 non-FIBO tables (`DISCLOSURE`,
   `ELEMENTOFFINANCIALSTATEMENT`, `ELEMENTSOFFINANCIALREPORT`, `FINANCIALREPORT`,
   `FINANCIALSERVICEACCOUNT`, `AUTONOMOUSAGENT`, the address tables, `FINANCIALMARKET`)
   are plain classes: they are not reporting line items.
3. Add the XBRL metric properties (value, period, unit, context dimensions) that FIBO
   does not have.

Result: 134 classes + 34 datatype properties + 156 object properties in the extension,
154 TriplesMaps generated from the DDL.

## XBRL facts, concepts and reports

The DDL models the XBRL layer as table-per-subclass:

- `ELEMENTSOFFINANCIALREPORT(id, ISMEMBEROF)` is the super-table: one row per report
  element, `ISMEMBEROF` → `FINANCIALREPORT`, which `ISPROVIDEDBY` a `CORPORATION`.
- `DISCLOSURE` and `ELEMENTOFFINANCIALSTATEMENT` hold the facts (value, unit, period,
  fiscal year); their primary key is a foreign key onto that super-table.
- 126 concept tables (`REVENUE`, `GOODWILL`, …; 118 under `DISCLOSURE`, 8 under
  `ELEMENTOFFINANCIALSTATEMENT`) hold only `(id, HASNAME)`; their id is a fact id.

The mapping follows that structure. A fact keeps its IRI (`…/disclosure/{id}` or
`…/elementoffinancialstatement/{id}`); the concept table types that IRI
(`fiben:REVENUE`, plus `fiben:hasName` "SalesRevenueNet"/"Revenues"), and the link table
puts `fiben:isMemberof` on it through two joins (one per fact table). Link rows whose
element is in neither fact table (7,511,912 of 8,120,084) keep the IRI family
`…/elementsoffinancialreport/{id}`. All three link maps assert
`fiben:ELEMENTSOFFINANCIALREPORT`; no `rdfs:subClassOf` connects it, the fact classes and
the concept classes, so no subject carries two class maps related by subclassing
(Ontop 5.4.0 miscounts aggregates over such subjects). Coverage: 208,158 of 208,158 disclosures and 443,794 of
443,794 statement elements reach a report and a corporation.

Two id overlaps exist in the source and are kept as published:
- 43,780 ids are both a disclosure and a statement element. All are `StockholdersEquity`
  facts with identical values, stored once under `STOCKHOLDERSEQUITY` (disclosure) and once
  under `EQUITY` (statement). The IRI families stay separate, so each appears twice, once
  per family, both linked to the same report.
- 14,198 statement ids are in both `COMPREHENSIVEINCOME` and `LOSS`, always with the name
  `NetIncomeLoss`; the fact carries both classes and one name.

## Verification against Ontop 5.4.0

`verify_sparql.py` (all 11,668,125 rows): every class (SQL distinct subject
IRIs over all maps of the class and its subclasses vs SPARQL `COUNT(DISTINCT ?s)`) and every
predicate (SQL distinct (s,o) vs untyped SPARQL `COUNT(*)`; non-distinct for the 8.1 M
link rows) match: 234 checks, including the 26 predicates mapped by more than one POM.
Typed and untyped `COUNT`/`SUM` of `fiben:hasMetricvalue` on the shared fact IRIs equal
SQL. Selected figures:

| Class / predicate | SPARQL = SQL |
|---|---:|
| `fibo:Corporation` | 2,324 |
| `fibo:Person` | 50,100 |
| `fibo:Holding` / `SecuritiesTransaction` | 534,473 / 500,000 |
| `fibo:MonetaryAmount` | 502,745 |
| `fiben:DISCLOSURE` / `ELEMENTOFFINANCIALSTATEMENT` | 208,158 / 443,794 |
| `fiben:REVENUE` / `GOODWILL` / `LONGTERMDEBT` | 42,474 / 34,290 / 20,315 |
| `fiben:DisclosureConcept` | 476,683 |
| `fiben:ELEMENTSOFFINANCIALREPORT`, `fiben:isMemberof` (non-distinct) | 8,163,864 |
| `fiben:hasMetricstartdate` / `hasMetricenddate` | 651,952 each |

Example queries: companies with ticker symbols, and XBRL figures by company and year,
e.g. Apple (`AAPL`) `SalesRevenueNet`, yearly: FY2014 182,795,000,000 · FY2015
233,715,000,000 · FY2016 215,639,000,000 · FY2017 229,234,000,000 USD.

## Modelling notes

1. Reusing a large third-party ontology needs a type compatibility check, not only a
   name match. Three mismatches each make Ontop abort:
   - `hasName`, `hasEffectiveDate`, `hasDateOfBirth` … are ObjectProperties in FIBO
     (it reifies names and dates into objects) while FIBEN stores literals.
   - `hasURL` is a DatatypeProperty but with `rdfs:range xsd:anyURI`; the mapping supplied
     `xsd:string`.
   - `hasName` exists twice in FIBO, as ObjectProperty and as DatatypeProperty in
     different modules. A name-based index picks one of them.
   The generator therefore checks declared type and range, and skips ambiguous names
   entirely.
2. The full FIBO crashes Ontop 5.4.0 with an internal
   `ClassCastException: RDFTermTypeConstantImpl cannot be cast to Variable` (133k triples
   with many constructs outside OWL 2 QL). The ontology therefore uses a FIBO subset
   (`fibo-subset.ttl`, 31 terms / 61 triples) containing only the terms the
   mapping uses, with their labels but without axioms.
3. Postgres truncates identifiers at 63 characters, and 6 FIBEN table names are longer;
   4 of them collide after truncation (all `SHAREBASEDCOMPENSATIONARRANGEMENT…OPTION*`).
   The loader shortens them deterministically (54 chars + 8-char hash) and writes a name
   map that the R2RML generator reuses (`generators/fiben_namemap.json`).
4. The CSVs have no header row; columns follow DDL order (checked against
   `CORPORATION.csv`: `1000,7372,237,ACCL,Accelrys`).
5. DB2 timestamp format `2011-01-16-00.00.00.000000` is not ISO and needs conversion.
   The XBRL period dates (`HASMETRICSTARTDATE`/`ENDDATE`) are written as `YYYYMMDD`
   (`20150930`); the loader converts both formats.
6. The data are sparse: only 2,745 of 502,745 `MONETARYAMOUNT` rows carry an amount (the last
   traded prices of the listings; transaction prices have none).
7. One FK property name, two targets. `ISMANAGEDBY` points to `CORPORATION` in
   `CONTRACT` and to `PERSON` in `FINANCIALSERVICEACCOUNT`. A single `rdfs:range`
   (Corporation) would type the 100 account managers as corporations; such properties get
   no range (`fibo:Corporation` = 2,324 = SQL).

## Limitations

- FIBEN has neither LEI nor CIK (only `HASTICKERSYMBOL` and `HASLEGALNAME`), so the
  bridge to `../gleif_l1` is not possible by key. SEC's public `ticker → CIK` file plus
  GLEIF's EDGAR URLs could provide it; this link is not included.
- The disclosure concepts are not aligned to the XBRL US-GAAP taxonomy. The 124 concept
  classes carry only `rdfs:label` and `skos:notation`.

## Reproduction

```bash
python load_fiben.py                    # all rows; FIBEN_SCHEMA=stage loads beside the live data
python generators/gen_fiben.py          # generates ontology + R2RML from the DDL
python verify_sparql.py
```
