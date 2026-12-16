# BSEE — US Outer Continental Shelf

US offshore domain data: leases, wells (API numbers), well completions, drilling permits,
production at lease and platform level, platforms, pipelines, decommissioning costs, safety
incidents and incidents of non-compliance: 3,041,998 rows in 21 tables, after `mastr` the
second-largest dataset in the benchmark.

The domain is the same as in [`npd`](../npd/) and [`nsta`](../nsta/), but the legal model is
different and there is no identifier join. The datasets can be reconciled only over
corporate brands (12 % against `npd`, 32 % against `nsta`).

## Artefacts

| Artefact | Content |
|---|---|
| `data/` | `fetch_bsee.py` downloads the 15 ZIPs (URLs extracted from `RawData.aspx`, ZIP magic checked) |
| `endpoints/bsee/` | `bsee_all.ttl` (npd-v2 terms only where the terms coincide; `Lease` is an own class); `bsee.r2rml.ttl` (39 TriplesMaps) |
| `mapping/` | `schema.sql` (21 tables), `load_bsee.py`, `verify_sparql.py` |

Modelling decisions and verification are described in [MODELING.md](MODELING.md);
`verify_sparql.py` runs 99 SPARQL checks against SQL.

## Scope of the source

The BSEE Data Center offers 47 raw-data files (publisher page as of 2026-11-04; no record
counts are published). 15 are fetched (`data/fetch_bsee.py`): the files that mirror the
entity spectrum of `npd`/`nsta` (wells, production, leases, operators, platforms,
pipelines) plus decommissioning costs and incidents. The other 32 (e.g. eWell APM/EOR files,
meters, royalty relief, scanned documents, plans, the separate INC file) are not fetched.

Of the 15 fetched ZIPs, 13 are loaded. Not loaded:

- `pipeline_loc.zip` (1,957,795 rows): pipeline geometry vertices, coordinates only, no
  attribute beyond the segment number.
- `ocs_production.zip` (4 files, 44 rows): monthly/annual OCS-wide oil and gas totals per
  region, aggregates of the loaded lease production.

Members of loaded ZIPs that are not loaded, with the reason (details in
[MODELING.md](MODELING.md#scope-of-the-load)):

| ZIP / member | Rows | Reason |
|---|---:|---|
| `platform` `mv_platstruc_authorityhist` | 7,127 | authorization history of structures; the authorization is already on the cost records |
| `platform` `mv_platstruc_rightofways` | 5,227 | right-of-way register (number, status, holder name); pipelines carry their right-of-way number and status |
| `platform` `mv_platstruc_ruers` | 752 | right-of-use and easement register (number, status, holder name) |
| `platform` `mv_platstruc_leases` | 31,666 | list of lease numbers with status, copy of the lease block register |
| `platform` `mv_platstruc_inccount` | 5,487 | INC count per platform, aggregate of the loaded INCs |
| `platform` `mv_platstruc_cgrefcodes` | 6 | code list without a column it decodes in the loaded members |
| `pipeline_permit` `mv_pipeperm_applications` | 84,409 | permit application workflow per segment (type, dates, coordinator, free text); process data, not the pipeline |
| `pipeline_permit` `mv_pipeperm_submittals` | 84,297 | submittal workflow per segment, same kind |
| `production` `mv_productionsum`, `mv_productionsumwd` | 39 + 39 | annual totals, aggregates of the loaded lease production |
| `production` `mv_production_waterdepth` | 31,662 | maximum water depth per lease, copy of the block water depth |

`mv_companies_active` (company ZIP) is read for the `bsee:isActive` flag only.

## Properties relevant for questions

- A third aggregation level of production. `npd`/`nsta` report at the field, `bsee` at the
  lease (monthly volume) and at the platform (rate per day). "How much did X produce?" has
  three reference levels and two kinds of quantity across the federation.
- A third modelling variant of participations: normalised with a percentage and a period,
  against `npd` (historicised) and `nsta` (wide).
- Meaningful key: `API_WELL_NUMBER` encodes region and area; `npd`/`nsta` use opaque IDs.
- Decommissioning costs as P50/P70/P90: a question about "the costs" is underspecified
  without a percentile. Platforms split further into removal and site clearance, and some
  items carry a deterministic estimate in addition to or instead of the percentiles.
- Safety incidents (2,012), without a counterpart in `npd`/`nsta`.
- Two senses of "incident": BSEE uses the word for accident investigations
  (`bsee:Incident`, 2,012) and for incidents of non-compliance issued at inspections
  (`bsee:IncidentOfNonCompliance`, 108,179 INCs).
- Wells at three levels: borehole register (current status), completions per producing
  interval (72,823, own status codes) and drilling permits (14,494 applications, 19,992
  electronic submissions).

## Notes

- Wrong URLs return HTTP 200 with HTML, not a 404. The fetcher checks the ZIP magic. See
  `ATTRIBUTION.md`.
- `DUNS_NUMBER` is empty in every row, so it cannot serve as a register bridge; `bsee` has no
  national register number.
- `?d a bsee:DecommissioningCostEstimate` returns 49,362 instead of the 12,871 item
  estimates (OWL inheritance over four subclasses, including the per-authorization
  `bsee:DecommissioningSummary` for leases, rights-of-way and rights-of-use). The published
  cost totals (`bsee:DecommissioningCostTotal`) are not a subclass.
- 19 installed platforms have two platform cost records (one per authorization, e.g. lease
  and right-of-use and easement) with identical values. Sums per platform must group by
  `bsee:decommissioningCostOf`.
- Licence: public domain (US federal agency), no conditions.
