# eurostat — modelling notes

## Source, database and mapping

Source -> database. Every dimension, period, value and flag of the five
TSVs is loaded (long format). Not loaded (reported by the loader):
geo codes outside EU27/EFTA/candidate countries (licence) or outside the NUTS
code list (aggregates such as EU27_2020), and empty `:` cells.
Database -> mapping. All columns are mapped; rows with a flag but no value
(287) produce no observation. Every code used in the cubes resolves to a
concept of the generated code lists.

Data caveats:
- Totals sit next to their parts: `sex` T = M + F, `age` TOTAL next to the age
  groups, `operator` TOTAL = PRR_MAIN + PRR_AUTO, SIEC totals (`TOTAL`,
  `RA000`, `CF`, `FE` …) next to the individual carriers. Eurostat code lists
  are flat; totals are not linked to their parts (no `Parent` element in any
  of the nine SDMX code lists, so no `skos:broader`). Eurostat annotates
  `RA000` itself as "not arithmetic sum of all R items".
- `geo` mixes NUTS levels 0-3 in the same cube; summing over all refAreas
  counts each person several times. `demo_r_pjanaggr3` also carries codes of
  older NUTS versions (e.g. 407 German NUTS-3 codes).
- Several units per cube (`nama_10r_2gdp`: MIO_EUR, EUR_HAB, PPS variants,
  MIO_NAC; `nrg_cb_pem`: GWH and PC; `hlth_rs_physreg`: NR, P_HTHAB, HAB_P).
- Flags (`estat:obsFlag`) mark estimated, provisional and break values.

Verification. `mapping/verify_sparql.py`: 29 checks, including `skos:broader` = 0 = SQL and the live NUTS resolution in `eu_vocabularies`.

## Modelling rationale per term

The ontology carries neutral definitions; the rationale and data-quality caveats are documented here so that they are not visible to a system under evaluation. Subject IRIs are given in full.

- `https://ec.europa.eu/eurostat/ontology/cube#obsFlag` (`eurostat.ttl`): Eurostat data quality flag of a single observation. Values follow the Eurostat OBS_FLAG code list; combined flags keep the concatenated Eurostat notation (e.g. 'bep' = break + estimated + provisional). Carried as a plain xsd:string literal, not as a code IRI, since a combined flag has no single code. Bound to the SDMX concept sdmx-concept:obsStatus via qb:concept, not via rdfs:subPropertyOf sdmx-attribute:obsStatus: sdmx-attribute:obsStatus is a qb:CodedProperty with an object range, so Ontop 5.4.0's OWL 2 QL translator classifies every subproperty as an object property and then rejects the literal mapping with MappingOntologyMismatchException. qb:concept expresses the same alignment (same SDMX content-oriented concept) without fixing the representation, which is the SDMX-RDF idiom for this case.
