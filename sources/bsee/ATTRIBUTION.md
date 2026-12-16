# BSEE — attribution & license

- Source: Bureau of Safety and Environmental Enforcement (BSEE), US
  Department of the Interior — *BSEE Data Center, Raw Data*.
  https://www.data.bsee.gov/Main/RawData.aspx
- License: Work of the US federal government → public domain (17 U.S.C.
  §105). No registration, no API key, no attribution requirement.
- Attribution (courtesy, not required): "Contains data from the US Bureau
  of Safety and Environmental Enforcement (BSEE)."
- Redistributable on Zenodo without restriction.
- Disclaimer of the publisher: BSEE does not support the downloadable raw
  data and does not warrant completeness or accuracy.

## Access note (observed at retrieval, 2026-07-28)

Guessed file names do not 404. `https://www.data.bsee.gov/<wrong>.zip`
answers HTTP 200 with an HTML error page. A downloader that only checks the
status code will silently write HTML into `.zip` files. `data/fetch_bsee.py`
therefore validates the **ZIP magic bytes (`PK`)**, not the status code, and
the URL list was extracted from `RawData.aspx` rather than guessed.

Two names that looked plausible but are wrong:
`LeaseAreaBlockRawData.zip` (correct: `LABRawData.zip`) and
`PlatformStrucRawData.zip` (correct: `PlatStrucRawData.zip`).

## Rebuild from the original source

```bash
python data/fetch_bsee.py        # -> data/*.zip    (15 of the 47 published files, 5,374,561 rows)
python mapping/load_bsee.py      # -> PostgreSQL 'bsee'  (3,041,998 rows in 21 tables)
```

Fetched 2026-07-28. 13 of the 15 ZIPs are loaded; the delta between fetched and
loaded rows is mainly `pipeline_loc.zip` (1.96 M pipeline geometry vertices,
coordinates only) and members of loaded ZIPs that are aggregates, copies or
permit workflow records. Every unloaded ZIP and member is listed with its
reason in `README.md` ("Scope of the source") and `MODELING.md` ("Scope of the
load").

## Ontology dependency

The ontology (`endpoints/bsee/bsee_all.ttl`) reuses npd-v2 only where the
concepts are equivalent (`Wellbore`, `Facility`, `Pipeline`, `Company`). `Lease`
is not mapped to `npdv:ProductionLicence` — see `MODELING.md`. Same npd-v2 licence caveat as noted in `../nsta/ATTRIBUTION.md`.
