# cwe_secutable — data quality

`cwe_secutable` comes from the SemTab / SecuTable table-annotation
challenge. Its tables are built for annotation systems, not as a clean
catalogue: the same weakness recurs across tables, rows carry injected errors
(misspelt names such as "J2EE Framwork", ids such as `"!54"` or `"?"`), and some
rows are foreign or shifted. All values below are the upstream CSV cells
unchanged (verified cell by cell against the release, see `ATTRIBUTION.md`).
Figures are measured against the endpoint.

## 1. `cwe:CWE` resources are table-scoped entries

Subject IRIs are `…/resource/CWE/tableN/{cwe_id}`: one resource per weakness
per source table. 8,111 `cwe:CWE` resources stand for 1,055 distinct
`cwe_id` values (`.0` suffix stripped; 887 of them well-formed numeric ids).
1,850 rows have no `cwe_id`.

This is deliberate: an IRI per `cwe_id` would merge rows from different tables
whose values conflict (different names, abstraction levels, foreign values),
producing resources that state more than any source row does. Questions about
"how many weaknesses" have to count distinct identifiers (last IRI segment,
`.0` stripped), not resources.

## 2. Foreign values mapped as CWE entries

`cwe:abstraction` should carry the five CWE abstraction levels (Pillar, Class,
Base, Variant, Compound). It carries 25 distinct values; besides the five
levels (and `" Final"`), single entries hold strings that have nothing to do
with software weaknesses:

```
"chemical compound"   "lenticular galaxy"   "female"   "Durango"   "road"
"People's Republic of China"   "Solar Hijri calendar"   "/m/02q22_n"
"cell line"   "22 November 1264"   "2 Hijri month"   "650s"   "Caussade"
```

Cause: the source corpus mixes CWE rows with foreign ones, and every table with
the CWE column layout is annotated (and therefore mapped) as `cwe:CWE`.
`table84` makes it visible — besides genuine CWE rows it holds
Wikidata/Freebase entities:

| cwe_id | weakness_abstraction | name |
|--------|----------------------|------|
| 65     | female               | elf in work a of fiction |
| 667    | main                 | asteroid |
| 671    | People's Republic of China | Liu Qingyi |
| 672    | road                 | Bundesautobahn |
| 676    | chemical compound    | gemtuzumab ozogamicin |

The R2RML is a plain column copy; nothing is corrupted in translation.

Effect: a level filter removes the foreign values (`cwe:abstraction "Base"`:
3,074 entries; Base/Variant/Class: 3,871); counting without a level filter
counts them in. Only 3,901 of the 8,111 entries carry an abstraction value.

The foreign values are left in the data: cleaning would change every CWE figure,
a correctly working system is not penalised (the values are visible in the
data), and telling foreign rows from shifted genuine rows needs a per-table
content check.

## 3. Column shift in `table6`, `table19`, `table59`, `table68`

In these tables some rows hold a value from a neighbouring column. Example from
`table19`:

| cwe_id | weakness_abstraction | name |
|--------|----------------------|------|
| 837.0  | Unique Action        | Improper Enforcement of a Single … |
| 1285.0 | Position             | Improper Validation of Specified Index … |

In `table6` 8 of 13 rows hold the taxonomy mapping in `affected_resources`
and the attack-pattern list in `taxonomy_mappings`. The `cwe_id` values with
a `.0` suffix (`table6`, `table19`, one row each in `table66`/`table67`) are
in the upstream CSVs as well.

Handling: the CWE content columns (`description`, `notes`, …) are not
mapped in these four tables, because shifted values would land under the
wrong property. The annotated columns are mapped as annotated.

## 4. Shifted CTA annotation in `table14`

The ground truth's column types for `table14` are shifted by one column
(CTA types column 14 "Common Consequences" as `DetectionMethod`, column 15
"Detection Methods" as `PotentialMitigation`, and columns 7/10/13 instead of
8/11). The column-property annotation (CPA) and the headers agree with each
other, so the detail class follows the CPA property: column 14 →
`CommonConsequence` (16 resources), column 15 → `DetectionMethod` (empty in
`table14`). The CPA link columns 6, 8, 11 and 16 of `table14`, which CTA does
not annotate at their position, are not mapped.

## 5. Detail resources without a linked entry

Detail resources exist for every non-empty cell, the link from the entry only
where the row has a `cwe_id`. Detail resources without an incoming link:
ApplicablePlatform 696, CommonConsequence 924, DetectionMethod 101,
ModeOfIntroduction 814, PotentialMitigation 634, RelatedWeakness 949.
Counting "entries with a mitigation" therefore goes through the link
(`cwe:hasPotentialMitigation`), counting mitigations through the class.

Reproduce:

```sparql
PREFIX cwe: <http://w3id.org/sepses/vocab/ref/cwe#>
SELECT ?a (COUNT(DISTINCT ?c) AS ?n) WHERE {
  ?c a cwe:CWE ; cwe:abstraction ?a .
} GROUP BY ?a ORDER BY DESC(?n)
```
