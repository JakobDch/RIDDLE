# Catalogue of the data space

`endpoints_catalog.ttl` (and the same content in `endpoints_catalog.jsonld`)
contains one entry in the Data Catalog Vocabulary (DCAT 3) for each of the 88
endpoints of the participants. Apart from this catalogue, a system receives no
description of the data space.

## Content of an entry

| Property | Content |
|---|---|
| `dct:title` | name of the participant and of its data |
| `dct:description` | description of the data |
| `dct:identifier` | identifier of the endpoint |
| `dct:publisher` | participant that provides the data |
| `dcat:keyword` | keywords |
| `dcat:theme` | themes of the data theme vocabulary of the EU |
| `dcat:landingPage` | web page of the publisher about the data |
| `dct:license`, `dct:rights` | license of the data |
| `odrl:hasPolicy` | permitted use of the data |
| `dct:conformsTo` | vocabularies that the endpoint uses |
| `dcat:distribution` | address of the SPARQL endpoint |

## Themes

Themes of the catalogue with the number of sources and endpoints. A source or an
endpoint with several themes is counted for each of them.

| Theme | Sources | Endpoints |
|---|---:|---:|
| Environment | 12 | 32 |
| Energy | 8 | 18 |
| Economy and finance | 12 | 15 |
| Government and public sector | 5 | 15 |
| Science and technology | 5 | 8 |
| Transport | 4 | 4 |
| Agriculture, fisheries, forestry and food | 3 | 3 |
| Regions and cities | 3 | 3 |
| Health | 2 | 2 |
| Population and society | 2 | 2 |
| Justice, legal system and public safety | 1 | 1 |

`endpoint_public_ids.json` maps the name of each endpoint in `endpoints/` to
the identifier that the catalogue shows. A system under test does not receive
this file.
