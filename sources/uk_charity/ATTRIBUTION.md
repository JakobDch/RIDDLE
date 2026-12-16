# Attribution — UK Charity Commission (England and Wales)

## Source

- Publisher: The Charity Commission for England and Wales
- Dataset: Charity Register — Full Register Download (Daily Extract)
- Page: https://register-of-charities.charitycommission.gov.uk/register/full-register-download
- Download host (tab-separated text in ZIP):
  `https://ccewuksprdoneregsadata1.blob.core.windows.net/data/txt/publicextract.<table>.zip`
- Retrieved: 2026-08-08 (five core tables) and 2026-11-04 (seven further tables)
- Data as of (`date_of_extract`): 2026-08-07 for the five core tables,
  2026-11-04 for the seven further tables (the download host keeps only the
  current daily extract)

## Licence: Open Government Licence v3.0

Verbatim quotation from the download page (read 2026-08-07 and 2026-08-08,
identical both times):

> "All content is available under the Open Government Licence v3.0, except
> where otherwise stated"

Licence text: http://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

OGL v3.0 expressly permits copying, publishing, distributing, adapting and
commercial use, provided that the source is cited.

### Required source citation

> Contains public sector information licensed under the Open Government
> Licence v3.0.
> Source: The Charity Commission for England and Wales, Charity Register
> (Full Register Download), retrieved 2026-08-08 and 2026-11-04.

## Loaded tables

| File | Rows | Role |
|---|---:|---|
| `publicextract.charity.txt` | 397,826 | master data |
| `publicextract.charity_annual_return_partb.txt` | 79,208 | SoFA financial report (50 columns) |
| `publicextract.charity_annual_return_history.txt` | 1,245,957 | gross totals per period |
| `publicextract.charity_classification.txt` | 1,742,637 | classification (What/Who/How) |
| `publicextract.charity_area_of_operation.txt` | 539,602 | areas of operation |
| `publicextract.charity_annual_return_parta.txt` (2026-11-04) | 668,628 | annual return Part A: fundraising, government funding, trustee benefits, employees by salary band, volunteers |
| `publicextract.charity_event_history.txt` (2026-11-04) | 700,828 | registrations, removals, asset transfers |
| `publicextract.charity_governing_document.txt` (2026-11-04) | 399,015 | governing document, charitable objects, area of benefit |
| `publicextract.charity_other_names.txt` (2026-11-04) | 175,326 | working and previous names |
| `publicextract.charity_other_regulators.txt` (2026-11-04) | 11,938 | other regulators |
| `publicextract.charity_policy.txt` (2026-11-04) | 1,445,402 | policies reported |
| `publicextract.charity_published_report.txt` (2026-11-04) | 176 | published regulatory reports |

12 of the 13 tables of the Full Register Download are loaded completely (all
rows, all columns). The seven 2026-11-04 tables are mapped only for the
register state of 2026-08-07 (see `README.md`, "Two extract dates").

## Not loaded

- **`publicextract.charity_trustee.txt`** (20.5 MB) — the only table of the
  13 not loaded. It contains names of natural persons (trustees). The table is published under OGL v3.0 and is legally
  usable, but it is not needed for this benchmark: the dataset targets
  organisational finances, not persons. See `README.md`, section "Personal
  data".
- Contact e-mail and telephone (`charity_contact_email`,
  `charity_contact_phone`): loaded, then set to NULL by `load_uk_charity.py`.
  For small charities these are often private addresses. The postcode is kept.

## Third-party vocabularies used alongside

| Vocabulary | Licence | Use |
|---|---|---|
| W3C Organization Ontology (`org:`) | W3C Software and Document Notice (free) | organisations, sites, classification |
| FIBO (subset, `fibo-fnd-*`) | MIT License (EDM Council) | monetary amounts, ISO 4217 currencies |
| GLEIF ontology (3 terms, `gleif-L1`/`gleif-base`) | CC0 | register anchors RA000589/RA000585 |
| SKOS | W3C | code lists |

The GLEIF data (Golden Copy, used to measure the join hits) are under CC0;
see `../gleif_l1/ATTRIBUTION.md`. This dataset contains only
`mapping/gleif_ra589_ids.json` derived from it (10,935 registration numbers
from the publication of 2026-08-07), as evidence for the measured join edge.
