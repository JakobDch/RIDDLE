# ais_gom — attribution & license

## Source

**Automatic Identification System (AIS) in US Offshore Waters — Vessel Traffic
Data**, Gulf of Mexico extract, January 2023.
Bureau of Ocean Energy Management (BOEM) · National Oceanic and Atmospheric
Administration (NOAA) · MarineCadastre.

- Data files: <https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2023/>
- Official repository: <https://github.com/ocm-marinecadastre/ais-vessel-traffic>
- Field documentation: NOAA InPort item 73064,
  <https://www.fisheries.noaa.gov/inport/item/73064>
- NCEI metadata record: `gov.noaa.ncdc:C01591`,
  <https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C01591>

## License — CC0 1.0 Universal

Licence text as retrieved on 2026-08-07 (NOAA Office for Coastal
Management GitHub repository, <https://github.com/ocm-marinecadastre/ais-vessel-traffic>):

> "All content is licensed under the CC0 1.0 Universal public domain
> dedication."

<https://creativecommons.org/publicdomain/zero/1.0/>

Additionally a work of the US federal government (17 U.S.C. §105).
Redistribution on Zenodo is unproblematic; CC0 imposes no attribution
requirement. The citation below is therefore honoured as a *request*, not as a
licence condition.

## Citation request (NCEI, verbatim)

NCEI metadata record, Use Constraints, as retrieved on 2026-08-07:

> "Cite as: Bureau of Ocean Energy Management (BOEM); National Oceanic and
> Atmospheric Administration (NOAA); Marine Cadastre. 2019. Automatic
> Identification System (AIS) in US Offshore Waters Vessel Traffic Data.
> Updated annually. [indicate subset used]. NOAA National Centers for
> Environmental Information. [access date]."

For this dataset the subset is: **Gulf of Mexico, bounding box 25.5–30.5 N /
97.5–87.5 W, 1–31 January 2023, commercial vessel types, 5-minute resampling**;
access date 2026-08-07.

## Not for navigation

Verbatim from the same NCEI record:

> "These data are intended for coastal and ocean use planning. **Not for
> navigation.**"

And:

> "NOAA and NCEI cannot provide any warranty as to the accuracy, reliability,
> or completeness of furnished data."

This dataset is a benchmark artefact for question answering over knowledge
graphs. It must not be used for navigation, collision avoidance, or any
safety-critical purpose.

## Derived content in this repository

- Vessel master data (table `ais_vessel`), derived by de-duplicating the AIS
  static fields over DISTINCT MMSI. Inherits CC0 from the source.
- `endpoints/ais_gom/vessel_type.ttl` — SKOS codelist of the ITU-R M.1371 "Ship and
  cargo type" codes. The code semantics originate from ITU Recommendation
  M.1371 (<https://www.itu.int/rec/R-REC-M.1371/en>); the *numbers and their
  meanings* are a factual technical standard, the RDF encoding here is our own
  and is published under CC BY 4.0 together with the rest of the benchmark.
- Flag-state table `ais_mid` (`mapping/flag_state.sql`): the ITU Table of
  Maritime Identification Digits in the transcription of the English Wikipedia
  (retrieved 2026-11-13), names as there.
- The position reports themselves are not in this repository — see
  `data/DOWNLOAD.md` for the reproducible fetch.

## Ontology dependencies

| Vocabulary | Use | License |
|---|---|---|
| GeoSPARQL 1.1 (OGC) | `geo:Feature`, `geo:Geometry`, `geo:asWKT` | OGC document licence, free reuse |
| SOSA/SSN (W3C/OGC) | `sosa:Observation`, `sosa:hasFeatureOfInterest`, `sosa:resultTime` | W3C Document Licence |
| OWL-Time (W3C) | `time:Interval`, `time:Instant`, `time:inXSDDateTime` | W3C Document Licence |
| SKOS (W3C) | vessel type codelist | W3C Document Licence |
| QUDT | units on measured quantities | CC BY 4.0 |

### datAcron — checked, deliberately not imported

The datAcron maritime trajectory ontology (Santipantakis, Vouros, Glenis,
Doulkeridis, Vlachou; EU H2020 project datAcron) was evaluated as the
domain-standard vocabulary for semantic trajectories.

Its licence is permissive and unambiguous — licence text as retrieved on
2026-08-07 (<http://ai-group.ds.unipi.gr/datacron_ontology/>):

> "You are granted a license to use, reproduce and create derivative works of
> this document under Creative Commons Attribution 3.0 Unported License. This
> copyright applies to datAcron Ontology specification and RDF."

It is nevertheless not imported, for two technical reasons documented in
`MODELING.md`:

1. No dereferenceable artefact. The namespace IRI
   `http://www.datacron-project.eu/datAcron` and every candidate OWL file under
   the publication directory return HTTP 404 (as of 2026-08-07). Only the
   HTML specification is served.
2. DUL dependency. datAcron imports `DUL.owl` (DOLCE Ultra-Lite) alongside
   OGC Simple Features and SSN. DOLCE's upper-level axiomatisation lies well
   outside OWL 2 QL, the profile Ontop relies on for query rewriting.

datAcron is therefore cited as a conceptual template (Trajectory →
TrajectoryPart → Event{Move, Stop}) and rebuilt in lean form. Citation:

> Santipantakis, G. M., Vouros, G. A., Glenis, A., Doulkeridis, C., Vlachou, A.
> *The datAcron Ontology for Semantic Trajectories.* ESWC 2017 Satellite Events.
