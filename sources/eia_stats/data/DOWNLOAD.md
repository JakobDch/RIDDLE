# Data acquisition `eia_stats`

Snapshot date: 2026-08-07 for the operational-data and capability routes
and the code lists; the facility-fuel route was retrieved from API v2 on
2026-11-04 (annual) and 2026-11-05 (monthly). All raw files are public
domain (see [ATTRIBUTION.md](../ATTRIBUTION.md)).

## 1. Bulk file ELEC.zip — operational-data route

| | |
|---|---|
| URL | <https://www.eia.gov/opendata/bulk/ELEC.zip> |
| Size | 291,920,911 bytes (291.9 MB) |
| SHA-256 | `bbcf3e9e0581c71eab465969952d52e71b6e00a27d8737b4fe753f1d01597647` |
| Last-Modified | 2026-07-24 |
| Unpacked | `ELEC.txt`, 1,418,202,402 bytes (1.4 GB), JSON lines |

The bulk file is not part of the repository. If `unzip` is not installed,
unpack with
`python3 -c "import zipfile; zipfile.ZipFile('ELEC.zip').extractall()"`.

Structure of the series IDs (the bulk file uses the API v1 syntax):

```
ELEC.<MEASURE>.<fueltypeid>-<location>-<sectorid>.<freq>            state level
ELEC.PLANT.<MEASURE>.<plantCode>-<fueltypeid>-<primeMover>.<freq>   plant level
```

### Filter script

`filter_elec_bulk.py` produces from `ELEC.txt`:

| Output | Rows | Filter |
|---|---|---|
| `epod_annual.csv.gz` | 548,560 | only `.A` (annual), 14 measure families of the EIA-923 route |
| `facility_fuel_annual.csv.gz` | 173,797 (not loaded; the loaded series comes from API v2, section 1b) | only `.A`, only `PLANT.GEN`, only `fuel=ALL`+`primeMover=ALL` (plant totals), only plantCodes from the `eia860` database |

The plantCode filter makes the federation join demonstrable and keeps the
volume small (instead of 8.7 million rows of the full route). The code list
comes from the `eia860` database (15,068 codes):

```sql
COPY (SELECT plant_code FROM eia860_plant ORDER BY 1) TO STDOUT
```

Invocation:

```bash
python3 filter_elec_bulk.py ELEC.txt eia860_plant_codes.txt .
```

SHA-256 of the result:
```
7933478e04e1b8e0f61a4b2dd7fc161eac9fe0bcef2fcf199eae722a24efea49  epod_annual.csv.gz
```

The last year of `epod_annual.csv.gz`, 2026, is a partial year (US total net
generation 2026 1,776,483 vs 2025 4,429,502 thousand MWh).

Bulk file and API for plant series: the plant series of the bulk file
leave out plant-years that API v2 publishes (single-year gaps: 1,452; plant 3
Barry has no 2018/2020/2023/2025). This holds for the issue of 2026-07-24 and
for the issue of 2026-10-23 (301,669,563 bytes, SHA-256
`73e289b5e23c28922f1c47686282f00e1459abee0376242862f17bfc2ada1f6b`; 180,354
plant rows, 14,039 plants). The facility-fuel route is therefore taken from
API v2.

## 1b. Facility-fuel from API v2 — annual series

| | |
|---|---|
| Route | `https://api.eia.gov/v2/electricity/facility-fuel/data/` |
| Request | `frequency=annual`, `data[0]=generation`, `facets[fuel2002][]=ALL`, `facets[primeMover][]=ALL`, sort period asc + plantCode asc, `length=5000` |
| Retrieved | 2026-11-04 (UTC); registered key (env `EIA_API_KEY`, kept outside the repository) |
| API total | 194,751 rows (all plants, 16,481 plant codes, 2001–2025), 39 pages, no null values |
| Plant code list | `eia860_plant_codes.txt` (15,068 codes, SHA-256 `7961c8a3793cb9f61c29fd15da3cde47dadf4e49814a443342ca6b3055b95f13`) |
| Result | `facility_fuel_annual.csv.gz`, 182,139 rows, 14,106 plants, 2001–2025; SHA-256 `3a72e188791fcce147e29cdf823a540d84d0993dd4596b111d22392a59960566` |

```bash
EIA_API_KEY=<own key> python3 fetch_facility_fuel.py fetch api_cache
python3 fetch_facility_fuel.py build api_cache eia860_plant_codes.txt .
```

`DEMO_KEY` is not sufficient for the 39 pages: the key is limited to 10
requests per window, shared across all users (`Retry-After` 27,049 s on two
different IPs).

No 2026 value: at retrieval the annual route returned 0 rows for 2026
(monthly data for 2026 existed up to 2026-08 but are not loaded). The filter
drops 12,612 API rows of plants outside the 2023 register (2018: 306, 2025:
1,054).

Against the bulk series of 2026-10-23 (180,354 rows): +1,785 plant-years,
−0, 67 more plants (14,039 → 14,106). Plant-years per year, bulk → API: 2003
3,745 → 4,253 (+508), 2004 +75, 2015 +139, 2018 8,814 → 8,887, 2023 12,177 →
12,271 (+94), 2024 12,742 → 12,854 (+112), 2025 12,926 → 13,038 (+112); 435
of the extra values are 0. Single-year gaps (plant present the year before
and after, absent in between) 1,452 → 525 (2003: 571 → 126, 2023:
63 → 32); the remaining ones are not published by the API either. Plant 3
(Barry) has every year 2001–2025 (2018 10,464,916; 2020 10,499,146; 2023
8,675,796; 2025 12,486,289 MWh); Martin Lake, Big Bend, Bonanza and Hunter
have 2023.

Values: all 180,354 shared plant-years carry the same value; 11,943 differ
only by rounding (bulk file three decimals, API two; every difference
≤ 0.005 MWh). Units identical (`megawatthours`).

## 1c. Facility-fuel from API v2 — monthly series

| | |
|---|---|
| Route | `https://api.eia.gov/v2/electricity/facility-fuel/data/` |
| Request | `frequency=monthly`, `start=2001-01`, `end=2025-12`, `data[0]=generation`, `facets[fuel2002][]=ALL`, `facets[primeMover][]=ALL`, sort period asc + plantCode asc, `length=5000` (same cut as 1b) |
| Retrieved | 2026-11-05, registered key (env `EIA_API_KEY`, kept outside the repository) |
| API total | 2,287,387 rows (all plants), 458 pages, no null values, no month outside 2001-01..2025-12 |
| Plant code list | same `eia860_plant_codes.txt` as 1b |
| Result | `facility_fuel_monthly.csv.gz` (period `YYYY-MM`), 2,139,707 rows, 14,106 plants, 300 months; 13,253,014 bytes, SHA-256 `afd57d6da33984f4601fea7020d336682902455e363eba0dec4ac9310541a58d` |

```bash
EIA_API_KEY=<own key> python3 fetch_facility_fuel.py fetch api_cache_monthly --monthly
python3 fetch_facility_fuel.py build api_cache_monthly eia860_plant_codes.txt . --monthly
python3 fetch_facility_fuel.py reconcile facility_fuel_annual.csv.gz facility_fuel_monthly.csv.gz
```

No 2026 months: the series ends with the last complete annual year, 2025
(at retrieval the API had monthly 2026 values up to 2026-08).

Monthly against annual (`reconcile`): the monthly series covers exactly the
182,139 plant-years of the annual CSV (no plant-year only on one side). The
sum of the months equals the annual value for every plant-year: 118,768
exactly, 63,371 within rounding (the API rounds to two decimals; largest
difference 0.06 MWh), 0 differing. 7,022 plant-years have fewer than twelve
months; the API has no row for the missing months, and the annual value is
the sum of the months that exist (e.g. plant 3 Barry has no row for 2018-05,
2018-11, 2020-01, 2023-01 and 2025-06; its eleven months of 2025 sum to the
annual 12,486,289 MWh, December 2025 = 1,173,049 MWh). 111,510 monthly values
are 0.

The table `eia_stats_facility_fuel_monthly` is defined in
`mapping/schema.sql`, section 3b (247 MB incl. its two indexes).

## 2. Capacity route — XLSX instead of API

| | |
|---|---|
| URL | <https://www.eia.gov/electricity/data/state/existcapacity_annual.xlsx> |
| Size | 2,524,663 bytes |
| SHA-256 | `faefdee9e0fade582bcde6c74634aff9406db6d577758fbb18ab2bb71e94c262` |
| Last-Modified | 2025-09-10 |
| Title | "Existing Nameplate and Net Summer Capacity by Energy Source, Producer Type and State, 1990-2024" |

The API route `state-electricity-profiles/capability` is not used:
`DEMO_KEY` is a shared quota that can answer with `OVER_RATE_LIMIT` /
HTTP 429 for hours, independently of the calling IP. The retrieval script
`fetch_capability.py` is included and works with one's own (free,
registration-required) key; for a build without registration, the official
XLSX publication of the same agency is used.

Difference between the two cuts:

| | API route | XLSX (used) |
|---|---|---|
| Rows | 56,719 | 55,890 |
| Producer types | 3 codes | 8 categories |
| Energy sources | 26 codes | 14 groups |
| Measures | 1 (capability) | 4 (nameplate, summer, generators, facilities) |

The XLSX is coarser in its dimensions but has more measures: it delivers
nameplate and net summer capacity, the two quantities that
`eia860_generator` also carries, which the micro-macro comparison needs.

`convert_capability_xlsx.py` normalises the plain-text categories to codes
(`Electric Generators, Electric Utilities` → `EU`, `Solar Thermal and
Photovoltaic` → `SOL`, …) and writes the long format:

```bash
python3 convert_capability_xlsx.py existcapacity_annual.xlsx .
# capability rows: 188719
```

SHA-256: `43559b65fba9a7b63d61b58630467aea37ab70415d3386c94c8eb8f2ee0a0185`

The original labels are retained as labels; the script writes them together
with the codes to `facets/cap_producertypeid.json` and
`facets/cap_energysourceid.json`.

## 3. Code lists — `/facet/` endpoints of API v2

Small enough for `DEMO_KEY` (with a 3 s pause between retrievals):

```bash
curl -s "https://api.eia.gov/v2/electricity/electric-power-operational-data/facet/fueltypeid?api_key=DEMO_KEY"
curl -s "https://api.eia.gov/v2/electricity/electric-power-operational-data/facet/sectorid?api_key=DEMO_KEY"
curl -s "https://api.eia.gov/v2/electricity/electric-power-operational-data/facet/location?api_key=DEMO_KEY"
curl -s "https://api.eia.gov/v2/electricity/facility-fuel/facet/primeMover?api_key=DEMO_KEY"
```

Results in `facets/`. The facet names are case-sensitive: `stateId` and
`primeMover` with capital letters, `fueltypeid`/`sectorid` lower case; a wrong
name returns HTTP 400 with a hint text.

The `state` scheme is fed from `epod_location.json`, not from
`/facet/stateId`: the location list is the superset (64 entries =
51 states + DC + PR + 11 census regions + `US`), and both routes map their
area column to the same `sdmx-dimension:refArea`.

## Reproduction in brief

```bash
wget https://www.eia.gov/opendata/bulk/ELEC.zip
python3 -c "import zipfile; zipfile.ZipFile('ELEC.zip').extractall()"
curl -o existcapacity_annual.xlsx https://www.eia.gov/electricity/data/state/existcapacity_annual.xlsx
psql -d eia860 -t -A \
  -c "COPY (SELECT plant_code FROM eia860_plant ORDER BY 1) TO STDOUT" > eia860_plant_codes.txt
python3 filter_elec_bulk.py ELEC.txt eia860_plant_codes.txt .   # epod_annual.csv.gz
EIA_API_KEY=<own key> python3 fetch_facility_fuel.py fetch api_cache
python3 fetch_facility_fuel.py build api_cache eia860_plant_codes.txt .   # facility_fuel_annual.csv.gz (1b)
EIA_API_KEY=<own key> python3 fetch_facility_fuel.py fetch api_cache_monthly --monthly
python3 fetch_facility_fuel.py build api_cache_monthly eia860_plant_codes.txt . --monthly   # facility_fuel_monthly.csv.gz (1c)
python3 convert_capability_xlsx.py existcapacity_annual.xlsx .
```
