# Ratings of the annotators

Four annotators rated how likely each reading of each aspect is. Three of them are authors of the paper and one
is an external linguist; two are experts in question answering over knowledge graphs and two in linguistics. They
appear here as `A1` to `A4`; the identifiers were assigned at random.

## What was rated

The annotators rated the 441 aspects of the 228 blocks that have at least one aspect. For each block, a web page
showed the questions of the block and, for each aspect, the phrase and its readings as sentences, without the
data and without the queries. For each aspect and each cell in which the aspect is not resolved, an annotator
distributed 100 points over the readings of the aspect in answer to the question "How likely would you choose
this reading if you only read this formulation?". Instead of distributing points, an annotator could state that
no reading fits or that they cannot judge the cell. The annotators worked independently of each other.

There are 684 pairs of aspect and cell and 2,736 judgments: 2,693 distributions of points, 10 "no reading fits"
and 33 "cannot judge".

## Files

`ratings.csv` holds every judgment, with one line per reading for a distribution of points and one line for
each of the other two judgments.

| column | content |
|---|---|
| `annotator` | `A1` to `A4` |
| `block` | id of the block in `blocks/blocks.yaml` |
| `aspect` | `frame` (frame axis of the block), `data` (data axis), or the name of an aspect listed under `data.aspects` or `aspects` of the block |
| `cell` | `AA`, `AR` or `RA` |
| `judgment` | `points`, `no_reading_fits` or `cannot_judge` |
| `reading` | id of the reading in the block (`intent` is the intended reading); empty unless `judgment` is `points` |
| `points` | points of the annotator for this reading; the points of one judgment sum to 100 |

`analysis.json` holds, per aspect and cell (`rows`), what the weighted scores use (`docs/SCORES.md`):

| field | content |
|---|---|
| `block`, `passage`, `cell` | block, aspect and cell as in `ratings.csv` |
| `readings` | ids of the readings of the aspect |
| `pooled` | mean share of the points per reading over the annotators who distributed points, in the order of `readings`, rounded to three decimals |
| `ambiguity` | (1 - max p) / (1 - 1/m) of the pooled distribution with m readings: 0 if all points are on one reading, 1 if they are distributed evenly |
| `annotators` | number of annotators who distributed points |
| `no_reading_fits`, `cannot_judge` | number of annotators with these judgments; both are left out of `pooled` |

`analysis.json` is the input `ratings` of `riddle_baseline.benchmark.paper_results` and of the option `--ratings`
of `riddle_baseline.benchmark.cells_run summary` (`baseline/README.md`).

## Ratings of the resolved questions

In each block, the question q_RR resolves every aspect in its wording, so it should leave only the intended
reading. Three further annotators, who are not authors of the paper and did not take part in the ratings above,
checked this on a sample of 50 of the 228 blocks, with 93 aspects. The sample has 26 blocks with all four
questions, 20 blocks with data aspects only and 4 blocks with wording aspects only, in proportion to the number
of blocks of each kind. Within a kind, the blocks were sorted by endpoint and block id and drawn at a fixed
interval from a random start, so that the sample covers 36 endpoints.

The web page was the same as above. For each aspect of a block, the annotator distributed 100 points over the
readings of the aspect for the question q_RR. The annotators appear as `E1` to `E3`; the identifiers were
assigned at random.

`ratings_resolved.csv` holds the 279 judgments in the format of `ratings.csv`; the cell is always `RR`. 278
judgments are distributions of points and one is "cannot judge". In 268 of the 279 judgments (96 %), all 100
points are on the intended reading, and the intended reading has 99.2 points on average over the 278
distributions of points.
