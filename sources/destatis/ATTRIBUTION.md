# Attribution

## Data source

Statistisches Bundesamt (Destatis), GENESIS-Online, EVAS 43312
("Erhebung über die Stromein- und -ausspeisung bei Netzbetreibern" — survey of
electricity feed-in and feed-out at grid operators):

- Table 43312-0001 — electricity-feeding installations, net nominal
  capacity, electricity feed-in: Germany, months, energy sources
  (January 2018 – May 2026)
- Table 43312-0002 — imports and exports of electricity: Germany, months,
  countries (January 1990 – May 2026)

Retrieval date: 2026-08-08, via the GENESIS REST API (`data/tablefile`,
`format=ffcsv`). The copyright notice of the API response reads
"© Statistisches Bundesamt (Destatis), 2026".

## Licence — verified against the primary text

Source: <https://www.destatis.de/DE/Service/Impressum/copyright-genesis-online.html>
(retrieved 2026-08-08)

Datenlizenz Deutschland – Namensnennung – Version 2.0 (DL-DE-BY-2.0),
<https://www.govdata.de/dl-de/by-2-0>

> "Die bereitgestellten Daten und Metadaten dürfen für die kommerzielle und
> nicht kommerzielle Nutzung insbesondere vervielfältigt, ausgedruckt,
> präsentiert, verändert, bearbeitet sowie an Dritte übermittelt werden"
>
> (The data and metadata provided may, for commercial and non-commercial use, in
> particular be reproduced, printed, presented, altered, edited and transmitted
> to third parties.)

Thus redistribution and commercial use are expressly covered — the
flat-CSV snapshots are redistributed with the benchmark's raw data, and the
dataset is reproducible without restriction. No licence reservation, no geo-filter
required (unlike for `eurostat`).

### Mandatory attribution

> Datenquelle: Statistisches Bundesamt (Destatis), Genesis-Online,
> Abrufdatum 2026-08-08; Datenlizenz by-2-0

In the case of altered data, the licence additionally requires a notice that the
data have been changed. For derived analyses from this dataset the statement is
therefore:

> Datenquelle: Statistisches Bundesamt (Destatis), Genesis-Online,
> Abrufdatum 2026-08-08; Datenlizenz by-2-0; eigene Berechnung

## Access / API token

Since 19.05.2025 the API requires a (free) registration. The token is
not part of the benchmark; it is read from the environment variable
`DESTATIS_TOKEN` — details and the exact access route are given in
[`data/DOWNLOAD.md`](data/DOWNLOAD.md).

## Reused vocabularies

| Vocabulary | Source | Licence |
|---|---|---|
| W3C RDF Data Cube (`qb:`) | <http://purl.org/linked-data/cube> | W3C Software and Document License |
| SDMX-RDF dimension/measure/attribute/concept/code | <http://purl.org/linked-data/sdmx/2009/*> | SDMX-RDF / UKGovLD, freely reusable |
| Eurostat code list UNIT (`codelist_unit.ttl`) | Eurostat SDMX API, via `sources/eurostat` | Eurostat Copyright Notice — reuse with source citation |
| SIEC concepts (target of the `skos:closeMatch`) | SIEC code list of `eurostat` (`endpoints/eurostat/eurostat_all.ttl`) | ditto |
| MaStR technology classes (target of the `skos:closeMatch`) | `mastr` ontology (`endpoints/mastr/mastr_all.ttl`) | DL-DE-BY-2.0 (Bundesnetzagentur) |

All reused vocabulary files are adopted unmodified (each with source URL,
licence and retrieval date in its header) and merged into
`endpoints/destatis/destatis_all.ttl`. The only change (removal of a single
`rdfs:range` axiom from `sdmx-dimension:timePeriod`, which Ontop would otherwise
read as an object-property range and so reject the literal periods) is made only
in the merged ontology `endpoints/destatis/destatis_all.ttl`; the vocabulary
files themselves stay in their original state.

## Cross-check micro↔macro

For the register-against-statistics comparison (see README), the **MaStR XML
full export of the Bundesnetzagentur** of 2026-08-08 is evaluated
(`Gesamtdatenexport_20260808_26.1.zip`, 3,128,442,692 bytes, DL-DE-BY-2.0,
<https://www.marktstammdatenregister.de/MaStR/Datendownload>). It serves only
for the measurement and is not distributed with this dataset; the benchmark
dataset `mastr` is independent of it.
