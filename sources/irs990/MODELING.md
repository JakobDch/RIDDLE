# Modelling decisions — irs990

## 1. The missing GLEIF link as a modelled property

`uk_charity` has a GLEIF link (RA000589, 10,804 hits).
`irs990` has none: the GLEIF
Registration Authorities List v1.8.1 (1,050+ registers) contains no
code for the IRS or the EIN; all 66 US entries are state registers
or sectoral supervisory authorities (SEC EDGAR keeps the CIK, not the EIN).

Therefore no `gleif-L1:BusinessRegistryIdentifier` instance is created. The
EIN is `irs:ein ⊑ org:identifier`, an identifier but not a register anchor.

`verify_sparql.py` checks this absence (check 17: 0 GLEIF register
instances), so it is a verifiable property of the VKG.

The key join of this dataset is 990 ↔ BMF via the EIN:
695,012 of 728,719 filings (95.4 %).

## 2. Catalogue and returns are modelled separately

Loaded are all twelve XML batches the IRS published for 2024
(`2024_TEOS_XML_01A` … `12A`, 728,719 returns). A batch is an IRS processing
batch, not a calendar month of filings: the returns cover tax periods ending
2019–2024, most of them 2023. The annual catalogue (index 2024) is in the VKG
as a class of its own, `irs:FilingCatalogEntry`; `irs:hasXmlFiling` connects an
entry to its loaded return.

Which catalogue entries have a loaded return stays queryable (anti-join on
`irs:hasXmlFiling`); for 2024 the set is empty (all 728,719 entries have their
return). The catalogue keeps its own form type, DLN, taxpayer name and
submission date, and it names 30,164 EINs that are not in the BMF.

## 3. Core-field subset instead of ~10,000 XPaths

MeF XML is not XBRL: the same field is named differently depending on the
`returnVersion` and sits at a different depth. Instead of fixed XPaths the loader
searches for element local names (namespace ignored), the same normalisation
performed by the *Master Concordance File* of the Nonprofit Open Data Collective,
restricted to the core-field subset.

The extracted fields are those that are stable across the current versions and
almost completely populated in the full 990s (Part I summary 100 %, balance
sheet 81–100 %). Not extracted are Schedules I/J/R, the programme descriptions
and the 990-EZ-/990-PF-specific fields; the README gives the reasons.

Filings under schema version 2013v3.0 are discarded (recommendation of the
Nonprofit Open Data Collective); the 2024 batches contain none (oldest:
2019v5.0), and the rule remains in the loader.

The schema drift stays visible: `irs:returnVersion` is present in the graph
(21 different versions, 2019v5.0–2023v7.0).

## 4. Two figures for the same assets

The BMF keeps its own totals (`ASSET_AMT`/`INCOME_AMT`/`REVENUE_AMT`) from the
latest state known to the IRS; the filing keeps the figures of the
tax year. Both are modelled separately:

- `irs:bmfAssetAmount` / `irs:bmfRevenueAmount` → dedicated
  `fibo:Asset`/`fibo:Income` nodes attached to the organisation
- `irs:FinancialItem` → attached to the filing

"How many assets does X have?" is answered differently depending on the source;
merging the two would remove this ambiguity.

## 5. Structure parallel to uk_charity

| uk_charity | irs990 |
|---|---|
| `ccew:Charity ⊑ org:FormalOrganization` | `irs:ExemptOrganization ⊑ org:FormalOrganization` |
| `ccew:AnnualReturn` | `irs:Form990Filing` |
| `ccew:FinancialItem ⊑ fibo:MonetaryAmount` | `irs:FinancialItem ⊑ fibo:MonetaryAmount` |
| `ccew:FinancialPosition ⊑ skos:Concept` | `irs:FinancialPosition ⊑ skos:Concept` |
| What/Who/How classification | NTEE major groups (26) |

The same question can therefore be put to both registers in the same form.

The 14 amount columns are unpivoted as in `uk_charity`, via
`CROSS JOIN LATERAL (VALUES …)` (5,876,510 financial items) with
`WHERE v.amt IS NOT NULL`; the code list is a table.

## 6. Tax exemption is a status

`irs:ExemptOrganization ⊑ org:FormalOrganization`, not equated: recognition
under IRC 501 is a status that an organisation has, not a
kind of organisation. The legal form stands alongside it (`irs:organizationCode`:
Corporation / Trust / Association).

The 501(c) subsection is a SKOS code list (36 entries): (c)(3)
charity vs. (c)(6) business league is a substantive difference that
appears in the raw data only as a number.

## 7. OWL inference and class counts

| Query | SPARQL | rows |
|---|---:|---:|
| `?s a irs:Form990Filing` | 728,719 | 728,719 |
| `?s a irs:ExemptOrganization` | 2,013,727 | 1,983,563 |

`irs:catalogEntryFor` (`rdfs:range irs:ExemptOrganization`) also creates
organisation IRIs for the 30,164 catalogue EINs without a BMF entry.
Catalogue entries carry their object ID as `irs:catalogObjectId`
(domain `irs:FilingCatalogEntry`), not as `irs:objectId`, whose
`rdfs:domain irs:Form990Filing` would type all 728,719 catalogue IRIs as filings
as well; `irs:hasXmlFiling`'s range only types the filing IRIs, which are filings
anyway.

Both figures are recorded in `verify_sparql.py` as checks of their own
(13, 14) and compared with the exact SQL expectation. The substantive counts run
over a characteristic property (`irs:ein`, `irs:returnVersion`). Benchmark
questions that count organisations have to take the effect into account.

## 8. Personal data

Under IRC § 6104, Form 990 data, including officer/key-employee compensation
(`Form990PartVIISectionAGrp`), are public records that the IRS publishes for
this purpose.

The compensation data are not loaded: the dataset targets organisational
finances. Compensation data on named natural persons are not needed for the
benchmark questions but increase the sensitivity of the collection.
`uk_charity` leaves out its trustee table for the same reason.

The BMF field `ICO` ("in care of") sometimes names a natural person; the
mapping declares `irs:inCareOf`, but the loader sets the column to NULL, so the
property carries no data.

## 9. Technical pitfalls

- The EIN is zero-padded to 9 digits; the BMF delivers it partly without the
  leading zero, and without normalisation the join fails.
- The EIN appears twice in the header (filer *and* `PreparerFirmEIN`); the
  parser takes the filer's, otherwise the tax advisory firm would become
  the reporting organisation.
- Views with varchar keys (`v_filing`, `v_bmf`), for the same
  reason as in `uk_charity`: Ontop unions TriplesMaps via SQL UNION,
  `integer` meets `text`, PostgreSQL aborts; a `::text` in the mapping is
  optimised away.

## 10. Loader details

- Name and address of the filer are read from `ReturnHeader/Filer`. Taking the first
  element of each local name in the whole return would pick the paid preparer's firm,
  because `PreparerFirmGrp` precedes `Filer` in the return header.
- 501(c)(3) status. `is_501c3` is true for `Organization501c3Ind` and for
  `Organization501c3ExemptPFInd` (the form in which a 990-PF states it), false where
  another exemption is stated, NULL where the return states none.
- 501(c) type is the attribute `organization501cTypeTxt` of `Organization501cInd`,
  not an element.
- Loading runs one commit per XML batch and is idempotent (`ON CONFLICT DO NOTHING`).
  Per batch: index rows = XML files = parsed = loaded, 0 parse errors, 0 returns below
  2013v3.0, 0 returns without filer EIN. Figures per batch are in `data/DOWNLOAD.md`.

## 11. Indexes for organisation queries

The views `v_bmf` / `v_filing` expose the EIN as `CAST(ein AS varchar)`; Ontop joins
organisations and filings on that expression. Without an index PostgreSQL scans all
1.98 million BMF rows once per row of the outer join, so e.g. "name and total assets of
organisations X and Y via their filing" exceeds a 5-minute statement timeout. Two
expression indexes in `schema.sql` (`ix_bmf_ein_txt`, `ix_filing_ein_txt`) bring such a
query to about 1 s.

## 12. Columns mapped beyond the core fields

| Column | Term |
|---|---|
| `eo_bmf.income_amt` | `irs:bmfIncomeAmount` |
| `eo_bmf.pf_filing_req_cd` | `irs:pfFilingRequirementCode` |
| `eo_bmf.group_code` | `irs:groupExemptionNumber` (`0000` = no group, left out) |
| `eo_bmf.activity`, `tax_period`, `asset_cd`, `income_cd`, `acct_pd` | `irs:activityCode`, `irs:bmfTaxPeriod`, `irs:assetCode`, `irs:incomeCode`, `irs:accountingPeriod` |
| `irs990_filing.address_line1`, `city_nm`, `state_abbreviation_cd`, `zip_cd` | `irs:filerAddressLine`, `irs:filerCity`, `irs:filerState`, `irs:filerZip` |
| `irs990_filing.organization_501c_type_txt` | `irs:organization501cType` |
| `irs990_filing.activity_or_mission_desc` | `irs:activityOrMissionDescription` |
| `irs990_index.return_type`, `dln` | `irs:catalogReturnType`, `irs:documentLocatorNumber` |

Unmapped columns: `irs990_index.return_id` (IRS-internal), `filing_type` (always
`EFILE`), `xml_batch_id` (batch name). `irs:isPrivateFoundation` is declared but
unpopulated: which foundation codes count as "private foundation" is a reading the
benchmark leaves open (`irs:foundationCode`).

Not loaded: the XML subset beyond the core fields (see above), e.g. officer
compensation (personal data), Schedule data, program service accomplishments.

## 13. Data caveats

- One organisation, several filings. 71,526 EINs have more than one filing in the
  2024 batches (990 and 990-T for the same period, returns for two tax periods, amended
  returns); sums of filing amounts per organisation count each, and a filter on
  `irs:taxPeriodEnd` selects one period. A 990-T carries none of the extracted
  balance-sheet amounts. Facts attached to the organisation from filings
  (`irs:legalDomicileState`, `irs:formationYear`, `irs:website`, `irs:is501c3`) can be
  multi-valued for them.
- 33,707 filings (30,164 EINs) have no BMF organisation.
- Range inference (check 14): `irs:catalogEntryFor` types the 30,164 catalogue EINs
  without BMF entry as organisations, so `?o a irs:ExemptOrganization` counts 2,013,727;
  `?f a irs:Form990Filing` counts the 728,719 filings (check 13).
- Three addresses: BMF site (`irs:state` …), the filer address in the return
  (`irs:filerState` …) and the legal domicile (`irs:legalDomicileState`) can differ.
- Three asset/income sources: BMF amounts (`irs:bmfAssetAmount`, `bmfIncomeAmount`,
  `bmfRevenueAmount`, latest state known to the IRS), BMF size classes (`irs:assetCode`,
  `irs:incomeCode`) and the filing's financial items.

## 14. Verification

`mapping/verify_sparql.py` runs 115 checks against the endpoint `:18145`; all pass.
Besides the substantive checks it compares typed and untyped counts and sums (checks
32–36) and runs one check per class and per predicate of the mapping (SQL distinct
subjects / (s, o) pairs over all maps vs SPARQL; untyped `COUNT(*)` for the predicates
mapped by several POMs: `rdfs:label`, `skos:notation`, `skos:prefLabel`,
`fibo:hasAmount`, `fibo:hasCurrency`). Checks 5 and 6 (`COUNT(DISTINCT)` over the
5,876,510 financial items) are the slowest; run the script with
`PGOPTIONS="-c statement_timeout=0"` so the SQL side is not cut off by a statement
timeout.

## 15. Query cost of financial items

Financial items are an unpivot of 14 columns of `irs990_filing` (`CROSS JOIN LATERAL
(VALUES …)`); Ontop joins them to the filing on `CAST(object_id AS TEXT)`, so
PostgreSQL materialises the unpivot of all 728,719 filings (5.9 million rows) for each
join instead of using the primary key. A query that picks the financial items of a
few named filings therefore takes several seconds regardless of how the filings are
selected (e.g. two organisations and `irs:taxPeriodEnd`: about 8 s through Ontop,
14 s for the generated SQL under `EXPLAIN ANALYZE`). An index on
`irs990_filing (ein, tax_period_end_dt)` is not used by that plan and is not created;
the filing lookup itself is served by `ix_filing_ein_txt`.

## 16. Merged ontology

`irs990_all.ttl` (in `../../endpoints/irs990/`) is the `irs:` vocabulary merged with the
W3C Organization Ontology and the FIBO subset by `../_shared/merge_ontology.py`
(`python ../_shared/merge_ontology.py <out.ttl> <in1.ttl> <in2.ttl> ...`; convert to LF
line endings afterwards when run on Windows).
