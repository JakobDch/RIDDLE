# RIDDLE baseline

The baseline agent, the simulated user and the evaluation of RIDDLE (Sect. 6 and 7 of the paper).

- Baseline agent (`riddle_baseline/agent.py`, `agent_tools.py`): a single LLM agent that answers a question
  by calling tools, without further agents for planning or checking. Its system prompt is the task statement
  of the benchmark (`blocks/task_statement.md`, word for word) followed by the budget of the run. Its tools:
  `list_endpoints`, `find_endpoints` and `read_endpoint` read the catalogue; `find_classes`, `read_class`,
  `find_properties` and `find_path` explore the schema of one endpoint; `find_values` and `search_entities`
  look up data values; `run_sparql` runs any query (also on the catalogue, as endpoint `catalog`);
  `ask_user` asks the user one clarification question with options; `submit_answer` ends the run with the
  query and the endpoint. The search tools order their candidates by embedding similarity
  (`text-embedding-3-large`) and show them without scores (ranker `baseline`).
- Simulated user (`riddle_baseline/benchmark/axis_user.py`, `llm_axis.py`): for each clarification question
  an LLM (DeepSeek in the paper) decides which aspects of the question it asks about and which reading each
  offered option describes; the reply follows from these two decisions by fixed rules (the text of the option
  that describes the intended reading, the value of a vague measure, "None of these is what I mean.",
  "I'm afraid I can't help you with that.", or, after six questions, "I have no time for further questions.
  Please go on with what you have.").
- Evaluation (`riddle_baseline/benchmark/block_scoring.py`, `weights.py`, `paper_results.py`): the endpoint
  score, the aspect score, the reading score, the share of runs with an off-topic question and the
  column-wise F1 score against the intended data and against every other reading, the weighted aspect and
  reading scores (Sect. 6.2, `docs/SCORES.md`), and the tables, numbers and figures of Sect. 7.

Limits of a run, as in the paper: one million LLM tokens; the user answers at most six questions; the working
phase also ends when the model has made the same tool call with the same arguments five times; a run that
ends without an answer gets one more turn in which the model can only submit.

## Layout

```
riddle_baseline/
  agent.py, agent_tools.py   the agent loop and its tools
  catalog.py                 the DCAT catalogue; which schema family describes an endpoint
  schema.py                  class semantic models: classes, properties, paths
  dataspace.py, entities.py  SPARQL access, entity search
  users.py                   who answers ask_user (AutoProxy, HumanProxy)
  rankers/                   ranker contract; embedding ranker; the baseline ranker without scores
  schema_build.py, schema_sql.py   builder of the class semantic models (scripts/build_csm.py)
  benchmark/
    blocks.py                blocks.yaml as runnable cells (AA, AR, RA, RR, U)
    axis_user.py, llm_axis.py  the simulated user
    block_scoring.py, evaluation.py, weights.py   scores of one run, weights from the ratings
    cells_run.py             batch runs on the cells, summaries
    infrastructure.py        keeps outages of the data space out of the results
    paper_results.py         scores, tables and figures of the paper from stored runs
    endpoints.py, llm.py     endpoint registry, chat models
scripts/build_csm.py         builds the class semantic models
scripts/results_readme.py    writes ../results/README.md and its figures from stored runs
data/                        csm_comment_edits.json (input of the builder);
                             datasets/<FAMILY>/class_semantic_models/ (the models used in the paper runs)
tests/                       offline unit tests
```

## Install

Python 3.11 or later.

```bash
cd baseline
pip install -e ".[plots,sql,dev]"        # or install the dependencies of pyproject.toml and run from baseline/
```

`langchain-anthropic` and `langchain-ollama` (extras `anthropic`, `ollama`) are needed only for models of
these providers.

## Configuration

Settings are environment variables; a `.env` file in the working directory or above is read as well.

| Variable | Default | Meaning |
|---|---|---|
| `DEEPSEEK_API_KEY` | | agent model `deepseek-chat` and the simulated user |
| `OPENAI_API_KEY` | | embeddings of the search tools; agent models of OpenAI |
| `OPENAI_API_KEY_FALLBACK` | off | optional: a second OpenAI key that takes over, for the rest of the process, once OpenAI says the budget of `OPENAI_API_KEY` is used up (GPT-6.x agent models and embeddings); a run records which key served it by label (`primary`, `fallback`) |
| `OPENROUTER_API_KEY` | | agent models `openrouter/<model>` |
| `OPENROUTER_PROVIDER` | | the one OpenRouter provider every request goes to, e.g. `cerebras/fp16` |
| `ANTHROPIC_API_KEY`, `OLLAMA_BASE_URL` | | other providers |
| `RIDDLE_AGENT_MODEL` | `deepseek-chat` | agent model when `--model` is not given |
| `RIDDLE_SIMULATED_USER` | `deepseek-chat` | model of the simulated user |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-large` | embedding model of the search tools |
| `RIDDLE_ROOT` | the directory above `baseline/` | the RIDDLE repository: `catalog/endpoints_catalog.ttl`, `blocks/blocks.yaml`, `blocks/task_statement.md`, `endpoints/endpoints.tsv` |
| `RIDDLE_PUBLIC_IDS` | `<RIDDLE_ROOT>/catalog/endpoint_public_ids.json` | benchmark name of every endpoint (as in `blocks.yaml`) -> the identifier the catalogue shows (`{"ids": {"eia860__aes": "ep17", ...}}`) |
| `RIDDLE_PORT_MAP` | | optional JSON port map instead of catalogue and `endpoints.tsv` |
| `RIDDLE_DATA_DIR` | `baseline/data` | class semantic models (`datasets/`), embedding cache (`cache/`), builds (`csm_build/`) |
| `RIDDLE_RUN_TOKEN_CAP` | `1000000` | LLM tokens per run (0: no cap) |
| `RIDDLE_RUN_TIMEOUT_SECONDS` | none | wall-clock cap per run |
| `RIDDLE_USER_QUESTION_LIMIT` | `6` | questions the simulated user answers per run |
| `RIDDLE_SERVER_MEMORY_COMMAND`, `RIDDLE_SERVER_MIN_MEMORY_GB` | off, 30 | optional: a command that prints `/proc/meminfo` of the machine of the data space; a run waits until enough memory is free |
| `RIDDLE_SERVER_BUSY_COMMAND` | off | optional: a command that prints the number of running database queries; a run waits until it is 0 |
| `RIDDLE_QUERY_SLOTS_DIR` | off | optional: a directory shared by batches that run side by side on one machine; a query that hits its time limit or finds no free connection while another batch queries is run again alone, and the run records it (`queries_run_alone`); a file `QUIET_MAX_WAIT` in it (seconds) caps the wait for quiet databases before a run |
| `RIDDLE_BUILD_DB_HOST`, `_PORT`, `_USER`, `_PASSWORD` | | PostgreSQL with the source databases, for `scripts/build_csm.py --from-database` |

The endpoints are reached at the URLs of the catalogue (`127.0.0.1` and the ports of
`endpoints/endpoints.tsv`). The agent sees only the catalogue identifiers; the blocks and the scores use the
benchmark names, and `endpoint_public_ids.json` translates between the two. Without that file, every
submitted endpoint counts as wrong.

## Prerequisites

1. The data space. Start all endpoints as described in the README of the repository
   (`python scripts/setup.py db`, `python scripts/setup.py up`). A run checks before it starts that the endpoints
   of its cell answer; a run that meets an outage (database restart, endpoint down, model API gone) is kept
   under `invalid/` and repeated, up to three times.
2. The class semantic models. The schema tools read one Turtle file per class from
   `<RIDDLE_DATA_DIR>/datasets/<FAMILY>/class_semantic_models/`. They are built from the mappings and ontologies
   in `endpoints/` and the source databases (every statement of a model is shown by a row of the database, a
   *witness*):

   ```bash
   export RIDDLE_BUILD_DB_HOST=127.0.0.1 RIDDLE_BUILD_DB_PORT=5432 RIDDLE_BUILD_DB_USER=... RIDDLE_BUILD_DB_PASSWORD=...
   python scripts/build_csm.py --from-database      # all families; --only NPD EIA860 for some
   python scripts/build_csm.py --install            # copy them to data/datasets/
   python scripts/build_csm.py --verify-witnesses   # optional: confirm every witness at its endpoint
   ```

   The models used in the paper runs are included in `data/datasets/` (all families), so the build is only
   needed after a change of a mapping or ontology. Each batch run records a checksum of all models in its
   `manifest.json`.

## Running the baseline on all blocks

One run per cell type; `--out` is `<run root>/<cell type>`, the layout that `paper_results` reads. Runs are
resumable: a cell whose result is stored is skipped.

```bash
ROOT=eval_results/deepseek_r1
for T in U RR RA AR AA; do
  python -m riddle_baseline.benchmark.cells_run run --cell $T --model deepseek-chat --out $ROOT/$T
done
```

The models of the paper:

| Model | `--model` | further settings |
|---|---|---|
| DeepSeek-V4.1-Flash | `deepseek-chat` | `DEEPSEEK_API_KEY` |
| Qwen3.8-27B | `openrouter/qwen/qwen3.8-27b` | `OPENROUTER_API_KEY`, `OPENROUTER_PROVIDER=cerebras/fp16` |
| GPT-6.2 Sol | `gpt-6.2-sol` | `OPENAI_API_KEY` (Responses API, reasoning effort `medium`, no temperature) |

The agent's temperature is 0.1 where the model takes one; the simulated user runs at temperature 0. Each model
answers each question three times (three run roots). Further options of `run`: `--ids <cell id> ...` (single
cells, e.g. `blk_adventureworks_reseller_threshold.AA`), `--sample N --seed S`, `--token-cap`, `--timeout`,
`--selectors <model> ...` (several simulated users; every question is also judged by the others without
answering).

Each run is stored as `<out>/<model>__baseline/<simulated user>/<cell id>.json`: the cell, the configuration,
every event (LLM turns, tool calls and results, questions with options, the decisions of the simulated user),
the transcript as the model saw it, the final answer and the score. `manifest.json` holds the system prompt,
the limits and checksums of the inputs.

```bash
python -m riddle_baseline.benchmark.cells_run summary $ROOT/AA/deepseek-chat__baseline
python -m riddle_baseline.benchmark.cells_run summary $ROOT/AA/deepseek-chat__baseline --ratings ../ratings/analysis.json
```

## Computing the scores of the paper

`paper_results` computes all scores of Sect. 6.2 from the stored runs, without network access (the decisions of
the simulated user are stored with every question): per model and cell type the aspect score and the reading
score over all aspects and the endpoint score and F1 as mean over cells (each cell averaged over its
repetitions), with 95 % bootstrap intervals, the weighted aspect and reading scores, the outcome of the runs on
questions with aspects, the scores per ambiguity category and on federated questions, and the causes of the
runs without the intended data.

```bash
cp paper_runs.example.json eval_results/paper_runs.json      # set the run roots and the ratings
python -m riddle_baseline.benchmark.paper_results --config eval_results/paper_runs.json
python scripts/results_readme.py --config eval_results/paper_runs.json --out ../results
```

Paths in the configuration are relative to the configuration file.

`ratings` is the analysis of the annotators' ratings (`ratings/analysis.json` of this repository, described in
`ratings/README.md`): a JSON file whose `rows` hold one entry per block, aspect
(`passage`) and cell with the pooled distribution `pooled`, the reading ids in the order of `pooled`
(`readings`) and the ambiguity `ambiguity`. Outputs go to `<paper>/generated/` (`results_table.tex`,
`results_failures.tex`, `results_numbers.tex`, `results_summary.md`) and `<paper>/figures/`
(`results_scores.pdf`, `results_outcomes.pdf`, `results_categories.pdf`, `results_federation.pdf`).

## Use as a library

```python
import asyncio
from riddle_baseline import SingleAgent, SchemaStore, build_agent_llm, build_ranker
from riddle_baseline.benchmark.axis_user import AxisUserProxy
from riddle_baseline.benchmark.blocks import get_cell
from riddle_baseline.benchmark.cells_run import task_statement

cell = get_cell("blk_adventureworks_reseller_threshold.AA")
agent = SingleAgent(build_agent_llm("deepseek-chat"), build_ranker("baseline"), SchemaStore(),
                    task_statement=task_statement())
result = asyncio.run(agent.run(cell.nl, AxisUserProxy(cell)))
result["final"], result["clarifications"]
```

`AutoProxy` (nobody answers) and `HumanProxy` (a person answers through a queue) can take the place of the
simulated user; the agent cannot tell them apart.

## Tests

```bash
cd baseline
python -m pytest
```

The tests run offline on a small synthetic data space.
