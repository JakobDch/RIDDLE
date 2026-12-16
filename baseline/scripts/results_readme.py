"""Write results/README.md of the repository from the stored runs and convert the figures to PNG.

    python scripts/results_readme.py --config eval_results/paper_runs.json --out ../results

Run `python -m riddle_baseline.benchmark.paper_results` with the same configuration first: the figures are
the PDFs it writes to `<paper>/figures/`, converted with `pdftoppm` (poppler) at 160 dpi.
"""
import argparse
import collections
import glob
import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

from riddle_baseline.benchmark import paper_results as pr
from riddle_baseline.benchmark.blocks import load_cells

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True, type=Path)
ap.add_argument("--out", required=True, type=Path, help="folder for README.md and the PNG figures")
args = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
cfg = json.loads(args.config.read_text(encoding="utf-8"))
cfg_dir = args.config.parent


def resolve(p):
    q = Path(p)
    return q if q.is_absolute() else (cfg_dir / q).resolve()


ratings, info = pr.load_ratings(resolve(cfg["ratings"]), resolve(cfg.get("blocks_full") or "."),
                                resolve(cfg["analyze"]) if cfg.get("analyze") else None)
cells = {c.id: c for c in load_cells()}
models = []
for i, m in enumerate(cfg["models"]):
    runs = [r for rep, root in enumerate(m["runs"], 1)
            for r in pr.runs_of(resolve(root), m["key"], rep, cells, ratings, collections.Counter())]
    models.append(pr.Model(m["name"], m["key"], m.get("short") or m["key"],
                           pr.MODEL_COLOURS[i % len(pr.MODEL_COLOURS)], runs, len(m["runs"])))
table = {m.key: {ct: pr.scores(m, ct, ratings) for ct, _ in pr.CELL_TYPES} for m in models}
complete = pr.complete_blocks()
fmt = pr.fmt
LABEL = {"AA": "q_AA", "AR": "q_AR", "RA": "q_RA", "RR": "q_RR", "U": "control"}

out = []
w = out.append
reps = {m.short: m.reps for m in models}
w("# Results of the baseline\n")
w("Results of the baseline agent (`baseline/`) with the language models DeepSeek-V4.1-Flash-1017, Qwen3.8-27B and")
w(f"GPT-6.2 Sol on the {len(cells)} questions of `blocks/blocks.yaml`. Each model answered each question "
  f"{'three' if set(reps.values()) == {3} else reps} times ({len(models[0].runs)} runs per model). The scores are")
w("defined in the paper and in `docs/SCORES.md`; `baseline/README.md` describes how they are computed.\n")

w("## Scores per cell type\n")
w("S_asp and S_read over all aspects of all runs, with numerator and denominator of each cell averaged over its")
w("repetitions; in parentheses: weighted with the ratings of the annotators (`docs/SCORES.md`). The other scores:")
w("means over cells, each cell averaged over its repetitions. *O*: share of runs with a clarification question that")
w("concerns no aspect of the question and not the form of the answer. *Q*: clarification questions per run. The last")
w(f"two columns give the same scores on the {len(complete)} blocks with all four cells.\n")
w("| Model | Cell | Cells | S_asp | S_read | S_ep | F1 | O | Q | S_asp (four cells) | F1 (four cells) |")
w("|---|---|---:|---|---|---|---|---:|---:|---:|---:|")
for m in models:
    for j, (ct, _) in enumerate(pr.CELL_TYPES):
        s = table[m.key][ct]
        amb = ct in pr.AMBIGUOUS

        def both(a, b):
            if s.get(a) is None or s[a][0] is None:
                return "–"
            v = fmt(s[a][0])
            return v if b is None or s.get(b) is None or s[b][0] is None else f"{v} ({fmt(s[b][0])})"

        def four(attr):
            if attr == "found" and not amb:
                return "–"
            stat, key = (pr.group_ratio, "asp") if attr == "found" else (pr.group_stat, attr)
            mean = stat(m, key, lambda c: c.cell == ct and c.block_id in complete)[0]
            return "–" if mean is None else fmt(mean)

        w(f"| {m.short if j == 0 else ''} | {LABEL[ct]} | {s['cells']} | {both('found', 'found_w')} | "
          f"{both('readings', 'readings_w')} | {both('ep', 'ep_w' if amb else None)} | "
          f"{both('f1', 'f1_w' if amb else None)} | {fmt(s['off'][0])} | {fmt(s['q'][0], 1)} | {four('found')} | {four('f1')} |")
w("")
w("![F1 and aspect score per cell type](results_scores.png)\n")
w("F1 and S_asp per cell type, with 95 % bootstrap intervals over questions and repetitions. Left: blocks with all")
w("four cells. Right: all questions.\n")

w("## Outcome of the runs\n")
w("![Outcome of the runs](results_outcomes.png)\n")
w("Outcome of the runs on questions with aspects, in percent. *Asked*: about every aspect of the question.")
w("*Intended data*: F1 = 1.\n")
w("| Model | " + " | ".join(o[1] for o in pr.OUTCOMES) + " |")
w("|---|" + "---:|" * len(pr.OUTCOMES))
for m in models:
    amb = [r for r in m.runs if r.cell.cell in pr.AMBIGUOUS]
    w(f"| {m.short} | " + " | ".join(f"{100 * sum(1 for r in amb if r.outcome == k) / len(amb):.1f}"
                                     for k, *_ in pr.OUTCOMES) + " |")
w("")
w("*Data of another reading*: F1 = 1 against the result of a reading other than the intended one.\n")

w("## Aspect score per ambiguity category\n")
w("![Aspect score per ambiguity category](results_categories.png)\n")
w("S_asp per ambiguity category (`docs/AMBIGUITY_TAXONOMY.md`), with 95 % bootstrap intervals. *n*: number of pairs")
w("of question and aspect.\n")
cats = {m.short: pr.category_scores(m) for m in models}
names = list(next(iter(cats.values())))
w("| Category | n | " + " | ".join(m.short for m in models) + " |")
w("|---|---:|" + "---:|" * len(models))
for c in names:
    n = next(iter(cats.values()))[c][1]
    w(f"| {pr.CATEGORY_NAMES[c]} | {n // models[0].reps} | " + " | ".join(fmt(cats[m.short][c][0]) for m in models) + " |")
w("")

w("## Federation\n")
w("![F1 and endpoint score with and without the federation endpoint](results_federation.png)\n")
w("F1 and S_ep on questions whose intended endpoint is a single endpoint and on questions whose intended endpoint")
w("is the federation endpoint, with 95 % bootstrap intervals. *n*: number of questions.\n")

w("## Causes of the runs without the intended data\n")
w("Runs on questions with aspects that did not return the intended data, by cause, in percent. *Not asked*: the")
w("agent did not ask about every aspect and returned no data of another reading (outcome *silent_other*). *Asked*:")
w("the agent asked about every aspect (outcome *asked_wrong*).\n")
groups = {m.key: ([r for r in m.runs if r.outcome == "silent_other"],
                  [r for r in m.runs if r.outcome == "asked_wrong"]) for m in models}


def pct(rs, keep):
    return f"{100 * sum(1 for r in rs if keep(r)) / len(rs):.0f}" if rs else "–"


rows = [("Answer after a limit", lambda r: r.failure == "limit"),
        ("  of these: five identical tool calls", lambda r: r.failure == "limit" and r.stop_reason == "repeated_call"),
        ("  of these: token limit", lambda r: r.failure == "limit" and r.stop_reason == "token_cap"),
        ("No answer", lambda r: r.failure == "none"),
        ("Endpoint other than the intended one", lambda r: r.failure == "endpoint"),
        ("No rows on the intended endpoint", lambda r: r.failure == "empty"),
        ("0 < F1 < 1 on the intended endpoint", lambda r: r.failure == "partial"),
        ("  of these: all intended rows and further rows", lambda r: r.failure == "partial" and (r.recall or 0) >= 1),
        ("  of these: part of the intended rows", lambda r: r.failure == "partial" and (r.recall or 0) < 1),
        ("F1 = 0 on the intended endpoint", lambda r: r.failure == "zero")]
w("| Cause | " + " | ".join(f"{m.short}, not asked | {m.short}, asked" for m in models) + " |")
w("|---|" + "---:|---:|" * len(models))
w("| Runs | " + " | ".join(f"{len(groups[m.key][0])} | {len(groups[m.key][1])}" for m in models) + " |")
for label, keep in rows:
    w(f"| {label} | " + " | ".join(f"{pct(groups[m.key][0], keep)} | {pct(groups[m.key][1], keep)}" for m in models) + " |")
w("")
fed = {m.key: [r for r in m.runs if r.chosen is not None] for m in models}
nfed = len(fed[models[0].key]) // models[0].reps
w(f"Endpoint that the agent submitted on the {nfed} questions whose intended endpoint is the federation endpoint,")
w("in percent of the runs:\n")
w("| Submitted endpoint | " + " | ".join(m.short for m in models) + " |")
w("|---|" + "---:|" * len(models))
for label, keep in (("federation endpoint", lambda r: r.chosen == "federation"),
                    ("a single endpoint", lambda r: r.chosen in ("reading_source", "other")),
                    ("no answer", lambda r: r.chosen == "none")):
    w(f"| {label} | " + " | ".join(pct(fed[m.key], keep) for m in models) + " |")
w("")

w("## Further figures of Sect. 7.2\n")


def cross_aspect(m):
    total = hit = 0
    for root in next(x for x in cfg["models"] if x["key"] == m.key)["runs"]:
        for f in glob.glob(str(resolve(root) / "*/*/*/*.json")):
            if f.endswith("manifest.json"):
                continue
            d = json.load(open(f, encoding="utf-8"))
            total += 1
            for c in d.get("clarifications") or []:
                rec = c.get("record") or {}
                if (rec.get("kind") == "axis_selector" and rec.get("reply") == "answer"
                        and set(rec.get("settled") or []) - set(rec.get("axes") or []) and not rec.get("values")):
                    hit += 1
                    break
    return 100 * hit / total


w("| Figure | " + " | ".join(m.short for m in models) + " |")
w("|---|" + "---:|" * len(models))
w("| Runs with a reply that selects the intended reading of an aspect the question did not ask about (%) | "
  + " | ".join(f"{cross_aspect(m):.0f}" for m in models) + " |")
w("| Runs on q_RR with an unnecessary clarification question (%) | "
  + " | ".join(f"{100 * table[m.key]['RR']['off'][0]:.0f}" for m in models) + " |")
w("| Runs on control questions with an unnecessary clarification question (%) | "
  + " | ".join(f"{100 * table[m.key]['U']['off'][0]:.0f}" for m in models) + " |")
w("| Runs ended by five identical tool calls | " + " | ".join(
    str(sum(1 for r in m.runs if r.stop_reason == "repeated_call")) for m in models) + " |")
w("| Runs ended by the token limit | " + " | ".join(
    str(sum(1 for r in m.runs if r.stop_reason == "token_cap")) for m in models) + " |")
w("")

w("## Tokens and durations\n")
w("Per run, over all runs of a model. Tokens: input and output tokens of all calls of the language model. Duration:")
w("wall-clock time of the run, including the queries to the endpoints and the replies of the simulated user.\n")
w("| Model | Runs | Tokens, median | Tokens, mean | Tokens, total (millions) | Calls of the model, median | Tool calls, median | Duration, median (s) | Duration, mean (s) |")
w("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
for m in cfg["models"]:
    tok, sec, calls, tools = [], [], [], []
    for root in m["runs"]:
        for f in glob.glob(str(resolve(root) / "*/*/*/*.json")):
            if f.endswith("manifest.json"):
                continue
            d = json.load(open(f, encoding="utf-8"))
            mt = d.get("metrics") or {}
            tok.append(mt.get("llm_tokens") or 0)
            sec.append(d.get("wall_seconds") or 0)
            calls.append(mt.get("n_llm_calls") or 0)
            tools.append(mt.get("n_tool_calls") or 0)
    w(f"| {m['short']} | {len(tok)} | {statistics.median(tok):,.0f} | {statistics.mean(tok):,.0f} | "
      f"{sum(tok) / 1e6:,.0f} | {statistics.median(calls):.0f} | {statistics.median(tools):.0f} | "
      f"{statistics.median(sec):.0f} | {statistics.mean(sec):.0f} |")
w("")

w("## Check of the simulated user\n")
w("149 decisions of the simulated user, about 50 per language model, drawn from the first repetition per cell type in")
w("proportion to the kind of reply, checked by hand against the rules of the simulated user. Wrong decisions by kind:\n")
w("| Kind of wrong decision | DeepSeek | Qwen | Sol | Total |")
w("|---|---:|---:|---:|---:|")
for label, vals in (("Selected an option that does not describe the intended reading", (3, 2, 1)),
                    ("Selected no option although one describes the intended reading", (0, 2, 2)),
                    ('Replied "None of these is what I mean." instead of the refusal', (1, 0, 2)),
                    ("Assigned the question to the wrong aspect (reply correct)", (1, 2, 1))):
    w(f"| {label} | " + " | ".join(map(str, vals)) + f" | {sum(vals)} |")
w("| Checked decisions | 49 | 50 | 50 | 149 |")
w("")
w("Weighted with the frequency of each kind of reply in all runs, 11.4 % of the decisions are wrong (95 % interval")
w("6.6–16.6 %); the share does not differ between the three models (permutation test, p = 1.0).")
args.out.mkdir(parents=True, exist_ok=True)
(args.out / "README.md").write_text("\n".join(out) + "\n", encoding="utf-8")
figures = resolve(cfg["paper"]) / "figures"
if shutil.which("pdftoppm"):
    for name in ("results_scores", "results_outcomes", "results_categories", "results_federation"):
        subprocess.run(["pdftoppm", "-png", "-r", "160", "-singlefile", str(figures / f"{name}.pdf"),
                        str(args.out / name)], check=True)
else:
    print("pdftoppm not found; figures not converted")
print("written", args.out / "README.md")
