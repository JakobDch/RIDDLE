# EEA Industrial Reporting Database — attribution & license

## Source

- Dataset: European Environment Agency (EEA), *"Industrial Reporting under
  the Industrial Emissions Directive 2010/75/EU and European Pollutant Release
  and Transfer Register Regulation (EC) No 166/2006"*,
  version 16.0 (Feb. 2026), tabular data.
- DOI: <https://doi.org/10.2909/657ac3cb-affa-4295-a4a9-27b4f539adab>
- Datahub entry:
  <https://www.eea.europa.eu/en/datahub/datahubitem-view/9405f714-8015-4b5b-a63c-280b82861b3d>
- Temporal coverage: E-PRTR 2007–2024, IED installations 2017–2024,
  LCP 2016–2024. 34 countries (EU-27 + IS, NO, RS, CH, LI, UK until Brexit).

## License: CC BY 4.0 — verified twice against the primary text (2026-08-07)

1. EEA Legal Notice (<https://www.eea.europa.eu/en/legal-notice>), quoted
verbatim:

> "EEA materials are published under the CC-BY license."

> "Information, documents and material available on this website and for which
> the EEA holds the rights of use are public and may be re-used without prior
> permission, free of charge, for commercial or non-commercial purposes,
> provided that the EEA is always acknowledged as the original source of the
> material and that the original meaning or message of the content is not
> distorted."

> "Such acknowledgment must be included in each copy of the material."

**2. ISO 19115 metadata of *this specific version***, retrieved
2026-08-07 from
<https://sdi.eea.europa.eu/catalogue/srv/api/records/657ac3cb-affa-4295-a4a9-27b4f539adab/formatters/xml>
(record title: *"… ver. 16.0 Feb. 2026 (Tabular data)"*), `mri:resourceConstraints`,
quoted verbatim:

> "License CC-BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
> Copyright holder: European Environment Agency (EEA)."

On the second constraints block. The same record also carries
*"public access limited according to Article 13(1)(a) of the INSPIRE
Directive"*. This is not a contradiction of the CC BY grant and not a
redistribution bar: Art. 13(1)(a) INSPIRE lets a member state withhold
*individual* values whose disclosure would harm the confidentiality of public
proceedings. Those values are withheld at source — they appear in the
export as the literal `CONFIDENTIAL` together with a
`confidentialityReason` (81 pollutant-release rows, 1.652 waste-transfer
rows in v16). Nothing access-restricted is contained in the download, and the
licence statement that governs *re-use* of what is published is the CC BY 4.0
line quoted above. **No conflict — redistribution with attribution is
permitted.**

### Required attribution

> Contains data from the European Environment Agency (EEA): "Industrial
> Reporting under the Industrial Emissions Directive 2010/75/EU and European
> Pollutant Release and Transfer Register Regulation (EC) No 166/2006",
> version 16.0 (2026), <https://doi.org/10.2909/657ac3cb-affa-4295-a4a9-27b4f539adab>,
> licensed under CC BY 4.0. Data not modified in substance; restructured into a
> relational schema and an RDF mapping for this benchmark.

## Downloaded artefacts

| File | Size | SHA-256 | Retrieved |
|---|---|---|---|
| `data/data.zip` (*"User friendly .csv files.zip"*, 16 CSVs) | 147.626.010 B | `d0e0c1c14f7173ee19f283025ae1d5718b74b082512b8f7148ecf82d4a334a6b` | 2026-08-07 |

Download URL (the WebDAV path 301-redirects to this one):

```
https://sdi.eea.europa.eu/datastore/public/eea_t_ied-eprtr_p_2007-2024_v16_r00/User%20friendly%20.csv%20files.zip
```

## NUTS and country codes

The published *"user friendly"* CSVs carry **only `countryName`** — no
`countryCode`, and no NUTS region at all. Without NUTS there is no join to
the NUTS SKOS vocabulary in `eu_vocabularies` (nor, by district name, to `mastr`), and
without an ISO country code no join to the `countries` authority table.

Both live in the Access database `Industrial_dataset_v_16_2026_02_16.accdb`
(2.031.214.592 B, 33 tables), in table `2_ProductionFacility`.

Extraction (2 GB download):

```bash
cd ~/eea_industrial_build
curl -L -o Industrial_dataset_v_16_2026_02_16.accdb \
  'https://sdi.eea.europa.eu/datastore/public/eea_t_ied-eprtr_p_2007-2024_v16_r00/Industrial_dataset_v_16_2026_02_16.accdb'

# mdbtools in a throwaway container — nothing installed on the host
docker run --rm -v ~/eea_industrial_build:/d debian:stable-slim bash -c \
  'apt-get update -qq && apt-get install -y -qq mdbtools &&
   for t in 1_ProductionSite 2_ProductionFacility 2c_Function \
            3g_CompetentAuthorityInspections; do
     mdb-export -T "%Y-%m-%d" -D "%Y-%m-%d" /d/Industrial_dataset_v_16_2026_02_16.accdb $t > /d/$t.csv
   done'
```

Without `-T`/`-D`, mdb-export writes DateTime columns as `MM/DD/YY HH:MM:SS`
with a two-digit year, so `dateOfStartOfOperation` loses its century
(1914-06-28 and 2014-06-28 both become `06/28/14`). `2_ProductionFacility.csv.gz`
is extracted with the flags; the other three extracts have no date columns.

Four tables are extracted (only these — not the whole 2 GB database) and
gzipped into `data/`, where the loader reads them:

| Extract | Rows | What it contributes |
|---|---:|---|
| `2_ProductionFacility.csv.gz` | 99.275 | **`NUTSRegionSourceCode` (98.919), `countryCode`, parent company, RBD** |
| `1_ProductionSite.csv.gz` | 97.758 | the site level, absent from the CSVs |
| `2c_Function.csv.gz` | 97.403 | NACE code (583 distinct) |
| `3g_CompetentAuthorityInspections.csv.gz` | 76.402 | the inspecting authority |

(Row counts as loaded. The raw `mdb-export` files have a few more physical
lines — embedded newlines inside quoted address fields — which the CSV reader
correctly reassembles into single records.)

Join rate verified at 100 %: every `FacilityInspireId` occurring in the
four facility-level CSVs (27.274 / 7.615 / 4.946 / 51.030 distinct) and every
parent facility of the installation files (64.041 / 1.443) is present in the
extracted master table. The two sources are consistent.

### Further Access extracts

Five further tables come from the `.accdb` as retrieved on 2026-11-04
(2.031.214.592 B, SHA-256
`804bdcab04a31a4c9fb7ffa7e4affde6253f44d4617b8eadd6a20a90648c28d7`; ACE12
format; mdbtools 1.0.1). Exact commands:

```bash
cd ~/eea_industrial_build
mkdir -p img && printf 'FROM debian:stable-slim\nRUN apt-get update -qq && apt-get install -y -qq mdbtools && rm -rf /var/lib/apt/lists/*\n' > img/Dockerfile
docker build -q -t local/mdbtools img
docker run --rm --memory 300m -v ~/eea_industrial_build:/d local/mdbtools bash -c \
  'for t in 2f_PollutantRelease 2f1_PollutantRelease_MethodClassification \
            2a_ProductionFacilityDetails 3f1_eSPIRSIdentifiers 3f2_ETSIdentifiers; do
     mdb-export -T "%Y-%m-%d" -D "%Y-%m-%d" /d/Industrial_dataset_v_16_2026_02_16.accdb $t > /d/$t.csv
   done'
gzip -9 -n 2f_PollutantRelease.csv 2f1_PollutantRelease_MethodClassification.csv \
  2a_ProductionFacilityDetails.csv 3f1_eSPIRSIdentifiers.csv 3f2_ETSIdentifiers.csv
```

| Extract | Rows | What it contributes |
|---|---:|---|
| `2f_PollutantRelease.csv.gz` | 629.676 | releases to LAND (3.319), method code M/C/E of every release |
| `2f1_PollutantRelease_MethodClassification.csv.gz` | 630.009 | method classification (CEN-ISO, PER, NRB, ETS, …) + details |
| `2a_ProductionFacilityDetails.csv.gz` | 873.090 | facility status, employees, operating hours, stack height per year |
| `3f1_eSPIRSIdentifiers.csv.gz` | 13.609 | eSPIRS (Seveso) identifiers of installations |
| `3f2_ETSIdentifiers.csv.gz` | 36.237 | EU ETS identifiers of installations |

Row counts of all 33 tables (`mdb-count`, 2026-11-04): 0a 663, 0b 609,
1 97.758, 2 99.275, 2a 873.090, 2b 22.862, 2c 97.403, 2d 76.277, 2e 0,
2f 629.676, 2f1 630.009, 2g 65.951, 2g1 66.268, 2h 1.093.928, 2h1 1.150.563,
3 73.808, 3a 498.974, 3b 44.742, 3c 494.036, 3d 478.867, 3e 2.572, 3f1 13.609,
3f2 36.237, 3g 76.402, 3h 71.775, 3i 472.394, 3j 6.161, 4 6.364, 4a 43.270,
4b 5.851, 4c 6.356, 4d 283.932, 4e 92.910. The tables not loaded and the reason
for each are listed in README.md ("What is loaded from the source").

Access 2f vs. the CSV extracts F1_4 + F2_4. 2f has AIR
372.121, WATER 254.155, LAND 3.319 and 81 rows with medium and pollutant
`CONFIDENTIAL` (no quantity); the CSVs have AIR 372.206 + WATER 254.156 =
626.362 rows. Compared on (facility, year, pollutant code, medium), the CSV
pollutant label mapped to its Eionet notation:

- 2.859 Access rows (152 facilities) write the INSPIRE ID in another letter
  case than the master table and the CSVs (e.g. `…/de.he.0945.DE7.pf.EU_Industrie/…`
  vs. `…/de.he.0945.de7.pf.eu_industrie/…`); compared case-insensitively.
- 626.264 rows are identical in key and quantity.
- 6 CSV rows are the sum of two Access rows each (12 Access rows: one UK
  facility 2013/2014 NOx, one Serbian facility 2016 NOx/SOx/Pb/Zn).
- 11 CSV rows (5 Danish facilities, 2018–2020, NH3/NOx/SOx/PM10) have no
  Access counterpart.
- The 81 `CONFIDENTIAL` rows are in both; the CSVs give them a medium
  (AIR 78 / WATER 3), 2f does not.

So the AIR/WATER content of 2f is the CSV content; only the LAND rows are
loaded from 2f (3.319 rows, 301 facilities, 15 countries — France 2.667,
2007–2024, total 9.191.771.359 kg; 3 facility IDs re-cased to the master
spelling). The CSV rows keep their values; the Access key and method are
attached to the 626.264 identical rows.

Key checks of the other extracts. 2f1: 629.917 of 630.009 rows belong to a
release in the table (92 to the unmatched/confidential Access rows). 2a: all
873.090 rows match a facility after re-casing 430 IDs. 3f2 ETS: 35.653 rows /
7.776 installations match `eea_installation`, 584 rows / 97 installation IDs
do not (not mapped). 3f1 eSPIRS: 13.142 rows / 2.711 installations match, 467
rows / 91 IDs do not (not mapped).

## CAS crosswalk — `data/pollutant_cas_crosswalk.csv`

The Eionet pollutant code list carries no CAS numbers (verified against the
RDF on 2026-08-07). They are in Annex II of Regulation (EC) No 166/2006.

- Source: EUR-Lex, CELEX 32006R0166, English consolidated XHTML via the
  CELLAR content-negotiation endpoint
  (`http://publications.europa.eu/resource/celex/32006R0166`, `Accept:
  application/xhtml+xml`, `Accept-Language: eng`), retrieved 2026-08-07.
  The obvious `eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:…`
  URL answers HTTP 202 with an empty body — only CELLAR serves the text.
- Result: all 91 Annex II pollutants, 58 with a CAS number. The
  remaining 33 are substance *groups* ("Zinc and compounds", "PAHs") which have
  no single CAS by definition.
- The column `cas_number_as_published` preserves the Official Journal string;
  `cas_number` normalises the middle segment to two digits (the OJ prints
  `36355-1-8` for hexabromobiphenyl, standard form `36355-01-8`).
- Regulation texts are covered by the Commission's general reuse decision
  (2011/833/EU); the CELEX document carries the standard EUR-Lex reuse notice.

## Eionet SKOS code lists — `data/eionet/*.rdf`

Downloaded 2026-08-07 from the Eionet Data Dictionary (`…/vocabulary/<id>/rdf`),
redistributed unchanged:

| Vocabulary | Concepts | Used for |
|---|---:|---|
| `EPRTRandLCP/EPRTRPollutantCodeValue` | 94 | pollutant IRIs (releases + transfers) |
| `EPRTRandLCP/MediumCodeValue` | 3 | AIR / WATER / LAND |
| `EPRTRandLCP/WasteTreatmentValue` | 2 | D (disposal) / R (recovery) |
| `EPRTRandLCP/WasteClassificationValue` | 2 | HW / NONHW |
| `EPRTRandLCP/FuelInputValue` | 8 | LCP fuel types |
| `EPRTRandLCP/LCPPollutantCodeValue` | 3 | SO2 / NOx / dust |
| `EPRTRandLCP/UnitCodeValue` | 180 | units of measure |
| `eprtr/activity` | 77 | E-PRTR Annex I activities |
| `ied/annex1` | 48 | IED Annex I activities |

Eionet content is published by the EEA/Eionet under the same CC BY terms as
above.

## Rebuild from the original sources

```bash
# 1. CSV package (147 MB) — see the URL above, save as data/data.zip
# 2. Access extracts — see the mdbtools block above
# 3. Eionet vocabularies:
#    curl -o data/eionet/<name>.rdf https://dd.eionet.europa.eu/vocabulary/<id>/rdf
# 4. Load (4.400.470 rows into 19 tables):
PGHOST=127.0.0.1 PGPORT=55432 python mapping/load_eea_industrial.py
# 5. Verify (all checks, see README):
PGHOST=127.0.0.1 PGPORT=55432 python mapping/verify_sparql.py
```

## Known source defects (documented, not repaired)

- Not referentially closed: 2.205 installations that have a competent
  authority, and 121 parent installations of incineration plants (2.305
  distinct), have no own row in `F6_1`. Their
  `eea:inspectedBy` / `eea:withinInstallation` links (2.228 authority rows, 649
  WI-part rows) are not mapped, so no data-less installation is minted;
  `eea:ProductionInstallation` = 70.847 = F6_1 (MODELING.md).
- Letter case of INSPIRE IDs differs between tables: Access 2f (152
  facilities) and 2a (430 facilities) spell some IDs differently from the
  master table; the loader uses the master spelling.
- No natural key is unique. Duplicates measured in v16: `F5_2` 1.316 keys,
  `F6_1` 163, `F4_2` 279, `F1_4` 17, `F3_2` 10. Cause: `CONFIDENTIAL` rows and
  installations with several IED chapters. Hence surrogate keys throughout.
- **`2e_ProductionVolume` is empty at source** (QA ongoing) — not loaded.
- Incomplete reporting (stated in the EEA metadata PDF): CY, CZ, DE, LT,
  MT, SK, ES, IS, CH incomplete; NO/RS historical only; UK from reporting year
  2020 covers Northern Ireland only.
- Dummy INSPIRE IDs: unmatched pre-2017 records were assigned identifiers
  in the namespace `<CC>.EEA` during the historical mapping exercise — the
  identifiers are therefore not everywhere "real" national ones.
- Two Belgian facilities are withheld entirely (litigation).
