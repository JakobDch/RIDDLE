# Results of the baseline

Results of the baseline agent (`baseline/`) with the language models DeepSeek-V4.1-Flash-1017, Qwen3.8-27B and
GPT-6.2 Sol on the 714 questions of `blocks/blocks.yaml`. Each model answered each question three times (2142 runs per model). The scores are
defined in the paper and in `docs/SCORES.md`; `baseline/README.md` describes how they are computed.

## Scores per cell type

Means over cells, each cell averaged over its repetitions. In parentheses: weighted with the ratings of the
annotators (`docs/SCORES.md`). *O*: share of runs with a clarification question that concerns no aspect of the
question and not the form of the answer. *Q*: clarification questions per run. The last two columns give the same
scores on the 117 blocks with all four cells.

| Model | Cell | Cells | S_asp | S_read | S_ep | F1 | O | Q | S_asp (four cells) | F1 (four cells) |
|---|---|---:|---|---|---|---|---:|---:|---:|---:|
| DeepSeek | q_AA | 117 | 0.35 (0.37) | 0.91 (0.92) | 0.91 (0.92) | 0.39 (0.37) | 0.14 | 1.1 | 0.35 | 0.39 |
|  | q_AR | 136 | 0.22 (0.22) | 0.91 (0.91) | 0.94 (0.94) | 0.47 (0.44) | 0.22 | 0.6 | 0.23 | 0.51 |
|  | q_RA | 209 | 0.43 (0.44) | 0.85 (0.85) | 0.87 (0.87) | 0.45 (0.46) | 0.15 | 0.8 | 0.47 | 0.51 |
|  | q_RR | 228 | – | – | 0.89 | 0.54 | 0.20 | 0.3 | – | 0.57 |
|  | control | 24 | – | – | 0.99 | 0.67 | 0.04 | 0.0 | – | – |
| Qwen | q_AA | 117 | 0.33 (0.35) | 0.86 (0.86) | 0.94 (0.94) | 0.47 (0.47) | 0.07 | 1.0 | 0.33 | 0.47 |
|  | q_AR | 136 | 0.29 (0.29) | 0.92 (0.92) | 0.93 (0.93) | 0.62 (0.60) | 0.12 | 0.5 | 0.28 | 0.67 |
|  | q_RA | 209 | 0.40 (0.40) | 0.86 (0.86) | 0.88 (0.89) | 0.53 (0.52) | 0.08 | 0.6 | 0.43 | 0.58 |
|  | q_RR | 228 | – | – | 0.90 | 0.66 | 0.14 | 0.2 | – | 0.72 |
|  | control | 24 | – | – | 0.96 | 0.77 | 0.06 | 0.1 | – | – |
| Sol | q_AA | 117 | 0.63 (0.64) | 0.93 (0.93) | 0.97 (0.97) | 0.70 (0.69) | 0.20 | 2.0 | 0.63 | 0.70 |
|  | q_AR | 136 | 0.53 (0.55) | 0.95 (0.95) | 0.99 (0.99) | 0.84 (0.83) | 0.25 | 1.2 | 0.51 | 0.86 |
|  | q_RA | 209 | 0.73 (0.73) | 0.88 (0.89) | 0.95 (0.96) | 0.72 (0.70) | 0.25 | 1.5 | 0.73 | 0.77 |
|  | q_RR | 228 | – | – | 0.98 | 0.85 | 0.28 | 0.6 | – | 0.88 |
|  | control | 24 | – | – | 0.97 | 0.89 | 0.08 | 0.2 | – | – |

![F1 and aspect score per cell type](results_scores.png)

F1 and S_asp per cell type, with 95 % bootstrap intervals over questions and repetitions. Left: blocks with all
four cells. Right: all questions.

## Outcome of the runs

![Outcome of the runs](results_outcomes.png)

Outcome of the runs on questions with aspects, in percent. *Asked*: about every aspect of the question.
*Intended data*: F1 = 1.

| Model | asked, intended data | asked, other data | not asked, intended data | not asked, data of another reading | not asked, other data or none |
|---|---:|---:|---:|---:|---:|
| DeepSeek | 11.6 | 16.7 | 13.9 | 7.6 | 50.2 |
| Qwen | 15.2 | 13.6 | 27.3 | 14.1 | 29.9 |
| Sol | 42.9 | 13.1 | 25.2 | 9.1 | 9.7 |

*Data of another reading*: F1 = 1 against the result of a reading other than the intended one.

## Aspect score per ambiguity category

![Aspect score per ambiguity category](results_categories.png)

S_asp per ambiguity category (`docs/AMBIGUITY_TAXONOMY.md`), with 95 % bootstrap intervals. *n*: number of pairs
of question and aspect.

| Category | n | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|---:|
| attachment | 34 | 0.01 | 0.01 | 0.05 |
| quantifier scope | 31 | 0.12 | 0.15 | 0.42 |
| collective/distributive | 79 | 0.15 | 0.32 | 0.71 |
| anaphora | 38 | 0.20 | 0.30 | 0.44 |
| deixis | 34 | 0.25 | 0.27 | 0.26 |
| gradable vagueness | 28 | 0.74 | 0.85 | 0.94 |
| unit left unnamed | 30 | 0.33 | 0.17 | 0.84 |
| class | 38 | 0.37 | 0.32 | 0.62 |
| property | 131 | 0.51 | 0.37 | 0.76 |
| source | 37 | 0.24 | 0.16 | 0.61 |
| value | 179 | 0.40 | 0.42 | 0.73 |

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
| Runs | 696 | 231 | 414 | 189 | 135 | 182 |
| Answer after a limit | 31 | 3 | 5 | 5 | 1 | 1 |
|   of these: five identical tool calls | 17 | 0 | 0 | 0 | 0 | 0 |
|   of these: token limit | 15 | 3 | 4 | 5 | 1 | 1 |
| No answer | 3 | 0 | 10 | 6 | 1 | 0 |
| Endpoint other than the intended one | 7 | 6 | 10 | 6 | 7 | 9 |
| No rows on the intended endpoint | 1 | 3 | 2 | 5 | 3 | 4 |
| 0 < F1 < 1 on the intended endpoint | 37 | 61 | 35 | 42 | 41 | 37 |
|   of these: all intended rows and further rows | 15 | 46 | 14 | 26 | 1 | 4 |
|   of these: part of the intended rows | 22 | 15 | 21 | 16 | 39 | 33 |
| F1 = 0 on the intended endpoint | 20 | 26 | 38 | 35 | 47 | 48 |

Endpoint that the agent submitted on the 109 questions whose intended endpoint is the federation endpoint,
in percent of the runs:

| Submitted endpoint | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|
| federation endpoint | 53 | 63 | 88 |
| a single endpoint | 41 | 15 | 12 |
| no answer | 6 | 22 | 0 |

## Further figures of Sect. 7.2

| Figure | DeepSeek | Qwen | Sol |
|---|---:|---:|---:|
| Runs with a reply that selects the intended reading of an aspect the question did not ask about (%) | 5 | 5 | 11 |
| Runs on q_RR with an unnecessary clarification question (%) | 20 | 14 | 28 |
| Runs on control questions with an unnecessary clarification question (%) | 4 | 6 | 8 |
| Runs ended by five identical tool calls | 253 | 4 | 0 |
| Runs ended by the token limit | 247 | 147 | 5 |

## Tokens and durations

Per run, over all runs of a model. Tokens: input and output tokens of all calls of the language model. Duration:
wall-clock time of the run, including the queries to the endpoints and the replies of the simulated user.

| Model | Runs | Tokens, median | Tokens, mean | Tokens, total (millions) | Calls of the model, median | Tool calls, median | Duration, median (s) | Duration, mean (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek | 2142 | 138,738 | 285,506 | 612 | 15 | 21 | 79 | 251 |
| Qwen | 2142 | 183,186 | 299,815 | 642 | 18 | 24 | 315 | 589 |
| Sol | 2142 | 51,852 | 78,446 | 168 | 9 | 16 | 83 | 194 |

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
