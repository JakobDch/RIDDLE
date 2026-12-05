# uspto — US patents (PatentsView), CPC slice H01M + B60L

An extract from the PatentsView holdings of granted US patents (published in the
USPTO Open Data Portal as product PVGPATDIS), cut to the
CPC subclasses H01M (batteries, fuel cells) and B60L
(electric vehicle propulsion). 3,936,185 rows in 7 source tables
(136,168 patents, 12,674 assignees, 1.79 million CPC assignments, 53,034 CPC
titles, 4,212 assignee locations, 1,761,188 citations made by slice patents)
plus 1,758,979 distinct citing–cited pairs in the derived table
`patent_cites`; about 31.9 million triples on the endpoint
(18.10 million without the citation graph + 13.79 million citation triples,
see "Citations").

The dataset links document, classification and actor: the patent as a dated
industrial property right, the disambiguated assignee as a cross-project
organisation, and CPC as the second large classification tree alongside CPV.
It is close in subject matter to [`catena_x`](../catena_x/) (automotive supply
chain) and [`mastr`](../mastr/) (storage/generation), and it is the IP counterpart of
the research funding in [`cordis`](../cordis/).

## Contents

| Artefact | Content |
|---|---|
| `data/` | `filter_cpc_slice.py`, `filter_cpc_titles.py`, `filter_locations.py`, `filter_citations.py` (produce the 7 filtered CSVs, which are not part of this folder), `snapshot_info.txt` (SHA-256 of the raw ZIPs, the CPC Title List ZIP and the filtered CSVs), `DOWNLOAD.md` |
| `mapping/` | `schema.sql` (8 tables), `load_uspto.py`, `verify_sparql.py` — 56 checks with `USPTO_CITATIONS=1` (47 core checks + 9 citation checks) |
| `../../endpoints/uspto/` | R2RML mapping `uspto.r2rml.ttl` (18 TriplesMaps of the core + 2 TriplesMaps of the citation part) and the merged ontology `uspto_all.ttl`: W3C Organization Ontology (unchanged) + the own core TBox `uspto.ttl` + the citation module `uspto_citation.ttl` (see "Citations") |

Endpoint: `http://127.0.0.1:18147/sparql` (Ontop 5.4.0), DB `uspto`.

## Tables

| Table | Rows | Content |
|---|---:|---|
| `patent_cpc` | 1,785,179 | CPC assignments (section/class/subclass/group, inventional vs. additional) |
| `assignee` | 142,619 | applications: disambiguated assignee ID, organisation name, type, location id (no person names, see "Personal data") |
| `location` | 4,212 | assignee locations (city, state, country code, county, lat/long) — only those of organisations |
| `patent` | 136,168 | patent number, type, grant date, title, WIPO kind, number of claims |
| `cpc_concept` | 53,785 | CPC concepts + derived hierarchy (9 sections, 126 classes, 586 subclasses, 53,064 groups) |
| `cpc_title` | 53,034 | official CPC titles (CPC Title List 2026.08) for the concepts above; 751 concepts have no entry in that list |
| `patent_citation` | 1,761,188 | citations made by slice patents — see "Citations" |
| `patent_cites` | 1,758,979 | distinct (citing, cited) pairs of `patent_citation`, materialised by `load_uspto.py` for `pv:cites` |

Period 1976-01-06 to 2025-12-30, all patents `utility`,
on average 13.11 CPC codes per patent.

## The extract

`g_cpc_current` (59.8 million rows) was filtered to the two target subclasses;
the resulting 136,168 patent IDs define the slice (nothing trimmed to fit).

Share of the whole: 136,168 granted utility patents with at least one CPC
assignment in H01M or B60L, granted 1976-01-06 – 2025-12-30. That is
≈ 1.5 % of the ≈ 9.36 million US patents granted 1976–2025 (third-party
total: https://patentworld.vercel.app/chapters/system-patent-count, accessed
2026-11-04; the publisher page sits behind a login). Of the 59.8 million
`g_cpc_current` rows, 1,785,179 (≈ 3 %) are loaded.

Counting pitfall: every patent carries all its CPC codes, so codes outside
H01M/B60L occur too, but counts per CPC class outside H01M/B60L cover only
the patents of this slice, not all US patents in that class (e.g. `Y02E`
with 99,195 patents here is the battery/fuel-cell share of Y02E, not Y02E as a
whole).

| | Patents |
|---|---:|
| H01M only (battery/fuel cell) | 94,174 |
| B60L only (electric propulsion) | 33,955 |
| both | 8,039 |

For these patents all CPC assignments are kept, not only the
two target subclasses; otherwise "which other technology fields does
this battery patent touch?" would be unanswerable and the classification tree
would have only two branches. The slice therefore touches all
9 CPC sections and 586 subclasses; the most frequent neighbours are `Y02E`
(99,195 patents, climate change mitigation technologies in energy), `Y02T`
(42,038, transport) and `H02J` (18,076, networks/charging).

## Characteristics

- A time-directed citation graph (`pv:cites` with the time anchor
  `pv:grantDate`, plus a reified `pv:Citation` node for date and category),
  1.76 million citations. See "Citations".
- Two classification trees of the same domain without a mapping between them (see below).
- The actor has the same type as elsewhere: `pv:Assignee` is
  `rdfs:subClassOf org:Organization`, with the same `org:` terms as
  `uk_charity` and `irs990`. The assignees are predominantly corporate groups
  (top 5: Toyota 7,473, Samsung Display 5,748, Honda 3,573, LG Chem 3,000,
  GM 2,930 patents).
- Most assignees are foreign: 7,456 of the 12,170
  assignee organisations are foreign companies (type 3), only 4,579
  US companies (type 2), mostly Asian; the data are left as published.

## CPC vs. CPV: an alignment case

CPC (here) and CPV ([`eu_vocabularies`](../eu_vocabularies/), used in
[`ted`](../ted/)) classify the same economic reality
(batteries, vehicles, electrical engineering) from two administrative logics:
CPC describes the *invention*, CPV the *procurement item*.

There is no official mapping between the two, and none is made here. Instead,
both trees are modelled as structurally identical SKOS hierarchies
(`skos:ConceptScheme` + `skos:broader` + `skos:notation` + `skos:topConceptOf`), so that
an alignment can be formulated as a task instead of being a given edge: two complete,
maintained, officially notated classification trees of the same domain without a
mapping.

Four trees in the benchmark carry this same construction: CPC (uspto),
CPV (ted/eu_vocabularies), euroSciVoc (cordis), EuroVoc (eurlex).

## Further cross-source links (measured)

| Anchor | Count | Target |
|---|---:|---|
| Assignee names verbatim identical in `cordis.organization` | 595 of 12,160 (4.89 %) | `cordis` |
| Assignee names after normalisation of the legal form | 663 | `cordis` (upper estimate) |
| Assignee organisations with a name | 12,170 | name-based link to `gleif_l1` |
| CPC concepts with an official notation | 53,785 | CPV alignment |

The cordis overlap is measured by check 18 in
`verify_sparql.py` (comparison across capitalisation and punctuation,
without resolving the legal form, so a conservative lower bound). Examples:
`AALBORG UNIVERSITET`, `ABB SCHWEIZ AG`, `AGFA-GEVAERT NV`,
`ACADEMIA SINICA`, `ACCUREC RECYCLING GMBH`. If legal form suffixes are
additionally resolved (`LIMITED`/`GMBH`/`INC` …), the count rises to 663,
but this variant is less precise (it merges, for example, "AIRBUS OPERATIONS
LIMITED" with "AIRBUS OPERATIONS GMBH", two different legal entities).
The same organisation thus appears once as an EU grant recipient and once
as a US patent applicant.

The link to GLEIF is only name-based: the source contains no LEI, and
`assignee_id` is a dataset-internal disambiguation ID. No `owl:sameAs` edge is set;
the name is exposed as `pv:assigneeName`.

## Ontology reuse in figures

| | Count |
|---|---:|
| Reused third-party terms in the mapping | 16: `org:` 3 (`FormalOrganization`, `classification`, `identifier`), `dct:` 3 (`title`, `issued`, `identifier`), `skos:` 6 (`Concept`, `broader`, `inScheme`, `notation`, `prefLabel`, `topConceptOf`), `foaf:` 1 (`Person`), `geo:` 2 (`lat`, `long`, W3C WGS84), `rdfs:label` |
| Own `pv:` terms in the mapping | 30 (all 30 declared in `uspto.ttl`; `pv:CPCScheme` is the scheme of `skos:inScheme`/`skos:topConceptOf`); citation module: 10 terms in `uspto_citation.ttl`, 8 of them mapped in the citation part of the R2RML mapping (`pv:citedBy`, `pv:hasCitation` only via `owl:inverseOf`) |
| TriplesMaps | 18 (+ 2 in the citation appendix) |

Each of the 45 terms in the mapping is declared in the ontology
(`uspto_all.ttl`; 0 missing). Every own class hangs via
`rdfs:subClassOf`/`rdfs:subPropertyOf` off a standard term:
`pv:Patent` → `dct:BibliographicResource`, `pv:Assignee` → `org:Organization`,
`pv:IndividualAssignee` → `foaf:Person`, `pv:cpc` → `dct:subject`,
`pv:grantDate` → `dct:issued`, `pv:cites` → `dct:references`,
`pv:Location` → `dct:Location`,
`pv:assignee` → `dct:rightsHolder`, `pv:assigneeId` → `org:identifier`.

No established patent ontology is imported. The
EPO Linked Data vocabulary (CEUR-WS Vol. 2198) is the closest relative. The EPO
publishes it, including the CPC scheme, as Linked open EP data under CC BY 4.0
(<https://www.epo.org/en/searching-for-patents/data/linked-open-data>; CPC dump
<https://data.epo.org/linked-data/download/cpc/cpc.nt.gz>). It is cited only via
`rdfs:seeAlso` as a conceptual reference, not imported: the benchmark keeps its
own small TBox, and the CPC concepts carry own code-based IRIs
(`…/resource/cpc/{code}`, scheme `pv:CPCScheme`) with no `skos:exactMatch` to the EPO
CPC IRIs.

## Notes and pitfalls

- Licence: US public domain (17 U.S.C. 105) and CC BY 4.0 from the
  PatentsView history; primary texts are quoted in
  [ATTRIBUTION.md](ATTRIBUTION.md). No patent texts: description,
  claims, abstract and drawings are authored by the applicant and
  fall under the third-party material warning of the USPTO terms of use. Only
  bibliographic metadata are taken over; the
  corresponding PatentsView tables are not downloaded.
- Ontop 5.4.0 does not support arbitrary-length property paths.
  `?x skos:broader+ <…H01M>` fails with
  `OntopUnsupportedInputQueryException: Unsupported arbitrary length path`,
  because the recursive descent cannot be translated into SQL. Hierarchy traversal
  must therefore be written with explicit depth
  (`skos:broader/skos:broader/…`, as a UNION if necessary). Because CPC has
  exactly four levels, this is possible here without loss (checks 8 and 9 do
  this and match the recursive SQL closure exactly).
- `assignee_type` is not a number: a leading `1` marks
  partial rights: `12` means "US company with a partial interest", not twelve.
  The column is therefore `varchar`; `12`, `14`, `15` occur in the slice.
- `assignee` is an application table, not an organisation table.
  The organisation arises in the mapping via `GROUP BY assignee_id`. `MAX()` is
  safe here, because per `assignee_id` only one name,
  one type and one individual flag occurs (measured: 0 conflicts).
- `::text` and `CASE` are optimised away by Ontop. The two
  derived values (`assignee_label`, `is_individual`) are therefore
  stored columns that `load_uspto.py` computes, not expressions in
  the SELECT; the mapping contains no CASE.
- `rr:template` with only one placeholder produces a relative IRI.
  Every template in the mapping therefore carries an absolute prefix; where a
  ready-made IRI would come from a column, there is `rr:column` +
  `rr:termType rr:IRI`.
- Reused vocabularies bring their own instances: `w3c-org.ttl`
  itself declares `org:` individuals. All counting questions in
  `verify_sparql.py` therefore restrict to
  `https://data.uspto.gov/resource/`.
- CPC titles: `skos:prefLabel` and `rdfs:label` of a
  CPC concept are its official title (`@en`) from the CPC Title List
  2026.08 (cooperativepatentclassification.org, see ATTRIBUTION.md); the code
  stays in `skos:notation`. 53,034 of 53,785 concepts have a title. The other
  751 (750 groups and the subclass `H01L`) are codes of `g_cpc_current`
  that are not in the 2026.08 scheme (2026.05 scheme: 740 missing, 2026.01:
  739; PatentsView carries some superseded codes); they keep the code as label
  (plain string). Titles are verbatim: a subgroup title continues the title of
  its next-higher group (e.g. `H01B1/02` "mainly consisting of metals or
  alloys"), and curly braces mark CPC-specific text; nothing is concatenated
  or rewritten. Queries that filter on codes (`skos:notation`, concept IRIs)
  are unaffected; queries that print `skos:prefLabel` print titles.
- 4,836 patents have no assignee (the inventors did not assign).
- The OWL 2 QL warnings at Ontop startup come from `w3c-org.ttl`
  (`ObjectUnionOf`, `HasKey`, `TransitiveObjectProperty`) and from
  `pv:withdrawn` (xsd:boolean as DataPropertyRange); Ontop
  discards these axioms, and no instance is typed incorrectly.

## Limitations

1. Citations: outgoing only. Only citations made by slice patents are
   loaded; cited patents outside the slice are untyped stubs (section
   "Citations").
2. Locations: organisations only (section
   "Assignee locations"). Natural-person assignees have no location (personal
   data); their `assignee_type` 4/5 still says US vs foreign individual.
3. Inventors are not loaded:
   `g_inventor_disambiguated` holds names of natural persons; the same rule applies to
   the trustees in `uk_charity` and the personal data in `mastr`. Consequence:
   the 4,836 patents without an assignee have no holder in the graph.
   See also "Personal data" below for the individual assignees.
4. The ODP's own licence text on the PatentsView product page cannot be
   archived verbatim because of the SPA/WAF/login. The licence status does not depend on it, because
   the USPTO terms of use (primary text, quoted in ATTRIBUTION.md) evidence the
   public domain status independently.

## Assignee locations

`g_location_disambiguated` (PVGPATDIS release 2026-04-10, the same release as
the other tables, see data/DOWNLOAD.md §4) restricted to the locations used by
organisation assignee rows: 4,212 of the 4,328 `location_id`s in
`assignee` (all 4,328 resolve; the 116 used only by natural persons are not
loaded). `pv:Location` (`rdfs:subClassOf dct:Location`,
`…/resource/location/{location_id}`) carries `pv:city` (4,199; 13 locations
are country-level only), `pv:stateCode` (1,849), `pv:countryCode` (4,212; 85
two-letter codes as in the source, a code literal; no country IRI is minted),
`pv:county` (1,731) and `geo:lat`/`geo:long` (W3C WGS84, `xsd:double`, all
4,212). `pv:assigneeLocation` links an organisation to each location
recorded for it on its patents: 15,499 organisation–location pairs, 12,039 of
the 12,170 organisations have at least one, 2,271 have several (up to 23).
`state_fips`/`county_fips` stay unmapped in the DB.

Counting pitfall: an organisation can have locations in several countries
(e.g. a group's US and Japanese addresses); "German companies" therefore
depends on whether one or all locations count. `assignee_type` 3 "foreign
company" and the country code are independent facts.

Geocoding errors in the source: PatentsView's disambiguated
locations contain mis-geocoded places, so a country filter picks up foreign
organisations. Examples: SAMSUNG DISPLAY CO., LTD. has a location in
"Leinfelden" (DE), Volvo Truck Corporation one in "Guteborn" (DE, a
mis-geocoded Göteborg), and Toyota Motor Engineering & Manufacturing North
America one in "Regensburg" (DE; its US place is Erlanger, Kentucky);
"Schlotheim" (DE) appears for BASF, Bosch, Mercedes-Benz and Grace. The
location is attached to the organisation (aggregated over all its patents),
not to the individual patent, so "located in X at the time of the patent"
cannot be expressed. There is no parent–subsidiary link between
organisations, so "German groups including their foreign subsidiaries" cannot
be counted either. Questions about "German companies" or other
nationality-based sets are therefore not reliable on this endpoint.

## Citations

`g_us_patent_citation` (release 2026-04-10, 152.6 million rows) filtered to
the citations made by slice patents (`data/filter_citations.py`):
1,761,188 rows from 108,886 citing patents (27,282 slice patents list no
US-patent citation), pointing at 293,513 distinct cited patents, of which
65,252 are themselves in the slice (647,884 rows). `record_name` (surname of
the cited patent's first-named inventor) is not loaded (personal data).
Modelling (citation module `uspto_citation.ttl` of the ontology and the citation part of the R2RML mapping):

- `pv:Citation` node per row (`…/resource/citation/{patent_id}_{citation_sequence}`,
  like `pv:CPCAssignment`): `pv:citationOf` (citing patent), `pv:citedPatent`,
  `pv:citationSequence`, `pv:citationDate` (first day of the cited patent's
  grant month), `pv:citationCategory` (cited by applicant / examiner / other …),
  `pv:citedWipoKind`. Date and category belong to one citation, not to a patent.
- `pv:cites` patent → patent (distinct pairs), `rdfs:subPropertyOf
  dct:references`. `pv:citedBy` and `pv:hasCitation` are only declared
  (`owl:inverseOf`); Ontop answers them, nothing is mapped twice.
- Cited patents outside the slice are stubs: the same IRI template as a
  slice patent (`…/resource/patent/{number}`), no type, no title, no date.
  `pv:cites`/`pv:citedPatent` therefore have no `rdfs:range`; a range
  `pv:Patent` would type all 228,261 outside targets and break the class count.
- 12 implausible citation dates (year < 1790 or > 2025, e.g. `0001-01-01`,
  `9193-04-01`) are loaded as NULL; 148,729 rows have no category (the source
  records the category only for citing patents granted from about 2001 on: all
  rows of 1976–1999 and part of 2000–2009 are without), 147,692 no kind code.
- `pv:cites` reads the table `patent_cites` (the 1,758,979 distinct pairs,
  materialised by `load_uspto.py`), not a `SELECT DISTINCT` view: Ontop wraps
  such a view in a second DISTINCT with `CAST(… AS TEXT)` and loses the
  indexes (1-hop 2.5 s → 0.02 s). Measured on the endpoint
  (warm cache): 1-hop and `pv:citedBy` ≈ 0.15 s, 2-hop 0.3 s, top 10
  most-cited with `dct:title` 0.5 s. Ask "most cited" without
  `?b a pv:Patent` (use `dct:title`/`pv:grantDate` to stay in the slice):
  the type triple expands into a union over every `rdfs:domain pv:Patent`
  source and takes ≈ 200 s instead of ≈ 0.5 s.

Counting pitfall: only citations made by slice patents are loaded.
"Most-cited patents" counts citations from battery/EV patents of the slice,
not all citations a patent received.

## Personal data

- Inventors (`g_inventor_disambiguated`): not loaded (limitation 3);
  likewise `record_name` of the citation table (first-named inventor of the
  cited patent).
- Person names on organisation rows are not stored. The source
  carries `name_first`/`name_last` of a person on 1,301 organisation
  assignee rows (9 assignee ids, types 2/3/6). They are not mapped;
  `load_uspto.py` stores `name_first`/`name_last` as NULL in every row
  (names are used only transiently to derive `is_individual`; for an existing DB:
  `load_uspto.py --strip-person-names`). Organisation names,
  `assignee_label`, `assignee_type` and `is_individual` are kept.
- Locations of natural persons are personal data as well: individual
  assignees are never linked to a location, and locations used only by them
  are not loaded (see "Assignee locations").
- Individual assignees have no names in the graph. 504 assignees
  (669 assignee rows, 546 patents) are natural persons rather than
  organisations (`is_individual`: no organisation name in the source). Their
  names are not published, as for the inventors, the trustees
  of `uk_charity` and the actor data of `mastr`: `load_uspto.py` uses the
  person name only to set `is_individual` and stores `name_first`,
  `name_last` and `assignee_label` as NULL for these rows, and
  `<#AssigneeIndividualMap>` emits no `pv:assigneeName`, `foaf:name`,
  `skos:prefLabel` or `rdfs:label` for them (no substitute label either).
  Kept: the type (`pv:IndividualAssignee`, `foaf:Person`), the assignee id
  (`pv:assigneeId`), `assignee.assignee_type` in the database and the patent
  links (`pv:assignee`, `pv:assigneeSequence`), so individual assignees stay
  countable ("patents assigned to natural persons": 546). Checks 25–30 of
  `verify_sparql.py` assert 0 named individuals. The filtered extract
  `data/assignee.csv.gz` contains the names (needed to derive the flag);
  it is not part of the repository.
  Check 38 asserts 0 rows with a person name; checks 34 and 31 that no
  individual has a location.

## Rebuild

```bash
# obtain the ZIPs manually (data/DOWNLOAD.md), then:
python data/filter_cpc_slice.py    # -> data/*.csv.gz  (~4 min)
# CPC Title List 2026.08 (public download, URL in data/filter_cpc_titles.py):
python -I data/filter_cpc_titles.py <dir>/CPCTitleList202608.zip   # -> data/cpc_title.csv.gz
python -I data/filter_locations.py <dir>/g_location_disambiguated.tsv.zip  # -> data/location.csv.gz
# optional (citation build): -> data/patent_citation.csv.gz, ~8 min
python -I data/filter_citations.py <dir>/g_us_patent_citation.tsv.zip
python mapping/load_uspto.py       # -> PostgreSQL 'uspto' (3,936,185 rows + 1,758,979 pairs in patent_cites)
# (an existing database without citations: python mapping/load_uspto.py --add-citations)
# endpoint files: ../../endpoints/uspto/uspto.r2rml.ttl (core + citation part) and
# uspto_all.ttl (merged with ../_shared/merge_ontology.py from uspto.ttl,
# uspto_citation.ttl and w3c-org.ttl)
USPTO_CITATIONS=1 python mapping/verify_sparql.py   # 56 checks
# without the citation graph: core mapping and core ontology only,
# verify_sparql.py without the switch (47 checks)
```
