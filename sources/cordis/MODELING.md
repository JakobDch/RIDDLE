# cordis — modelling notes

## Ontology annotations

The ontology carries neutral definitions only; modelling rationale and data-quality caveats
are kept here so that they are not visible to a system under evaluation. Subject IRIs are
given in full.

- `http://data.europa.eu/s66/ontology-ext#WebLink` (`cordis-ext`): An outbound link published by CORDIS for a project (project website, deliverable download, social media, related page). `webLink.csv` gives only a URL and a link category. The deliverables themselves are mapped separately from the deliverables file as `eurio:ProjectDeliverable` (section "Deliverables" below).

## Mapping coverage

Source → database: all columns of the eight CSVs are loaded. `objective` (project
abstract) is dropped in `data/fetch_cordis.py` (beneficiary free text, excluded from the
release). Decimal comma, booleans, dates and the realigned rows are handled as described in
the README.

Participation amounts:

| Column | Term |
|---|---|
| `organization.netecontribution` | `cext:netEcContribution` (literal on the `eurio:OrganisationRole`) |
| `organization.totalcost` | `cext:participationTotalCost` (literal on the `eurio:OrganisationRole`) |

They are literals on the role, not further `eurio:GrantPayment` amounts, so that
`eurio:hasPaymentAmount` keeps one amount per payment (sums over it stay correct).
`eurio:isNet` is not used: it means "after tax deduction", which is not what CORDIS'
net EU contribution is.

Unmapped columns: `project.subcall` (identical to `mastercall` in every row),
`project.frameworkprogramme` (always `HORIZON`), `project.topics` (same values as the
`topic` table, which is mapped), `euroscivoc_concept.depth` (follows from
`skos:broader`), `web_link.source` / `status` / `availablelanguages` (CORDIS workflow
metadata: source corda/editorial/rtd; status set for 35 links; languages `en` for all but
23 links), `organization.active` (empty in all 145,274 rows of the snapshot, and also in the
publisher file of 2026-10-08 with 148,155 rows; the column stays in the database as a source
column).

Data caveats:

- Three amounts per participation: EU contribution (`eurio:GrantPayment` amount), net
  EU contribution and the participant's total cost; the net contribution differs from the
  EU contribution in 9,538 rows (linked third parties often have an EU contribution of 0
  and a positive net contribution). The project has two more: `eurio:hasTotalCost` and the
  maximum EU contribution.
- Duplicate participation keys: 48 (project, PIC, role) keys occur twice (all
  `thirdParty`), so 145,274 rows give 145,226 roles; for 13 of them the two rows carry
  different amounts, which then sit as two values on one role or amount node. SPARQL sums
  over these nodes count identical values once.
- Organisations are built per PIC over all participations (see the README).

`endpoints/cordis/cordis_all.ttl` = `python ../_shared/merge_ontology.py cordis_all.ttl
eurio.ttl cordis-ext.ttl` (EURIO v2.4 and the extension).

## Deliverables

Source: `cordis-HORIZONprojectDeliverables-csv.zip` (fetched 2026-11-04, file date
2026-10-05; `data/fetch_cordis.py --deliverables-only`), table `deliverable`, 63,280 rows.
The file is newer than the project snapshot (2026-08-08); the fetch keeps only deliverables
whose project is in the snapshot: all 63,280 qualify, 0 dropped (10,377 carry a CORDIS update
date after 2026-08-08). 27 rows are column-shifted by an unescaped `";"` in `description` and
are realigned like the project and publication rows.

| Column | Mapping |
|---|---|
| `rcn` | subject key `…/resource/deliverable/{rcn}` (unique; the file has no `id`), `eurio:rcn` |
| `projectid` | `eurio:isResultOf` → project, inverse `eurio:hasResult` (as for publications) |
| `deliverabletype` | `eurio:hasResultType` → `…/resource/deliverabletype/{code}`, a `skos:Concept` with `skos:notation` (code) and `skos:prefLabel` (label as in the source) |
| `url` | `eurio:url` (62,453 rows; 827 deliverables have no URL) |
| `projectacronym`, `contentupdatedate`, `collection` | loaded, not mapped: copy of the project acronym, CORDIS workflow date, constant `Project deliverable` |
| `description` | not loaded: consortium-written text, excluded from the CC BY 4.0 grant like `objective` (ATTRIBUTION.md) |

The file has no title column (the publisher's field documentation lists `id` and
`title`, the CSV and XLSX distributions do not carry them), so deliverables carry no
`eurio:title`/`rdfs:label`. The type codes (R, DMP, DEC, O, D, DATA, E; ORDP and SECURITY do
not occur) are those of the publisher's field documentation (`DET_fields_description.pdf`
in the ZIP) and sit in the reference table `deliverable_type` (`schema.sql`); the loader
stops if a type label has no code. Counts: Documents, reports 43,880 · Data Management Plan
8,100 · Websites, patent fillings, videos etc. 4,742 · Other 3,686 · Demonstrators, pilots,
prototypes 1,991 · Data sets, microdata, etc 825 · Ethics Requirements 21 · no type 35;
11,842 projects have at least one deliverable.

Relation to `cext:WebLink`: 58,395 of the 58,736 `projectDeliverable` web links have the same
(project, URL) as a deliverable; 341 web-link URLs are not in the deliverables file and
4,058 deliverable URLs are not in the (older) link list. The web links are separate subjects
(`…/weblink/{id}`); the deliverable is a separate subject with the same `eurio:url`
literal. No subject receives values from both sources.

Inference effects: `eurio:Result` counts publications and deliverables (150,081);
`eurio:hasResult`/`eurio:isResultOf` likewise; `skos:Concept` 2,549 (1,013 euroSciVoc + 1,529
NUTS + 7 deliverable types). The official EURIO KG mints one result-type node per
deliverable (`…/resource/restypes/<uuid>`), which cannot be reproduced from the CSV.

## Class maps on a shared subject template

`OrganisationMap` (`eurio:Organisation`) and five subclass maps (`ResearchOrganisation`,
`HigherOrSecondaryEducation`, `ForProfitOrganisation`, `PublicBody`, `SME`, all
`rdfs:subClassOf eurio:Organisation`) assert classes on the same subject template
`…/organisation/{organisationid}`. With Ontop, aggregates over typed subjects in this
pattern can undercount, so typed and untyped counts are compared: `?o a eurio:Organisation ;
eurio:hasRole ?r . ?r cext:netEcContribution ?v` COUNT 145,260 / SUM 62,423,997,946.65 =
untyped = SQL over distinct roles; `?o a eurio:Organisation ; eurio:legalName ?v` 35,122 =
untyped; `?o a eurio:SME` with contributions 26,832 / 10,577,269,393.41 = SQL over the
"ever-SME" PICs; `COUNT(?o a eurio:Organisation)` 35,122; typed
`?d a eurio:ProjectDeliverable ; eurio:url ?u` 62,453 and
`?d a eurio:Result ; eurio:isResultOf ?p` 150,081 = SQL. Any change to these maps needs the
typed-vs-untyped comparison again. The deliverable maps use their own templates and assert
no subclasses.

## NUTS anchor

The NUTS IRIs `http://data.europa.eu/nuts/code/{code}` match `eurostat` (1,381 of 1,529) and
resolve to NUTS concepts in `eu_vocabularies` (1,381 of 1,529; the 148 others are non-NUTS
country codes). The resolvable codes are NUTS 2013–2021 codes (1,320 valid in NUTS 2021,
1,206 in NUTS 2024).

## Verification

`mapping/verify_sparql.py` runs 42 checks against the endpoint, including the deliverable
class, per-type counts, and untyped `COUNT(*)` against SQL for every predicate the
deliverables share with other maps (`eurio:url` 128,293, `eurio:rcn` 208,653,
`eurio:isResultOf` and `eurio:hasResult` 150,081, `skos:notation` and `skos:prefLabel`
1,020).
