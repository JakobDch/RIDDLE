# uspto — modelling notes

## Modelling notes on ontology terms

The following note documents a data caveat for an individual term. The ontology carries only a neutral definition, because the note must not be visible to a system under evaluation. The subject IRI is given in full.

- `https://data.uspto.gov/ontology/patentsview#Assignee` (`uspto.ttl`): An organisation recorded as assignee on at least one granted US patent, as identified by the PatentsView disambiguation algorithm (g_assignee_disambiguated.assignee_id). The identifier is dataset-internal: it is neither an LEI nor any other cross-register ID.

## Source coverage of the mapping

- Source → database: the filtered CSVs are loaded completely. Of `g_patent`
  only `filename` is dropped (8 columns per the data dictionary
  `PV_grant_data_dictionary.pdf`; the name of the raw parse file); of
  `g_assignee_disambiguated` all 8 columns and of `g_cpc_current` all 7 columns are
  kept. Abstracts, claims and descriptions are separate tables (`g_patent_abstract`,
  `g_claim`, `g_detail_desc_text`, `g_draw_desc_text`, `g_brf_sum_text`), not loaded
  for copyright reasons (ATTRIBUTION.md). `g_location_disambiguated` is loaded for
  organisations and the citation table for citations made by slice patents (see
  "Locations and citations" below). Not loaded from PatentsView:
  `g_inventor_disambiguated` (personal data, see below) and PatentsView's own
  `g_cpc_title` (the CPC titles come from the official CPC Title List instead, see below).
- Not mapped: `assignee.location_id` as a literal (it is the key of
  `pv:assigneeLocation` for organisation rows), `assignee.name_first` / `name_last`
  (only used to derive `is_individual`; NULL in all rows, see "Personal data"),
  `patent_cpc.cpc_section/class/subclass` (reachable through the `skos:broader` chain of
  the group).
- Pitfalls for queries: 9,846 patents have several assignees and 4,836 none; every patent
  carries all its CPC codes (13 on average, inventional and additional), so counts per
  CPC class outside H01M/B60L cover only the slice; `assignee_type` 3 (foreign company)
  does not give the country.

## CPC titles, citations, locations, inventors

- CPC titles. Source: the official CPC Title List 2026.08
  (`CPCTitleList202608.zip`, cooperativepatentclassification.org bulk data, sha256 in
  `data/snapshot_info.txt`), filtered to the slice's concepts by
  `data/filter_cpc_titles.py` into table `cpc_title` (code, title verbatim, dot depth,
  version). It is used instead of PatentsView's `g_cpc_title` because it is a public
  download (no login), and instead of the archived scheme XML (2026.05/2026.01) because
  it is the flat title list itself; coverage is practically the same (missing: 751 with
  2026.08, 740 with 2026.05, 739 with 2026.01). `<#CPCTitleMap>` maps the title as
  `skos:prefLabel` and `rdfs:label` `@en` (53,034 concepts); `<#CPCCodeLabelMap>` keeps
  the code as plain label for the 751 concepts without a title (750 groups and the
  subclass `H01L`, codes that are not in the 2026.08 scheme). `skos:notation` holds the
  code. Pitfalls: subgroup titles are fragments that continue the title of the
  next-higher group (CPC convention; `cpc_title.title_depth` holds the dot level, not
  mapped), the hierarchy in the graph goes group → subclass directly (the dot
  hierarchy between groups is not modelled), and curly braces in titles mark
  CPC-specific text. Titles of the 2026.08 scheme may differ from the wording in force
  when an old patent was classified.
- Citations. The terms are in the citation module of the ontology, merged into
  `uspto_all.ttl` together with the citation maps; see "Locations and citations" below.
- Inventors are not loaded. `g_inventor_disambiguated` consists of names of
  natural persons (plus their locations); the benchmark does not republish them (as
  for the trustees of `uk_charity` and the personal data in `mastr`).

## Personal data: no names of individual assignees

The 504 individual assignees (natural persons named as rights holders,
`pv:IndividualAssignee` / `foaf:Person`; 669 assignee rows on 546 patents) keep their
type, `pv:assigneeId`, the database column `assignee_type` and their patent links, but
no name: `load_uspto.py` derives `is_individual` from the person name and then stores
`name_first`, `name_last` and `assignee_label` as NULL (for an existing database:
`load_uspto.py --strip-individual-names`), and `<#AssigneeIndividualMap>` maps no
`pv:assigneeName`, `foaf:name`, `skos:prefLabel` or `rdfs:label`. No neutral label
("individual assignee <id>") is generated: no benchmark question reads the name of an
individual, and a made-up label would only repeat the id. `pv:assigneeName` is
therefore an organisation-only property in the data (it carries no `rdfs:domain`).
Resulting counts: `pv:assigneeName` 12,170, `rdfs:label` 202,124, `skos:prefLabel` (incl.
inference) 78,136, `foaf:name` 0.

## Locations and citations

Both files come from the PVGPATDIS release 2026-04-10 (manual download
2026-11-04, sha256 in `data/snapshot_info.txt`), which is the same release as the three
tables retrieved 2026-08-08 (data through the 2025-12-30 issue; evidence in
`data/DOWNLOAD.md` §4).

- Locations. `data/filter_locations.py` keeps the 4,212 locations that
  occur on organisation assignee rows (of 4,328 used ids, all resolvable; 116 used only
  by natural persons are not loaded). Table `location` keeps all 9 source columns.
  `<#LocationMap>`: `pv:Location` ⊑ `dct:Location` with `pv:city`, `pv:stateCode`,
  `pv:countryCode` (code literal as in the source, 85 codes), `pv:county`,
  `geo:lat`/`geo:long` (W3C WGS84, `xsd:double`; declared in `uspto.ttl` as datatype
  properties only). `<#AssigneeLocationMap>`: `pv:assigneeLocation` from the organisation
  to each distinct location on its rows (15,499 pairs, 12,039 organisations; a location
  belongs to a patent record, so an organisation can have several). The location
  properties carry no `rdfs:domain`. Not mapped: `state_fips`, `county_fips` (numeric
  codes duplicating state/county), and `assignee.location_id` of individual rows.
  Personal data: the place of a natural person is personal data like the
  name. Country level alone would be acceptable, but `assignee_type` 4/5 already says
  "US / foreign individual", and a location node shared with an organisation would
  expose city and coordinates, so individuals get no location link at all.
- Person names on organisation rows. `name_first`/`name_last` are NULL in
  all rows (1,301 organisation rows, 9 assignee ids, carry a person's name in the
  source); these columns are not mapped.
- Citations. `data/filter_citations.py` keeps the 1,761,188
  rows whose citing patent is in the slice (152.6 M source rows); `record_name` (the
  cited patent's first-named inventor) is dropped. Reified node `pv:Citation`
  (`…/citation/{patent_id}_{citation_sequence}`, as `pv:CPCAssignment`) with
  `pv:citationOf`, `pv:citedPatent`, `pv:citationSequence`, `pv:citationDate`,
  `pv:citationCategory`, `pv:citedWipoKind`; direct `pv:cites` over distinct pairs.
  `pv:citedBy`/`pv:hasCitation` only via `owl:inverseOf` (never mapped twice).
  Cited patents outside the slice (228,261 of 293,513 distinct targets) are untyped
  stub IRIs in the patent IRI space; `pv:cites` and `pv:citedPatent` therefore carry
  no `rdfs:range pv:Patent` (it would type every stub). 12 implausible
  dates → NULL in `load_uspto.py`. The citation maps form a separate part of the R2RML
  mapping, appended to the core mapping in `endpoints/uspto/uspto.r2rml.ttl`;
  `verify_sparql.py` with `USPTO_CITATIONS=1` runs 56 checks.
- Pitfalls for queries: only citations made by slice patents are loaded, so in-degree
  ("most cited") counts citations from the slice only; `pv:citationCategory` is missing
  for citing patents granted before about 2001 (source); an organisation's locations can
  span several countries.
- Performance: `pv:cites` is mapped from the materialised pair table `patent_cites`
  (Ontop wraps an `rr:sqlQuery` with `SELECT DISTINCT` in a second DISTINCT with
  `CAST(… AS TEXT)`, without index use). `?x a pv:Patent` in an aggregate is slow (≈ 200 s)
  because Ontop unions all `rdfs:domain pv:Patent` sources; `dct:title` or
  `pv:grantDate` restrict to the slice in ≈ 0.5–1.2 s.
