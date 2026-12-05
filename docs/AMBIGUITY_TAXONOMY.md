# Ambiguity taxonomy

This document defines how the ambiguity of a RIDDLE question is classified. The
questions and their readings are stored as blocks in `blocks/blocks.yaml`; the
format is described in `blocks/BLOCKS_SPEC.md`.

## Categories

The categories, with the names used in the paper, a definition, the reference
that provides the theoretical background and an example question. The code in
parentheses is the name of the category in `blocks/blocks.yaml` and in the
sections below. Wording aspects are called frame aspects there.

| Category | Definition | Reference | Example |
|---|---|---|---|
| **Wording aspects** | | | |
| Attachment (`ATT`) | A modifier permits different syntactic attachments. | Hindle and Rooth 1993; Fortuny and Payrató 2024 | How many wind turbines and solar units in California are on record? |
| Quantifier scope (`SCO`) | Quantificational expressions permit different relative scope relations. | Hobbs and Shieber 1987 | How many Paris sales of multiple flats topped a million euros in 2023? |
| Collective/distributive (`COL`) | A predicate or condition can apply to a collection as a whole or at the level of its individual members. | Link 1983; Saparina and Lapata 2024 | Which power plants have more than 1000 megawatts of generator capacity? |
| Anaphora (`ANA`) | An anaphoric expression permits different antecedents. | Hobbs 1978 | List the operators of the coal-fired power plants and their state. |
| Deixis (`DEI`) | A deictic expression requires unresolved contextual information to determine its interpretation. | Levinson 1983, Ch. 2 | How much did my hospital stay cost me? |
| Gradable vagueness (`GRD`) | A relative gradable expression leaves its contextual standard of application unspecified. | Kennedy 2007 | How many large power plants are there in the USA? |
| Unit left unnamed (`MSU`) | A numerical expression leaves its measurement unit or scale unspecified. | Schwarzschild 2006 | How many wellbores on the UK shelf are hotter than 150 degrees? |
| **Data aspects** | | | |
| Class (`class`) | The kind of entity intended or its criteria of individuation remain open. | Bhaskar et al. 2023 | How many wind power installations are there in Texas? |
| Property (`property`) | Multiple relations or quantities represented in the data space fit the question. | Bhaskar et al. 2023 | What did inpatient care at New York Presbyterian in Manhattan cost? |
| Source (`source`) | Multiple data providers supply distinct, plausible answers to the question. | Jarke and Quix 2022 | How much wind capacity is installed in Germany? |
| Value (`value`) | The question permits alternative selections of entities or values within the data space. | Min et al. 2020; Shen et al. 2015 | How many routes does Vy operate in Norway? |
| **Form of the answer** | | | |
| Answer form | The intended representation of the requested information remains unspecified. | Rijgersberg et al. 2013 | How deep is well 11/24b-D Wick? |

References:

- Bhaskar, A., Tomar, T., Sathe, A., Sarawagi, S.: Benchmarking and Improving Text-to-SQL Generation under Ambiguity. EMNLP 2023. https://doi.org/10.18653/v1/2023.emnlp-main.436
- Dong, M., Ashok Kumar, N., Hu, Y., et al.: PRACTIQ: A Practical Conversational Text-to-SQL Dataset with Ambiguous and Unanswerable Queries. NAACL 2025. https://doi.org/10.18653/v1/2025.naacl-long.13
- Fortuny, J., Payrató, L.: Ambiguity in Linguistics. Studia Linguistica (2024). https://doi.org/10.1111/stul.12221
- Hindle, D., Rooth, M.: Structural Ambiguity and Lexical Relations. Computational Linguistics 19, 103–120 (1993)
- Hobbs, J.R.: Resolving Pronoun References. Lingua (1978). https://doi.org/10.1016/0024-3841(78)90006-2
- Hobbs, J.R., Shieber, S.M.: An Algorithm for Generating Quantifier Scopings. Computational Linguistics 13, 47–63 (1987)
- Jarke, M., Quix, C.: Federated Data Integration in Data Spaces. In: Designing Data Spaces. Springer (2022). https://doi.org/10.1007/978-3-030-93975-5_11
- Kennedy, C.: Vagueness and Grammar: The Semantics of Relative and Absolute Gradable Adjectives. Linguistics and Philosophy (2007). https://doi.org/10.1007/s10988-006-9008-0
- Levinson, S.C.: Pragmatics. Cambridge University Press (1983). https://doi.org/10.1017/CBO9780511813313
- Link, G.: The Logical Analysis of Plurals and Mass Terms: A Lattice-Theoretical Approach. In: Meaning, Use, and Interpretation of Language. De Gruyter (1983). https://doi.org/10.1515/9783110852820.302
- Min, S., Michael, J., Hajishirzi, H., Zettlemoyer, L.: AmbigQA: Answering Ambiguous Open-domain Questions. EMNLP 2020. https://doi.org/10.18653/v1/2020.emnlp-main.466
- Rijgersberg, H., van Assem, M., Top, J.: Ontology of Units of Measure and Related Concepts. Semantic Web (2013). https://doi.org/10.3233/SW-2012-0069
- Saparina, I., Lapata, M.: AMBROSIA: A Benchmark for Parsing Ambiguous Questions into Database Queries. NeurIPS 2024, Datasets and Benchmarks Track. https://doi.org/10.52202/079017-2876
- Schwarzschild, R.: The Role of Dimensions in the Syntax of Noun Phrases. Syntax (2006). https://doi.org/10.1111/j.1467-9612.2006.00083.x
- Shen, W., Wang, J., Han, J.: Entity Linking with a Knowledge Base: Issues, Techniques, and Solutions. IEEE Transactions on Knowledge and Data Engineering (2015). https://doi.org/10.1109/TKDE.2014.2327028

Counts per category are in `docs/STATISTICS.md`.

## 1. How the pieces fit together

The benchmark asks a system to return the data the user intended, for a
natural-language question posed against a federated data space of SPARQL
endpoints. Where the question leaves a choice open, the system is expected to
ask the user.

| Term | Meaning |
|---|---|
| Block | One intended request, written up to four times with different amounts of ambiguity. All wordings share one intent (one SPARQL query). |
| Cell | One wording of the block (`AA`, `AR`, `RA`, `RR`, or `U` for an unambiguous control question). |
| Axis | One decision the system has to take and cannot take from the question alone. A block has a frame axis, a data axis, or both, and optionally further aspects. |
| Reading | An interpretation the user could equally have meant. Every alternative reading is a SPARQL query that has been run and returns a result different from the intent's. |

Ambiguity is classified on two axes:

1. Frame axis — the ambiguity sits in the sentence itself. It is ambiguous
   over any data. Its classes are the linguistic phenomena of §2.
2. Data axis — the ambiguity appears only when the words meet the data: the
   wording fits two or more schema elements or values equally well. It is
   classified by a locus (`vocabulary`, the TBox, or `data`, the ABox) and a
   type (§3).

The two axes correspond to different capabilities a system needs: reading the
sentence, choosing in the schema, and resolving entities and values in the
instances. They are reported separately. The answer form (§3, *Answer form*)
is a further choice that concerns the shape of the result.

```mermaid
flowchart TD
    B[Block] -->|frame axis| F[phenomenon:<br/>ATT · SCO · COL · ANA · DEI · GRD · MSU · none]
    B -->|data axis| D{locus}
    D -->|vocabulary| VT[class · property · source]
    D -->|data| DT[value]
    D -->|none| N[not ambiguous]
    B -->|one SPARQL query| I[intent]
    B -->|one query each, measured| ALT[alternative readings]
```

### Deciding the axis

> Frame: the two readings are two different *logical forms* of the same
> sentence — two parse trees, two quantifier orders, two referent bindings, or a
> parameter the sentence leaves unbound. They can be written down as two
> non-equivalent paraphrases using nothing but the words of the sentence and
> general English. No element of the data space is needed to show them.
>
> Data: the sentence has one form; the readings differ in *which element of
> the data space* a word denotes. Whether that element is a schema element
> (class, property, endpoint) or an instance-level element (a value, an entity,
> a key) decides between `vocabulary` and `data`.

The frame test is the paraphrase and coordination test of the linguistics
literature (Zwicky & Sadock 1975, *Ambiguity tests and how to fail them*, Syntax
and Semantics 4), applied with the data space taken away. It is independent of
the subject matter and of who reads the sentence.

A word with several *senses* in an otherwise fixed sentence ("cost" as list
price, payment or reimbursement) is therefore not a frame phenomenon. The
sentence has one form; what varies is the denotation. Word-sense choice lives on
the data axis, where the data space supplies the candidate senses.

On the data axis the type is not inferred from the sentence. It is determined
by what the alternative query changes relative to the intent query (§4): the kind
of change is the type.

```mermaid
flowchart TD
    S([Reading is result-changing,<br/>left open by the sentence, plausible]) --> T{Two readings = two logical forms<br/>of the sentence, data not needed?}
    T -->|yes| FR[frame axis — phenomenon from what differs in the form]
    T -->|no| E{What does the alternative<br/>change in the intent query?}
    E -->|the endpoint| source
    E -->|a class, the kind of thing counted,<br/>or the key that decides what counts as one| class
    E -->|a relation or the computed quantity| property
    E -->|a constant, a filter, a selection| value
    FR --> L1{ }
    L1 -->|which constituent a modifier binds to| ATT
    L1 -->|order or reach of quantifiers| SCO
    L1 -->|collection as a whole vs each member| COL
    L1 -->|which referent a pronoun or ellipsis binds to| ANA
    L1 -->|who or when a speaker-relative word refers to| DEI
    L1 -->|a threshold of a gradable word is left unbound| GRD
    L1 -->|a number without its unit or scale| MSU
```

## 2. Frame phenomena

Ambiguity that is a property of the sentence. These are classical categories of
the linguistics literature; the sources are the ones the definitions are taken
from.

### `ATT` — modifier attachment

Definition. A modifier (prepositional phrase, adjective, relative clause) can
syntactically attach to more than one constituent. The typical case is a modifier
next to a coordination: "new-build terraced houses and flats" — does "new-build"
cover both conjuncts or only the first?

Test. Draw the two parse trees. If the sentence is grammatical under both and
they yield different result sets, it is `ATT`.

Example. *"How many wind turbines and solar units in California are on
record?"* — "in California" restricts both kinds or only solar units.

Sources. Hindle & Rooth (1993), *Structural ambiguity and lexical relations*,
Computational Linguistics 19(1) — the standard reference for PP-attachment.
Saparina & Lapata (2024), *AMBROSIA: A benchmark for parsing ambiguous questions
into database queries*, NeurIPS 2024, §3.2 ("attachment").

### `SCO` — quantifier scope

Definition. Two quantifiers (or a quantifier and a negation) can be nested in
either order, and the two orders give different answers.

Test. Paraphrase the sentence once with each quantifier outermost. If both
paraphrases are natural and give different answers, it is `SCO`.

Example. *"Which company was the operator of every wellbore drilled on the Clair
field in 2013?"* — for each wellbore the company that operated it, or one company
that operated all of them.

Sources. Hobbs & Shieber (1987), *An algorithm for generating quantifier
scopings*, Computational Linguistics 13(1). Used as an ambiguity class for
text-to-query by Saparina & Lapata (2024), §3.2 ("scope").

### `COL` — collective / distributive

Definition. A plural or a threshold whose reach is not fixed: the condition can
apply to a collection as a whole (collective reading) or to each member
individually (distributive reading).

Test. Rewrite the sentence once with "taken together" and once with "each on
its own". If both are natural and give different answers, it is `COL`.

Example. *"Which power plants have more than 1000 megawatts of generator
capacity?"* — the plant's generators taken together, or a single generator on its
own.

Sources. Link (1983), *The logical analysis of plurals and mass terms*.
Saparina & Lapata (2024), §3.2 ("scope", which includes collective and
distributive readings).

### `ANA` — anaphoric ambiguity

Definition. A pronoun, possessive or elliptical phrase does not determine its
referent among the entities the sentence mentions ("their state" — the operator's
or the plant's). The open item is an entity (who, what); if it is a value
(when, how much), the phenomenon is `GRD` or `MSU`.

Test. Ask "which one does *it / their / this* stand for?" If the sentence gives
two candidates, it is `ANA`.

Example. *"List the operators of the coal-fired power plants and their
state."* — the company's state or the plant's.

Sources. Hobbs (1978), *Resolving pronoun references*, Lingua 44.

### `DEI` — deixis / indexicality

Definition. A word whose referent depends on the speaker or the time of
speaking ("my hospital stay", "currently", "last year") and that the sentence does
not anchor. Over a data set frozen at a point in time, "currently" can mean the
time of asking or the latest state on record.

Test. Ask "who is *I*, which *now*?" If the answer changes the result and the
sentence does not supply it, it is `DEI`.

Example. *"How much electricity did hydropower plants feed into the German grid
last year?"* — the previous calendar year or the past twelve months, counted from
the time of asking.

Sources. Levinson (1983), *Pragmatics*, ch. 2; Fillmore (1997), *Lectures on
Deixis*. Used as the ambiguity class "time-dependency" ("temporal deixis") in
Min et al. (2020), AmbigQA, §4.1.

### `GRD` — gradable vagueness

Definition. The sentence uses a gradable or context-dependent expression
("large", "recently", "own") and does not supply the parameter that would make it
precise — a threshold or a share. This is not a choice between a finite set of
readings but a missing value on a continuum; the user supplies it in the
dialogue (`frame.value` in `blocks.yaml`).

Test. Can the reading be fixed by inserting a number, a date or a share into
the sentence? If yes, and nothing in the sentence supplies it, it is `GRD`.

Example. *"How many large power plants are there in the USA?"* (threshold).

Boundary to `value` (share). A verb of possession such as "own" is not vague on
its own; the question *"How many drilling leases in the Gulf of Mexico does Shell
own?"* only opens a threshold because the register records a share for every
stake and nothing that separates ownership from participation. The readings are
changes of the filter on that value, so the ambiguity is `data/value`.

Boundary to `property`. A missing point in time is a frame phenomenon only
when the sentence itself leaves it open ("How large is Bavaria's economic
output?" names no year). If the sentence fixes the tense — "Who operates Troll?"
is present tense — and the data merely keep a current-operator relation next to
an operator history, the choice is between two relations.

Boundary to `value`. If the expression has one fixed meaning in general
English and only the data split it into categories — "normal weekday" is Monday
to Friday, but the timetable keeps a separate Friday calendar — the ambiguity is
`data/value`, not a frame phenomenon.

Sources. Vagueness as distinct from ambiguity: Zwicky & Sadock (1975); Pinkal
(1995), *Logic and Lexicon: The Semantics of the Indefinite*. Gradable adjectives
and thresholds: Kennedy (2007), *Vagueness and grammar*, Linguistics and
Philosophy 30. Used as the category "Ambiguous Filter Criteria" (relative terms
such as "young/old") in Dong et al. (2025), *PRACTIQ: A practical conversational
text-to-SQL dataset with ambiguous and unanswerable queries*, NAACL 2025.

### `MSU` — measurement-scale underspecification

Definition. A number in a condition of the question comes without its unit or
scale ("hotter than 150 degrees", "heavier than 400"), and the data admit more than
one. The unit decides which data match.

Test. Insert each candidate unit after the number. If the sentence is natural
with each and the results differ, it is `MSU`.

Example. *"How many wellbores are hotter than 150 degrees?"* — Celsius or
Fahrenheit.

Sources. Kennedy (2007) on measure phrases and scales.

## 3. Data axis: locus and type

The sentence has one logical form; the readings differ in which element of the
data space a word denotes. The type is the kind of change that turns the
intent query into the alternative's (§4). One principle governs both loci:
types describe differences in meaning, never differences in computation. The
benchmark scores result sets, not queries. Two ways of computing the *same*
meaning are either result-equivalent (then there is no ambiguity) or they disagree
because the data are inconsistent (then it is a property of the data, not a choice
the user could resolve).

### Locus `vocabulary` (TBox)

#### `source`

Definition. Which endpoint (data set, authority) supplies the answer. The
readings live in different graphs; the change is the endpoint, and the query is
necessarily rewritten in the other vocabulary. The scope choice between one
participant and the federation is of this type (see `FEDERATION.md`).

Not `source`: two authorities that sit in the *same* endpoint (the DEFRA and
EPA emission-factor registries in `ghg_factors`) are a `data/value` choice on the
property that names the registry.

Example. *"How much wind capacity is installed in Germany?"* — the installation
register, national statistics or Eurostat carry three different, equally official
figures.

#### `class`

Definition. Which kind of thing is meant: the readings swap a class, or count a
different kind of entity (stations instead of sampling points, generators instead
of plants, securities instead of corporations). Properties that follow necessarily
from the class (waste is filed in tonnes, releases in kilograms) change with it and
do not make it a second ambiguity.

This includes the question what counts as one thing of the kind named. It does
not matter whether the data set models the intended kind as a class of its own or
only keeps entries from which it has to be rebuilt with a key (a register number, a
well number prefix, a name). Plants against generators, where both are classes, and
wells against sidetracks, where only the boreholes are modelled, are the same
choice. In linguistic terms this is the *criterion of identity* of a count noun,
the standard example being "book" as a copy or as a work.

Boundary to `value`. If the candidates are several entries for the same
real-world thing (one hospital with three Medicare registrations), the choice is
what counts as one, so it is `class`. If they are different things that the
wording fails to separate (four Duke hospitals sharing a name), the choice is which
of them are meant, so it is `value`.

Examples. *"How many wind power installations are there in Texas?"* — plant
sites or the generators within them. *"How many Polish companies appear in the
notices?"* — 1,130 companies by register number, or 1,863 business entries. *"How
many hospitals belong to the Mayo Clinic group?"* — 10 hospitals or 32 Medicare
registrations.

Sources. "Table ambiguity" in Bhaskar et al. (2023), *Benchmarking and
improving text-to-SQL generation under ambiguity* (AmbiQT), EMNLP 2023. Criteria of
identity for count nouns: Geach (1962), *Reference and Generality*; Gupta (1980),
*The Logic of Common Nouns*. Entries that denote the same entity: Christen (2012),
*Data Matching*, Springer, ch. 1–2.

#### `property`

Definition. Which quantity or relation is meant. The class and the instances
are fixed; two or more quantities or relations fit the wording and the data carry
each. It does not matter whether a quantity is stored as a property of its own or
has to be derived from several properties (gross production of a lease versus the
operator's equity share; emissions per vehicle kilometre versus per passenger
kilometre; metres versus feet): what the user chooses is the quantity, and how the
data set models it is the data set's decision. Includes a superproperty against one
of its subproperties, a classification scheme recorded as a separate property, and
a direct relation against its historised (reified) counterpart.

Examples. *"What did inpatient care at New York Presbyterian in Manhattan
cost?"* — list price, total payment or Medicare's share. *"How much oil did Shell
produce in the Gulf of Mexico in 2023?"* — everything the leases yielded, or
Shell's share of it.

Sources. "Column ambiguity" in Bhaskar et al. (2023). Vocabulary mismatch in
ontology-based data access: Xiao et al. (2018), *Ontology-based data access: a
survey*, IJCAI 2018.

### Locus `data` (ABox)

#### `value`

Definition. Which instances or values are meant. The schema is fixed; the
selection differs. The candidates are visible only in the instances, not in the
schema: a system can detect the ambiguity only by looking into the data. Covers
(a) several entities under one name ("Vy" is three rail companies; one Duke
hospital or the four sharing the name), (b) a status or category boundary drawn
over a code list ("installed" — with or without temporarily decommissioned units;
"rural" — with or without its subdivisions), (c) picking one instance out of
several ("my stay" — four admissions on record), (d) a measure or indicator that
the data set files as a code-list value rather than as a property (Eurostat units,
LCA indicators).

Whether the value is stored as an IRI or as a literal is a modelling decision of
the data set and does not change the type.

Examples.

- *Entity named in the question:* *"How many routes does Vy operate in Norway?"* —
  the schema only has `gtfs:Agency` with `foaf:name`; the data hold three agencies
  named exactly "Vy" (19, 3 and 1 routes) and three more with "Vy" as a name
  prefix. Depending on which are meant: 19, 23 or 60 routes.
- *Code-list value:* *"How many hospitals are owned by financial investors?"* — the
  schema only has `m:ownerCategory`; the data hold the codes `PRIVATE_EQUITY`,
  `INVESTMENT_FIRM`, `FINANCIAL_INSTITUTION` and `HOLDING_COMPANY`. Depending on
  which of them count: 41, 244, 394 or 1,019 hospitals.

Sources. Entity references as an ambiguity class in Min et al. (2020), *AmbigQA:
Answering ambiguous open-domain questions*, EMNLP 2020; "Ambiguous Values Within
Columns" in Dong et al. (2025), PRACTIQ.
Entity linking: Shen, Wang & Han (2015), *Entity linking with a knowledge base:
issues, techniques, and solutions*, IEEE TKDE 27(2).

### Answer form

Definition. How the answer is returned when the question does not say: whether
an entity comes back as its identifier or its name, which value columns accompany
it, and whether a list comes back as rows. The intended data are the same; the
result set differs in shape. Because the benchmark expects exactly one result set
per question, a shape the question leaves open is a choice like any other: the
system asks, it does not decide silently.

A block records the answer form in `answer` (`form: open | fixed`, see
`blocks/BLOCKS_SPEC.md`). The intent returns each entity in one form for the
whole block: its name if every result has one and the names tell the results
apart, otherwise its identifier (for example when several results share a generic
name such as "Kraftwerk").

Not answer form:

- *The unit of a number in the answer.* A number is answered in the unit the data
  hold unless the question names one. An unnamed unit in a condition of the
  question ("heavier than 400") changes which data match and is the frame
  phenomenon `MSU`.
- *Which entities or values are meant* (operating company or group, one per route
  or one for all routes, a whole-field total or its national shares): these change
  the content of the answer and belong to the types above.

Example. *"Which companies operate wind turbines in the Cuxhaven area?"* — the
operators can be returned as register entries or as names, with or without the
number of turbines each runs. The intent returns one row per operator with its
name.

## 4. Data-axis types as changes of the intent query

Every alternative reading on the data axis is a query that differs from the
intent query by one kind of change. The kind of change is the type; nothing is
inferred from the wording.

Formally. Let *Q* be the intent query, seen as a structure (prefixes,
projection, a graph pattern of triples, filters and nested groups, and solution
modifiers). A reading *r* on the data axis is obtained by one operation *op* with
arguments, *r* = *op*(*Q*, *args*), and its type is type(*op*). A data axis is
admissible only if every alternative is a single operation and all alternatives of
the axis have the same type. The operations are defined on the query structure —
which triples exist, what they connect, which constants and keys they carry — and
not on the query text, so they apply to any SPARQL SELECT query regardless of
formatting or nesting. The same definitions transfer to SQL with table, column,
WHERE condition and GROUP BY key as the structural elements.

| Operation | What it changes | Type |
|---|---|---|
| `endpoint` | the endpoint (the query is rewritten in the other vocabulary) | vocabulary/source |
| `replace_class` | one class for another; dependent property renames may follow | vocabulary/class |
| `count_entity` | which variable is counted, of another class; helper triples added or dropped | vocabulary/class |
| `distinct_by` | the key that decides what counts as one, where the intended kind is not a class of its own; key triples added or dropped | vocabulary/class |
| `replace_relation` | one predicate for another, a path, or a reified sub-pattern | vocabulary/property |
| `replace_quantity` | the computed value expression; triples added or removed for it | vocabulary/property |
| `replace_value` | one constant for another | data/value |
| `widen_value` / `narrow_value` | a constant for a set of constants (FILTER IN, CONTAINS) or back | data/value |
| `replace_filter` / `remove_filter` / `add_filter` | a selection condition changed, dropped or added (including an existence join that only restricts the answer set) | data/value |
| `replace_selection` | the anchor of the answer entity swapped where the same things cannot be named otherwise (number vs. name) | data/value |
| `select_instance` | one instance instead of all (ORDER BY … LIMIT 1) | data/value |

Frame readings are not restricted to one operation: their structure differs from
the intent's as the phenomenon requires.

Rules that follow from this:

- One alternative, one change. An alternative that needs two kinds of change
  belongs to two axes (the data axis and a further aspect, see
  `blocks/BLOCKS_SPEC.md`), each resolved on its own.
- Every alternative of one axis has the same type. If two alternatives would
  need different operations, the axis is not one decision.
- The intent query is the base. Alternatives are written by changing the
  intent. Anchor entities are written the same way in every reading, so that the
  change shows only the difference in meaning.
- Dependent changes are part of the operation, not a second change: a class
  swap that carries its own quantity property, a widening that turns a single value
  into a sum, a relation swap that needs an intermediate node or another
  vocabulary, a weighted sum that needs every join row instead of the intent's
  DISTINCT subquery.

## 5. Where the classification is stored

Each block records the frame phenomenon in `frame.phenomenon` and the data axis in
`data.locus` and `data.type`; further aspects carry their own `locus` and `type`.
Every alternative reading stores its own SPARQL query and its measured result,
which differs from the intent's. The field definitions are in
`blocks/BLOCKS_SPEC.md`.
