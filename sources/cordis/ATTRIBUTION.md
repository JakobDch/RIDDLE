# cordis — attribution & license

- Source: CORDIS — the Community Research and Development Information
  Service of the European Union, published by the **Publications Office of the
  European Union. Bulk CSV distribution of the Horizon Europe** framework
  programme (2021-2027), <https://cordis.europa.eu/data/>.
  Projects and publications: snapshot 2026-08-08; deliverables: fetched
  2026-11-04 (file date 2026-10-05), restricted to the projects of the
  2026-08-08 snapshot (`data/snapshot_info.txt`, with SHA-256 of all three ZIPs).
- Content: structured project, participation, classification,
  publication and deliverable metadata only — grant numbers, titles,
  acronyms, dates, amounts, organisation names/PIC/VAT/addresses/NUTS,
  euroSciVoc subjects, legal bases, topics, publication bibliography and DOIs,
  deliverable type and download URL.
  No beneficiary free text (see below).

## License — verified in the original (2026-08-08 and 2026-11-04)

CORDIS Legal Notice, <https://cordis.europa.eu/about/legal>, section
"Copyright notice", retrieved 2026-08-08; same wording on 2026-11-04.
Verbatim:

> © European Union, 1994-2026
>
> The Commission's reuse policy is implemented by Commission Decision
> 2011/833/EU of 12 December 2011 on the reuse of Commission documents.
>
> Unless otherwise noted (e.g. in individual copyright notices), the reuse of
> the editorial content on this website owned by the EU is authorized under the
> Creative Commons Attribution 4.0 International (CC BY 4.0) licence. This
> means that reuse is allowed, provided appropriate credit is given and any
> changes are indicated.

The `data.europa.eu` catalogue records the same regime for the Horizon Europe
dataset as license id `COM_REUSE` ("European Commission reuse notice",
<http://data.europa.eu/eli/dec/2011/833/oj>).

- Attribution: "Contains information from CORDIS, © European Union,
  1994-2026, published by the Publications Office of the European Union and
  reused under CC BY 4.0."
- Changes indicated (required by CC BY 4.0): the CSVs written by
  `data/fetch_cordis.py` are not byte-identical to the source. The fetch script
  normalises EU decimal commas to points, drops the `objective` column
  (projects) and the `description` column (deliverables), filters invalid DOIs,
  realigns column-shifted rows and derives the euroSciVoc hierarchy. Every
  change is documented in `data/fetch_cordis.py` and in the README.
- Redistributable in the benchmark with this attribution.

## The beneficiary exception — why there is NO free text

The same Legal Notice carves out material that the EU does not own:

> **Materials provided by beneficiaries receiving EU funding may only be used
> according to the terms and conditions applicable to the respective grant.**

> You may be required to clear additional rights if a specific content depicts
> identifiable private individuals or includes third-party works […]. To use or
> reproduce content that is not owned by the EU, you may need to seek
> permission directly from the respective rightholders.

The project abstract (`objective` in `project.csv`) is written and supplied
by the grant beneficiaries, not by the Commission — it falls under that
exception. It is therefore **dropped in `data/fetch_cordis.py` before anything
is written to disk**: it is not in the CSVs, not in the database and not in the
RDF graph. For this reason `project.csv.gz` is ~2.7 MB instead of the 54 MB the
source ships.

The same applies to the deliverable description (`description` in
`projectDeliverables.csv`): a short text in which the consortium describes
its own deliverable (e.g. "The CDE plan describes a detailed communication
dissemination and exploitation strategy …"). It is beneficiary material in the
sense of the clause quoted above and is **dropped in `data/fetch_cordis.py`**
in the same way. The deliverables file has no title column, so a deliverable
in the graph carries type, download URL, record number and project, but no
name.

Not ingested at all, for the same reason: `report summaries`, the deliverable
documents themselves (behind the download URLs) and the project
`objective`/`teaser` texts.

Kept, as short structured fields that are Commission-produced catalogue
metadata rather than authored works: project `title`, `acronym`, `keywords`,
publication `title`/`authors`/`journalTitle` (bibliographic facts, the same
class of data Crossref treats as unprotectable), organisation names and
addresses.

> Note: the official EURIO Knowledge Graph *does* publish `eurio:abstract` for
> projects. The benchmark omits it — the exception is in the licence text, and
> the benchmark does not need the free text.

## Ontology

- EURIO v2.4, the EUropean Research Information Ontology, retrieved
  2026-08-08 from `http://data.europa.eu/s66#` by content negotiation
  (`Accept: text/turtle`, served from CELLAR as `EURIO.ttl`).
  Published by the Publications Office; the file itself carries
  `dcterms:license "https://creativecommons.org/licenses/by/4.0/"` → CC BY 4.0.
  Used unmodified; it is merged with the extension into
  `endpoints/cordis/cordis_all.ttl`.
  Landing page: <https://op.europa.eu/en/web/eu-vocabularies/eurio>.
  EURIO is the model the Publications Office uses to publish CORDIS itself, so
  it is the native vocabulary for this dataset rather than a borrowed one.
- `cordis-ext` — own minimal extension, 9 terms
  (`cext:pic`, `cext:activityType`, `cext:endOfParticipation`,
  `cext:WebLink`, `cext:hasWebLink`, `cext:linkType`,
  `cext:uniqueProgrammePart`, `cext:netEcContribution`,
  `cext:participationTotalCost`), also part of `endpoints/cordis/cordis_all.ttl`.

## Reused external identifier spaces (no new IRIs minted)

| Space | IRI pattern | Provenance |
|---|---|---|
| euroSciVoc | `http://data.europa.eu/8mn/euroscivoc/<uuid>` | resolved via `skos:notation` against the official EURIO KG — all 1,013 concepts |
| NUTS | `http://data.europa.eu/nuts/code/{code}` | identical to `../eurostat`; concepts in `../eu_vocabularies` |
| DOI | `https://doi.org/{doi}` | publications + CORDIS grant DOIs |

## Rebuild from the original source

```bash
python data/fetch_cordis.py       # -> data/*.csv[.gz] (+ SHA-256 in snapshot_info.txt)
python mapping/load_cordis.py     # -> PostgreSQL 'cordis' (485,561 rows)
python mapping/verify_sparql.py   # -> 42 checks SPARQL vs SQL
```
