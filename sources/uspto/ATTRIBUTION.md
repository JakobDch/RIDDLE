# uspto — attribution & license

- Source: United States Patent and Trademark Office (USPTO), **Open Data
  Portal, product PVGPATDIS** — "PatentsView Granted Patent Disambiguated
  Data", <https://data.uspto.gov/bulkdata>. Retrieved manually 2026-08-08
  (SHA-256 of the three source ZIPs in `data/snapshot_info.txt`).
  PatentsView migrated into the USPTO Open Data Portal on 2026-03-20.
- Content: granted-patent metadata only — patent number, type, grant
  date, title, WIPO kind code, claim count; disambiguated assignee names,
  types and ids; CPC classification codes; assignee locations of organisations
  (`g_location_disambiguated`, city/state/country/coordinates); US patent
  citations made by the slice's patents (`g_us_patent_citation`). CPC titles come from a second source (below).
- Release: all PVGPATDIS tables are from the release published
  2026-04-10 (data through the 2025-12-30 issue). `g_patent`,
  `g_cpc_current`, `g_assignee_disambiguated` retrieved 2026-08-08;
  `g_us_patent_citation`, `g_location_disambiguated` retrieved 2026-11-04
  (manual download after login; SHA-256 in `data/snapshot_info.txt`).
  No full text, no abstracts, no claims, no drawings (see the exception
  below — this is the reason).
- Slice: CPC subclasses H01M (batteries, fuel cells) and B60L
  (electric propulsion of vehicles) → 136,168 patents, 1976-01-06 to
  2025-12-30.

## License — two independent grounds, both permitting redistribution

### 1. US government works are in the public domain (primary text, verified)

USPTO *Terms of Use for USPTO Websites*,
<https://www.uspto.gov/terms-use-uspto-websites>, section "Copyright status of
USPTO materials", retrieved and read in the original 2026-08-08. Verbatim:

> Pursuant to federal law, most government-produced materials appearing on this
> website are not subject to copyright restrictions within the United States and
> are therefore in the public domain.

and, in the same section:

> Public domain information may be freely distributed and copied, but it is
> requested that in any subsequent use the United States Patent and Trademark
> Office (USPTO) be given appropriate acknowledgement (e.g., "Source: United
> States Patent and Trademark Office, www.uspto.gov").

Acknowledgement is requested, not required — we give it anyway (below).

### 2. PatentsView has historically been published under CC BY 4.0

The PatentsView data products — of which PVGPATDIS is the direct successor —
have been distributed under a **Creative Commons Attribution 4.0
International** licence throughout the project's life, and catalogue records of
the PatentsView tables carry that licence. Attribution is given below in the
form CC BY 4.0 requires.

Both regimes permit redistribution.

- Attribution used: "Source: United States Patent and Trademark Office,
  www.uspto.gov — PatentsView Granted Patent Disambiguated Data (PVGPATDIS).
  Contains data from PatentsView, licensed CC BY 4.0."
- Changes indicated (as CC BY 4.0 requires): the CSVs in `data/` are not
  byte-identical to the source. `data/filter_cpc_slice.py` restricts the rows
  to the CPC slice, projects a subset of the columns, and derives the
  `cpc_concept` table (code → level → broader code) from the four CPC code
  columns. `mapping/load_uspto.py` normalises empty strings to NULL, parses
  dates, and materialises two helper columns (`assignee_label`,
  `is_individual`). `data/filter_locations.py` keeps only the locations of
  organisation assignees; `data/filter_citations.py` keeps the citations made
  by slice patents and drops `record_name`; `load_uspto.py` sets 12 implausible
  citation dates to NULL. Every change is documented in those files.
- Personal data removed: the names of the 504 individual
  (natural-person) assignees are not republished — `name_first`, `name_last`
  and `assignee_label` are NULL for these rows and the mapping exposes no name
  for them; their type, assignee id and patent links are kept, so they remain
  countable. Person names that the source carries on 1,301 organisation
  rows are not stored either (`name_first`/`name_last` NULL in all rows). The
  locations of natural persons are not republished (only organisation
  locations are loaded), nor is `record_name` of the citation table (the cited
  patent's first-named inventor). Inventors (`g_inventor_disambiguated`) are
  not loaded at all.

## The third-party exception — why there is no patent text

The very same Terms of Use page carves out material the US government did not
produce:

> WARNING: Not all materials on the USPTO website are works of the U.S.
> government. When using USPTO websites, you may encounter documents,
> illustrations, photographs, or other informational resources contributed or
> licensed by private individuals, companies, or organizations that may be
> protected by U.S. and foreign copyright laws.

A granted patent document contains exactly such contributed material: the
specification, claims, abstract and drawings are authored by the applicant,
not by the USPTO. The same page also notes that USPTO's own marks are
protected:

> USPTO, the USPTO logo, and United States Patent and Trademark Office are
> registered trademarks of the USPTO.

and that

> The USPTO reserves the right to assert copyright protection internationally.

**Consequence for this dataset — deliberately ingested: bibliographic and
administrative metadata only.** Patent number, grant date, type, kind code,
claim count, assignee name/type, CPC codes are facts recorded by the office in
the course of examination, and are the class of data the register itself
publishes as its catalogue.

Deliberately NOT ingested, although PatentsView ships them as separate
tables: `g_patent_abstract` (abstracts), `g_claim` (claim text),
`g_detail_desc_text` (description), `g_draw_desc_text` (drawing descriptions),
`g_brf_sum_text` (summaries). These are applicant-authored works falling under
the warning above. Patent titles are kept: they are short factual
designations that the office itself uses as the record's label, the same class
of data as a bibliographic title. Where in doubt: leave it out.

Trademarks appearing inside patent metadata (assignee names such as "TOYOTA
JIDOSHA KABUSHIKI KAISHA") are used nominatively, to identify the
organisation that holds the patent — not as source identifiers for any product.

## CPC titles — second source

- Source: CPC Title List, version 2026.08 (in force since 2026-08-01),
  bulk data of the Cooperative Patent Classification website
  <https://www.cooperativepatentclassification.org/cpcSchemeAndDefinitions/bulk>,
  file
  <https://www.cooperativepatentclassification.org/sites/default/files/cpc/bulk/CPCTitleList202608.zip>
  (4,680,549 bytes, `Last-Modified: Wed, 08 Jul 2026 07:33:42 GMT`, sha256
  `cd3a6431…77541f92`, full value in `data/snapshot_info.txt`), retrieved
  2026-11-04 without login. The CPC is a joint classification of the EPO and
  the USPTO; the site states "This website is managed by the European Patent
  Office." The 2026.08 list is the version in force when the PatentsView files
  were taken (2026-08-08); PatentsView does not state the CPC version of
  `g_cpc_current`.
- Content used: the title of each CPC symbol that occurs in the slice
  (53,034 of 254,314 entries in the list), verbatim.
- Terms (checked 2026-11-04, primary text). The CPC website has no terms
  page of its own. Two grounds apply:
  1. The CPC scheme is also published by the EPO as part of **Linked open EP
     data** (the CPC site's page "CPC open linked Data" says the CPC scheme "is
     part of the product Linked open EP data" and that one can "freely reuse
     the data on the basis of an open data license"). The EPO page
     <https://www.epo.org/en/searching-for-patents/data/linked-open-data>
     states verbatim:

     > The EPO grants usage of Linked open EP data under "Creative Commons
     > Attribution 4.0 International Public" License

  2. The general *Terms and conditions of use for the website of the European
     Patent Office* (last updated 26.4.2022,
     <https://www.epo.org/en/terms-of-use/terms-and-conditions-use-website-european-patent-office>),
     section 6, verbatim:

     > 6.2 You may, subject to the conditions specified in section 6.4 : (a)
     > access and display the information online for private and commercial
     > purposes (b) download and print the information for private and
     > commercial purposes and (c) process the information for private and
     > commercial purposes.

     > 6.4 […] When distributing or reproducing information, you must display
     > it accurately and cite the website as your source. When using
     > information to produce adaptations […] you must: mark or distinguish
     > any alterations appropriately […] name the author of the information
     > […] and cite the website as your source […]. Your right of use does not
     > include permission to copy all - or a substantial part of - the data,
     > data structures and software from the Office or EPO databases accessible
     > from the website and, in particular, does not permit you to use data
     > mining, robots or similar tools for gathering and extracting data except
     > where this is a specific feature of the service provided.

     The title list is offered as a bulk download (a specific feature of the
     service); only the titles of the slice's codes are republished. Ground 1
     (CC BY 4.0) is the operative licence.
- Attribution used: "CPC titles: Cooperative Patent Classification, CPC
  Title List 2026.08, © EPO and USPTO, www.cooperativepatentclassification.org;
  CPC scheme data licensed CC BY 4.0 by the EPO (Linked open EP data)."
- Changes indicated: rows restricted to the slice's CPC symbols; title and
  dot depth kept verbatim; version column added (`data/filter_cpc_titles.py`).

## Ontology

The merged ontology `endpoints/uspto/uspto_all.ttl` combines the following parts:

- `w3c-org.ttl` — W3C Organization Ontology (`http://www.w3.org/ns/org#`),
  W3C Recommendation, published under the **W3C Software and Document Notice
  and License**. Byte-identical to the copy used in `../uk_charity` and
  `../irs990`, so the organisation terms really are the same terms.
- `uspto.ttl` — own TBox, 30 terms used in the mapping
  (`uspto_citation.ttl`: 10 further citation terms). There is
  no established, clearly licensed patent OWL ontology to adopt:
  * The EPO linked-data vocabulary (`data.epo.org`, described in
    "European Patent Information and the CPC Taxonomy as Linked Open Data",
    CEUR-WS Vol. 2198) is the closest prior art and is cited as such via
    `rdfs:seeAlso`. The EPO publishes it, including the CPC scheme, as Linked
    open EP data under CC BY 4.0 (see "CPC titles" above; CPC dump
    <https://data.epo.org/linked-data/download/cpc/cpc.nt.gz>). It is **not
    imported** and not linked: the benchmark keeps its own thin TBox and
    code-based CPC IRIs in its own namespace (no `skos:exactMatch` to the EPO
    CPC IRIs).
  * PatentsView publishes a relational data dictionary, not an ontology.
  Every own class is anchored to a standard term via `rdfs:subClassOf` /
  `rdfs:subPropertyOf` (`dct:BibliographicResource`, `org:Organization`,
  `foaf:Person`, `skos:Concept`, `dct:subject`, `dct:issued`,
  `dct:references`, `dct:Location`).
- `uspto_all.ttl` — merge of these parts for the Ontop endpoint, produced by
  `../_shared/merge_ontology.py` (strips `owl:imports`, which Ontop cannot
  dereference at startup). Generated artefact, not a source.

## Reused external identifier spaces

| Space | IRI pattern | Note |
|---|---|---|
| W3C org | `http://www.w3.org/ns/org#…` | identical terms to `../uk_charity`, `../irs990` |
| Dublin Core | `http://purl.org/dc/terms/…` | title, issued, identifier, subject, references, Location |
| W3C WGS84 | `http://www.w3.org/2003/01/geo/wgs84_pos#…` | `lat`, `long` of assignee locations |
| SKOS | `http://www.w3.org/2004/02/skos/core#…` | CPC scheme, same shape as CPV in `../eu_vocabularies` |

No external IRIs are minted or guessed. The EPO publishes the CPC scheme as
RDF (Linked open EP data, CC BY 4.0, IRIs under `data.epo.org`); the benchmark does
not use those IRIs: CPC concepts carry code-based IRIs in our own namespace
(scheme `pv:CPCScheme`) and their official notation as `skos:notation`, with no
`skos:exactMatch` to the EPO CPC IRIs.
The assignee data contains no LEI, so **no `owl:sameAs` towards
`../gleif_l1` is asserted** — the bridge stays a measured name overlap, see
README.

## Rebuild from the original source

```bash
# 1. fetch the ZIPs manually (see data/DOWNLOAD.md)
python data/filter_cpc_slice.py    # -> data/*.csv.gz (+ SHA-256 snapshot_info.txt)
python -I data/filter_cpc_titles.py <dir>/CPCTitleList202608.zip  # -> data/cpc_title.csv.gz
python -I data/filter_locations.py <dir>/g_location_disambiguated.tsv.zip
python -I data/filter_citations.py <dir>/g_us_patent_citation.tsv.zip   # optional
python mapping/load_uspto.py       # -> PostgreSQL 'uspto' (2,174,997 rows; +1,761,188 citations)
python mapping/verify_sparql.py    # 47 checks (56 with USPTO_CITATIONS=1)
```
