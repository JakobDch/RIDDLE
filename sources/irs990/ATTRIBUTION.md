# Attribution — IRS Form 990 e-File + EO Business Master File

## Sources

### 1. Form 990 series downloads (Modernized e-File XML)

- Publisher: Internal Revenue Service (IRS), U.S. Department of the Treasury
- Page: https://www.irs.gov/charities-non-profits/form-990-series-downloads
- Downloaded:
  - `https://apps.irs.gov/pub/epostcard/990/xml/2024/2024_TEOS_XML_{01A…12A}.zip`
    (twelve IRS processing batches of 2024, 4,390,910,270 bytes, 728,719 filings
    with tax periods ending 2019–2024; batch `01A` 104,816,571 bytes, 17,246 filings;
    sizes per batch in `data/DOWNLOAD.md`)
  - `https://apps.irs.gov/pub/epostcard/990/xml/2024/index_2024.csv`
    (91,056,866 bytes, 728,719 catalogue entries — annual index 2024)
- Retrieved: 2026-08-08 (index, batch `01A`), 2026-11-04 (batches `02A`–`12A`,
  `01A` and index again, unchanged)

### 2. Exempt Organizations Business Master File (EO BMF)

- Page: https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf
- Downloaded: `https://www.irs.gov/pub/irs-soi/eo{1,2,3,4}.csv`
  (1,983,563 organisations, 344 MB in total)
- Retrieved: 2026-08-08

## Licence: US Government Work / Public Domain

The IRS pages themselves carry no explicit licence statement (checked
2026-08-07 and 2026-08-08). The legal basis is the status as a
US Government work. Verbatim quotation from resources.data.gov
(https://resources.data.gov/open-licenses/, read 2026-08-07):

> "Data and content created by government employees within the scope of their
> employment are not subject to domestic copyright protection under
> 17 U.S.C. § 105."

> "Government works are by default in the U.S. Public Domain."

> "U.S. government works enter the public domain automatically under
> 17 U.S.C. § 105, so no license grant is required."

### Statutory duty to publish the data themselves

The 990 data are published by the IRS **precisely for the purpose of public
inspection: IRC § 6104** (Publicity of information required from certain
exempt organizations) requires public disclosure of the
tax returns of tax-exempt organisations.

### Source statement

> Source: Internal Revenue Service, Form 990 series downloads (2024 XML batches
> 01A–12A and annual index) and Exempt Organizations Business Master File,
> retrieved 2026-08-08 and 2026-11-04. U.S. Government work, public domain (17 U.S.C. § 105).

## Personal data — what is NOT loaded

**`Form990PartVIISectionAGrp` (names and compensation of officers, directors,
trustees and key employees) is NOT extracted.**

These particulars *would* be legally publishable: under IRC § 6104 they are
legally public records and are published by the IRS itself.
The dataset leaves them out because it targets organisational
finances — compensation data on natural persons contribute nothing to the
research question of the benchmark, but they markedly increase the sensitivity of
the collection. `../uk_charity/` leaves out its trustee table for the same reason.

**`ICO` ("in care of") is not republished.** In some cases this BMF field
names a natural person as the contact. `load_irs990.py` sets `eo_bmf.ico` to
NULL for all organisations, so `irs:inCareOf` carries no data.

The mission free text (`mission_desc`, `activity_or_mission_desc`) is kept.
It is part of the return that the organisation must disclose under IRC
§ 6104, and the IRS publishes it itself.

## Third-party vocabularies used alongside

| Vocabulary | Licence | Use |
|---|---|---|
| W3C Organization Ontology (`org:`) | W3C Software and Document Notice (free) | organisations, sites |
| FIBO (subset, `fibo-fnd-*`) | MIT License (EDM Council) | amounts, ISO 4217 USD, asset/income |
| SKOS | W3C | code lists |

## Field-semantics references (not shipped, only cited)

- IRS MeF XML schemas for tax-exempt organisations:
  https://www.irs.gov/e-file-providers/current-valid-xml-schemas-and-business-rules-for-exempt-organizations-and-other-tax-exempt-entities-modernized-e-file
- Master Concordance File of the Nonprofit Open Data Collective (mapping of the
  ~10,000 XPaths across the schema versions):
  https://nonprofit-open-data-collective.github.io/irs-efile-master-concordance-file/
- NTEE taxonomy: National Center for Charitable Statistics (Urban Institute)
