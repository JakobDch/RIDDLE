# Attribution

## Data

- Source: Eclipse Tractus-X Item Relationship Service (IRS),
  https://github.com/eclipse-tractusx/item-relationship-service,
  folder `local/testing/testdata/`
- Files: `CX_Testdata_v1.7.0_PartInstance-reduced.json` (6,064,253 bytes) and
  `CX_Testdata_v.1.7.0_PartType.json` (488,982 bytes); byte-identical to the
  repository files (checked 2026-11-04)
- Release: IRS test data v1.7.0, reduced set as published in the IRS
  repository; share of the full Catena-X Test Data Generator package unknown
  (that package is not retrievable)
- Licence: Apache License 2.0 — the repository's `LICENSE` file (checked
  2026-11-04 via the GitHub licence API: `apache-2.0`). The repository's
  `NOTICE.md` declares Apache-2.0 for code and CC BY 4.0 for non-code; the JSON
  files carry no file-level licence header. Both licences allow redistribution
  and derived works with attribution, which is given here.
- Attribution: "Eclipse Tractus-X Item Relationship Service, test data v1.7.0"
  (authorship per the repository's NOTICE.md: the respective authors or their
  employers, see the repository logs)

## Schema

- Source: Eclipse Tractus-X sldt-semantic-models,
  https://github.com/eclipse-tractusx/sldt-semantic-models
- Licence: CC BY 4.0 (models; SPDX header in every TTL), tools Apache 2.0
- Evidence: LICENSE in the repository (checked 2026-07-27); SPDX headers of the
  model files
- Condition: attribution (copyright among others BMW, Bosch, SAP, Siemens, ZF;
  the copyright lines of each model are in its file header)
- Model versions taken from the repository history where the release used by
  the test data is not in the main branch: DigitalProductPassport 1.0.0
  (commit e61e212), MaterialForRecycling 1.1.0 (commit 3d304ac). Nearest
  available version used where the test data's version was never published in
  the repository: PhysicalDimension 1.0.0 → `io.catenax.shared.physical_dimension`
  1.0.0, ReturnRequest 1.0.1 → 1.1.1, TransmissionPass 1.0.0 →
  `io.catenax.transmission.transmission_pass` 1.0.0.

## Tools

- Eclipse ESMF SDK (samm-cli), Apache 2.0 — consulted, not redistributed
