# RIDDLE

RIDDLE (Resolving Intent in Dialogue over Distributed Linked Endpoints) is a benchmark
for ambiguous questions in knowledge graph question answering (KGQA) and virtual KGQA (VKGQA)
over a federated data space. A system receives a natural-language question and a DCAT catalogue
of SPARQL endpoints. It may ask a simulated user clarification questions and must return the
endpoint and the SPARQL query whose result is the data the user intends.

| | |
|---|---|
| Sources | 45 openly licensed sources in 11 domains, 282.1 million rows |
| Endpoints | 88 SPARQL endpoints (Ontop virtual knowledge graphs and one RDF store) and one FedX federation endpoint, each with an entry in the catalogue |
| Schema | 802 classes, 3,841 properties, 3,490 mapping rules |
| Questions | 252 blocks, 714 questions, 441 aspects, 1,090 queries with measured results |

![Sources, knowledge graphs and endpoints of the data space](docs/data_space.png)

The data space of RIDDLE. *B*: relational database of a source; *O*, *M*: ontology and R2RML mapping;
*G*: knowledge graph; *e*: SPARQL endpoint; *C*: catalogue; *e*<sub>fed</sub>: federation endpoint over the
88 endpoints. The numbers on top state how many sources each column stands for: 39 sources have one database
and one endpoint, one source is published as RDF, four sources are divided into eleven endpoints each, and
one source is divided into four endpoints.

## Repository layout

```
catalog/      DCAT 3 catalogue of the data space (endpoints_catalog.ttl / .jsonld); the input a system sees; README.md: content of an entry, themes
blocks/       question blocks (blocks.yaml, the ground truth), format (BLOCKS_SPEC.md), task statement
endpoints/    one folder per Ontop endpoint as served: R2RML mapping, ontology, Ontop properties;
              endpoints.tsv lists container name, port and files of every endpoint
partitions/   endpoints that divide five sources along the organisations that reported the data
federation/   FedX federation endpoint over all members (source, Dockerfile, member list)
sources/      one folder per source: documentation, attribution and licence, download and loader scripts
baseline/     baseline agent, simulated user and evaluation
release/      scripts that build and load the Zenodo packages
scripts/      setup of the whole data space with Docker
results/      results of the baseline: scores, figures, causes of failed runs, check of the simulated user, cost
ratings/      ratings of the annotators: points per reading of every aspect (ratings.csv), pooled distributions
              and ambiguity per aspect (analysis.json), ratings of the resolved questions (ratings_resolved.csv)
docs/         ambiguity taxonomy and categories (AMBIGUITY_TAXONOMY.md), statistics of the blocks (STATISTICS.md),
              weighted scores (SCORES.md), creation of ontologies and mappings (CODING_AGENT.md), federation,
              comparison with existing benchmarks (RELATED_BENCHMARKS.md)
```

## Data

The data are published on Zenodo in two records:

- Source databases (PostgreSQL schema and one CSV per table, per source):
  https://doi.org/10.5281/zenodo.24338728
- Knowledge graphs (one N-Triples graph per endpoint, materialised from the databases with the
  mappings and ontologies of this repository): https://doi.org/10.5281/zenodo.24338730

The source `dvf` is not redistributed; `python scripts/setup.py dvf` fetches it from its publisher and
loads it with the scripts in `sources/dvf/`.

## Setup

Requirements: Docker with the compose plugin, Python 3.9 or later. The full data space needs about
95 GB of disk for the databases. The Java heap limits in `endpoints/endpoints.tsv` add up to about
190 GB; with all endpoints running and every reading query of `blocks/blocks.yaml` executed, the
containers used about 80 GB of memory. `--only` starts a subset.

```bash
python scripts/setup.py download          # source-database packages from Zenodo
python scripts/setup.py download --kg     # the eu_vocabularies graph (served by an RDF store)
python scripts/setup.py db                # PostgreSQL 16 in Docker, load all packages
python scripts/setup.py dvf               # fetch dvf from its publisher and load it
python scripts/setup.py up                # all Ontop endpoints, the RDF store and the federation endpoint
python scripts/setup.py verify            # query every endpoint once
```

All endpoints listen on `127.0.0.1` at the ports of the catalogue. Each Ontop endpoint translates
SPARQL into SQL over its database. Alternatively, load a graph of the knowledge-graph record into
any triple store; a query returns the same answers there.

## Running the baseline

See [baseline/README.md](baseline/README.md).

## Contributing

Errors in a query, missing readings, further aspects, new blocks and ratings can be submitted as
[issues](https://github.com/JakobDch/RIDDLE/issues/new/choose); each kind has its own form.
Questions about the setup, the task or the scores go to the
[discussion forum](https://github.com/JakobDch/RIDDLE/discussions). Each release fixes the data,
the blocks and the ratings under its own version number, and results refer to one version.

## Licences

- Code in this repository: MIT licence ([LICENSE](LICENSE)).
- Our own content (documentation, ontologies and mappings we wrote, catalogue, question blocks):
  CC BY 4.0 ([LICENSE-CONTENT](LICENSE-CONTENT)).
- Each source keeps the licence of its publisher. `sources/<source>/ATTRIBUTION.md` names the
  licence, the required attribution and the changes made to the data. Ontologies reused from third
  parties keep their licences as stated in the source folders; for example, the NPD ontology and
  mapping are under the Apache License 2.0 (`sources/npd/ATTRIBUTION.md`), and the ORIONT ontology is
  included with the permission of its publishers and is not covered by the licences of this
  repository (`sources/_shared/oriont/ATTRIBUTION.md`).

## Citation

Please cite the RIDDLE paper (ESWC 2027, Resources Track; reference follows) and the Zenodo records.
