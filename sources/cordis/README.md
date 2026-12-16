# cordis — EU research projects (Horizon Europe)

Projects, organisations, publications and deliverables (metadata, without descriptions) of
the Horizon Europe framework programme (2021-2027) from CORDIS, the research information
service of the EU Publications Office; no report summaries, no project abstracts; H2020/FP7
not included. 485,561 rows in 9 tables (23,451 projects, 35,122 organisations, 86,801
publications, 63,280 deliverables).

The dataset links funding, actors and science: the project as a funding contract (grant),
the organisation as a cross-project entity (PIC), the publication as an outcome with a DOI.
It links via NUTS to [`eurostat`](../eurostat/), loosely via VAT and country to
[`gleif_l1`](../gleif_l1/), and via DOIs to external sources.

## Files

| Artefact | Content |
|---|---|
| `data/` | `fetch_cordis.py` writes the 9 CSVs (projects/publications snapshot 2026-08-08, deliverables fetched 2026-11-04; SHA-256 in `snapshot_info.txt`) |
| `mapping/` | `schema.sql` (9 tables + 1 reference table of deliverable type codes), `load_cordis.py`, `verify_sparql.py` (42 checks SPARQL vs SQL, see [MODELING.md](MODELING.md)) |
| `../../endpoints/cordis/` | `cordis.r2rml.ttl` (61 TriplesMaps), `cordis_all.ttl` (official EURIO v2.4, unmodified, + the 9-term extension), `cordis.properties` (Ontop 5.4.0) |

## Tables (snapshot 2026-08-08; deliverables 2026-11-04)

| Table | Rows | Content |
|---|---:|---|
| `project` | 23,451 | grant agreement no., acronym, title, status, duration, costs, EU contribution, call/topic, grant DOI |
| `organization` | 145,274 | participations (not organisations): PIC, VAT, name, role, address, NUTS, geo, contribution |
| `project_publication` | 86,801 | title, authors, journal, year, ISSN/ISBN, DOI |
| `web_link` | 59,552 | project websites, deliverable links, social media (URL + link category) |
| `deliverable` | 63,280 | deliverable type, download URL, record number, project (no title in the source; description not loaded) |
| `project_euroscivoc` | 52,491 | indexing project → field of science |
| `legal_basis` | 30,248 | programme-part hierarchy (HORIZON.x.y) |
| `topic` | 23,451 | call topic with title |
| `euroscivoc_concept` | 1,013 | euroSciVoc taxonomy including derived hierarchy (6 roots, depth 1-7) |

Period 2021-01-01 to 2037-06-30 (remaining durations), 189 countries, funding volume EUR
62.42 billion (`ecMaxContribution`).

## Properties of the dataset

- The ontology is that of the data publisher: EURIO is the model with which the
  Publications Office publishes CORDIS as RDF. 89 EURIO terms are used directly; the
  extension needs only 9 own terms (see below).
- Reified participation: `eurio:OrganisationRole` carries role, order and status; the same
  organisation appears in many projects in different roles. The participation pattern also
  occurs in gleif_l2, ocds, ted, cms and eia860.
- Three classification trees meet: euroSciVoc (here), CPV (`ted`), EuroVoc (`eurlex`), all
  as SKOS with EU IRIs.
- No invented IRIs: the 1,013 euroSciVoc concepts carry their official IRIs, resolved via
  `skos:notation` against the EURIO knowledge graph of the Publications Office.
- Independent reference: the same data exist as the official EURIO KG (SPARQL); see the
  sample comparison below.

## Federation anchors

| Anchor | Figure | Target |
|---|---:|---|
| NUTS IRIs `http://data.europa.eu/nuts/code/{code}` | 1,529 distinct, of which 1,381 resolvable in `eurostat` (136,681 participations) and 1,381 resolve to a NUTS concept in `eu_vocabularies` | `eurostat`, `eu_vocabularies`, `ted` |
| publication DOIs (`https://doi.org/{doi}`) | 73,043 distinct (77,602 publications) | Crossref/OpenAIRE |
| grant DOIs (`10.3030/{id}`) | 23,224 | citable project ID |
| PIC (`cext:pic`) | 35,122 distinct, unique across projects | internal organisation identity |
| VAT (`eurio:vatNumber`) | 28,943 organisations | loose GLEIF bridge (name+country+VAT) |
| euroSciVoc concepts | 1,013 official IRIs, 1,007 `skos:broader` edges | `eu_vocabularies` pattern |

The 148 NUTS values not resolvable in `eurostat` or `eu_vocabularies` are non-EU country
codes (`US`, `CN`, `BR`, …); for these CORDIS enters the country in the NUTS field. The
GLEIF bridge remains loose: there is no official PIC↔LEI mapping, and VAT and commercial
register numbers are different systems. Both fields are exposed, not linked.

## Ontology reuse in figures

| | Count |
|---|---:|
| EURIO terms used in the mapping | 89 = 25 classes (`Project`, `Organisation`, `OrganisationRole`, `Grant`, `GrantPayment`, `MonetaryAmount`, `FundingScheme`, `Site`, `PostalAddress`, `AdministrativeArea`, `Coordinates`, `ProjectPublication`, `ProjectDeliverable` + 6 publication and 5 organisation subclasses …) + 64 properties |
| Own extension terms | 9 |
| SKOS/RDFS (euroSciVoc, labels, seeAlso) | 8 |

Each of the 98 `eurio:`/`cext:` terms in the mapping is declared in
`endpoints/cordis/cordis_all.ttl`.

The 9 own terms: `cext:pic` (PIC is cross-project, `eurio:identifier` is functional and
already taken) · `cext:activityType` (raw code; `OTH` has no EURIO subclass) ·
`cext:endOfParticipation` (status of the participation, not of the organisation) ·
`cext:netEcContribution`, `cext:participationTotalCost` (amounts of the participation) ·
`cext:WebLink`, `cext:hasWebLink`, `cext:linkType` (the heterogeneous link list of
`webLink.csv`: websites, deliverable downloads, social media, with its link category) ·
`cext:uniqueProgrammePart`. The deliverables themselves are `eurio:ProjectDeliverable` (from
the separate deliverables file, typed via `eurio:hasResultType`), not extension terms.

## Notes

- Licence CC BY 4.0 (Decision 2011/833/EU), wording checked against the original, see
  [ATTRIBUTION.md](ATTRIBUTION.md). Beneficiary free text is not included: the column
  `objective` (project abstract) is supplied by beneficiaries and is excluded from the
  release, so the fetch script discards it; it is neither in the CSVs nor in the graph. This
  is why `project.csv.gz` is 2.7 MB instead of 54 MB.
- Source defect, shifted columns: the unescaped free text contains the character sequence
  `";"`; as a result 193 rows in `project.csv` and 1,146 in `projectPublications.csv` have a
  wrong field count (a timestamp ends up in `rcn`, the grant DOI in `Human-validated`).
  `fetch_cordis.py` realigns them head-from-the-left/tail-from-the-right. 1 project row and
  2 publication rows cannot be recovered (additionally doubled quotation marks); the affected
  fields are emptied, or the row without a valid `projectID` is discarded (86,803 → 86,801).
- The EU decimal comma (`2073781,25`) is normalised to a point.
- `organization` is a participation table. The organisation is formed in the mapping via
  `GROUP BY organisationid`. This is valid because per PIC only one name, one VAT no., one
  NUTS code and one `activityType` occurs (0 conflicts). The only exception: `sme` varies
  over time for 218 PICs, so `MAX` there means "was at some point recorded as an SME".
- 17 rows carry two NUTS codes in one field (`DE217;HU312`), 2 carry two countries. For the
  region IRI only the first one is taken (`split_part`), so that no phantom region arises.
- `eurio:url` is a datatype property. The resolvable `https://doi.org/…` IRI therefore hangs
  on `rdfs:seeAlso`; otherwise Ontop aborts with `MappingOntologyMismatchException`.
- `eurio:hasNUTSCode` has `rdfs:domain eurio:AdministrativeArea`, so it does not hang on the
  organisation. Chain: `Organisation → hasSite → Site → hasGeographicalLocation →
  AdministrativeArea`.
- RDF set semantics: the four `hasFundingScheme` subproperties point into the same IRI space;
  for 6,846 projects the topic code is identical to the call code, which gives one triple,
  not two. The SQL counter-check must use `DISTINCT` (as `verify_sparql.py` does).
- The cardinality and union axioms of EURIO are not OWL 2 QL; Ontop discards them at startup
  (WARN), so they cause no phantom typing.
- `policyPriorities.csv` is not used (sparse flag rows without a stable structure or
  meaning).
- Deliverables come from a separate, newer file (`cordis-HORIZONprojectDeliverables-csv.zip`,
  fetched 2026-11-04, file date 2026-10-05) than the project snapshot (2026-08-08). Only
  deliverables of projects in the snapshot are kept; all 63,280 qualify, none is dropped;
  10,377 of them were updated at CORDIS after 2026-08-08. The file has no title column, and
  its `description` (consortium-written text) is not loaded for licence reasons (see
  [ATTRIBUTION.md](ATTRIBUTION.md)). Deliverable types: Documents, reports 43,880 · Data
  Management Plan 8,100 · Websites, patent fillings, videos etc. 4,742 · Other 3,686 ·
  Demonstrators, pilots, prototypes 1,991 · Data sets, microdata, etc 825 · Ethics
  Requirements 21 · no type 35.
- H2020 is not included (scope: Horizon Europe).

## Comparison with the official EURIO knowledge graph

The Publications Office endpoint <https://cordis.europa.eu/datalab/sparql> (80,208 projects,
H2020+HE) publishes the same data as RDF and serves as an independent reference. Samples (3
projects):

| Checked | Result |
|---|---|
| title, status, start/end date, total costs (3 projects) | value-identical, including one of the 193 realigned rows (101039436) |
| organisation 912743326: `legalName`, `vatNumber` | value-identical (LOMARTOV SL / ESB98896137) |
| publication DOIs project 101044282 | all 18 KG DOIs are a subset of the 24 in this dataset |
| consortium 101069359 | differs: KG 2 participations, VKG 8 |
| euroSciVoc 101069359 | differs: KG 5 concepts, VKG 4 |

The two deviations come from the age of the data: the KG contains 22,160 HE projects with a
maximum signature date of 2025-10-10, the bulk snapshot 23,451 (snapshot 2026-08-08). In the
CSV source, project 101069359 has 8 participations and 4 concepts, and the VKG reproduces
the bulk snapshot exactly. For euroSciVoc, the KG has the parent concept (`1685` solar
energy) where the bulk snapshot carries the more specific child (`85521413` solar thermal),
a reclassification in the taxonomy, not a contradiction. KG and VKG agree at the value
level; the differences in counts come from the snapshot age.

## Rebuild

```bash
python data/fetch_cordis.py       # -> data/*.csv[.gz]  (all three ZIPs, current files)
# benchmark snapshot: 2026-08-08 project/publication CSVs, then
#   python data/fetch_cordis.py --deliverables-only   (2026-11-04)
python mapping/load_cordis.py     # -> PostgreSQL 'cordis' (485,561 rows)
python mapping/verify_sparql.py   # -> 42 checks
```
