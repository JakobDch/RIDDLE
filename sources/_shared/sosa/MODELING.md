# _shared/sosa — modelling notes

## Modelling rationale and data caveats

The ontology itself carries neutral definitions only. The notes below record modelling
rationale and data-quality caveats that are kept out of the served ontology so that they are
not visible to a system under evaluation. Subject IRIs are given in full.

- `https://benchmark.example.org/ontology/observation-ext#validity` (`obs-ext.ttl`): Points
  at a coded validity concept, not at a string. eea_airquality ->
  `dd:aq/observationvalidity/{1,2,3,4,-1,-99}`. Values 2 and 3 mean "valid, but below
  detection limit"; whether they belong in a mean is a modelling decision, not a fact. No
  `rdfs:range`, since epa_aqs and dwd attach their own code lists.
- `https://benchmark.example.org/ontology/observation-ext#aggregationType` (`obs-ext.ttl`):
  The averaging period the observation refers to (hour / day / variable). One and the same
  table mixes them, so summing across aggregation types adds hourly to daily values.
- `https://benchmark.example.org/ontology/observation-ext#SamplingPoint` (`obs-ext.ttl`): A
  station can host several sampling points for the same pollutant, so station counts and
  sampling-point counts differ (eea_airquality DE/NO2: 815 stations vs. 845 sampling points).
- `https://benchmark.example.org/ontology/observation-ext#dataCapture` (`obs-ext.ttl`):
  Decides whether an aggregate counts as valid at all; Directive 2008/50/EC requires 75 % for
  hourly-based daily values.
