# Attribution & licence — `epa_aqs`

## Primary source: US EPA Air Quality System (AQS) / AirData

Publisher: U.S. Environmental Protection Agency (EPA)
Files obtained: Pre-Generated Data Files, <https://aqs.epa.gov/aqsweb/airdata/download_files.html>
Retrieval date: 2026-08-08

### Licence status: Public Domain (17 U.S.C. § 105)

Primary text (checked 2026-08-08): EPA Disclaimers,
<https://www.epa.gov/web-policies-and-procedures/epa-disclaimers>, verbatim:

> "Unless otherwise specified, geospatial data produced by the EPA is by
> default in the public domain and is not subject to domestic copyright
> protection under 17 U.S.C. § 105."

The AQS/AirData files are data produced by a US federal agency in the course of its
official duties. Under 17 U.S.C. § 105, works of the
US federal government are not eligible for copyright protection; they are therefore in the
public domain.

Note on the precision of the quotation: the sentence quoted above speaks expressly
of *geospatial data*. AQS measurement data are georeferenced (every site and every
monitor carries coordinates and a datum specification) and therefore fall under this statement.
Independently of that, 17 U.S.C. § 105 applies to works of federal employees
generally. The same page states the following about EPA documents in general:

> "The U.S. Government retains a nonexclusive, royalty-free license to publish
> or reproduce these documents, or allow others to do so, for U.S. Government
> purposes. These documents may be freely distributed and used for
> non-commercial, scientific and educational purposes."

At the same time it points out that individual documents may carry differing
copyright terms ("Commercial use of the documents
available from the EPA websites may be protected under the U.S. and Foreign
Copyright Laws"). For the AQS bulk files obtained here, no such
differing statement is present (download page checked on 2026-08-08,
see below) — the public domain classification therefore remains sound for
scientific redistribution within the benchmark package.

The download page itself (<https://aqs.epa.gov/aqsweb/airdata/download_files.html>)
carries no licence, copyright or terms-of-use text of its own
(checked on 2026-08-08) — there is therefore no restrictive special provision
that would override the public domain default rule.

Consequence: redistribution, modification and inclusion in a
benchmark package (including on Zenodo) are permissible. A source statement is
not legally required, but is given here as a matter of scientific
practice.

### The EPA's note on data currency

The download page states that the files are regenerated twice a year
("once in June to capture the complete data for the prior year and
once in December to capture the data for the summer (ozone season)") and that
reporting agencies have up to six months. The file version used here
is therefore documented by SHA256 sums and retrieval date in `DOWNLOAD.md`;
later retrievals of the same URLs may differ.

Recommended citation:

> U.S. Environmental Protection Agency (2026): Air Quality System (AQS)
> Pre-Generated Data Files — hourly ozone (44201) and nitrogen dioxide
> (42602) 2023, site and monitor descriptions.
> https://aqs.epa.gov/aqsweb/airdata/download_files.html (retrieved 2026-08-08).
> Public Domain (17 U.S.C. § 105).

---

## Vocabularies used alongside

### W3C SOSA/SSN — Semantic Sensor Network Ontology

Publisher: W3C / OGC
IRIs: <http://www.w3.org/ns/sosa/>, <http://www.w3.org/ns/ssn/>
Specification: <https://www.w3.org/TR/vocab-ssn/>
Licence: W3C Software and Document License
(<https://www.w3.org/copyright/software-license-2023/>) — use,
reproduction and redistribution are expressly permitted.
Copy in the repo: `../_shared/sosa/sosa.ttl`, `../_shared/sosa/ssn.ttl`
(retrieved 2026-08-08, unmodified). The files reside in the **shared
module** `_shared/sosa/`, which `eea_airquality`, `epa_aqs` and `dwd`
share; they are not duplicated in this dataset folder. The
copies serve the offline operation of the Ontop container; the IRIs remain the
canonical W3C IRIs.

### W3C OWL-Time

IRI: <http://www.w3.org/2006/time>
Specification: <https://www.w3.org/TR/owl-time/>
Licence: the ontology file itself declares
`dct:license <https://creativecommons.org/licenses/by/4.0/>` (CC BY 4.0).
Copy in the repo: `../_shared/sosa/time.ttl` (retrieved 2026-08-08,
unmodified; likewise in the shared module).

### Shared observation extension

File: `../_shared/sosa/obs-ext.ttl`
(IRI `https://benchmark.example.org/ontology/observation-ext#`)
Part of the benchmark (CC BY 4.0 according to its own declaration), shared
between `eea_airquality`, `epa_aqs` and `dwd`. From it, `epa_aqs` uses
`obsx:unitOfMeasureCode`.

### QUDT — units

IRIs: <http://qudt.org/vocab/unit/PPM>, <http://qudt.org/vocab/unit/PPB>
Licence: CC BY 4.0 (QUDT.org)
Only QUDT IRIs are referenced; no QUDT files are
redistributed.

### W3C WGS84 Geo Positioning

IRI: <http://www.w3.org/2003/01/geo/wgs84_pos#>
Only `geo:lat` / `geo:long` are referenced.

### Eionet Data Dictionary — Air Quality Pollutant Vocabulary

Publisher: European Environment Agency (EEA) / Eionet
IRIs: <http://dd.eionet.europa.eu/vocabulary/aq/pollutant/>
Licence: EEA Legal Notice, <https://www.eea.europa.eu/en/legal-notice> —
verbatim:

> "Information, documents and material available on this website and for which
> the EEA holds the rights of use are public and may be re-used without prior
> permission, free of charge, for commercial or non-commercial purposes,
> provided that the EEA is always acknowledged as the original source of the
> material and that the original meaning or message of the content is not
> distorted."

Use here: exclusively as target IRIs of `skos:closeMatch`
(24 bridges, built into `parameter_eionet_crosswalk.csv` by
`data/build_parameter_codelist.py`). Its input `eionet_aq_pollutant.csv` is the
CSV export of the code list; source: EEA/Eionet, retrieved 2026-08-08.

### EPA AQS parameter code table

URL: <https://aqs.epa.gov/aqsweb/documents/codetables/parameters.csv>
Licence: identical to the primary source (public domain, see above).
Local copy: `aqs_parameters.csv` (retrieved 2026-08-08; fetched by `data/build_parameter_codelist.py`).

The EPA publishes no dereferenceable RDF/SKOS vocabulary of the
parameter codes (checked on 2026-08-08: under `aqs.epa.gov` there are only
CSV and HTML code tables, no content negotiation for RDF; the AQS REST API
delivers JSON without IRIs). The SKOS code list of this dataset is therefore
produced reproducibly from the official CSV — script:
`data/build_parameter_codelist.py`.

---

## Benchmark components in this dataset

The ontology and the R2RML mapping (`endpoints/epa_aqs/`), the SQL schema, the
loading and verification scripts as well as the derived parameter code list
including the EU↔US bridge are part of the benchmark and follow the licence of
the overall benchmark.
