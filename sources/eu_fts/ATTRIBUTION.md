# Attribution — EU Financial Transparency System (FTS)

## Source

- Publisher: European Commission, DG Budget
- Dataset: Financial Transparency System — annual datasets 2023 and 2024
- Page: https://ec.europa.eu/budget/financial-transparency-system/
- Download: `https://ec.europa.eu/budget/financial-transparency-system/download/{YEAR}_FTS_dataset_en.xlsx`
- Retrieved: 2026-08-08
- File sizes: 2023 = 20,213,822 bytes | 2024 = 18,216,940 bytes

## Licence: Creative Commons Attribution 4.0 International (CC BY 4.0)

The dataset is registered on data.europa.eu at
https://data.europa.eu/data/datasets/fts. According to the metadata API (read
2026-08-07), all distributions carry:

> "Creative Commons Attribution 4.0 International" (SPDX: `CC-BY-4.0`)

plus the "European Commission reuse notice".

The legal basis is Decision 2011/833/EU of the Commission of
12 December 2011 on the reuse of Commission documents:
http://data.europa.eu/eli/dec/2011/833/oj

The Commission's legal notice (https://commission.europa.eu/legal-notice_en,
read 2026-08-07) confirms:

> "Content owned by the EU on this website is licensed under the Creative
> Commons Attribution 4.0 International (CC BY 4.0) licence"

Licence text: http://creativecommons.org/licenses/by/4.0/

### Required source citation

> Source: European Commission, Financial Transparency System, annual datasets
> 2023 and 2024, retrieved 2026-08-08. Licensed under CC BY 4.0
> (Commission Decision 2011/833/EU).

## Scope

| Reporting year | Rows | Columns |
|---|---:|---:|
| 2023 | 118,331 | 39 |
| 2024 | 106,358 | 39 |
| total | 224,689 | |

## Personal data

No natural persons. The beneficiaries in FTS are organisations.
According to the Commission's own statement, it does not publish names where
natural persons are beneficiaries. The ontology accordingly contains
no person class.

Additional note from the Commission (help page
https://ec.europa.eu/budget/financial-transparency-system/help.html):
for procurement contracts below EUR 15,000, no beneficiary information is
published.

## Third-party vocabularies used alongside

| Vocabulary | Licence | Use |
|---|---|---|
| W3C Organization Ontology (`org:`) | W3C Software and Document Notice (free) | beneficiary organisations, sites |
| FIBO (subset, `fibo-fnd-*`) | MIT License (EDM Council) | amounts, ISO 4217 EUR |
| SKOS | W3C | code lists (programmes, budget lines, amount kinds) |
| NUTS (SKOS-AP-EU) | CC BY 4.0 (Publications Office) | region IRIs `data.europa.eu/nuts/code/...` |

The NUTS resolution uses the official SKOS file
(version 20260701-0, CELLAR item `7d2cf5d6-755e-11f1-bf5e-01aa75ed71a1`,
retrieved 2026-08-08). This dataset contains only the derived label→code index
`mapping/nuts_label2code.json` derived from it (6,249 labels / 3,417 codes);
the complete file is loaded in `../eu_vocabularies` (download link and checksum in
`../eu_vocabularies/data/DOWNLOAD.md`).
