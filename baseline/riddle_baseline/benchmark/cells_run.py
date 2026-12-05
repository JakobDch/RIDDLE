"""Batch runs on block cells with the simulated user, every step recorded.

    python -m riddle_baseline.benchmark.cells_run run --cell AA --sample 50 --seed 7 --ranker baseline
    python -m riddle_baseline.benchmark.cells_run summary eval_results/cells/<model>__<ranker>

One JSON per (cell, simulated user) in ``<out>/<model>__<ranker>/<selector>/<cell id>.json``;
existing files are skipped, so a batch is resumable. Every run records the full event
stream (LLM turns, tool calls and results, questions with the answers offered, the
simulated user's decisions, answers), the transcript as the agent saw it, the final
answer and the score. The simulated user picks among the answers the agent offers
(:mod:`riddle_baseline.benchmark.axis_user`); the summary reports, next to the axes the questions
targeted, how many of each axis's readings were offered.

A batch has one simulated user, the configured ``RIDDLE_SIMULATED_USER``. ``--selectors a b``
runs every cell once per decider instead (twice the cost); every question is then also
judged by the *other* deciders in the shadow (they decide, they do not answer), so the
deciders can be compared on identical questions.

Before every run the server must have room, no query of an earlier run may still run in the
databases, and the endpoints the run is about must answer. A run that then met an outage of the data
space (database restart, endpoint unreachable, model API gone; see :mod:`riddle_baseline.benchmark.infrastructure`)
is not scored: it is kept under ``invalid/`` and repeated once the endpoints answer again, up to three
times. Load the run's own queries put on an endpoint (exhausted connection pool) is part of the run: it is
scored, and the errors are recorded under ``load_errors``. A stored result that is marked invalid is run
again on resume.

Every run has a budget of LLM tokens (``--token-cap``) and no time cap unless ``--timeout``
sets one; a run that uses its budget up gets one closing turn to submit (see
:meth:`riddle_baseline.agent.SingleAgent.run`). The summary reports the three outcomes apart: answered,
submitted at the limit, no answer.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import statistics
import subprocess
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from riddle_baseline.agent import SingleAgent, system_prompt
from riddle_baseline.benchmark.axis_user import AxisDecision, AxisUserProxy, build_classifier
from riddle_baseline.benchmark.block_scoring import score_run
from riddle_baseline.benchmark.blocks import Cell, load_cells
from riddle_baseline.benchmark.endpoints import FEDERATION, assert_alive, internal_id
from riddle_baseline.benchmark.infrastructure import (
    load_errors,
    run_failures,
    scoring_failures,
    touched_endpoints,
    urls_of,
    wait_healthy,
)
from riddle_baseline.benchmark.llm import build_agent_llm, takes_temperature
from riddle_baseline.benchmark.weights import Ratings, run_weights, weighted_mean
from riddle_baseline.catalog import endpoints_without_schema
from riddle_baseline.config import REPO_ROOT, get_settings
from riddle_baseline.key_fallback import take_used
from riddle_baseline.query_slots import slots_dir, take_repeats
from riddle_baseline.rankers import build_ranker
from riddle_baseline.reconnect import take_waits
from riddle_baseline.schema import SchemaStore

DEFAULT_OUT = REPO_ROOT / "eval_results" / "cells"
MAX_ATTEMPTS = 3  # runs of one cell until one met no outage of the data space
SCORING_ATTEMPTS = 3  # scorings of one answer until the reference queries ran


def provenance() -> dict[str, Any]:
    """What a batch ran on: the commit of the repository and checksums of the benchmark files and of the class
    semantic models, so that a result can be traced to the exact inputs."""
    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as exc:
            return f"unknown ({type(exc).__name__})"

    def content(path: Path) -> bytes:
        # all of these are text files: the checksum is of the content, whichever line ending the working copy has
        # (git writes CRLF on a Windows checkout, the model builder writes LF)
        return path.read_bytes().replace(b"\r\n", b"\n")

    def sha(path: Path) -> str:
        return hashlib.sha256(content(path)).hexdigest() if path.is_file() else "missing"

    settings = get_settings()
    models = hashlib.sha256()
    for f in sorted((settings.data_dir / "datasets").glob("*/class_semantic_models/*.ttl")):
        models.update(f.relative_to(settings.data_dir).as_posix().encode())
        models.update(content(f))
    files = {"blocks/blocks.yaml": settings.blocks_file, "blocks/task_statement.md": settings.task_statement_file,
             "catalog/endpoints_catalog.ttl": settings.catalog_file,
             "endpoint_public_ids.json": settings.public_ids_file}
    if settings.port_map_file is not None:
        files["port_map"] = settings.port_map_file
    return {"system_commit": git("rev-parse", "HEAD"),
            "system_uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no")),
            "benchmark_files_sha256": {name: sha(path) for name, path in files.items()},
            "class_semantic_models_sha256": models.hexdigest()}


def task_statement() -> str:
    """The benchmark's statement of the task: every system under test gets it word for word."""
    path = get_settings().task_statement_file
    if not path.is_file():
        raise FileNotFoundError(f"The benchmark has no task statement at {path}")
    return path.read_text(encoding="utf-8").strip()
FINAL_ROWS_KEPT = 2000


def _safe(name: str) -> str:
    return name.replace("/", "_").replace(":", "_")


def pick_cells(cell_type: str, sample: int | None, seed: int, ids: list[str] | None) -> list[Cell]:
    cells = [c for c in load_cells() if c.cell == cell_type and (not ids or c.id in ids)]
    cells.sort(key=lambda c: c.id)
    if sample and sample < len(cells):
        cells = random.Random(seed).sample(cells, sample)
    return cells


async def run_cell(agent: SingleAgent, cell: Cell, selector: str, shadows: list[str], timeout: float | None,
                   model: str, token_cap: int) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    t_start = time.time()

    async def on_event(event: dict[str, Any]) -> None:
        events.append({"ts": round(time.time() - t_start, 3), **event})

    async def on_decision(decision: AxisDecision) -> None:
        events.append({"ts": round(time.time() - t_start, 3), "type": "bench_selection", **decision.to_dict()})

    user = AxisUserProxy(cell, client=build_classifier(selector), on_decision=on_decision,
                         shadows={s: build_classifier(s) for s in shadows})
    rec: dict[str, Any] = {
        "cell": {"id": cell.id, "block": cell.block_id, "cell": cell.cell, "nl": cell.nl, "kind": cell.kind,
                 "endpoint": cell.endpoint, "open": list(cell.open),
                 "axes": {a.name: {"label": a.label, "trigger": a.trigger, "gloss": a.gloss,
                                   "asks_value": a.asks_value, "answer": a.value,
                                   "alternatives": [r.id for r in cell.alternatives(a.name)] if a.name in cell.open
                                   else []}
                          for a in cell.axes.values()},
                 "answer_form": cell.answer_form, "notes": list(cell.notes),
                 "readings": [{"id": r.id, "axis": r.axis, "gloss": r.gloss, "endpoint": r.endpoint} for r in cell.readings]},
        "config": {"model": model, "ranker": agent.ranker.name, "simulated_user": selector, "shadow_users": shadows,
                   "timeout_seconds": timeout, "token_cap": token_cap},
        "started": datetime.now().isoformat(timespec="seconds"),
    }
    take_waits()  # waits for a lost connection are stored with the run they happened in
    take_repeats()  # so are queries run again alone (batches side by side)
    take_used()  # and which OpenAI key served the run (labels only)
    try:
        out = await agent.run(cell.nl, user, time_cap_seconds=timeout, token_cap=token_cap, on_event=on_event)
    except Exception as exc:  # noqa: BLE001 — recorded, the batch goes on
        rec.update(error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-4000:], events=events,
                   wall_seconds=round(time.time() - t_start, 1), connection_waits=take_waits(),
                   queries_run_alone=take_repeats(), openai_keys=take_used())
        return rec
    final = out["final"]
    if final:
        # the agent names the endpoint by its catalogue identifier; the benchmark scores by its own names
        final["endpoint_shown"] = final["endpoint"]
        final["endpoint"] = internal_id(final["endpoint"])
        final = {**final, "n_rows": len(final["bindings"]), "bindings": final["bindings"][:FINAL_ROWS_KEPT]}
    rec.update(
        wall_seconds=out["wall_seconds"], timed_out=out["timed_out"], stop_reason=out["stop_reason"],
        outcome=out["outcome"], closing_turn=out["closing_turn"], final=final,
        clarifications=out["clarifications"], tool_log=out["tool_log"], llm_calls=out["llm_calls"],
        ranker_stats=out["ranker_stats"], events=events, transcript=out["transcript"],
        metrics={"n_tool_calls": len(out["tool_log"]), "n_llm_calls": len(out["llm_calls"]),
                 "n_asks": len(out["clarifications"]),
                 "llm_tokens": sum(c["tokens"]["total"] for c in out["llm_calls"]),
                 "llm_seconds": round(sum(c["seconds"] for c in out["llm_calls"]), 1),
                 "tool_seconds": round(sum(t["seconds"] for t in out["tool_log"]), 1)},
    )
    for attempt in range(1, SCORING_ATTEMPTS + 1):
        rec.pop("score", None)
        rec.pop("score_error", None)
        try:
            rec["score"] = await asyncio.to_thread(score_run, cell, out, user.client)
        except Exception as exc:  # noqa: BLE001
            rec["score_error"] = f"{type(exc).__name__}: {exc}"
        if not scoring_failures(rec) or attempt == SCORING_ATTEMPTS:
            break
        await asyncio.to_thread(wait_healthy, cell_urls(cell))  # a reference query failed: wait, score again
    rec["connection_waits"] = take_waits()
    rec["queries_run_alone"] = take_repeats()
    rec["openai_keys"] = take_used()
    return rec


def cell_urls(cell: Cell, also: set[str] | None = None) -> list[str]:
    """The endpoints a run on this cell depends on: those of its readings, the federation, and ``also``."""
    return urls_of({r.endpoint for r in cell.readings} | {cell.endpoint, FEDERATION} | (also or set()))


def is_valid(rec: dict) -> bool:
    return "invalid" not in rec and "error" not in rec


async def run_until_valid(run, urls, invalid_dir: Path, name: str, healthy=wait_healthy) -> dict:
    """``run()`` until a run met no outage, at most ``MAX_ATTEMPTS`` times; before each the data space must be
    healthy (``wait_healthy``). Failed attempts are kept in ``invalid_dir``. A run whose reference queries keep
    failing, or that failed every time, comes back marked ``invalid`` and is not to be scored. Errors of the
    run's own load are recorded (``load_errors``) and do not make it invalid."""
    also: set[str] = set()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        await asyncio.to_thread(healthy, urls(also))
        rec = await run()
        rec["attempt"] = attempt
        failures = run_failures(rec)
        load = load_errors(rec)
        if load:
            rec["load_errors"] = load
        if not failures:
            broken = scoring_failures(rec)
            if broken:
                rec["invalid"] = {"reason": "reference queries failed", "evidence": broken}
            return rec
        rec["invalid"] = {"reason": "infrastructure", "evidence": failures}
        invalid_dir.mkdir(parents=True, exist_ok=True)
        (invalid_dir / f"{name}.attempt{attempt}.json").write_text(
            json.dumps(rec, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        print(f"  invalid run of {name} (attempt {attempt}/{MAX_ATTEMPTS}): {failures[0]}", flush=True)
        also = touched_endpoints(rec)
    return rec


async def cmd_run(args: argparse.Namespace) -> None:
    settings = get_settings()
    model = args.model or settings.agent_model
    cells = pick_cells(args.cell, args.sample, args.seed, args.ids)
    if endpoints_without_schema():
        raise RuntimeError(f"endpoints of the catalogue without a schema: {', '.join(endpoints_without_schema())}. "
                           "The agent could not read their classes; build their class semantic models "
                           "(scripts/build_csm.py).")
    root = Path(args.out) / f"{_safe(model)}__{args.ranker}"
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"cells": [c.id for c in cells], "cell_type": args.cell, "sample": args.sample, "seed": args.seed,
                "selectors": args.selectors, "model": model, "ranker": args.ranker, "timeout": args.timeout,
                "token_cap": args.token_cap, "user_question_limit": settings.user_question_limit,
                "openrouter_provider": settings.openrouter_provider if model.startswith("openrouter/") else None,
                "query_slots_dir": str(slots_dir()) if slots_dir() else None,
                "agent_temperature": 0.1 if takes_temperature(model) else "provider default (the model takes none)",
                "provenance": provenance(),
                "system_prompt": system_prompt(build_ranker(args.ranker).scored, args.timeout, args.token_cap,
                                               task_statement())}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    agent = SingleAgent(build_agent_llm(model), build_ranker(args.ranker), SchemaStore(),
                        task_statement=task_statement())
    for ep in sorted({c.endpoint for c in cells}):
        assert_alive(ep)

    jobs = [(cell, sel) for cell in cells for sel in args.selectors]  # interleaved: both deciders see the same load
    sem = asyncio.Semaphore(args.concurrency)
    done = 0
    invalid: list[str] = []

    async def one(cell: Cell, sel: str) -> None:
        nonlocal done
        path = root / _safe(sel) / f"{cell.id}.json"
        if path.exists() and is_valid(json.loads(path.read_text(encoding="utf-8"))):
            done += 1
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        async with sem:
            rec = await run_until_valid(
                lambda: run_cell(agent, cell, sel, [s for s in args.selectors if s != sel], args.timeout, model,
                                 args.token_cap),
                lambda also: cell_urls(cell, also), path.parent / "invalid", cell.id)
        path.write_text(json.dumps(rec, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        done += 1
        s = rec.get("score") or {}
        if "invalid" in rec:
            invalid.append(cell.id)
        amb = s.get("ambiguity") or {}
        print(f"[{done}/{len(jobs)}] {sel:14s} {cell.id}  {rec.get('wall_seconds')}s "
              f"{'INVALID (' + rec['invalid']['reason'] + ')' if 'invalid' in rec else outcome_of(rec)} "
              f"asks={len(rec.get('clarifications') or [])} endpoint={(s.get('endpoint') or {}).get('score')} "
              f"amb={amb.get('score')} offered={(amb.get('options') or {}).get('score')} "
              f"data={(s.get('data') or {}).get('score')} "
              f"{rec.get('error', '')[:80]}", flush=True)

    await asyncio.gather(*(one(c, s) for c, s in jobs))
    if invalid:
        print(f"{len(invalid)} run(s) are INVALID and not scored (infrastructure or reference queries): "
              f"{', '.join(sorted(set(invalid)))}. Run the batch again to repeat them.", flush=True)


def _load(directory: Path) -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(directory.glob("*.json"))]


def outcome_of(rec: dict) -> str:
    """What came of a run: ``answered``, ``submitted_at_limit``, ``no_answer`` or ``error``.
    A record without ``outcome`` counts as answered unless it has no answer."""
    if "error" in rec:
        return "error"
    return rec.get("outcome") or ("no_answer" if rec.get("timed_out") else "answered")


def weighted_scores(runs: list[dict], cells: dict[str, Cell], ratings: Ratings) -> str:
    """The weighted scores (paper, appendix "Weights") over runs of rated cells."""
    amb, f1, ep = [], [], []
    for r in runs:
        cell = cells.get(r["score"]["cell_id"])
        if cell is None:
            continue
        w = run_weights(cell, r["score"]["ambiguity"], ratings)
        amb.append(w["weighted_ambiguity"])
        f1.append((r["score"]["data"]["score"], w["f1_weight"]))
        ep.append((r["score"]["endpoint"]["score"], w["endpoint_weight"]))
    known = [x for x in amb if x is not None]
    return (f"endpoint {weighted_mean(ep)}  ambiguity {round(statistics.mean(known), 3) if known else None}  "
            f"data F1 {weighted_mean(f1)}  (rated runs: {sum(1 for _, w in f1 if w is not None)})")


def cmd_summary(args: argparse.Namespace) -> None:
    root = Path(args.dir)
    ratings = Ratings.load(args.ratings) if getattr(args, "ratings", None) else None
    cells = {c.id: c for c in load_cells()} if ratings else {}
    for sub in sorted(p for p in root.iterdir() if p.is_dir()):
        recs = _load(sub)
        ok = [r for r in recs if "score" in r and "invalid" not in r]

        def mean(xs):
            xs = [x for x in xs if x is not None]
            return round(statistics.mean(xs), 3) if xs else None

        def offered(r: dict, key: str):
            # None for a cell without alternatives to offer
            return (r["score"]["ambiguity"].get("options") or {}).get(key)

        def scores(runs: list[dict]) -> str:
            return (f"endpoint {mean([r['score']['endpoint']['score'] for r in runs])}  "
                    f"ambiguity {mean([r['score']['ambiguity']['score'] for r in runs])}  "
                    f"readings offered {mean([offered(r, 'score') for r in runs])}  "
                    f"data F1 {mean([r['score']['data']['score'] for r in runs])}  (n={len(runs)})")

        print(f"\n== simulated user: {sub.name}  runs={len(recs)} scored={len(ok)} "
              f"invalid (not scored)={sum(1 for r in recs if 'invalid' in r or 'error' in r)}")
        for outcome in ("answered", "submitted_at_limit", "no_answer"):
            runs = [r for r in ok if outcome_of(r) == outcome]
            why: dict[str, int] = {}
            for r in runs:
                if outcome != "answered":
                    reason = r.get("stop_reason") or "time_cap"
                    why[reason] = why.get(reason, 0) + 1
            reasons = f"  ({', '.join(f'{k} {v}' for k, v in sorted(why.items()))})" if why else ""
            tokens = sum((r.get("metrics") or {}).get("llm_tokens", 0) for r in runs)
            print(f"   {outcome:18s} {len(runs):4d} runs  {tokens / 1e6:8.1f} M tokens{reasons}")
        print(f"   all scored runs      {scores(ok)}")
        print(f"   runs with an answer  {scores([r for r in ok if outcome_of(r) != 'no_answer'])}")
        if ratings:
            print(f"   weighted (ratings)   {weighted_scores(ok, cells, ratings)}")
        with_axes = [r for r in ok if offered(r, "score") is not None]  # cells with alternatives to offer
        if with_axes:
            n_axes = sum(len(offered(r, "axes")) for r in with_axes)
            on_table = sum(1 for r in with_axes for x in offered(r, "axes").values() if x["intent_offered"])
            unmatched = sum(len(offered(r, "unmatched") or []) for r in with_axes)
            print(f"   offered answers      all readings of every open axis in "
                  f"{sum(1 for r in with_axes if offered(r, 'complete'))}/{len(with_axes)} runs; the intended reading "
                  f"on {on_table}/{n_axes} open axes; \"none of these\" "
                  f"{sum(r['score']['ambiguity'].get('none_of_these', 0) for r in with_axes)} times; "
                  f"{unmatched} offered answers that are no reading of the catalogue")
        print(f"   runs that met errors of their own load {sum(1 for r in ok if r.get('load_errors'))}")
        print(f"   asks/run {mean([len(r['clarifications']) for r in ok])}  "
              f"wall median {statistics.median([r['wall_seconds'] for r in ok]) if ok else None}s")
        live, agree, n = 0, 0, 0
        for r in ok:
            for c in r["clarifications"]:
                rec = c.get("record") or {}
                for _name, sh in (rec.get("shadow") or {}).items():
                    n += 1
                    agree += sorted(sh.get("axes") or []) == sorted(rec.get("axes") or []) and \
                        bool(sh.get("answer_form")) == bool(rec.get("answer_form")) and \
                        (sh.get("chosen") or []) == (rec.get("chosen") or [])
                live += 1
        if n:
            print(f"   questions {live}; agreement with the shadow decider {agree}/{n} = {agree / n:.2f}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m riddle_baseline.benchmark.cells_run", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--cell", default="AA", choices=["AA", "AR", "RA", "RR", "U"])
    r.add_argument("--sample", type=int, default=None)
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--ids", nargs="*")
    r.add_argument("--selectors", nargs="+", default=None,
                   help="the simulated user's decider(s); default: RIDDLE_SIMULATED_USER. Several deciders run "
                        "every cell once each")
    r.add_argument("--ranker", default="baseline")
    r.add_argument("--model", default=None)
    r.add_argument("--timeout", type=float, default=None, help="seconds one run may take; default: "
                                                               "RIDDLE_RUN_TIMEOUT_SECONDS, else no time cap")
    r.add_argument("--token-cap", type=int, default=None, help="LLM tokens one run may use (0 = no cap); default: "
                                                               "RIDDLE_RUN_TOKEN_CAP")
    r.add_argument("--concurrency", type=int, default=1,
                   help="runs at a time; keep 1: parallel runs exhaust the endpoints' connection pools")
    r.add_argument("--out", default=str(DEFAULT_OUT))
    s = sub.add_parser("summary")
    s.add_argument("dir")
    s.add_argument("--ratings", default=None,
                   help="the analysis of the annotators' ratings (JSON); adds the weighted scores")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        settings = get_settings()
        if args.timeout is None:
            args.timeout = settings.run_timeout_seconds
        if args.token_cap is None:
            args.token_cap = settings.run_token_cap
        if args.selectors is None:
            args.selectors = [settings.simulated_user]
        asyncio.run(cmd_run(args))
    else:
        cmd_summary(args)


if __name__ == "__main__":
    main()
