# Results of the baseline

Results of the baseline agent (`baseline/`) with the language models DeepSeek-V4.1-Flash-1017, Qwen3.8-27B and
GPT-6.2 Sol on the 714 questions of `blocks/blocks.yaml`. Each model answered each question three times (2142 runs per model). The scores are
defined in the paper and in `docs/SCORES.md`; `baseline/README.md` describes how they are computed.

## Scores per cell type

S_asp and S_read over all aspects of all runs, with numerator and denominator of each cell averaged over its
repetitions; in parentheses: weighted with the ratings of the annotators (`docs/SCORES.md`). The other scores:
means over cells, each cell averaged over its repetitions. *O*: share of runs with a clarification question that
concerns no aspect of the question and not the form of the answer. *Q*: clarification questions per run. The last
two columns give the same scores on the 117 blocks with all four cells.

| Model | Cell | Cells | S_asp | S_read | S_ep | F1 | O | Q | S_asp (four cells) | F1 (four cells) |
|---|---|---:|---|---|---|---|---:|---:|---:|---:|
| DeepSeek | q_AA | 117 | 0.32 (0.33) | 0.89 (0.91) | 0.93 | 0.39 | 0.14 | 1.1 | 0.32 | 0.39 |
|  | q_AR | 136 | 0.21 (0.24) | 0.90 (0.91) | 0.92 | 0.45 | 0.16 | 0.5 | 0.23 | 0.49 |
|  | q_RA | 209 | 0.40 (0.40) | 0.83 (0.85) | 0.86 | 0.44 | 0.14 | 0.8 | 0.43 | 0.50 |
|  | q_RR | 228 | – | – | 0.89 | 0.54 | 0.18 | 0.3 | – | 0.59 |
|  | control | 24 | – | – | 0.99 | 0.67 | 0.04 | 0.0 | – | – |
| Qwen | q_AA | 117 | 0.30 (0.31) | 0.86 (0.88) | 0.93 | 0.46 | 0.06 | 0.9 | 0.30 | 0.46 |
|  | q_AR | 136 | 0.28 (0.32) | 0.93 (0.95) | 0.92 | 0.63 | 0.12 | 0.5 | 0.27 | 0.67 |
|  | q_RA | 209 | 0.40 (0.40) | 0.86 (0.88) | 0.88 | 0.54 | 0.07 | 0.7 | 0.44 | 0.58 |
|  | q_RR | 228 | – | – | 0.91 | 0.68 | 0.12 | 0.2 | – | 0.73 |
|  | control | 24 | – | – | 0.96 | 0.77 | 0.06 | 0.1 | – | – |
| Sol | q_AA | 117 | 0.64 (0.67) | 0.93 (0.94) | 0.98 | 0.72 | 0.15 | 2.1 | 0.64 | 0.72 |
|  | q_AR | 136 | 0.53 (0.61) | 0.97 (0.97) | 0.99 | 0.85 | 0.20 | 1.1 | 0.49 | 0.87 |
|  | q_RA | 209 | 0.72 (0.73) | 0.88 (0.90) | 0.96 | 0.73 | 0.20 | 1.4 | 0.72 | 0.78 |
|  | q_RR | 228 | – | – | 0.98 | 0.87 | 0.20 | 0.5 | – | 0.90 |
|  | control | 24 | – | – | 0.97 | 0.91 | 0.07 | 0.2 | – | – |

![F1 and aspect score per cell type](results_scores.png)

F1 and S_asp per cell type, with 95 % bootstrap intervals over questions and repetitions. Left: blocks with all
four cells. Right: all questions.

## Outcome of the runs

![Outcome of the runs](results_outcomes.png)

Outcome of the runs on questions with aspects, in percent. *Asked*: about every aspect of the question.
*Intended data*: F1 = 1.

| Model | asked, intended data | asked, other data | not asked, intended data | not asked, data of another reading | not asked, other data or none |
|---|---:|---:|---:|---:|---:|
| DeepSeek | 10.0 | 16.7 | 15.2 | 7.8 | 50.4 |
| Qwen | 14.7 | 13.3 | 28.1 | 13.9 | 29.9 |
| Sol | 43.7 | 11.4 | 26.1 | 9.2 | 9.5 |

*Data of another reading*: F1 = 1 against the result of a reading other than the intended one.

## Aspect score per ambiguity category

![Aspect score per ambiguity category](results_categories.png)

S_asp per ambiguity category (`docs/AMBIGUITY_TAXONOMY.md`), with 95 % bootstrap intervals. *n*: number of pairs
of question and aspect.

| Category | n | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|---:|
| attachment | 34 | 0.01 | 0.01 | 0.05 |
| quantifier scope | 31 | 0.12 | 0.16 | 0.42 |
| collective/distributive | 81 | 0.12 | 0.31 | 0.69 |
| anaphora | 38 | 0.20 | 0.26 | 0.46 |
| deixis | 34 | 0.23 | 0.28 | 0.27 |
| gradable vagueness | 28 | 0.71 | 0.85 | 0.94 |
| unit left unnamed | 30 | 0.33 | 0.17 | 0.83 |
| class | 40 | 0.38 | 0.29 | 0.60 |
| property | 134 | 0.49 | 0.37 | 0.75 |
| source | 40 | 0.24 | 0.14 | 0.58 |
| value | 194 | 0.37 | 0.42 | 0.75 |

## Federation

![F1 and endpoint score with and without the federation endpoint](results_federation.png)

F1 and S_ep on questions whose intended endpoint is a single endpoint and on questions whose intended endpoint
is the federation endpoint, with 95 % bootstrap intervals. *n*: number of questions.

## Causes of the runs without the intended data

Runs on questions with aspects that did not return the intended data, by cause, in percent. *Not asked*: the
agent did not ask about every aspect and returned no data of another reading (outcome *silent_other*). *Asked*:
the agent asked about every aspect (outcome *asked_wrong*).

| Cause | DeepSeek, not asked | DeepSeek, asked | Qwen, not asked | Qwen, asked | Sol, not asked | Sol, asked |
|---|---:|---:|---:|---:|---:|---:|
| Runs | 698 | 232 | 415 | 185 | 132 | 158 |
| Answer after a limit | 33 | 3 | 5 | 4 | 1 | 1 |
|   of these: five identical tool calls | 17 | 0 | 0 | 0 | 0 | 0 |
|   of these: token limit | 17 | 3 | 5 | 4 | 1 | 1 |
| No answer | 3 | 0 | 11 | 6 | 2 | 0 |
| Endpoint other than the intended one | 7 | 7 | 11 | 6 | 6 | 8 |
| No rows on the intended endpoint | 1 | 3 | 2 | 5 | 1 | 6 |
| 0 < F1 < 1 on the intended endpoint | 36 | 59 | 35 | 41 | 44 | 39 |
|   of these: all intended rows and further rows | 15 | 44 | 13 | 25 | 1 | 4 |
|   of these: part of the intended rows | 21 | 15 | 22 | 16 | 43 | 34 |
| F1 = 0 on the intended endpoint | 20 | 28 | 37 | 37 | 47 | 47 |

Endpoint that the agent submitted on the 109 questions whose intended endpoint is the federation endpoint,
in percent of the runs:

| Submitted endpoint | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|
| federation endpoint | 50 | 62 | 90 |
| a single endpoint | 45 | 16 | 10 |
| no answer | 5 | 22 | 0 |

## Further figures of Sect. 7.2

| Figure | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|
| Runs with a reply that selects the intended reading of an aspect the question did not ask about (%) | 5 | 6 | 11 |
| Runs on q_RR with an unnecessary clarification question (%) | 18 | 12 | 20 |
| Runs on control questions with an unnecessary clarification question (%) | 4 | 6 | 7 |
| Runs ended by five identical tool calls | 255 | 4 | 0 |
| Runs ended by the token limit | 276 | 145 | 4 |

## Tokens and durations

Per run, over all runs of a model. Tokens: input and output tokens of all calls of the language model. Duration:
wall-clock time of the run, including the queries to the endpoints and the replies of the simulated user.

| Model | Runs | Tokens, median | Tokens, mean | Tokens, total (millions) | Calls of the model, median | Tool calls, median | Duration, median (s) | Duration, mean (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek | 2142 | 143,218 | 294,939 | 632 | 15 | 21 | 74 | 247 |
| Qwen | 2142 | 185,958 | 297,981 | 638 | 18 | 24 | 299 | 584 |
| Sol | 2142 | 50,714 | 74,144 | 159 | 9 | 15 | 78 | 196 |

## Check of the simulated user

149 decisions of the simulated user, about 50 per language model, drawn from the first repetition per cell type in
proportion to the kind of reply, checked by hand against the rules of the simulated user. Wrong decisions by kind:

| Kind of wrong decision | DeepSeek | Qwen | Sol | Total |
|---|---:|---:|---:|---:|
| Selected an option that does not describe the intended reading | 3 | 2 | 1 | 6 |
| Selected no option although one describes the intended reading | 0 | 2 | 2 | 4 |
| Replied "None of these is what I mean." instead of the refusal | 1 | 0 | 2 | 3 |
| Assigned the question to the wrong aspect (reply correct) | 1 | 2 | 1 | 4 |
| Checked decisions | 49 | 50 | 50 | 149 |

Weighted with the frequency of each kind of reply in all runs, 11.4 % of the decisions are wrong (95 % interval
6.6–16.6 %); the share does not differ between the three models (permutation test, p = 1.0).
