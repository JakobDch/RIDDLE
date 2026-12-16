# IRS Form 990 + EO Business Master File — US nonprofits

The main dataset of family F7: tax returns of US
nonprofits from the IRS Modernized e-File XML, joined with the
complete organisation register. 1,983,563 tax-exempt
organisations, 728,719 filings (all twelve XML batches the IRS
published for 2024) and the matching 728,719 catalogue entries of the
2024 index.

The US counterpart to [`uk_charity`](../uk_charity/), with one
asymmetry: there is no GLEIF bridge here (see below).

## Files

| Artefact | Content |
|---|---|
| `data/` | `DOWNLOAD.md` only; the raw data (4.4 GB zipped XML, 435 MB CSV) are downloaded, not part of the repository |
| ontology | [`../../endpoints/irs990/irs990_all.ttl`](../../endpoints/irs990/irs990_all.ttl): the `irs:` vocabulary merged with the reused W3C Organization Ontology and a FIBO subset |
| `mapping/` | `schema.sql` (6 tables + 2 views), `load_irs990.py`, `verify_sparql.py`; the R2RML mapping (22 TriplesMaps) is [`../../endpoints/irs990/irs990.r2rml.ttl`](../../endpoints/irs990/irs990.r2rml.ttl) |

`verify_sparql.py` runs 115 SPARQL checks against the endpoint (see [MODELING.md](MODELING.md)); all pass. Endpoint: `irs990-ontop`, port 18145, PostgreSQL database `irs990` (about 1.2 GB).

## Tables

| Table | Rows | Source |
|---|---:|---|
| `eo_bmf` | 1,983,563 | EO BMF, 4 state CSVs |
| `irs990_index` | 728,719 | annual index 2024 |
| `irs990_filing` | 728,719 | the twelve 2024 XML batches `2024_TEOS_XML_01A` … `12A` (MeF XML) |
| `financial_position` (code list) | 14 | |
| `ntee_code` (code list) | 26 | NTEE major groups |
| `subsection_code` (code list) | 36 | IRC 501(c) |

Derived: 5,876,510 financial items, 4 form types, 21 MeF schema versions.

The XML batches are IRS processing batches, not the filings of one calendar
month: the returns of 2024 cover tax periods ending 2019–2024 (2023: 594,434;
2024: 90,988; 2022: 29,084; 2021: 13,815; 2020: 356; 2019: 42). Form mix
990 363,100 / 990-EZ 215,355 / 990-PF 126,982 / 990-T 23,282 (= the index).

## No GLEIF link for the EIN

There is no GLEIF join for the EIN. The GLEIF Registration Authorities List v1.8.1 (1,050+ registers)
contains no code for the IRS or the EIN. All 66 US entries are
individual state registers (RA000594–RA000644, e.g. RA000602 Delaware) or
sectoral supervisory authorities: RA000665 SEC EDGAR (CIK), RA000744 FDIC, RA000745 NCUA,
RA000746 NAIC, RA000792 OCC, RA001033 FINRA, RA001102 NY Charities Bureau.
In the local GLEIF L1 holdings, too, no US record carries an EIN as
`RegistrationAuthorityEntityID`.

This mapping therefore creates no
`gleif-L1:BusinessRegistryIdentifier` instance, unlike `uk_charity`, where
RA000589 links the register to GLEIF. `verify_sparql.py` checks this
(check 17: 0 GLEIF register instances).

The same question ("Link this organisation to its LEI") is therefore
answerable in England and not in the USA. The key join of this dataset is
990 ↔ BMF via the EIN: 695,012 of 728,719 filings (95.4 %) find their
organisation in the BMF.

## Why this dataset

- The catalogue and the returns are separate, linked sources. The annual
  index lists all 728,719 filings for 2024; `irs:hasXmlFiling` links each entry
  to its loaded return. With all twelve batches loaded every 2024 entry has its
  return (the anti-join "catalogue entry without XML" is empty); the
  index also names 30,164 EINs that are not in the BMF.
- Schema drift is queryable. Across the versions, MeF has ~10,000 XPaths;
  the data contain 21 different `returnVersion` values (2019v5.0–2023v7.0). The
  version is kept in the graph as `irs:returnVersion`.
- There are two figures for the same assets. The BMF keeps its own totals
  (`ASSET_AMT`/`INCOME_AMT`/`REVENUE_AMT`) from the latest state known to the
  IRS; the filing keeps the figures of the tax year. Both are modelled
  separately (`irs:bmfAssetAmount` vs. `irs:FinancialItem`), because
  "How many assets does X have?" is answered differently depending on the source.
- Four form types (990 / 990-EZ / 990-PF / 990-T) with
  differing levels of detail: 990-EZ is the short form, 990-PF applies to
  private foundations.
- NTEE taxonomy (26 major groups) as the counterpart to the
  What/Who/How classification of `uk_charity`.

## Core-field subset and what is not extracted

MeF XML is not XBRL. Instead of fixed XPaths the loader searches for
element local names (namespace ignored), the same normalisation performed
by the *Master Concordance File* of the Nonprofit Open Data Collective,
restricted to the core-field subset.

Loaded fields (degree of population measured in the 363,100 full 990s):

| Area | Fields | Population |
|---|---|---|
| Header | EIN, name, period, type, `returnVersion`, address | 100 % |
| Part I | Total Revenue/Expenses, Contributions, Program Service Revenue, Investment/Other Income, Grants Paid, Salaries | 100 % |
| Balance sheet | Assets/Liabilities BOY+EOY, Net Assets, Gross Receipts | 81–100 % |
| Description | Mission, year of founding, domicile, website, employees, volunteers | 72–100 % |

Not extracted:

- `Form990PartVIISectionAGrp`: names and compensation of officers,
  directors and key employees. See "Personal data".
- Schedule I (itemised list of grants awarded), Schedule J
  (compensation details), Schedule R (related organisations),
  `ProgramSrvcAccomplishmentGrp` (programme descriptions): each would need
  tables of its own and version-specific handling; the total of grants is
  contained in `CYGrantsAndSimilarPaidAmt`.
- 990-EZ-/990-PF-specific fields: filings of these types are
  loaded and typed, but only with the shared core fields.
- Filings under schema version 2013v3.0 are discarded, following the
  recommendation of the Nonprofit Open Data Collective. The 2024 batches
  contain no such filing (oldest version: 2019v5.0); the rule remains in the
  loader.

## Personal data

Officer compensation is not modelled.

Under IRC § 6104, Form 990 data are public records, and the IRS publishes
them for this purpose. The dataset nevertheless leaves them out, because it
targets organisational finances: compensation data on named natural persons
are not needed for the benchmark questions but increase the sensitivity of
the collection. `uk_charity` leaves out its trustee table for the same reason.

The BMF field `ICO` ("in care of") sometimes names a natural person as
contact. The mapping declares it as `irs:inCareOf`, but the loader sets the
column to NULL, so the property carries no data (see [ATTRIBUTION.md](ATTRIBUTION.md)).

## Ontology reuse

| Level | in the mapping | of which reused |
|---|---:|---:|
| Classes | 11 | 3 (`org:Site`, `fibo:Asset`, `fibo:Income`) |
| Object/structural predicates | 17 | 5 (`org:hasRegisteredSite`, `fibo:hasAmount`, `fibo:hasCurrency`, `skos:*`) |
| Datatype properties | 35 | 1 |

`irs:ExemptOrganization ⊑ org:FormalOrganization`,
`irs:FinancialItem ⊑ fibo:MonetaryAmount`, the same structure as in
`uk_charity`, so that the two nonprofit registers can be queried the same way.
The 34 own datatype properties are leaf fields of US tax law
(`irs:deductibilityCode`, `irs:foundationCode` …), each with its rationale in
the ontology (`irs990_all.ttl`).

## Notes

- OWL inference changes class counts:
  `COUNT { ?s a irs:ExemptOrganization }` returns 2,013,727 instead of
  1,983,563, because `irs:catalogEntryFor` has `rdfs:range irs:ExemptOrganization`
  and 30,164 catalogue EINs have no BMF entry. `?s a irs:Form990Filing` equals
  the loaded filings (728,719): catalogue entries carry their own
  `irs:catalogObjectId`, not the filing property `irs:objectId` (whose
  `rdfs:domain irs:Form990Filing` would type them as filings). Both counts are
  checks of their own in `verify_sparql.py` (13, 14); the substantive counts also run over a
  characteristic property (`irs:ein`, `irs:returnVersion`).
- The EIN is zero-padded to 9 digits everywhere; the BMF delivers it
  partly without the leading zero.
- The EIN appears twice in the header (filer and `PreparerFirmEIN`); the
  parser takes the filer's.

Licence: US Public Domain, 17 U.S.C. § 105, see [ATTRIBUTION.md](ATTRIBUTION.md).
