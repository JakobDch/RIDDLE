# cwd (ACME Insurance) — Insurance data, synthetic

A small synthetic property-insurance portfolio: policies, claims,
policyholders, agents and underwriters of a fictional insurer ("ACME"). From
data.world's *Chat With Your Data* benchmark: 977 rows across 29 tables, the
smallest dataset in the data space. It covers the insurance domain and is small
enough that complete result sets can be checked by hand.

## Contents

| Class | Meaning |
|---|---|
| `Policy`, `PolicyAmount`, `PolicyCoverageDetail` | insurance contracts, sums insured, coverage details |
| `Claim` | 2 claims, linked to policies |
| `FireClaimRecord` (`cwdx:`) | 820 rows of table `fireclaim`: unlinked risk records (loss ratio, distance to fire station, firefighters, fireplace, year built) — no policy, claim or location reference; not claims in the sense of `Claim` |
| `PolicyHolder`, `Agent`, `Underwriter` | the people and roles involved |
| `InsurableObject`, `Location` | insured objects and their locations |
| `Premium` | premiums |
| `Catastrophe` | catastrophe events as a cause of loss |
| `UnderwritingAssessment` | risk assessment |
| `Organization`, `Occurrence` (`cwdx:`) | the insurer's name (1 row), loss events (2) |

The mapping (`endpoints/cwd/cwd.r2rml.ttl`) types dates and amounts, joins policyholder and
underwriting assessment to their policy, and maps `fireclaim`, `organization`, `occurrence`
and the names of agent, policyholder and underwriter. Not mapped: `agreement` (duplicates
`policy`), `party` (30 ids, all other columns empty) and `party_role` (3 code labels).

Largest tables: `fireclaim` (820), `party` (30), `person` (29),
`policy_amount` (12), `physical_location` (8), `location_address` (8).

The data is synthetic, not real. Person names and addresses are invented —
relevant when questions ask about specific people.

## Basis of this description

1. [`ATTRIBUTION.md`](./ATTRIBUTION.md) names the source
   ([datadotworld/cwd-benchmark-data](https://github.com/datadotworld/cwd-benchmark-data),
   folder `ACME_Insurance/`), the licence (Apache 2.0) and the loading path into
   PostgreSQL.
2. The class names above are those of the ontology and mapping.
3. Every row count is measured with `SELECT count(*)` against the loaded database.
4. The data.world source repository contains for `ACME_Insurance/` an insurance ontology
   (`ontology/insurance.ttl`), a DDL (`DDL/ACME_small.ddl`), CSV data and an R2RML mapping,
   as data for the *Chat With Your Data* benchmark.

The characterisation as "synthetic" rests on this being a named benchmark
dataset for a fictional company; the sources contain no evidence of real
insurance data.

## Licence

See [`ATTRIBUTION.md`](./ATTRIBUTION.md): Apache License 2.0, redistribution
with attribution and NOTICE.
