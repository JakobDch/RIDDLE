# GLEIF LEI Level 2 (RR-CDF 2.1 + Reporting Exceptions)

Ownership graph ("who owns whom"), publish 2026-11-04 08:00 UTC (the same publish as the
gleif_l1 golden copy): 492,586 relationship records (54 columns; among others
IS_ULTIMATELY_CONSOLIDATED_BY, IS_DIRECTLY_CONSOLIDATED_BY, IS_FUND-MANAGED_BY) + 6,461,043
reporting exceptions (12 columns; reasons for missing parent reports: 3,234,164 for the direct,
3,226,879 for the ultimate accounting-consolidation parent, on 3,243,647 LEIs). Generates
recursive path structures (self-joins over LEI) — federated with gleif_l1.

## Contents

| Artefact | Content |
|---|---|
| source files | `20261104-0800-gleif-goldencopy-rr-golden-copy.csv.zip` (24,478,184 B, 492,586 records, sha256 `60414a947b7218dcc0e84a2430bd222b1b0455f33f80371ce3039966415903f9`) + `20261104-0800-gleif-goldencopy-repex-golden-copy.csv.zip` (62,613,306 B, 6,461,043 records, sha256 `397a9c02f17bf02f27e0636c7439149eb0e7792936785fbae8d4ce4e4d02a2e9`), record counts = GLEIF API `record_count` = data rows; URLs: `https://goldencopy.gleif.org/storage/golden-copy-files/2026/11/04/1296920/20261104-0800-gleif-goldencopy-rr-golden-copy.csv.zip` and `…/2026/11/04/1296962/20261104-0800-gleif-goldencopy-repex-golden-copy.csv.zip` (API `https://goldencopy.gleif.org/api/v2/golden-copies/publishes/rr/20261104-0800`). Not included in this repository. `load_gleif_l2.py` reads `data/rr-golden-copy.csv.zip` and `data/repex-golden-copy.csv.zip`, so the two files go under these names in a `data/` directory next to `mapping/` |
| loaded | RR: all 492,586 relationships (866,415 periods, 153,243 qualifiers, 52,967 quantifiers). RepEx: all 6,461,043 exceptions with 6,475,455 reasons |
| ontology | official GLEIF L2 ontology ("Who Owns Whom") + base + own `gleif-l2-ext.ttl` (reporting exceptions, which are not officially modelled); served merged as `endpoints/gleif_l2/gleif_l2_all.ttl` |
| `mapping/` | `schema.sql` (6 tables), `load_gleif_l2.py` (streams, COPY, all exceptions by default), `verify_sparql.py`; R2RML in `endpoints/gleif_l2/gleif_l2.r2rml.ttl` (19 TriplesMaps) |

Modelling decisions and verification are in [MODELING.md](MODELING.md).

L1 and L2 merge by IRI: the entity IRIs use exactly the same template
(`.../data/entity/{lei}`), so relationships draw the names directly from L1. With the full L1
golden copy and the full L2 files (both 2026-11-04): all 492,586 relationships have their child
in L1, 492,582 also their parent (the 4 others point to four parent LEIs that are not in the L1 file);
all 3,243,647 LEIs with a reporting exception are L1 records. Of the 3,484,093 L1 entities,
305,955 are the child of at least one relationship, 3,243,647 have an exception, 3,365,487 at
least one of both.

## Endpoint

The endpoint `gleif_l2` (:18161) serves all relationship records and all reporting
exceptions of the 2026-11-04 publish from the database `gleif`, which also holds the full L1
golden copy of the same publish (endpoint `gleif_l1`, :18160). The two endpoints are joined in
the federation on the entity IRI.

## Notes

- RR end nodes may point to lapsed/merged LEIs, so there is only a soft FK to Level 1.
- The L2 ontology references RR format 1.1, the data are 2.1; the core is congruent.
