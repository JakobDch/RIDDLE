# NPD — attribution & license

- Source: Norwegian Offshore Directorate (Sodir/NPD) FactPages, via the
  [ontop/npd-benchmark](https://github.com/ontop/npd-benchmark) modelling.
- Data license: Norwegian Licence for Open Government Data (NLOD 2.0) — free to
  use/redistribute with attribution. https://data.norge.no/nlod/en/2.0
- Attribution: "Contains data from the Norwegian Offshore Directorate (Sodir)."
- Redistributable on Zenodo. Third-party rights may apply to some report/log content.

## Ontology and mapping

- Origin: the ontology `endpoints/npd/npd.owl` is the NPD ontology `ontology/npd-v2-ql.owl`
  of [ontop/npd-benchmark](https://github.com/ontop/npd-benchmark) (D. Lanti, M. Rezk, G. Xiao,
  D. Calvanese: The NPD Benchmark: Reality Check for OBDA Systems, EDBT 2015); the R2RML mapping `endpoints/npd/npd.r2rml.ttl` is based on the
  PostgreSQL mapping of the same repository.
- Licence: Apache License 2.0; the licence text is in
  `endpoints/npd/LICENSE-npd-benchmark.txt`.
- Changes: the ontology adds terms for source columns without an npd-v2 term and for the
  Norwegian-language task values; these additions are marked "Benchmark extension" in the file.

## Rebuild from the original source (optional)

The Zenodo dump is optional; the database can be rebuilt from the original data:
- Original data: NPD/Sodir FactPages CSV/dumps, as modelled by
  https://github.com/ontop/npd-benchmark (Apache 2.0).
- Processing: the NPD tables are loaded into PostgreSQL, producing the dump `npd.psql`
  (the form the R2RML mapping in `../../endpoints/npd/` expects).
- Convenience: the ready-to-load `npd_data.zip` on Zenodo is exactly this dump.
