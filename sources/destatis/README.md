# destatis — German official energy statistics (EVAS 43312)

Official macro statistics of the German Federal Statistical Office on
electricity feed-in: number of installations, net nominal capacity and
electricity fed in per energy source, monthly. Family F3b (data cube): the
German macro counterpart to the plant register [`mastr`](../mastr/), modelled
with the same vocabulary as [`eurostat`](../eurostat/).

## Scope

| Table | Content | Period | SQL rows | of which with a value |
|---|---|---|---|---|
| `tab_43312_0001` | Installations / net nominal capacity / electricity feed-in per energy source (46 category values) | 2018-01 – 2026-05 | 14,904 | 9,823 |
| `tab_43312_0002` | Imports/exports of electricity per partner country (10 category values) | 1990-01 – 2026-05 | 13,320 | 11,645 |
| Total | | | 28,224 | 21,468 |

All 28,224 rows are `qb:Observation` at the endpoint. The 21,468 rows with a
value carry `sdmx-measure:obsValue`; the 6,756 rows without a value (marker `.`
to be kept confidential, `...` figure will become available later, `-` nothing
present) carry `dstat:obsMarker` and no value.

## Files

| Artefact | Content |
|---|---|
| `data/` | `fetch_destatis.py` (writes both flat CSVs; DL-DE-BY-2.0 permits redistribution). Access route of the API: [`data/DOWNLOAD.md`](data/DOWNLOAD.md) |
| `mapping/` | `schema.sql` (5 tables: 2 data tables + 3 code lists), `load_destatis.py`, `generate_codelists.py`, `verify_sparql.py` (36 SPARQL checks against the SQL ground truth, incl. 5b, live NUTS resolution in `eu_vocabularies`) |
| `../../endpoints/destatis/` | `destatis.r2rml.ttl` (11 TriplesMaps), `destatis_all.ttl` (6 reused standard vocabularies unmodified + the destatis terms: 2 DSDs, 2 DataSets, 2 dimensions, 1 attribute, 1 datatype property + 5 SKOS code lists), `destatis.properties` (Ontop 5.4.0) |

## Build

```bash
export DESTATIS_TOKEN=<token>          # only needed if data is to be reloaded
python data/fetch_destatis.py          # 1. fetch flat CSVs
python mapping/load_destatis.py        # 2. into PostgreSQL (DB `destatis`)
python mapping/generate_codelists.py   # 3. SKOS code lists + the 3 code-list tables
python scripts/setup.py up --only destatis-ontop  # 4. start the Ontop endpoint (run from the repository root)
python mapping/verify_sparql.py        #    check: 36 checks
```

Step 3 must run after step 2: it reads the loaded data and fills the code-list
tables `codelist_energietraeger`, `codelist_merkmal` and `codelist_country`.
Both steps are idempotent, and the four steps reproduce the database exactly (a
rebuild into a separate database gives all five tables identical). The scripts
expect PostgreSQL on 127.0.0.1:55432.

## Ontology

Reused unmodified, with source URL and licence in the header: `qb:` (W3C RDF
Data Cube), `sdmx-dimension:`, `sdmx-measure:`, `sdmx-attribute:`,
`sdmx-concept:`, `sdmx-code:`. These are the same files and the same modelling
as in `eurostat`, so that both cubes can be federated without a translation
layer. The units use the same Eurostat UNIT IRIs (`.../vocab/unit/MW`, `/MWH`,
`/NR`); no separate unit list is minted.

Own terms, 6 in total:

| Term | Kind | Why own |
|---|---|---|
| `dstat:energyCarrier` | `qb:DimensionProperty` | SDMX-RDF has no energy-source dimension |
| `dstat:partnerCountry` | `qb:DimensionProperty` | `refArea` is already taken by the reporting area; one category value is the inseparable double position "Belgien und Luxemburg" |
| `dstat:obsMarker` | `qb:AttributeProperty` | destatis has its own marker alphabet, not the SDMX COG list |
| `dstat:refYear` | `owl:DatatypeProperty` | numeric aggregation is not possible over `xsd:gYearMonth` |
| `dstat:dsd_*`, `dstat:ds_*` | 2 DSDs + 2 DataSets | structurally required (one per table) |

`unit`, `freq`, `refArea`, `timePeriod` and the measure dimension
`qb:measureType` are reused, not minted.

## Federation anchors

1. Region → NUTS. `sdmx-dimension:refArea` points to
   `http://data.europa.eu/nuts/code/DE`, which resolves in `eu_vocabularies`;
   it is the same IRI that `eurostat`, ePO and TED use. The source is
   exclusively nationwide (category value `DG`), that is NUTS-0.
2. Energy source → SIEC and mastr. The energy-source code list carries 85
   `skos:closeMatch` edges: 41 to the SIEC concepts of `eurostat` and 44 to
   the technology classes of `mastr`. This gives the triangular join
   `mastr ↔ destatis ↔ eurostat`.

The edges are `closeMatch`, not `exactMatch`, because the three classification
systems are not congruent (grid-operator survey vs. energy-product
classification vs. plant register). Five energy sources have no SIEC edge
(Kohlenwertstoffe, Grubengas, Staub-/Trockenkohle, Wirbelschichtkohle,
Andere Speicher), because none of the SIEC concepts matches them.

Hydropower follows the SIEC split by pumping: run-of-river and reservoir →
`RA110` (pure hydro), pumped storage with natural inflow → `RA120` (mixed
hydro), pumped storage without natural inflow → `RA130` (pure pumped hydro).
Both pumped-storage codes point to `mastr:StorageUnit`, because the MaStR
registers every pumped storage plant as a storage unit (MaStRV annex B.1.9.3).

`generate_codelists.py` validates the crosswalk targets against the source
files on every run: it checks that each SIEC code exists and has the intended
meaning, because a wrong but existing code (e.g. Klärgas on "Biogases from
thermal processes" instead of "Sewage sludge gas") yields a syntactically
valid IRI.

## Micro and macro figures for Germany

The comparison uses the destatis macro figure for 2024-12 and the register
total from the MaStR XML full export of 2026-08-08 (in operation, commissioning
≤ 2024-12-31, not decommissioned):

| Quantity | MaStR (register) | destatis (statistics) | Deviation |
|---|---:|---:|---:|
| Wind, net nominal capacity | 71,476.885 MW | 72,714.105 MW | −1.70 % |
| Wind, incl. temporarily decommissioned | 72,687.979 MW | 72,714.105 MW | −0.04 % |
| Wind, number of installations | 30,415 | 31,088 | −2.16 % |
| Photovoltaics, net nominal capacity | 89,867.744 MW | 94,973.014 MW | −5.38 % |
| PV, number of installations | 4,835,788 | 4,041,926 | +19.64 % |

1. For wind the difference is one of definition, not a data gap. The plain
   register total lies 1.70 % below the statistics; if the temporarily
   decommissioned installations are included (they remain connected to the
   grid and are reported by the grid operators), 0.04 % remain.
2. For PV the deviations point in opposite directions: the register has
   19.6 % more installations but 5.4 % less capacity. The cause is the
   counting unit: the MaStR registers technical units, destatis counts
   electricity-feeding installations per grid connection.

In the US pair `eia860 ↔ eia_stats`, utility-scale wind is exactly equal
(0.0000 %) and the difference lies solely in the estimated category DPV, which
is missing from the register. In Germany no quantity is exactly equal, and no
category is absent. The German statistics are not an evaluation of the
register but an independent survey of the grid operators, so the question is
which of several individually correct figures is meant.

The `skos:closeMatch` to SIEC gives a third figure: via the same SIEC and NUTS
IRI, the `eurostat` endpoint answers the same question with 91,204.0 MW (PV,
DE, 2024), +4.1 % relative to destatis, measured by a join over both
endpoints.

## Language

Ontology and R2RML are in English, although the source is German. The SQL
schema keeps the German destatis column names (`energietraeger_code`,
`merkmal_code`, `zeit`, …), because it mirrors the source data. The German
terms are kept as `rdfs:label`@de and as `skos:prefLabel`@de +
`skos:notation`, as in `mastr` and `dwd`.

## Notes

- The monthly survey is updated retrospectively. The data are those of the
  snapshot of 2026-08-08; a repeated retrieval may differ.
- "Insgesamt" is larger than the sum of the parts. Energy sources kept
  confidential (`.`) are missing from the individual positions but are
  contained in the total row (2024-05, net nominal capacity: 258,754.663 MW
  against 238,363.597 MW from 45 sources with 13 confidential cells). The
  total row is the official quantity, not the sum of the parts.
- No regional level. Regional tables by federal state or district are at
  regionalstatistik.de, which requires a separate account (the GENESIS token
  is rejected there with `Code 2`). A `mastr` join over federal states is
  therefore not possible with this dataset.
- Ontop does not serve SKOS annotations from the ontology. `skos:prefLabel`
  and `skos:closeMatch` lie outside OWL 2 QL and are discarded by the reasoner
  (0 hits, as at the `eurostat` endpoint). The code lists of energy sources,
  measures and partner countries are therefore also stored relationally and
  mapped (`skos:prefLabel` @de + @en, `skos:notation`); the SKOS code lists are
  also part of `endpoints/destatis/destatis_all.ttl`. Months are not mapped (no
  content beyond `timePeriod`). Details in `mapping/schema.sql`.
