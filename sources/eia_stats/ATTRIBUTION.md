# Attribution — `eia_stats`

## Data source

U.S. Energy Information Administration (EIA), Open Data API v2 and
bulk download `ELEC.zip`.

| Route | Obtained via | Retrieval date |
|---|---|---|
| `electricity/state-electricity-profiles/capability` | API v2, paginated | 2026-08-07 |
| `electricity/electric-power-operational-data` (Form EIA-923) | bulk `ELEC.zip` | 2026-08-07 (file dated 2026-07-24) |
| `electricity/facility-fuel` (Form EIA-923, plant-level) | API v2, paginated (annual and monthly, plant totals) | 2026-11-04 (annual: 194,751 API rows, 182,139 after the plant filter) |
| `/facet/` endpoints (code lists) | API v2 | 2026-08-07 |

Bulk URL: <https://www.eia.gov/opendata/bulk/ELEC.zip>
API base: <https://api.eia.gov/v2/>

## Licence — public domain

Source: <https://www.eia.gov/about/copyrights_reuse.php> (verified in the
primary text on 2026-08-07):

> "U.S. government publications are in the public domain and are not subject
> to copyright protection."

> "You may use and/or distribute any of our data, files, databases, reports,
> graphs, charts, and other information products."

No conditions apply to use or redistribution. The EIA *requests* a source
citation in the form:

> "Source: U.S. Energy Information Administration (Oct 2008)."

— with the publication date of the respective product.

Exceptions (do not concern this dataset, as exclusively numerical data
routes are used here):

- Third-party content (e.g. supplied photographs, graphics) remains protected:
  "Transmission or reproduction of protected items beyond that allowed by fair
  use requires the written permission of the copyright owners."
- The EIA logo is a registered trademark; the figure "Energy Ant" is a
  registered service mark. Neither is used here.

## Citation form for this dataset

> Source: U.S. Energy Information Administration, Form EIA-860 (State
> Electricity Profiles — Existing Capability) and Form EIA-923 (Electric Power
> Operational Data / Facility Fuel), retrieved 2026-08-07 (facility fuel
> 2026-11-04).

## Reused vocabularies (merged into `endpoints/eia_stats/eia_stats_all.ttl`)

| File | Vocabulary | Source | Licence |
|---|---|---|---|
| `cube.ttl` | W3C RDF Data Cube (`qb:`) | <http://purl.org/linked-data/cube> | W3C Software and Document License / CC BY 4.0 (W3C Recommendation 2014-01-16) |
| `sdmx-dimension.ttl` | SDMX-RDF Dimensions | <http://purl.org/linked-data/sdmx/2009/dimension> | W3C Software and Document License (SDMX-RDF, published via purl.org) |
| `sdmx-measure.ttl` | SDMX-RDF Measures | <http://purl.org/linked-data/sdmx/2009/measure> | see above |
| `sdmx-attribute.ttl` | SDMX-RDF Attributes | <http://purl.org/linked-data/sdmx/2009/attribute> | see above |
| `skos.ttl` | SKOS Core | <http://www.w3.org/2004/02/skos/core> | W3C Software and Document License |

All five downloaded on 2026-08-07, unchanged. The source URL is stated in a
comment at the start of each vocabulary section of the merged ontology file.

The cube structure is deliberately **vocabulary-identical to the dataset
`eurostat`** (same `qb:` classes, same `sdmx-dimension:`/`sdmx-measure:`
anchors, own DSDs per source), so that federated questions over both official
statistics run without subsequent alignment.
