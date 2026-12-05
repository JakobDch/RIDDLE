# catena_x — data quality: one part ID in two part tables

The defects described here are in the source data (Catena-X IRS test data v1.7.0).

## Conflicting part records

The same `catenax_id` occurs in two source tables with contradictory values.
Example `urn:uuid:18922081-bf04-490e-bec3-61582040326d`:

| table | catenax_id | name | manufacturing_country |
|-------|------------|------|----------------------|
| `cx_serial_part` | urn:uuid:18922081-… | Door Key | DEU |
| `cx_jis_part`    | urn:uuid:18922081-… | Mirror left | HUR |

Row counts: 465 serial + 29 batch + 10 JIS = 504 rows over 494 distinct twins.
Overlap across the three tables:

| pair | shared ids |
|------|------------|
| `cx_jis_part` × `cx_serial_part` | 10 |
| every other pair | 0 |

All ten JIS parts also exist as serial parts. A part can be registered under
several aspect models in Catena-X, so this is consistent with Catena-X
semantics, but the two records disagree on manufacturer part ID, name and
country.

## How the mapping represents it

The JustInSequencePart payload is a resource of its own,
`https://catenax.example.org/data/jis/id/{catenax_id}`, typed
`cx:JustInSequencePart` and linked from the twin by `cx:hasJustInSequencePart`;
`cx:JustInSequencePart` is not a subclass of `cx:Part`. The twin carries the
SerialPart values ("Door Key", DEU), the JIS record carries its own ("Mirror
left", HUR). Nothing is dropped: the conflict is visible by following
`cx:hasJustInSequencePart`.

Consequences:

- `?p a cx:Part ; cx:manufacturingCountry ?c` gives one country per part
  (494 parts, 494 country statements); the ten twins are DEU.
- Every part manufactured outside Germany is a "Mirror left" (29 batches, plus
  the 10 JIS records). SQL has no Door Key with a country other than DEU.
- All ten JIS twins are in `cx_tier2`.

The same rule (one resource per aspect payload) applies to the other 16 aspect
types, several of which repeat SAMM fields of the part aspects
(DigitalProductPassport: manufacturerPartId, nameAtManufacturer, manufacturing
country and date; physical dimensions in four aspects).

## Invalid country code

The non-German code is `HUR`. Hungary is `HUN` in ISO 3166-1 alpha-3; `HUR`
is not a valid code. It comes from the Catena-X sample data and is kept as
published. A question phrased as "manufactured in Hungary" has no match on the
country code.

## Reproduce

```sql
SELECT a.src, b.src, count(*) FROM
 (SELECT catenax_id,'serial' src FROM cx_serial_part
  UNION ALL SELECT catenax_id,'batch' FROM cx_batch
  UNION ALL SELECT catenax_id,'jis' FROM cx_jis_part) a
JOIN (…same…) b ON a.catenax_id=b.catenax_id AND a.src<b.src
GROUP BY 1,2;
```
