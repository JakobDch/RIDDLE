# Attribution

Source ADEME, données AGRIBALYSE v3.2 (Core variant prepared by GreenDelta, openLCA Nexus) – 23 June 2026

- Producer of the data: ADEME (Agence de la transition écologique), AGRIBALYSE® programme.
- Core variant: prepared by GreenDelta and published on openLCA Nexus
  (https://nexus.openlca.org/database/Agribalyse) on 23 June 2026
  (https://www.openlca.org/agribalyse-3-2-core-is-now-available-for-free/). The newest
  modification timestamp inside the database is 2025-05-04.
- Licence: Licence Ouverte / Open Licence 2.0 (Etalab) —
  https://www.etalab.gouv.fr/licence-ouverte-open-licence. Reuse, adaptation,
  redistribution and commercial use are permitted subject to acknowledging the source and
  the date of the last update. Licence documents: `Licence_Ouverte_v2.0_Etalab.pdf` and the
  Nexus licence sheet `agribalyse_core_open_licence_2026.pdf` (see also
  [`../agribalyse/ATTRIBUTION.md`](../agribalyse/ATTRIBUTION.md)).

## Important notes

- Core is not the official AGRIBALYSE version. GreenDelta removed all ecoinvent
  background datasets so that the database can be used without an ecoinvent licence.
  ADEME advises against using Core, because about 200 ecoinvent datasets that ADEME had
  adjusted for AGRIBALYSE are missing. Supply chains are therefore not closed (inputs from
  the removed background are left unlinked), and the values are **not suitable for LCA
  claims** or for comparison with official AGRIBALYSE results.
- No endorsement. This reuse is not recognised, endorsed or reviewed by ADEME,
  GreenDelta or any other public body. The benchmark uses the data only as test content.
- The database contains datasets adapted from the World Food LCA Database (WFLDB, Quantis /
  Agroscope) and from ACYVIA; ADEME distributes them as part of AGRIBALYSE under the same
  licence.
- Restricted datasets removed. 142 processes carry the source note "Copyright protected
  data: 3=Restricted ACYVIA" in their description. `load_agribalyse_lci.py` deletes them
  together with their exchanges (4,370), allocation factors (16,076) and parameters (1,756).
  No other process references them (links run via flows), so the remaining supply chains are
  unchanged.
- Modifications made here: e-mail addresses and telephone numbers in free-text
  documentation fields were removed; the data were restructured into relational tables and
  mapped to RDF (see `MODELING.md`).
- Apache Derby (used only for extraction, not redistributed): Apache License 2.0.
