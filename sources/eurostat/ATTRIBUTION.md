# eurostat — attribution & license

## Source

Eurostat (Statistical Office of the European Union), SDMX 2.1 dissemination
API, bulk TSV. Snapshot date: 2026-08-07 — Eurostat updates the bulk files
continuously, so a fresh download will differ from the snapshot.

| Cube | Bulk URL (`format=TSV&compressed=true`) |
|---|---|
| `nrg_inf_epc` | `https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/nrg_inf_epc?format=TSV&compressed=true` |
| `nrg_cb_pem` | `.../data/nrg_cb_pem?format=TSV&compressed=true` |
| `demo_r_pjanaggr3` | `.../data/demo_r_pjanaggr3?format=TSV&compressed=true` |
| `nama_10r_2gdp` | `.../data/nama_10r_2gdp?format=TSV&compressed=true` |
| `hlth_rs_physreg` | `.../data/hlth_rs_physreg?format=TSV&compressed=true` |

Code lists (SKOS conversion `codelist_*.ttl`, merged into `endpoints/eurostat/eurostat_all.ttl`) come from
`https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/codelist/ESTAT/{ID}`
— the same lists are embedded in each cube's DSD
(`.../datastructure/ESTAT/{CUBE}?references=descendants`). No key, no
registration.

## License — verified in the primary text

Source: <https://ec.europa.eu/eurostat/en/help/copyright-notice>
(verified 2026-08-07):

> "Reuse of statistical data, metadata, publications, and other dissemination
> tools published on this website for commercial or non-commercial purposes is
> authorised provided the source is acknowledged."

Required attribution: "Source: Eurostat, [dataset code], extracted
2026-08-07."

### The exception that forces a geo filter

The same notice restricts a number of categories to non-commercial reuse
only. The one that bites here:

> Data for countries other than: Member States of the European Union (EU),
> Member States of the European Free Trade Association (EFTA), official EU
> acceding and candidate countries

(the other exceptions — third-party data, co-publications, LI/CH trade data
since 1995, Austrian trade data at CN-8 level — do not apply to these five
cubes: all five are Eurostat's own production and none is trade data.)

**Consequence, implemented in `mapping/load_eurostat.py` (`ALLOWED`):** only
EU27 + EFTA + official candidate countries are loaded. Everything else is
dropped at load time, so the restricted material never enters the database,
the VKG or the repository.

Excluded, counted at load time (TSV rows, before the time-column unpivot):

| geo | rows dropped | reason |
|---|---|---|
| `GE` (Georgia) | 183 | candidate status, but not in the NUTS classification; excluded conservatively |
| `MD` (Moldova) | 183 | same |
| `XK` (Kosovo) | 131 | only a *potential* candidate, not an official candidate |
| `UK` | 3,539 | since 2020 neither EU nor EFTA nor candidate |
| `EU`* aggregates (`EU27_2020`, `EU28`, …) | 235 | Eurostat aggregates, not NUTS areas |
| `EA`* aggregates (`EA19`, `EA20`, …) | 267 | same |
| `EF`* (EFTA aggregate) | 15 | same |
| `FX` (metropolitan France) | 3 | not a NUTS code |

Kept as candidates: `AL`, `BA`, `ME`, `MK`, `RS`, `TR`, `UA`. Kept as EFTA:
`CH`, `IS`, `LI`, `NO`.

Additionally dropped because they are not NUTS concepts (extra-regio /
"unknown region" placeholders, which would produce dead IRIs):
`ALX/ALXX/ALXXX`, `FRX/FRXX/FRXXX`, `HUX/HUXX/HUXXX`, `MKX/MKXX/MKXXX`,
`DE_TOT` — 195 rows in total.

`verify_sparql.py` re-checks the gate on the served cube: no
`GE`/`MD`/`XK`/`UK`/`EU27_2020`/`EA20` area survives, and all 1,926
remaining `refArea` IRIs are proven to be valid NUTS codes (code list from the
NUTS SKOS file) and to resolve live to a NUTS concept in `eu_vocabularies`.

Aggregate EU figures remain answerable by summing over the member states, so
the filter costs no analytical capability.

## Reused vocabularies (unmodified, with source in the header)

| File | Source URL | License |
|---|---|---|
| `cube.ttl` | `http://purl.org/linked-data/cube` | W3C Software and Document License (W3C Recommendation, 2014) |
| `sdmx-dimension.ttl`, `sdmx-measure.ttl`, `sdmx-attribute.ttl`, `sdmx-concept.ttl` | `http://purl.org/linked-data/sdmx/2009/{dimension,measure,attribute,concept}` | published by the SDMX-RDF / UKGovLD group, freely reusable |
| `nuts_codes.txt` (in `data/`) | NUTS SKOS-AP-EU distribution referenced in `sources/eu_vocabularies/data/DOWNLOAD.md` | EU Publications Office, reuse permitted with attribution |

The downloaded vocabulary files are kept byte-unchanged. The single
necessary deviation (removing one over-restrictive `rdfs:range` axiom on
`sdmx-dimension:timePeriod`) is applied only to the merged ontology served by
the endpoint, `endpoints/eurostat/eurostat_all.ttl` (reason: see README.md).

## Redistribution

The five TSVs (2.8 MB total) and the generated SKOS code lists are
redistributable on Zenodo with the source acknowledged, given the geo
filter above.

## Rebuild from the original source

```bash
python data/fetch_eurostat.py        # -> data/*.tsv.gz   (5 files, 2.8 MB)
python mapping/generate_codelists.py # -> codelist_*.ttl (9 schemes)
python mapping/load_eurostat.py      # -> PostgreSQL 'eurostat' (1,036,367 rows)
python scripts/setup.py up --only eurostat-ontop  # -> endpoint :18134 (from the repository root)
python mapping/check_terms.py        # every R2RML term backed by the ontology
python mapping/verify_sparql.py      # SPARQL checks against SQL
```
