# Attribution

- Source: Synthea (MITRE), synthetic patient generator; sample data `synthea_sample_data_csv_latest.zip` from https://synthetichealth.github.io/synthea-sample-data/ (files dated 2026-07-22)
- Licence: Apache License 2.0
- Evidence: https://raw.githubusercontent.com/synthetichealth/synthea/master/LICENSE (checked 2026-07-27)
- Condition: retain the licence notice; citation requested: Walonoski J. et al., "Synthea: An approach, method, and software mechanism for generating synthetic patients and the synthetic electronic health care record", JAMIA 25(3), 2018.
- All patients are synthetic; there are no real persons in the data.

## Clinical terminology

The `DESCRIPTION` and `REASONDESCRIPTION` columns contain SNOMED CT and LOINC display texts,
exactly as Synthea writes them into its openly published sample data. They are kept
unchanged. SNOMED CT and LOINC are licensed by their owners (SNOMED International,
Regenstrief Institute). Anyone who uses these texts beyond this benchmark is responsible
for the terminology licences that apply to them.
