# EEA Air Quality Download Service — attribution & license

## Source

- Dataset: European Environment Agency (EEA), *Air Quality Download
  Service*, dataset 2 = E1a "Verified data" (reporting years 2013–2024).
- Download API:
  <https://eeadmz1-downloads-api-appservice.azurewebsites.net/swagger/index.html>
- Web portal: <https://eeadmz1-downloads-webapp.azurewebsites.net/>
- Station metadata:
  <https://discomap.eea.europa.eu/map/fme/metadata/PanEuropean_metadata.csv>
- Legal basis of the data: Directive 2008/50/EC (Ambient Air Quality) and
  Implementing Decision 2011/850/EU, data flow E1a (verified annual delivery).

## Licence: CC-BY-style EEA attribution licence — checked against the primary text (2026-08-08)

EEA Legal Notice (<https://www.eea.europa.eu/en/legal-notice>), retrieved
and quoted verbatim on 2026-08-08:

> "EEA materials are published under the CC-BY license."

> "Information, documents and material available on this website and for which
> the EEA holds the rights of use are public and may be re-used without prior
> permission, free of charge, for commercial or non-commercial purposes,
> provided that the EEA is always acknowledged as the original source of the
> material and that the original meaning or message of the content is not
> distorted."

Read with redistribution in mind. The permission is not confined to use,
but expressly covers re-use without prior
permission, including commercially. The only substantive condition is
attribution of the source and the prohibition on distorting its meaning. Both are met: the
measured values are adopted unchanged in substance (no rounding, no
interpolation, no discarding of invalid values — the validity flags
are carried along), merely restructured relationally.

The one restriction that does exist (likewise in the Legal Notice): third-party
content whose rights do not lie with the EEA is excluded. This does not affect
this dataset — the air quality data are reported to the EEA by the
member states under the directive named and published by the
EEA as its own work. Likewise excluded is the EEA logo, which
is not used here.

→ Suitable for Zenodo with a source statement. No obstacle to redistribution.

### Required attribution

> Contains data from the European Environment Agency (EEA), *Air Quality
> Download Service*, data flow E1a (verified), retrieved 2026-08-08 from
> <https://eeadmz1-downloads-api-appservice.azurewebsites.net/>, together with
> the PanEuropean station metadata from
> <https://discomap.eea.europa.eu/map/fme/metadata/PanEuropean_metadata.csv>.
> © European Environment Agency, re-used under the EEA Legal Notice (CC-BY).
> Data not modified in substance; filtered to Germany 2022–2023 (NO2, PM10,
> O3) and restructured into a relational schema and an RDF mapping for this
> benchmark.

## Eionet SKOS code lists

Retrieved on 2026-08-08 from `https://dd.eionet.europa.eu/vocabulary/aq/<id>/rdf`
(by `data/fetch_eea_airquality.py`), redistributed unchanged as the loaded
`aq_*_vocab` tables. All URIs checked live on 2026-08-08 (HTTP 200):

| Vocabulary | Concepts | Use in the mapping |
|---|---:|---|
| `aq/pollutant` | 678 | `sosa:ObservableProperty` directly (no IRI of our own); loaded, `skos:Concept` |
| `aq/observationvalidity` | 6 | `obsx:validity`; loaded, `skos:Concept` |
| `aq/observationverification` | 3 | `obsx:verification`; loaded, `skos:Concept` |
| `aq/aggregationprocess` | 93 | `obsx:aggregationType` (only `P1D`, see below); loaded, `skos:Concept` |
| `aq/measurementequipment` | 380 | `aq:measurementEquipment` (column empty in DE: not loaded, no triples) |
| `aq/timezone` | 13 | `aq:timezone` (all DE stations: `UTC+01`); loaded, `skos:Concept` |

Eionet content is published by EEA/Eionet under the same terms as
above.

**`aq/aggregationprocess` does NOT cover `hour`.** The vocabulary knows
`P1D` ("Daily average (24-hour mean)"), `P1M`, `P8H`, various AOT40 variants
— but no `P1H` (checked against the RDF, 2026-08-08). For hourly values,
therefore, no IRI is invented; they carry only the raw code
`obsx:aggregationTypeCode "hour"`. An invented `P1H` IRI would point to a
concept that does not exist.

## W3C ontologies — in `_shared/sosa/`

`sosa.ttl`, `ssn.ttl` and `time.ttl` come unchanged from
<https://www.w3.org/ns/sosa/>, <https://www.w3.org/ns/ssn/> and
<http://www.w3.org/2006/time> (retrieved 2026-08-08, SHA-256 in
`_shared/sosa/README.md`). They are under the
[W3C Software and Document License](https://www.w3.org/copyright/software-license-2023/),
which expressly permits redistribution.

QUDT unit IRIs (<http://qudt.org/vocab/unit/>) are referenced, not
shipped; QUDT is under CC BY 4.0.

## Downloaded artefacts

| Artefact | Volume | Retrieved |
|---|---:|---|
| `PanEuropean_metadata.csv` (EU-wide, TSV) | 26,901,240 B, 69,342 rows | 2026-08-08 |
| 1,843 Parquet files (DE, NO2+PM10+O3, E1a) | 1.9 GB, 109,737,032 rows | 2026-08-08 |

The raw measured values are NOT in the repository (1.9 GB). The repository holds
the fetch script and `data/DOWNLOAD.md` with URLs, date and volume;
`data/fetch_eea_airquality.py` reproduces the raw files from the API.

Stability of the URLs. The downloads run via Azure blob host names
(`eeadmz1batchservice02.blob.core.windows.net`), which do not look like permanently
stable addresses.

## Known source idiosyncrasies (documented, not repaired)

- The Parquet files contain the entire history, not only the
  requested year: 109.7 million rows across 2013–2024 (measured). The
  time filter only takes effect at load time — whoever overlooks this loads
  six times as much.
- **`-9999` is the missing-value code** of the metadata (`KerbDistance`,
  `BuildingDistance`, `InletHeight`). It becomes `NULL` at load time; otherwise
  every mean over these columns would be wrong.
- One sampling point has several sampling processes (up to 4, measured).
  The reason is changes of equipment and method over time — not a defect,
  but the reason for the separate table `aq_samplingprocess`.
- Not every sampling point of the measured values has a metadata row. The
  metadata CSV is a snapshot export; decommissioned measuring points
  may be missing while their historical measured values continue to be
  delivered. The loader counts such cases and sets the foreign key only
  if it holds (result in `README.md`).
- **`Validity` knows negative codes** (`-1` not valid, `-99`
  maintenance/calibration). They are not filtered out: which
  validity levels belong in an analysis is a modelling
  decision and exactly the kind of underspecification that this benchmark
  is meant to represent.
