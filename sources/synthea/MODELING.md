# synthea — Modelling notes

## Source

Synthea sample data (`synthea_sample_data_csv_latest.zip`, files dated
2026-07-22), 18 CSVs, 108 synthetic patients with complete longitudinal records.
The ZIP is byte-identical (git blob `9d6dfc76…`) to the file published in
`synthetichealth/synthea-sample-data` commit `6be1d129` (2026-07-22), whose
message names the generator: Synthea `master` at commit `7e08387c` (2026-07-22),
a development build after release v4.0.0 (2026-03-05), not a tagged release.
The generator does not fix a population size; the benchmark uses the published sample. Licence Apache 2.0.
The data are fully synthetic, without patient consent or de-identification concerns, so they
can be redistributed in a published benchmark, unlike clinical databases with
access restrictions.

Loaded into PostgreSQL database `synthea`, 216,926 rows across 18 tables.

## Billing side

It is the only healthcare source in the benchmark with an enterprise
side. `claims` and `claims_transactions` (9,995 and 91,071 rows) model billing:
charges, payments, adjustments, transfers, outstanding balances per insurance
line. Clinical facts and money are linked through the same encounter, so queries
like "which diagnoses generate the most unpaid claims" are answerable in one
graph.

## Ontology: own vocabulary, aligned to FHIR

FHIR-RDF exists and is downloadable (`hl7.org/fhir/R4/fhir.ttl`, 4.7 MB), and Synthea
generates FHIR natively, but FHIR-RDF is not used. It is reified, so every value becomes its
own node:

```turtle
fhir:Patient.birthDate [ fhir:value "1974-12-25"^^xsd:date ; fhir:index 0 ]
```

Mapping a flat CSV column onto that shape requires an artificial intermediate
resource per column. Three triples plus a blank node replace one triple, the
mapping roughly triples in size, and every SPARQL query has to traverse a blank
node to reach a literal. For a VKG over flat tables this adds cost without
information, and it would make the SPARQL queries unnatural.

The vocabulary used instead is a lean own vocabulary
(`https://synthetichealth.github.io/synthea/ontology#`) whose classes carry
`rdfs:seeAlso` to the corresponding FHIR resource type. The link to the standard
stays documented and machine-readable without adopting its serialisation, following the
same pattern as the OEO alignment in `mastr`.

21 classes, 117 properties (11 object, 106 datatype; 20 classes are mapped). `syn:ClinicalEvent` is a pure inference class:
it has no mapping of its own, and all 105,907 instances come from `rdfs:subClassOf`
reasoning over the ten event classes. Queries over it therefore require reasoning.

## Terminology codes: kept as literals

The data carries real terminology codes — SNOMED CT (conditions, procedures),
LOINC (observations), RxNorm (medications), CVX (immunizations), DICOM (imaging).
They are not resolved into class hierarchies:

| System | Licence situation |
|---|---|
| SNOMED CT | Affiliate licence required (IHTSDO) |
| LOINC | free with registration, redistribution restricted |
| RxNorm | free under UMLS terms |
| CVX | public domain (CDC) |
| DICOM | free |

Importing SNOMED CT or LOINC would break the benchmark's licence profile. The
code stays a literal on `syn:hasCode` and the issuing system goes on
`syn:hasCodeSystem`, so anyone who does hold a licence can resolve it. Where the
source carries a `SYSTEM` column it is used verbatim; where it does not
(medications = RxNorm, observations = LOINC, immunizations = CVX) the mapping
supplies the constant, because Synthea documents the system per file.

`syn:hasDescription` carries the human-readable term, so questions can be phrased over
"Hypertension" without any licensed terminology being redistributed.

## Modelling details

1. `imaging_studies.Id` is not a primary key. One imaging study spans several
DICOM series and instances, each on its own row, so `id` alone is not unique. The
key is `(id, series_uid, instance_uid)`, and the subject IRI template uses all
three parts. The column is named `Id`, so an automatically bootstrapped mapping
would key on it and merge rows.

2. `hasStart`/`hasStop`/`hasDate` span two datatypes. Conditions, allergies,
care plans and supplies carry a plain `DATE`, while encounters, procedures,
medications and devices carry a full timestamp. An `rdfs:range xsd:dateTime`
makes Ontop reject the mapping (`MappingOntologyMismatchException`). The schema
mirrors the source, so the properties have no range declaration rather than
coerced data. The property means "some point in time"; precision is whatever the
source recorded.

3. Events without an ID. Conditions, procedures, observations, medications,
allergies, devices, supplies and payer transitions have no identifier column. The
subject IRI is composed of `patient + code + date` (`start` for medications), which
is stable across reloads. The key is not unique in every file: the sample
repeats it in three tables (330 observation rows, 9 medication rows and 17
supply rows share their key with an earlier row (observations: the same LOINC
code recorded several times at the same timestamp, 316 of the 330 repeats with a
different value; supplies: 16 of 17 repeats identical to the first line)). With a plain template these rows would collapse onto one
IRI, and their values would merge on one subject.

The three tables therefore carry a column `row_seq`, set after the load
(`schema.sql`, end of file) to the position of the row among the rows with the
same key: 1 for every unique key and for the first row of a repeated key,
2, 3, … for the further rows (deterministic order: observations by `value, encounter`;
medications by `stop, dispenses, totalcost`; supplies by `quantity, encounter`).
The main maps (`Observation`, `Medication`, `Supply`) select
`row_seq = 1` and use the plain IRI; three extra maps
`ObservationRepeated`, `MedicationRepeated` and `SupplyRepeated` select
`row_seq > 1` and append `/{row_seq}` to the IRI
(`…/observation/{patient}/{code}/{date}/{row_seq}`). Every source row has its
own subject: `syn:Observation` 75,343, `syn:MedicationRequest` 4,522,
`syn:Supply` 2,754, equal to the row counts. Verification counts
`SELECT DISTINCT` on the key including `row_seq`. The other five event tables
have no repeated key.

3a. Identity numbers are not mapped. `syn_patients.ssn`,
`drivers` and `passport` are loaded but not mapped. They are synthetic, but they
look like social security, driving licence and passport numbers, and the benchmark
does not ask about personal identity documents. No benchmark question uses them.

4. No `rdfs:domain` on `syn:hasPatient`. Fourteen tables carry a
patient reference. Multiple `rdfs:domain` axioms are read conjunctively in OWL,
so declaring them would type every subject as the intersection of all
fourteen classes. `oriont:hasLocation` and `agriext:hasLciName` follow the same
rule elsewhere in the benchmark.

## Verification

`mapping/verify_sparql.py`, endpoint `http://127.0.0.1:18166/sparql`.
All 53 checks pass: every class instance count, the inferred
`ClinicalEvent` count, object and datatype property triple counts, a grouped
aggregate over billed amounts per encounter class, and a cross-table join.

```
Patient 108 · Encounter 5,473 · Observation 75,343 · ClaimTransaction 91,071
ClinicalEvent (inferred) 105,907
total_claim_cost[ambulatory] 9,636,393 == SQL
patients with condition + open claim: 7 == SQL
```

## Reproduction

`mapping/load_synthea.py` rebuilds the database from the ZIP in `data/`: it runs
`schema.sql`, COPYs each of the 18 CSVs (CSV with header; the column order of
every file equals that of its table) and then applies the `row_seq` step from the
end of `schema.sql`. The target database must be empty.

```sh
# PostgreSQL on 127.0.0.1:55432 (defaults of the script)
python mapping/load_synthea.py --dbname synthea --create
#   per-table counts, then: rows with row_seq > 1: observations 330,
#   medications 9, supplies 17; total rows: 216,926
```

Equivalent in `psql`: `\i mapping/schema.sql`, then per table
`\copy syn_<file> FROM '<file>.csv' CSV HEADER` (the `syn_` table name is the
file name without `.csv`; for observations, medications and supplies list the CSV
columns, e.g. `\copy syn_supplies (date, patient, encounter, code, description,
quantity) FROM 'supplies.csv' CSV HEADER`, because `row_seq` is not in the file),
then the three `UPDATE … row_seq` statements at the
end of `schema.sql`.

A database rebuilt with the script is equal to the database behind the endpoint:
all 18 tables have the same row count, the same md5 of their rows sorted as text
(including `row_seq`) and identical column definitions.

## Known limitations

- Payer as a separate class. FHIR models an insurer as an `Organization`
  with a payer role. `syn:Payer` is a separate class because the source carries
  payer-specific aggregate columns (covered/uncovered encounters, member months,
  QOLS average) that would sit oddly on a generic Organization.
- `syn:hasValue` is `xsd:string`. Observations mix numeric results
  (`"120"`) with textual ones (`"Never smoker"`) in the same column, so a numeric
  range is impossible without splitting the property. Splitting would mean a
  mapping-level `CASE`, which interprets the schema beyond the source. Numeric comparison
  in queries therefore needs an explicit cast.
- Claims carry up to 8 diagnoses (`diagnosis1..8`) and three parallel
  insurance status lines (`status1/2/p`, `outstanding1/2/p`). Only
  `outstanding1` is mapped. Fully modelling the repeating groups would need
  either eight predicates or a `rr:sqlQuery` UNION that unpivots them; secondary
  insurance is not modelled.


## Modelling notes on ontology terms

The ontology carries neutral definitions only; modelling rationale and data-quality caveats are kept here so that they are not visible to a system under evaluation. Subject IRIs are given in full.

- `https://synthetichealth.github.io/synthea/ontology#hasPatient` (`synthea.ttl`): Without rdfs:domain, because many classes carry a patient.
