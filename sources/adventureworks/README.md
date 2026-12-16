# AdventureWorks OLTP (Postgres port)

A fictitious bicycle manufacturer (ERP) in 5 domain schemas (Person,
HumanResources, Production, Purchasing, Sales) with 90 foreign keys. The
dataset can be split by domain into separate federation parties.

## Source and release

Microsoft AdventureWorks OLTP install script, 2025 release (build
17.0.1000.3, 2025-10-06; the zip linked in `data/DOWNLOAD.md`), loaded with the
Postgres port lorint/AdventureWorks-for-Postgres. The port's header says
"2014 OLTP"; the loaded data are the 2025 release: sales orders dated
2022-05-30 … 2025-06-29, product reviews 2024-09-17 … 2024-11-14.

## Loaded scope

| | Original | Loaded |
|---|---|---|
| Domain tables | 68 | 68 |
| Rows | 759,239 | 759,239 (100 %) |
| Columns | 465 | 456 + 2 re-computed in the mapping (see below) |

- Not loaded: the 3 technical `dbo` tables (`AWBuildVersion`, `DatabaseLog`,
  `ErrorLog`) — build and error logs, no domain content.
- Computed columns: the port drops the 9 computed columns of the SQL Server
  schema. 7 are re-computed in the R2RML mapping from the formulas of the
  install script (line totals, stocked quantities, total due, customer account
  number, sales order number); the hierarchy levels
  `Employee.OrganizationLevel` and `Document.DocumentLevel` are not exposed
  (derivable from the hierarchy path).
- Product reviews: the port hard-codes the 4 reviews with 2013 dates
  because the release file has line breaks inside the review texts.
  `mapping/prepare_csvs.py` parses that file instead, so the 4 reviews carry
  the release's own 2024 dates.
- `hierarchyid` columns are stored as text paths (`/1/1/2/`), lossless.
- In addition to the 68 tables the port creates 2 materialized views
  (1,764 + 181 rows), which the mapping does not use.

What the mapping exposes and what it leaves out is described in
[MODELING.md](MODELING.md#mapping-scope).

## Note
The AdventureWorks schema is widely published, so language models may know it;
answers must be checked against the data rather than against model memory.
