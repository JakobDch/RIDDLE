# Download

## USLCI release (loaded)

`uslci_jsonld.zip` — USLCI v1.2026-06.0, openLCA JSON-LD export of the repository
`National_Renewable_Energy_Laboratory/USLCI_Database_Public` (30,584,998 bytes, entries dated
2026-06-30). Release links per quarterly release (JSON-LD, ILCD, `.zolca`):
https://github.com/uslci-admin/uslci-content (`docs/release_info/release-downloads.md`).
v1.2026-09.0 (without the library) is not used.

## eLCI library (loaded in part)

The release depends on the openLCA library named in `openlca.json` of the export:

- id `U.S._electricity_baseline_v1.2026-06.0`
- URL https://www.lcacommons.gov/lca-collaboration/ws/public/libraries/U.S._electricity_baseline_v1.2026-06.0
  (no key needed)
- retrieved 2026-11-04, 166,928,772 bytes,
  SHA-256 `fb545416220e6b3739496661f623081f6fd96de4b1c6508dd6353d88c2b33143`;
  inner `meta.zip` SHA-256 `4e50ba5e8c929cf71a254934d7f47c6615a1bf6002f0749daae5c205aadee498`
  (openLCA schema version 5)
- licence CC0 1.0 (Federal LCA Commons)

The library file is not part of the repository. `../mapping/extract_library_objects.py` copies the
objects the export references (1,245 flows, 17 processes, 18 locations, 2 actors, 2 sources,
2 flow properties, 4 unit groups) verbatim into `elci_library_objects.json`, with the
provenance above:

```bash
curl -o <download dir>/U.S._electricity_baseline_v1.2026-06.0.zip \
  https://www.lcacommons.gov/lca-collaboration/ws/public/libraries/U.S._electricity_baseline_v1.2026-06.0
python -I ../mapping/extract_library_objects.py <download dir>/U.S._electricity_baseline_v1.2026-06.0.zip 2026-11-04
```

## Further FLCAC repositories (all CC0, not loaded)

Overview of all 27 repositories: `flcac_repos.json` (API, 2026-07-27).

- Web: https://www.lcacommons.gov/
- API: https://api.nal.usda.gov/FederalLCACommonsapi/ (api.data.gov key, DEMO_KEY for tests)
- Candidates for the federation: `Federal_LCA_Commons/US_electricity_baseline` (electricity
  mix, ElectricityLCI 3.0.0, reference year 2023), `Federal_LCA_Commons/elementary_flow_list`
  (FEDEFL, flow nomenclature), USEEIO (input-output models).
