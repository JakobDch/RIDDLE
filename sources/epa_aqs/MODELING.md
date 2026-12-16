# epa_aqs — modelling notes

## Source, database and mapping

Source -> database. All columns of `aqs_sites.csv` (28), `aqs_monitors.csv`
(32), the two hourly files (24) and `parameters.csv` (8) are loaded; row counts
match the source (20,994 / 370,090 / 12,616,167 / 1,491).

Database -> mapping. Besides the core SOSA mapping, the mapping includes
`aqs:parameterAlternateName` (+ `skos:altLabel`),
`aqs:roundingRule` ("round"/"truncate" from R/T), `aqs:meteorologicalSite`
(link to the AQS site named by the three Met Site code columns; all 437
references resolve), `aqs:metSiteType`, `aqs:metSiteDistance` (metres),
`aqs:metSiteDirection`, `aqs:measurementScaleDefinition` and
`aqs:extractionDate` on monitors. Not mapped:
`aqs_monitor.local_site_name/address/city_name/tribe_name` (identical to the
site row for every monitor), `aqs_hourly.latitude/longitude/datum/parameter_name`
(copies of monitor attributes), the split date/time columns of `aqs_hourly`
(mapped as combined timestamps), `aqs_param_eionet` columns other than the URI
(copies of the two code lists), `obs_id` (surrogate).

Properties of the data:
- Several monitors (POC) per site and parameter: 1,722 monitors deliver hourly
  data at 1,674 site/parameter combinations, so per-site sums or means over
  monitors count those sites twice.
- `aqs_monitor` holds every monitor of every parameter ever operated; only
  1,722 of the 370,090 monitors have hourly values in this extract.
- 60 monitors reference 18 parameter codes absent from the code table; through
  the range of `aqs:measuresParameter` they appear as `aqs:Parameter` without
  label (1,509 parameter instances vs. 1,491 codes).
- Coordinates are in mixed datums (WGS84 19,174 sites, NAD83 949, NAD27 865,
  UNKNOWN 6) but are all published as `geo:lat/geo:long`.
- Closed sites and historic monitors remain in the master files.
- `aqs:metSiteDistance` has implausible outliers in the source (up to 31,670 km).
- The master data are a snapshot: the site and monitor files (retrieved
  2026-08-08) were extracted by the EPA on 2026-06-26. All 20,994 sites carry
  `extraction_date` 2026-06-26 (`aqs:extractionDate`), the latest
  `last_sample_date` is 2026-06-24, and one site has a future
  `site_established_date` (2026-12-01). "Current", "active" or "last N months"
  readings refer to this snapshot, not to the query date.
- `aqs:uncertainty` is mapped but empty (0 triples): the source column
  `Uncertainty` is empty for all ozone and NO2 hourly rows.

The `rdfs:comment` texts of the ontology are neutral
definitions: they name no other dataset of the benchmark, no counts and no
modelling intent. `aqs:geodeticDatum` names all four datum values.

`mapping/verify_sparql.py` defines 36 checks: 23 by default,
10 that scan all hourly rows with `VERIFY_FULL=1`, and 3 spot checks against
the extracted hourly CSV.


## Notes on ontology terms

The ontology carries neutral definitions only. The following notes on modelling rationale and data-quality caveats are kept here, outside the ontology, so that a system under evaluation does not see them. Subject IRIs are given in full; the ontology is `endpoints/epa_aqs/epa_aqs_merged.ttl`.

- `https://www.epa.gov/aqs/ontology#`: The four imported vocabularies are held as files in the shared module `_shared/sosa/` (sosa.ttl, ssn.ttl, time.ttl, obs-ext.ttl) and are merged into the ontology `epa_aqs_merged.ttl` from there; they are not duplicated in this folder.
- `https://www.epa.gov/aqs/ontology#AmbientAir`: The feature of interest of every AQS observation: the outdoor air at one monitoring site. AQS does not model this entity; it is materialised per site so that sosa:hasFeatureOfInterest points to a resource and generic SOSA queries stay answerable. One AmbientAir individual per site, not per monitor, because several monitors at a site sample the same air.
- `https://www.epa.gov/aqs/ontology#unit`: QUDT unit IRI of the reported value: unit:PPM for 'Parts per million' (ozone), unit:PPB for 'Parts per billion' (NO2). SOSA leaves units open (sosa:hasSimpleResult carries a plain literal), so an explicit unit link is required. QUDT is used because other datasets of the benchmark carry QUDT IRIs (eia860, epa_tri), which makes the ppm/ppb vs. ug/m3 difference to the EU counterpart machine-readable. No conversion is performed.
- `https://www.epa.gov/aqs/ontology#stateName`: Includes non-state jurisdictions that AQS reports on: 'Puerto Rico', 'Virgin Islands', 'District Of Columbia' and even 'Country Of Mexico' / 'Canada' (border monitors). 'How many US states have ozone monitors?' is therefore ambiguous.
- `https://www.epa.gov/aqs/ontology#siteClosedDate`: Empty for active sites. Closed sites remain in the master file, so counting 'monitoring sites' depends on whether this is filtered.
- `https://www.epa.gov/aqs/ontology#poc`: Distinguishes several monitors measuring the same parameter at the same site (1, 2, 3, ...). This is the main modelling difference to the EU counterpart: the US has no monitor identifier, only this counter. Ignoring the POC merges physically distinct devices and double-counts observations.
- `https://www.epa.gov/aqs/ontology#naaqsPrimaryMonitor`: Marks the monitor whose data is authoritative for National Ambient Air Quality Standards comparison where several monitors cover one site. Relevant where several POCs exist.
- `https://www.epa.gov/aqs/ontology#dateTimeLocal`: Start of the measured hour in the site's local standard time (no daylight saving), assembled from the source's separate 'Date Local' and 'Time Local' columns. Carries no timezone designator, because the value is a local wall-clock reading; the offset is on the site (aqs:gmtOffset).
- `https://www.epa.gov/aqs/ontology#mdl`: The method's detection limit in the same unit. Values at or below the MDL are reported as measured (the EPA does not censor them), so 'how many hours exceeded X?' needs a decision on sub-MDL values.
- `https://www.epa.gov/aqs/ontology#qualifier`: EPA qualifier / null-data / exceptional-event code, e.g. 'SX' (does not meet QA criteria) or 'IF' (fire - natural). Empty for the large majority of rows. This is the US analogue of the Eionet Validity/Verification codes but structurally different: a single free-text code column instead of two controlled vocabularies; the asymmetry is kept.
