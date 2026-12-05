# Question blocks: format of `blocks.yaml`

`blocks.yaml` holds the questions of RIDDLE with their ground truth. The unit of
the file is the block: one intended request, written up to four times with
different amounts of ambiguity. Each wording is a cell. The agent under test
receives the wording of one cell (`nl`) together with the task statement
(`task_statement.md`) and the endpoint catalogue (`../catalog/endpoints_catalog.ttl`).

## The 2×2 design

Two independent axes can be ambiguous:

- Frame axis. The ambiguity sits in the sentence itself: its structure
  (attachment, quantifier scope, collective/distributive, anaphora) or a
  context-dependent word such as *large*, *recently*, *last year*, or a bare
  number without a unit. It is ambiguous over any data. Frame phenomena:
  - `ATT` modifier attachment
  - `SCO` quantifier scope
  - `COL` collective / distributive
  - `ANA` anaphoric ambiguity
  - `DEI` deixis / indexicality
  - `GRD` gradable vagueness
  - `MSU` measurement-scale underspecification
- Data axis. The ambiguity appears only when the words meet the data: the
  wording fits two or more classes, properties, sources or code values equally
  well. With different data the same sentence could be unambiguous. The data
  axis is described by a locus (`vocabulary` or `data`) and a type (`class`,
  `property`, `source`, `value`), as defined in `../docs/AMBIGUITY_TAXONOMY.md`.

The key of a cell names the state of the frame axis first and of the data axis
second, `A` for ambiguous and `R` for resolved:

| | data axis ambiguous | data axis resolved |
|---|---|---|
| frame ambiguous | `AA` | `AR` |
| frame resolved  | `RA` | `RR` |

`AR` is `AA` plus a phrase that settles the data axis, `RA` is `AA` plus a
rewording that settles the frame axis, and `RR` contains both; nothing else in
the wording changes. All cells of a block share one intent (one SPARQL query),
and `RR` admits only the intent.

Partial blocks. A block need not have all four cells. A block whose only
ambiguity lies in the data sets `frame: {phenomenon: none}` and carries `RA` and
`RR`; a block whose only ambiguity lies in the frame sets `data: {locus: none}`
and carries `AR` and `RR`. Every 2×2 block has `RR` and at least one ambiguous
cell.

Unambiguous control blocks (`kind: unambiguous`, cell `U`). A naturally
unambiguous question: read against the data space, the sentence admits exactly
one reading, although competing figures may exist in the data (a duplicate
representation, a neighbouring class, an older record). It measures whether a
system answers without asking an unnecessary clarification question. Such a
block has no frame or data ambiguity (`frame: {phenomenon: none}`,
`data: {locus: none}`), one reading `intent` and one cell `U`. It differs from an
`RR` cell: `RR` is the resolved rewording of an ambiguous question and exists
only next to an ambiguous cell, while `U` is a question that never needed
resolving.

## Properties of every block

1. One intent. The intent query answers every cell of the block.
2. Minimal pairs. Cells differ only in the phrases that settle an axis.
3. Genuine frame phenomenon. The frame ambiguity matches one phenomenon
   above and is ambiguous over any data.
4. Genuine data ambiguity. The data ambiguity rests on concrete schema
   elements or values, which `data.basis` names.
5. Measured and different. Every alternative reading has been run against
   its endpoint, and its result differs from the intent's.
6. Plausible. Every alternative is something a real user could mean.
7. Natural wording. The questions are English as a domain user asks them,
   experts included. Rare technical terms occur; schema names, internal codes and
   endpoint names do not.
8. Residual check. Other open choices (time, unit, status, identity of a
   named entity, ...) are either settled in all cells or absent from the data;
   `residual_check` lists what was checked.
9. Same form. Every reading of a block returns its result in the same form
   (see *Answer form* below), so that the F1 score of an answer depends on the
   data it contains and not on its form.
10. Run time. Every query of a block returns its result within 120 s, also on
    the federation endpoint.

Control blocks additionally carry the four checks of `unambiguous_certificate`
(see *Residual check and certificate* below).

## Fields of a block

```yaml
- id: blk_<topic>                 # also pair_<topic>_<nnn>; unamb_<topic> for control blocks
  kind: unambiguous               # control blocks only; 2x2 blocks carry no kind
  endpoint: <endpoint> | federation
  answer_endpoints: [<endpoint>, ...]   # optional
  frame:
    phenomenon: ATT | SCO | COL | ANA | DEI | GRD | MSU | none
    trigger: "<word or construction>"
    gloss: <what the readings of the frame axis are>
    value: <optional: what the user says when asked, in the user's words>
  data:
    locus: vocabulary | data | none
    type: class | property | source | value
    trigger: "<word>"
    basis: <schema elements or values the word fits, with counts>
    aspects:                      # optional, several data ambiguities (see below)
      - {name: <name>, locus: ..., type: ..., trigger: ..., basis: ...}
  aspects:                        # optional, see "Further aspects"
    <name>: {locus: ..., type: ..., trigger: ..., basis: ..., open_in: [AA]}
  readings:
    intent: {gloss: ..., sparql: |, result: ..., measured_at: YYYY-MM-DD}
    <reading id>: {axis: frame | data | both | [<axis>, ...], gloss: ..., sparql: |,
                   endpoint: <endpoint>, result: ..., measured_at: YYYY-MM-DD}
  cells:
    AA: {nl: ..., readings: [intent, ...]}
    AR: {nl: ..., readings: [intent, <frame readings>]}
    RA: {nl: ..., readings: [intent, <data readings>]}
    RR: {nl: ..., readings: [intent]}
  answer:
    form: open | fixed
    returns: <one result row in words>
    key: [<variables that identify a row>]
    reply: <optional: the answer form as the user states it>
  residual_check: <what else was checked, and why the wording excludes it>
  unambiguous_certificate:        # control blocks only
    {U1_lexical: verified, U2_structural: verified, U3_scope: verified, U4_human: verified}
```

A control block has `frame: {phenomenon: none}`, `data: {locus: none}`, the
single reading `intent` and the single cell `U: {nl: ..., readings: [intent]}`.

### Identification and endpoints

- `id`: unique name of the block. A cell is addressed as `<block id>.<cell>`,
  e.g. `blk_adventureworks_reseller_threshold.AA`.
- `kind`: `unambiguous` for control blocks; absent for 2×2 blocks.
- `endpoint`: the endpoint on which the intent runs, or `federation` when the
  intended answer needs data from more than one endpoint. A federated query is
  posed to the federation endpoint without `SERVICE` clauses, and every triple
  pattern is answerable by one endpoint on its own (see `../docs/FEDERATION.md`).
- `answer_endpoints`: the endpoints on which an answer is accepted when the
  block's own endpoint is not offered to the agent. This applies to datasets that
  the data space offers only as partitions (`../partitions/README.md`): the
  reference query runs on the whole dataset, and the answer is expected on the
  partition that alone holds the intent's rows, else on the federation.

### Frame and data axes

- `frame.phenomenon`: one of the phenomena above, or `none` when the frame axis
  is not ambiguous in this block.
- `frame.trigger`, `data.trigger`: the words that carry the ambiguity.
- `frame.gloss`: what the readings of the frame axis are.
- `frame.value`: optional. On a value axis the user does not pick from offered
  answers but states a value (where a vague measure draws the line, or who "my"
  refers to). As a rule the value is the figure of the intent's query in which
  the frame readings differ, and these readings differ in no other number. A
  block whose value is not a figure, or that wants it said in particular words,
  states it here.
- `data.locus`, `data.type`: locus and type of the data ambiguity, or
  `locus: none` when the data axis is not ambiguous in this block.
- `data.basis`: the schema elements or values the trigger fits, with counts.
- `data.aspects` (five blocks): the wording is ambiguous at more than one place
  on the data side. Each place is listed with a `name` and the fields `locus`,
  `type`, `trigger` and `basis`, and is an axis of its own. All of them are open
  in the cells whose name marks the data axis ambiguous (`A` in the second
  position) and resolved in the others. Readings name the data aspects they
  depart on (`axis: [<name>]`, `axis: [<name>, <name>]`); `data` and `both` are
  not used in such a block. A name is not `frame`, `data`, `both`, `none`,
  `form` or the name of a further aspect, and contains no `+`.

### Further aspects

A block may name a choice outside the 2×2 design that the agent has to resolve
as well. Such an aspect is open only in the cells listed in `open_in` (ambiguous
cells only) and settled in the wording of all other cells. An open aspect counts
like an open axis: the agent has to offer its readings, the simulated user picks
among them, and the ambiguity score counts it. The name of an aspect is not
`frame`, `data`, `both`, `none` or `form`, and contains no `+`. Its fields
`locus`, `type`, `trigger` and `basis` have the meaning they have under `data`.
Readings that depart from the intent on an aspect name it in `axis` as a list,
e.g. `axis: [frame, ownership]`.

### Readings

`readings` holds every reading used by any cell. The reading `intent` is the
answer the user means; every other reading is an alternative.

- `axis`: the axes on which the reading departs from the intent: `frame`,
  `data`, `both` (frame and data), or a list of axis and aspect names. The intent
  has no `axis`.
- `gloss`: what the reading computes, in words. A gloss states exactly what its
  query computes ("every single order above 50,000" where the query requires all
  orders to be above it).
- `sparql`: the query of the reading.
- `endpoint`: optional; the endpoint of this reading when it differs from the
  block's `endpoint`. This expresses source ambiguity (`type: source`): the same
  quantity is published by several endpoints, and each reading queries a
  different one or the federation.
- `result`: the measured result: a number, a value with its unit
  (`{value, unit}`), a count of result rows (`n_results`, with `display` listing
  the rows in words, or `min` and `max` of a numeric column), or a short text.
- `measured_at`: the date on which the result was measured.

Readings may be nested: an alternative on one axis can make the other axis
disappear. Each cell therefore lists its readings explicitly instead of taking
the product of both axes.

### Cells

- `nl`: the question as posed to the agent.
- `readings`: the readings the wording admits, the intent first. A resolved
  cell (`RR`, `U`) lists only `intent`; a cell with open axes lists, for each open
  axis, at least one reading that departs from the intent on that axis alone.

### Answer form

- `answer.form`: `fixed` when the wording fixes the shape of the answer (a block
  whose intent is one number), `open` when the agent has to ask how the answer
  should look.
- `answer.returns`: one result row of the intent in words.
- `answer.key`: the variables of the intent that identify a result row; scoring
  aligns rows on them.
- `answer.reply`: optional; the answer form as the user states it in one sentence.

The 2×2 cells do not resolve the answer form. Every reading of a block returns
the same shape: each entity in one form for the whole block (its name if every
result has one and the names tell the results apart, otherwise its IRI), only
the values the question asks for (no helper columns used for ranking or
thresholds), lists as rows (no `GROUP_CONCAT`). Numbers come in the unit the
data hold unless the question names one.

### Residual check and certificate

- `residual_check`: the other open choices that were looked for, the competing
  figures that were measured, and why the wording or the data exclude them.
- `unambiguous_certificate` (control blocks): four checks, each `verified` or
  `pending`:
  - `U1_lexical`: every content word has one counterpart in the vocabulary or
    the data, or the wording selects one;
  - `U2_structural`: two structurally different queries return the same result;
  - `U3_scope`: no second participant endpoint and no time or scope cut changes
    the answer, or the wording excludes it;
  - `U4_human`: a human annotator judged the competing figures not to be
    readings of the sentence.

## What the simulated user goes by

The simulated user picks among the answers the agent offers when it asks; no
answer is written for it in advance. It knows what it means, not the data, so
everything it goes by is in the block:

- *Per open axis, the alternatives the agent has to offer:* the intent and
  every reading of the cell that departs from it on that axis alone (`axis:
  frame`, `axis: data`, or one aspect). A reading that departs on several axes
  combines sides that are listed under each of them. An offered answer is
  compared with the gloss and the query of these readings.
- *For the answer form:* `answer.returns` and the intent's query.
- *On a value axis* (frame phenomenon `GRD`, or a block with `frame.value`): the
  agent cannot offer the value; the user states it when asked, taken from
  `frame.value` or from the intent's query.
