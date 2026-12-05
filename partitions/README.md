# partitions/ — horizontal partitions along real organisational boundaries

Real data spaces have many participants with the same schema and different
data. The partitions give the RIDDLE federation this property: without them,
endpoint selection would be solvable from the vocabulary alone.

## What a partition is

A PostgreSQL schema `p_<family>_<id>` in the dataset's database, holding one
view per base table: filtered where the table can be tied to the partition
key, a pass-through otherwise. The dataset's ontology and R2RML are reused
unchanged; the endpoint selects its schema through `currentSchema=` in the
JDBC URL. IRIs are therefore identical across the partitions of a family, as
across the four Catena-X role endpoints.

| Family | Reporting organisation = partition | Partitions | Remainder published as |
|---|---|---|---|
| `eea_industrial` | national PRTR authority (country) | 10 | EEA |
| `epa_aqs` | state air monitoring agency (state) | 10 | EPA AQS |
| `eia860` | utility filing Form EIA-860 (utility) | 10 | EIA |
| `ted` | national procurement portal (buyer country = ORG-0001) | 10 | TED |

Definitions, keys and the real-world basis of each family: `partitions.yaml`.

## Only partitions, no aggregates

A partitioned dataset is offered only through its partitions; the
whole-dataset endpoints `eea_industrial`, `epa_aqs`, `eia860` and `ted` are not
in the catalogue or the federation. Otherwise the data space would show the
whole dataset next to its parts, while endpoints with the same schema are meant
to be told apart only by their metadata. A question that spans partitions goes
to the federation.

Every family has an eleventh endpoint, the remainder (`<family>__other`,
`remainder` in `partitions.yaml`): everything that is not in one of the ten
partitions, NULL keys and rows whose parent is missing included (EEA: inspections,
ETS/ESPIRS identifiers and release-method rows that point to no facility; built
as the complement of the ten with `NOT EXISTS`). It is published as the agency
that collects the reports (EEA, EPA, EIA, TED) for the reporters without a portal
of their own. The eleven partitions of a family together hold every row of the
base tables exactly once.

- Pass-through tables that are only joined inside other triples maps
  (`eia860_energy_source`, `ted_legal_basis_celex`) are in every partition and
  produce no triples of their own.
- Reference tables are only in the remainder. Code lists that have triples maps of
  their own (`eea_pollutant_cas`; `aqs_parameter`, `aqs_param_eionet`) are served
  by the remainder endpoint only; in the ten partitions their views are empty
  (`REFERENCE_TABLES` in `build_partitions.py`). Otherwise the federation would
  return each of their rows eleven times, and a federated sum over a join with
  them would be multiplied by eleven.

`gleif_l1` has a partition definition by LEI issuer (LOU) in
`partitions.yaml`, but it is not deployed: `gleif_l1` is offered as one endpoint.
Every realistic GLEIF question (by country, category, status) spans the LEI
issuers, because many issuers serve entities of every country, and FedX over the
eleven same-schema partitions exceeds the time limit of 120 s where the whole
endpoint answers in about 2 s.

## Building and serving

```bash
python build_partitions.py [family ...]   # creates the views (idempotent; rerun after
                                          # every reload of a family's tables)
python build_partitions.py --only other   # rebuild only the given partition ids
python build_partitions.py --drop         # remove all partition schemas
```

Each partition is an Ontop 5.4.0 endpoint that serves the ontology and mapping of
its parent endpoint (`../endpoints/<family>/`) with its own properties file in
`generated/` (`currentSchema=p_<family>_<id>`, connection pool capped at 2).

Ports: 19001–19040 for the ten partitions of each family in the order of
`partitions.yaml`, 19051–19054 for the remainders. All partitions and remainders
are members of the federation endpoint (`../federation/README.md`).

## Notes

- Views are used instead of `rr:sqlQuery`: Ontop reads column types from the
  database metadata, which also avoids the ASK failure described in
  `../sources/batterypass12k/MODELING.md`.
- TED carries no `buyer_org_id` in the source; the buyer is taken as the
  organisation `ORG-0001` of the notice.
