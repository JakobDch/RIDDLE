# UK Charity Commission (England & Wales) — register + annual accounts

The nonprofit counterpart to [`fiben`](../fiben/): financial reports of
organisations that are not listed on a stock exchange. 397,826 charities,
79,208 of them with a complete SORP/SoFA financial report over 37 positions.

Within family F7 (organisational finances beyond the stock exchange), this dataset carries
the only direct GLEIF link: `uk_charity` ↔ [`gleif_l1`](../gleif_l1/) via the registration
authority RA000589. Against the GLEIF golden copy of 2026-11-04 served by `gleif_l1`,
10,880 charity numbers (10,925 LEIs) match a main charity (see "The GLEIF link in
figures").

## Contents

| Artefact | Content |
|---|---|
| source data | 12 of the 13 ZIPs of the Full Register Download (165 MB, tab-separated text): 5 core tables as of 2026-08-07, 7 further tables as of 2026-11-04, without the trustee table (personal data) |
| ontology (`endpoints/uk_charity/uk_charity_all.ttl`) | `uk-charity.ttl` merged with the reused `w3c-org.ttl`, `fibo-subset.ttl`, `gleif-bridge.ttl` |
| `mapping/` | `schema.sql` (6 core tables), `schema_supplementary.sql` (7 further tables + derived `annual_return`), `load_uk_charity.py`, `verify_sparql.py`, `gleif_ra589_ids.json`; R2RML (41 TriplesMaps) in `endpoints/uk_charity/uk_charity.r2rml.ttl` |

All 111 SPARQL checks pass, including every class and property of the seven further tables
(see [MODELING.md](MODELING.md)). Endpoint: `uk_charity-ontop`, port 18143.

## Tables

| Table | Rows |
|---|---:|
| `charity` | 397,826 (185,460 Registered / 212,366 Removed) |
| `charity_annual_return_partb` | 79,208 filings × 50 columns |
| `charity_annual_return_history` | 1,245,957 |
| `charity_classification` | 1,742,637 |
| `charity_area_of_operation` | 539,602 |
| `sofa_position` (code list) | 37 |
| `charity_annual_return_parta` (2026-11-04) | 668,628 (635,735 mapped) |
| `charity_event_history` (2026-11-04) | 700,828 (697,449 mapped) |
| `charity_governing_document` (2026-11-04) | 399,015 (397,823 mapped) |
| `charity_other_names` (2026-11-04) | 175,326 (174,993 mapped) |
| `charity_other_regulators` (2026-11-04) | 11,938 (11,920 mapped) |
| `charity_policy` (2026-11-04) | 1,445,402 (1,443,853 mapped) |
| `charity_published_report` (2026-11-04) | 176 (162 mapped) |
| `annual_return` (derived: returns with Part A and/or Part B) | 638,562 |

Totals: 12 source tables with 7,406,543 rows (core 4,005,230; further
3,401,313) plus the 37-row code list. The trustee table, the 13th table, is not
loaded (personal data).

### Two extract dates

The five core tables are the daily extract of 2026-08-07. The seven further
tables are the extract of 2026-11-04 (the download host keeps only the
current day). To keep the graph one consistent register state, rows of the
further tables are mapped only when they belong to the state of 2026-08-07
(column `in_snapshot`): the charity is in table `charity`, and dated rows are on
or before 2026-08-07 (annual return received, event, report published). Not
mapped, but loaded: 32,893 Part A returns received 2026-08-08 to 2026-11-03,
3,357 register events after 2026-08-07, 14 reports published after it, and the
rows of 1,192 charities registered after 2026-08-07. Undated content (governing
document, other names, regulators, policies) is that of 2026-11-04. 2,827
Part B returns of 2026-08-07 have no Part A in the later extract (they left its
five-period window).

## Characteristics

- 37 financial positions instead of one total. Part B is a complete SoFA
  report (Charities SORP / FRS 102). Unpivoted via `CROSS JOIN LATERAL`, it
  yields 2,913,858 financial items, each with amount, currency (GBP) and
  SKOS position. "How much did X spend?" thus has different correct answers
  depending on the position meant.
- Two levels of detail of the same thing: `AnnualReturnPartB` (37
  positions, only charities with income > 500k GBP) against
  `AnnualReturnSummary` (2 gross totals, all charities), a contrast in level of detail
  like `bsee` ↔ `npd`.
- The GLEIF link: the charity number is materialised as a dedicated
  `gleif-L1:BusinessRegistryIdentifier` instance, built the same way as in `gleif_l1`,
  so the federated join is a pure graph join without literal conversion.
- Three-facet classification (What 17 / Who 7 / How 10 codes) and
  453 areas of operation with a `skos:broader` hierarchy.
- Registered office ≠ area of operation: a charity with its registered
  office in London may operate in Kenya. The two are modelled separately
  (`org:hasRegisteredSite` vs. `ccew:operatesIn`).

## The GLEIF link in figures

Against the GLEIF Golden Copy of 2026-08-07 (3,397,167 LEI records):

| | Count |
|---|---:|
| LEIs with `RegistrationAuthorityID = RA000589` | 10,981 |
| of which exactly onto one main charity | 10,804 (98.4 %) |
| additionally resolvable as a linked sub-charity | 47 → 10,851 (98.8 %) |
| of which onto currently registered charities | 9,835 |
| LEIs with `RA000585` (Companies House) | 111,060 |
| of which onto a charity company number | 1,296 |

Both registration numbers are zero-padded to eight digits, so no
normalisation is required. The 10,935 RA000589 registration numbers are
included as `mapping/gleif_ra589_ids.json`, so that the check is reproducible
without a 500 MB download (`verify_sparql.py`, check 15).

Live data space (`gleif_l1` = golden copy of 2026-11-04): 11,061 `gleif_l1` records under
RA000589 (11,059 with a registration number, 11,014 distinct numbers); 10,880 charity
numbers / 10,925 LEIs match a main charity, and 9,913 of these charities are currently
registered (SQL across both databases).
Selective federated joins answer through FedX (e.g. charities with "Gallery" in
their name: 12 rows); a federated `COUNT` over the whole link exceeds the
federation's 600 s limit.

## Ontology: reuse in figures

The backbone is reused, the leaf fields are own terms:

| Level | in the mapping | of which reused |
|---|---:|---:|
| Classes | 17 | 4 (`org:Site`, `fibo:MonetaryAmount`, `fibo:Income`, `gleif-L1:BusinessRegistryIdentifier`); own classes reuse `org:` as superclasses (`ccew:RegisterEvent ⊑ org:ChangeEvent`, `ccew:Regulator ⊑ org:FormalOrganization`) |
| IRI-valued predicates | 22 | 6 (`org:classification`, `org:subOrganizationOf`, `org:hasRegisteredSite`, `skos:broader`, `fibo:hasCurrency`, `gleif-base:isRegisteredIn`) |
| Literal-valued predicates | 107 | 6 (`rdfs:label`, `skos:prefLabel`, `skos:notation`, `fibo:hasAmount`, `dct:modified`, `gleif-L1:hasEntityID`) |

(Counted from the mapping.) The own literal properties are leaf fields of the source
(`ccew:claimsGiftAid`, `ccew:cioIsDissolved` …), terms of English charity law without a
counterpart in `org:`/FIBO. Every own term carries a definition in the ontology.

## Personal data

`publicextract.charity_trustee.txt` is not loaded. The table contains names
of natural persons (trustees). It is published under OGL v3.0 and would be
legally usable, but the dataset covers organisational finances, not persons.
Residual personal reference in contact fields (`charity_contact_email`,
`charity_contact_phone`) concerns the organisation, not named persons.

None of the seven further tables has a column holding names of natural persons or contact
details, so all their columns are loaded. Part A asks about trustees only as yes/no answers
for the organisation (e.g. whether any trustee received a benefit) and gives employee
numbers per salary band, never names. Names of natural persons occur only
incidentally inside organisation names and free text, as they do in
`charity_name` (6,689 charity names with a title such as
"MRS"/"REV"): charity and other names named after a benefactor ("MRS ELIZABETH
TUCKFIELD", 929 of 175,326 other names), historical wills in the governing
document description ("WILL OF MISS EMMA RICE DATED 11 FEB. 1949", 291 of
399,015) and charitable objects (956). `regulator_web_url` and
`report_location` are web addresses of public bodies and of gov.uk pages.

## Notes and pitfalls

- The Part B key is (regno, ar_cycle_reference,
  fin_period_order_number): 60 charities report two accounting periods in
  one cycle (change of financial year).
- `charity_annual_return_history` contains 5 duplicate rows (all
  AR17). The VKG therefore shows 1,245,952 instead of 1,245,957 nodes (RDF set
  semantics).
- Part A and Part B are one return. Part A is mapped onto the same
  `annualreturn/…` resource as Part B, matched on (charity, cycle, period
  start). `fin_period_order_number` is a rolling slot (1 = latest of the last
  five periods) that shifts between extracts, so it cannot match the two
  extract dates. Returns with Part A only get the period start as IRI key
  (`annualreturn/{regno}/{cycle}/{yyyy-mm-dd}`).
- Ontop and column types: the IRI templates must build on `varchar`
  columns (stored generated columns `regno`, `linkno`, `cyc`, `ord`, `pstart`
  of the tables, MODELING §8). A `::text` in the mapping is optimised away; the
  query then fails with `UNION types text and integer cannot be matched`
  while the endpoint is running and reported as "healthy". Details in
  `mapping/schema.sql`.
- `org:siteAddress` is an object property; populating it with a string
  makes Ontop abort with `MappingOntologyMismatchException`. Address lines
  therefore go to dedicated datatype properties.
- Removal reasons are administrative, not a merger record. The reasons
  entered for a removal or an asset transfer ("Amalgamated", "Transfer of
  funds", "Funds transferred (gi)", "Ceased to exist", …) are not applied
  consistently: the Paddock Wood branch of the Royal Naval Association carries
  two asset-transfer events into the national body in 2024, one with
  "Amalgamated" and one with "Funds transferred (gi)". The reliable record of
  a merger is the asset-transfer event itself (`ccew:eventType "Asset transfer
  in"` / `"Asset transfer out"` with `ccew:associatedCharity`), which links the
  dissolving charity to the receiving one whatever reason was entered.

Licence: Open Government Licence v3.0, see [ATTRIBUTION.md](ATTRIBUTION.md).
