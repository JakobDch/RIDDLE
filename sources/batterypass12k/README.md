# BatteryPass-12K — digital battery passports (GBA pilots, synthetic variations)

10,800 digital battery passports derived from the six Global Battery Alliance
MVP pilots of 2024: battery identification and technical data, traced raw
materials with supplier shares, ESG and traceability indicators, assurance
parties, and a conformance label: 182,755 rows in 10 tables. This is the complete
published release (training and validation splits); the 1,200-passport test split of the
12,000 generated passports is withheld by the authors to avoid leakage.

It is the only dataset with battery passport instances. [`catena_x`](../catena_x/)
carries the Catena-X BatteryPass aspect *model*, but no passports. The
batteries here are typed as `cx:SerialPart` / `cx:Batch`, the companies as
`org:Organization`, the countries point at the EU Vocabularies country
authority table served by [`eu_vocabularies`](../eu_vocabularies/).

## Artefacts

| Artefact | Content |
|---|---|
| `data/` | `fetch_batterypass12k.py` downloads `batterypass-12K.zip` (25 MB, not in the repository) from Hugging Face |
| `endpoints/batterypass12k/` | `batterypass12k_all.ttl` — the `gbp:` vocabulary (8 classes, 15 object / 67 datatype properties) merged with `catenax-ext` and W3C `org` for Ontop; `batterypass12k.r2rml.ttl` (15 TriplesMaps) |
| `mapping/` | `schema.sql` (10 tables), `load_batterypass12k.py`, `verify_sparql.py` |

Modelling decisions are described in [MODELING.md](MODELING.md). `verify_sparql.py` runs
33 SPARQL checks (Ontop 5.4.0) against SQL. The endpoint is a member
of the FedX federation.

## Properties relevant for questions

- Passport versus battery. The passport is a data product with a tracing
  period, indicators and a conformance label; the battery is the physical
  object with chemistry, mass and capacity. Both share the serial number.
  "How heavy is passport X?" attaches to the wrong resource.
- Three production countries per battery (cells, pack, vehicle) and an
  origin country per traced material and per supplier share. "Where does the
  battery come from?" has five candidate answers.
- Traced versus physical mass. In 2,112 material records the traced mass
  exceeds the physical mass; 3,610 physical amounts exceed the traced ones.
  "How much lithium is in battery X?" has two readings.
- Lifetime without a unit. 8,987 batteries state the expected lifetime as
  a bare number, 1,813 with the suffix "cycles"; 1,105 non-conformant
  passports state "10".
- Half the passports (5,400) are non-conformant by construction, with
  the injected inconsistency types as data: invalid chemistry codes (3,085),
  tracing periods that end before they start (3,185), non-positive masses
  (1,043). "How many LFP batteries did CATL produce?" silently includes or
  excludes them.
- Name variants of the same company in one dataset: `EVE` / `EVE Power`,
  `FinDreams` / `FinDreams Battery`, `Smart` / `Smart Automobile`,
  `Botree` / `Botree Recycling` (pilot partner list versus passport fields).
- Individual versus batch. Pilot 09 issues one passport per *batch of
  batteries* (1,813); all others per individual battery.

## Notes

- Licence CC BY 4.0, see `ATTRIBUTION.md`. The data are synthetic: six real
  pilot passports, varied 2,000 times each by an LLM, half of them deliberately
  corrupted. The same caveat applies as for `synthea`.
- The passports carry no register identifier for companies; none of the
  Chinese producers is present in `gleif_l1`, so there is no register edge.
  The federation edges are the EU country IRIs and the Catena-X part classes.
- Default ports of the scripts: PostgreSQL 55432, Ontop endpoint 18115.
