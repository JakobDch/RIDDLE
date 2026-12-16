"""The scores of the baseline experiments (paper, Sect. 6.2 and 7.2), computed from stored runs.

    python -m riddle_baseline.benchmark.paper_results [--config eval_results/paper_runs.json]

Every output is written anew on each call.

Inputs (``paper_runs.json``, see ``paper_runs.example.json``; relative paths are relative to that file):

``models``   per language model a display name, a key for LaTeX macros (letters only) and the run roots, one
             per repetition. A run root holds ``<cell type>/<model>__<ranker>/<selector>/<cell id>.json`` as
             written by :mod:`riddle_baseline.benchmark.cells_run`. A model without run roots appears with dashes.
``ratings``  the annotators' ratings: the JSON of their analysis (rows with ``block``, ``passage``, ``cell``,
             ``pooled``, ``readings``, ``ambiguity``), a directory of rating documents, or a CSV of the ratings;
             the last two are passed through the analysis script ``analyze`` first.
``blocks_full``  the blocks file the ratings refer to (needed when the analysis script runs).
``analyze``  the analysis script (default: ``analyze.py`` next to ``blocks_full``).
``paper``    the output directory; outputs go to ``<paper>/generated/`` and ``<paper>/figures/``.

What is computed per run: the ambiguity scores (S_asp, S_read) are computed anew from the stored clarification
questions (:func:`riddle_baseline.benchmark.block_scoring.score_ambiguity`, offline: the simulated user's
decisions are stored with each question), the endpoint score and the F1 score are taken as stored. Per model and
cell type, a cell's value is the mean over its repetitions. The endpoint score and the F1 score are the mean over
cells. The aspect score and the reading score are taken over all aspects (paper, Sect. 6.2): the sum over the
cells of the asked aspects (offered shares of readings) over the sum of the open (asked) aspects, both averaged
over the repetitions of a cell first; weighted, every aspect counts with its ambiguity, and the share of readings
is that of the points on the offered readings (:mod:`riddle_baseline.benchmark.weights`). Only these two scores
are weighted, and the weighted value is compared with the unweighted one on the same (rated) cells. Every value
has a 95 % two-stage bootstrap interval over cells and, within each cell, over its repetitions.

Outcome of a run on an ambiguous cell (Fig. ``results_outcomes``): whether the agent asked about every open
aspect (``targeted_share`` = 1), and whether its answer is the intent's data (F1 = 1), exactly another
reading's data (a silent failure), or something else (wrong data or no answer).
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import statistics
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from riddle_baseline.benchmark.block_scoring import score_ambiguity
from riddle_baseline.benchmark.blocks import Cell, load_cells
from riddle_baseline.benchmark.cells_run import is_valid, outcome_of
from riddle_baseline.benchmark.weights import Ratings, run_parts
from riddle_baseline.config import REPO_ROOT

CELL_TYPES = [("AA", r"$q_{\mathrm{AA}}$"), ("AR", r"$q_{\mathrm{AR}}$"), ("RA", r"$q_{\mathrm{RA}}$"),
              ("RR", r"$q_{\mathrm{RR}}$"), ("U", "control")]
AMBIGUOUS = ("AA", "AR", "RA")
OUTCOMES = [  # order of the stacked bars; colours checked for contrast on a light surface
    ("asked_right", "asked, intended data", "#2a78d6"),
    ("asked_wrong", "asked, other data", "#eda100"),
    ("silent_right", "not asked, intended data", "#1baf7a"),
    ("silent_failure", "not asked, data of another reading", "#eb6834"),
    ("silent_other", "not asked, other data or none", "#8a8983"),  # neutral: the remainder
]
MODEL_COLOURS = ["#6250d6", "#e87ba4", "#008300"]  # one per model; not used for scores
CATEGORY_NAMES = {  # wording phenomena (BLOCKS_SPEC.md) and data types; the names of the categories in Sect. 3.2 of the paper
    "ATT": "attachment", "SCO": "quantifier scope", "COL": "collective/distributive", "ANA": "anaphora",
    "DEI": "deixis", "GRD": "gradable vagueness", "MSU": "unit left unnamed",
    "class": "class", "property": "property", "source": "source", "value": "value",
}
WORDING = ["ATT", "SCO", "COL", "ANA", "DEI", "GRD", "MSU"]
DATA = ["class", "property", "source", "value"]
BOOTSTRAP = 2000


def category(cell: Cell, aspect: str) -> str:
    """The ambiguity category of an open aspect: the wording phenomenon or the data type."""
    axis = cell.axes[aspect]
    if axis.phenomenon in CATEGORY_NAMES:
        return axis.phenomenon
    if axis.locus == "linguistic":  # further aspects "one figure for both or one for each"
        return "COL"
    return axis.type


# -- ratings ---------------------------------------------------------------------------------------------------


def csv_to_documents(path: Path, out: Path) -> None:
    """A CSV of the ratings (reviewer_id, block_id, passage, cell, reading, points, none, unclear) -> one rating
    document per reviewer."""
    docs: dict[str, dict] = collections.defaultdict(lambda: {"scores": {}})
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            slot = docs[row["reviewer_id"]]["scores"].setdefault(row["block_id"], {}).setdefault(
                row["passage"], {}).setdefault(row["cell"], {})
            if row.get("unclear") == "1":
                slot.clear()
                slot["unclear"] = True
            elif row.get("none") == "1":
                slot.clear()
                slot["none"] = True
            elif row.get("points") not in (None, "") and not slot.get("none") and not slot.get("unclear"):
                slot[row["reading"]] = float(row["points"])
    out.mkdir(parents=True, exist_ok=True)
    for rid, doc in docs.items():
        (out / f"{rid}.json").write_text(json.dumps(doc), encoding="utf-8")


def load_ratings(source: Path, blocks_full: Path, analyze: Path | None = None) -> tuple[Ratings, dict[str, Any]]:
    """Ratings from the analysis JSON, a directory of rating documents or a CSV of the ratings."""
    if source.is_file() and source.suffix == ".json":
        data = json.loads(source.read_text(encoding="utf-8"))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            if source.suffix == ".csv":
                csv_to_documents(source, docs)
            else:
                docs = source
            out = Path(tmp) / "analysis.json"
            analyze = analyze or blocks_full.parent / "analyze.py"
            subprocess.run([sys.executable, str(analyze), str(blocks_full), str(docs), str(out)], check=True,
                           capture_output=True)
            data = json.loads(out.read_text(encoding="utf-8"))
    rows = [r for r in data["rows"] if "pooled" in r]
    info = {"annotators": len(data.get("reviewers") or []), "rated_items": len(rows),
            "items": len(data["rows"]), "rated_blocks": len({r["block"] for r in rows})}
    return Ratings(data["rows"]), info


# -- runs ------------------------------------------------------------------------------------------------------


@dataclass
class Run:
    model: str
    rep: int
    cell: Cell
    s_amb: float | None
    s_ep: float | None
    f1: float | None
    n_questions: int
    outcome: str | None  # one of OUTCOMES for ambiguous cells
    aspect_scores: dict[str, float] = field(default_factory=dict)
    # the two parts of s_a: share of the open aspects asked about (S_asp), and for the aspects asked about the share
    # of their readings offered (S_read; vague measures left out: they have no options)
    found: float | None = None
    readings: float | None = None
    # the same as (numerator, denominator) over the aspects of the run, unweighted and weighted with the ratings
    # (weights.run_parts); the scores over a set of runs are ratios of sums over all aspects
    asp: tuple[float, float] | None = None
    asp_w: tuple[float, float] | None = None
    read: tuple[float, float] | None = None
    read_w: tuple[float, float] | None = None
    found_by: dict[str, float] = field(default_factory=dict)
    off: float | None = None  # 1 if the run has a clarification question on no aspect of A(q) and not on the answer form
    failure: str | None = None  # FAILURES class of a run that did not return the intended data (failure_class)
    chosen: str | None = None  # endpoint choice on a question with e* = e_fed (federation_choice)
    stop_reason: str | None = None
    recall: float | None = None  # recall of the rows of the answer against D* (score.data.recall)


# Failure analysis (paper, Sect. 7.2): classes of a run without the intended data, mutually exclusive, checked in
# this order.
FAILURES = [("limit", "submitted at a limit"), ("none", "no answer"), ("endpoint", "wrong endpoint"),
            ("empty", "empty result"), ("partial", "partly correct data"), ("zero", "other data (F1 = 0)")]


def failure_class(rec: dict, cell: Cell) -> str:
    final = rec.get("final") or {}
    data = rec["score"]["data"]
    if not final.get("query"):
        return "none"
    if outcome_of(rec) == "submitted_at_limit":
        return "limit"
    if final.get("endpoint") not in cell.expected_endpoints:
        return "endpoint"
    if data.get("error") or not data.get("got_rows"):
        return "empty"
    return "partial" if (data.get("score") or 0) > 0 else "zero"


def federation_choice(rec: dict, cell: Cell) -> str:
    """For e* = e_fed: the federation endpoint, an endpoint of a source that a reading uses (a partition included),
    another participant's endpoint, or no answer."""
    final = rec.get("final") or {}
    if not final.get("query"):
        return "none"
    ep = final.get("endpoint") or ""
    if ep == "federation":
        return "federation"
    return "reading_source" if ep.split("__")[0] in {r.endpoint.split("__")[0] for r in cell.readings} else "other"


def runs_of(root: Path, model: str, rep: int, cells: dict[str, Cell], ratings: Ratings,
            skipped: collections.Counter) -> list[Run]:
    out = []
    for path in sorted(root.glob("*/*/*/*.json")):
        if path.name == "manifest.json":
            continue
        rec = json.loads(path.read_text(encoding="utf-8"))
        cell = cells.get(path.stem)
        if cell is None:
            skipped["cell not in blocks.yaml"] += 1
            continue
        if "score" not in rec or not is_valid(rec):
            skipped["invalid or unscored run"] += 1
            continue
        clar = rec.get("clarifications") or []
        try:
            amb = score_ambiguity(cell, clar, None)
        except Exception:  # noqa: BLE001 — a stored decision that does not fit the cell
            skipped["ambiguity not recomputable"] += 1
            amb = {"score": None, "aspect_scores": None, "targeted_share": None}
        data = rec["score"]["data"]
        f1 = data.get("score")
        outcome = None
        if cell.open:
            asked_all = amb.get("targeted_share") == 1.0
            matched = data.get("matched_reading")
            if f1 == 1.0:
                outcome = "asked_right" if asked_all else "silent_right"
            elif asked_all:
                outcome = "asked_wrong"
            elif matched and matched != "intent" and outcome_of(rec) != "no_answer":
                outcome = "silent_failure"
            else:
                outcome = "silent_other"
        found = readings = None
        found_by: dict[str, float] = {}
        readings_by: dict[str, float] = {}
        if cell.open and amb.get("score") is not None:
            targeted = set(amb.get("targeted") or [])
            axes = (amb.get("options") or {}).get("axes") or {}
            found_by = {a: 1.0 if a in targeted else 0.0 for a in cell.open}
            readings_by = {a: float(axes[a]["coverage"]) for a in cell.open
                           if a in targeted and a not in cell.value_axes and a in axes}
            found = statistics.mean(found_by.values())
            readings = statistics.mean(readings_by.values()) if readings_by else None
        parts = run_parts(cell, amb, ratings)
        out.append(Run(model, rep, cell, amb.get("score"),
                       rec["score"]["endpoint"].get("score"), f1, len(clar), outcome, amb.get("aspect_scores") or {},
                       found, readings, parts["asp"], parts["asp_w"], parts["read"], parts["read_w"],
                       found_by,
                       None if amb.get("score") is None else (1.0 if (amb.get("off_target") or 0) > 0 else 0.0),
                       failure_class(rec, cell) if f1 != 1.0 else None,
                       federation_choice(rec, cell) if "federation" in cell.expected_endpoints else None,
                       rec.get("stop_reason"), data.get("recall")))
    return out


# -- statistics ------------------------------------------------------------------------------------------------


def per_cell_runs(runs: list[Run], attr: str) -> dict[str, list[float]]:
    """The values of the repetitions of each cell."""
    by: dict[str, list[float]] = collections.defaultdict(list)
    for r in runs:
        v = getattr(r, attr)
        if v is not None:
            by[r.cell.id].append(float(v))
    return dict(by)


def per_cell(runs: list[Run], attr: str) -> dict[str, float]:
    """The mean over the repetitions of each cell."""
    return {c: statistics.mean(v) for c, v in per_cell_runs(runs, attr).items()}


def mean_ci(values: dict[str, list[float]], weights: dict[str, float] | None = None,
            seed: int = 7) -> tuple[float | None, float | None, float | None]:
    """(Weighted) mean over cells, a cell's value being the mean over its repetitions, and a 95 % two-stage
    bootstrap interval: each draw draws the cells with replacement and, within each drawn cell,
    its repetitions with replacement, so that the interval covers the choice of questions and the variation
    between repetitions."""
    keys = [k for k in values if weights is None or (weights.get(k) or 0) > 0]
    if not keys:
        return None, None, None

    def m(ks: list[str], val) -> float | None:
        if weights is None:
            return statistics.mean(val(k) for k in ks)
        total = sum(weights[k] for k in ks)
        return sum(val(k) * weights[k] for k in ks) / total if total > 0 else None

    rng = np.random.default_rng(seed)
    n = np.asarray([len(values[k]) for k in keys])
    table = np.zeros((len(keys), int(n.max())))  # the repetitions of each cell, padded
    for i, k in enumerate(keys):
        table[i, :n[i]] = values[k]
    cells = rng.integers(0, len(keys), (BOOTSTRAP, len(keys)))  # stage 1: cells with replacement
    nc = n[cells]
    # stage 2: within each drawn cell, as many repetitions as it has, with replacement; mean of the drawn ones
    sums = np.zeros(cells.shape)
    for j in range(int(n.max())):
        draw = table[cells, (rng.random(cells.shape) * nc).astype(int)]
        sums += np.where(j < nc, draw, 0.0)
    cell_means = sums / nc
    if weights is None:
        boot = [float(x) for x in cell_means.mean(axis=1)]
    else:
        w = np.asarray([weights[k] for k in keys], dtype=float)[cells]
        tot = w.sum(axis=1)
        boot = [float(x) for x in (cell_means * w).sum(axis=1)[tot > 0] / tot[tot > 0]]
    boot.sort()
    lo, hi = boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot)) - 1]
    return m(keys, lambda k: statistics.mean(values[k])), lo, hi


def per_cell_parts(runs: list[Run], attr: str) -> dict[str, list[tuple[float, float]]]:
    """The (numerator, denominator) pairs of the repetitions of each cell (an aspect-level score of the run)."""
    by: dict[str, list[tuple[float, float]]] = collections.defaultdict(list)
    for r in runs:
        v = getattr(r, attr)
        if v is not None:
            by[r.cell.id].append((float(v[0]), float(v[1])))
    return dict(by)


def _two_stage_sums(values: dict[str, list[tuple[float, ...]]], seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Per column of the tuples, the sum over the cells of the mean over the repetitions of each cell, and the same
    sums for BOOTSTRAP two-stage resamples (cells with replacement, then repetitions within each; all columns of a
    repetition are drawn together)."""
    keys = list(values)
    point = np.asarray([np.mean(np.asarray(values[k], dtype=float), axis=0) for k in keys]).sum(axis=0)
    rng = np.random.default_rng(seed)
    n = np.asarray([len(values[k]) for k in keys])
    t = np.zeros((len(keys), int(n.max()), len(point)))
    for i, k in enumerate(keys):
        t[i, :n[i]] = values[k]
    cells = rng.integers(0, len(keys), (BOOTSTRAP, len(keys)))
    nc = n[cells]
    s = np.zeros((*cells.shape, len(point)))
    for j in range(int(n.max())):
        pick = (rng.random(cells.shape) * nc).astype(int)
        s += np.where((j < nc)[..., None], t[cells, pick], 0.0)
    return point, (s / nc[..., None]).sum(axis=1)


def _interval(boot: np.ndarray) -> tuple[float, float]:
    b = np.sort(boot)
    return float(b[int(0.025 * len(b))]), float(b[int(0.975 * len(b)) - 1])


def ratio_ci(values: dict[str, list[tuple[float, float]]],
             seed: int = 7) -> tuple[float | None, float | None, float | None]:
    """A score over all aspects: per cell the numerator and the denominator averaged over its
    repetitions, then the sum of the numerators over the sum of the denominators of the cells; with the same
    two-stage bootstrap interval as :func:`mean_ci` (cells with replacement, then repetitions within each)."""
    if not values:
        return None, None, None
    (num, den), boot = _two_stage_sums(values, seed)
    if den <= 0:
        return None, None, None
    ok = boot[:, 1] > 0
    return float(num / den), *_interval(boot[ok, 0] / boot[ok, 1])


def paired_parts(runs: list[Run], attr_w: str, attr: str) -> dict[str, list[tuple[float, float, float, float]]]:
    """Per cell, for each repetition with both values, the (numerator, denominator) of the weighted and of the
    unweighted aspect-level score of the same run."""
    by: dict[str, list[tuple[float, float, float, float]]] = collections.defaultdict(list)
    for r in runs:
        w, u = getattr(r, attr_w), getattr(r, attr)
        if w is not None and u is not None:
            by[r.cell.id].append((float(w[0]), float(w[1]), float(u[0]), float(u[1])))
    return dict(by)


def ratio_diff_ci(values: dict[str, list[tuple[float, float, float, float]]],
                  seed: int = 7) -> tuple[float | None, float | None, float | None]:
    """Weighted minus unweighted score on the same runs (:func:`paired_parts`), with a paired two-stage bootstrap
    interval: both scores are computed on the same resampled cells and repetitions."""
    if not values:
        return None, None, None
    (nw, dw, nu, du), boot = _two_stage_sums(values, seed)
    if dw <= 0 or du <= 0:
        return None, None, None
    ok = (boot[:, 1] > 0) & (boot[:, 3] > 0)
    return float(nw / dw - nu / du), *_interval(boot[ok, 0] / boot[ok, 1] - boot[ok, 2] / boot[ok, 3])


@dataclass
class Model:
    name: str
    key: str
    short: str
    colour: str
    runs: list[Run]
    reps: int


def aspect_scores(rs: list[Run]) -> dict[str, Any]:
    """S_asp and S_read over all aspects of the runs: unweighted over all cells (``found``, ``readings``),
    weighted (``found_w``, ``readings_w``) and unweighted on the same rated cells (``found_rated``,
    ``readings_rated``), and the number of rated cells."""
    asp, asp_w = per_cell_parts(rs, "asp"), per_cell_parts(rs, "asp_w")
    read, read_w = per_cell_parts(rs, "read"), per_cell_parts(rs, "read_w")
    return {"found": ratio_ci(asp), "found_w": ratio_ci(asp_w),
            "found_rated": ratio_ci({c: v for c, v in asp.items() if c in asp_w}),
            "found_diff": ratio_diff_ci(paired_parts(rs, "asp_w", "asp")),
            "readings": ratio_ci(read), "readings_w": ratio_ci(read_w),
            "readings_rated": ratio_ci({c: v for c, v in read.items() if c in read_w}),
            "readings_diff": ratio_diff_ci(paired_parts(rs, "read_w", "read")),
            "rated_cells": len(asp_w)}


def scores(model: Model, ctype: str, ratings: Ratings) -> dict[str, Any]:
    rs = [r for r in model.runs if r.cell.cell == ctype]
    cells = {r.cell.id: r.cell for r in rs}
    out = {"cells": len(cells), "runs": len(rs),
           "amb": mean_ci(per_cell_runs(rs, "s_amb")),
           "ep": mean_ci(per_cell_runs(rs, "s_ep")), "f1": mean_ci(per_cell_runs(rs, "f1")),
           "q": mean_ci(per_cell_runs(rs, "n_questions")), "off": mean_ci(per_cell_runs(rs, "off"))}
    if ctype in AMBIGUOUS:
        out.update(aspect_scores(rs))
    return out


# -- outputs ---------------------------------------------------------------------------------------------------


def fmt(x: float | None, digits: int = 2) -> str:
    return "--" if x is None else f"{x:.{digits}f}"


def results_table(models: list[Model], table: dict, path: Path) -> None:
    """Table results: per model and cell type the scores, weighted values in parentheses (ambiguous cells only)."""
    lines = [
        "% Generated by riddle_baseline.benchmark.paper_results. Do not edit; rerun the script.",
        r"\begin{table}[t]",
        r"\caption{Results of the baseline agent per language model and cell type. $S_{\mathrm{asp}}$ and",
        r"$S_{\mathrm{read}}$ over all aspects, the other scores means over cells; each cell averaged over its",
        r"repetitions. In parentheses: weighted with the ratings (App.~\ref{app:weights}).",
        r"$O$: share of runs with a clarification question that concerns no aspect of $A(q)$ and not the form",
        r"of the answer. $Q$: clarification questions per run. Right: the same scores on the blocks with all",
        r"four cells (left panels of Fig.~\ref{fig:scores}).}",
        r"\label{tab:results}",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{3pt}",
        r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}llrrrrrrrrr@{}}",
        r"\toprule",
        r" & & \multicolumn{7}{c}{All questions} & \multicolumn{2}{c}{All four cells} \\",
        r"\cmidrule(lr){3-9}\cmidrule(l){10-11}",
        r"Model & Cell & Cells & $S_{\mathrm{asp}}$ & $S_{\mathrm{read}}$ & $S_{\mathrm{ep}}$ & $F_1$ & $O$ & $Q$"
        r" & $S_{\mathrm{asp}}$ & $F_1$ \\",
        r"\midrule",
    ]
    complete = complete_blocks()
    for i, model in enumerate(models):
        if i:
            lines.append(r"\addlinespace")
        for j, (ctype, label) in enumerate(CELL_TYPES):
            s = table[model.key][ctype]
            name = model.short if j == 0 else ""

            def both(a: str, b: str | None) -> str:
                if s.get(a) is None:
                    return "--"
                base = fmt(s[a][0])
                return base if b is None or s.get(b) is None or s[b][0] is None else f"{base} ({fmt(s[b][0])})"

            amb = ctype in AMBIGUOUS

            def four(attr: str) -> str:
                """Unweighted mean over the cells of this type in the blocks with all four cells (Fig. scores)."""
                if attr == "found" and not amb:
                    return "--"
                keep = lambda c: c.cell == ctype and c.block_id in complete  # noqa: E731
                mean = (group_ratio(model, "asp", keep) if attr == "found" else group_stat(model, attr, keep))[0]
                return "--" if mean is None else fmt(mean)

            lines.append(f"{name} & {label} & {s['cells']} & {both('found', 'found_w')} "
                         f"& {both('readings', 'readings_w')} "
                         f"& {both('ep', None)} "
                         f"& {both('f1', None)} & {fmt(s['off'][0])} & {fmt(s['q'][0], 1)} "
                         f"& {four('found')} & {four('f1')} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}}", r"\end{table}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def failures_table(models: list[Model], path: Path) -> None:
    """Table failures (Sect. 7.2): for the runs on questions with aspects that did not return the intended data, the
    share of each failure class, separately for the runs that did not ask about every aspect (and returned no data of
    another reading) and for those that asked about every aspect; below, the endpoint submitted on the questions with
    e* = e_fed."""
    labels = {"limit": r"Answer after a limit",
              "none": r"No answer",
              "endpoint": r"Endpoint $\neq e^{*}$",
              "empty": r"No rows on $e^{*}$",
              "partial": r"$0 < F_1 < 1$ on $e^{*}$",
              "zero": r"$F_1 = 0$ on $e^{*}$"}

    def pct(rs: list[Run], keep) -> str:
        return f"{100 * sum(1 for r in rs if keep(r)) / len(rs):.0f}" if rs else "--"

    groups = {m.key: ([r for r in m.runs if r.outcome == "silent_other"],
                      [r for r in m.runs if r.outcome == "asked_wrong"]) for m in models}
    n = len(models)
    lines = [
        "% Generated by riddle_baseline.benchmark.paper_results. Do not edit; rerun the script.",
        r"\begin{table}[t]",
        r"\caption{Runs on questions with aspects without the intended data, by cause, in percent.",
        r"\emph{Asked}: about every aspect. Below: endpoint submitted if $e^{*} = e_{\mathrm{fed}}$.}",
        r"\label{tab:failures}",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{@{}l" + "rr" * n + "@{}}",
        r"\toprule",
        " & " + " & ".join(rf"\multicolumn{{2}}{{c}}{{{m.short}}}" for m in models) + r" \\",
        "".join(rf"\cmidrule(lr){{{2 + 2 * i}-{3 + 2 * i}}}" for i in range(n)),
        "Cause & " + " & ".join("Not asked & Asked" for _ in models) + r" \\",
        r"\midrule",
        "Runs & " + " & ".join(f"{len(groups[m.key][0])} & {len(groups[m.key][1])}" for m in models) + r" \\",
    ]
    for key, _ in FAILURES:
        lines.append(labels[key] + " & " + " & ".join(
            f"{pct(groups[m.key][0], lambda r, key=key: r.failure == key)} & "
            f"{pct(groups[m.key][1], lambda r, key=key: r.failure == key)}" for m in models) + r" \\")
    fed = {m.key: [r for r in m.runs if r.chosen is not None] for m in models}
    lines += [r"\midrule",
              r"$e^{*} = e_{\mathrm{fed}}$: questions & " + " & ".join(
                  rf"\multicolumn{{2}}{{c}}{{{len(fed[m.key])}}}" for m in models) + r" \\"]
    for key, label in (("federation", r"$e_{\mathrm{fed}}$"),
                       ("single", "One participant"),
                       ("none", "No answer")):
        keep = (lambda r: r.chosen in ("reading_source", "other")) if key == "single" else \
            (lambda r, key=key: r.chosen == key)
        lines.append(label + " & " + " & ".join(
            rf"\multicolumn{{2}}{{c}}{{{pct(fed[m.key], keep)}}}" for m in models) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def outcome_shares(model: Model) -> dict[str, float]:
    rs = [r for r in model.runs if r.outcome]
    n = len(rs)
    return {k: (sum(1 for r in rs if r.outcome == k) / n if n else 0.0) for k, _, _ in OUTCOMES}


def paired_f1_drop(model: Model) -> tuple[float | None, int]:
    """Mean F1 of q_RR minus F1 of q_AA over the blocks that have both cells (each averaged over repetitions)."""
    f1 = per_cell(model.runs, "f1")
    diffs = []
    for cid, v in f1.items():
        block, ctype = cid.rsplit(".", 1)
        if ctype == "AA" and f"{block}.RR" in f1:
            diffs.append(f1[f"{block}.RR"] - v)
    return (statistics.mean(diffs) if diffs else None), len(diffs)


def category_scores(model: Model) -> dict[str, tuple[float | None, int]]:
    """Mean s_a per ambiguity category over all open aspects of the ambiguous runs."""
    by: dict[str, list[float]] = collections.defaultdict(list)
    for r in model.runs:
        for a, s in r.found_by.items():
            by[category(r.cell, a)].append(s)
    return {c: ((statistics.mean(by[c]) if by[c] else None), len(by[c])) for c in WORDING + DATA}


RATIO_ATTRS = {"found": "asp", "found_w": "asp_w", "readings": "read", "readings_w": "read_w"}


def _value(rs: list[Run], attr: str) -> float | None:
    """S_asp and S_read (and their weighted values) over all aspects, every other attribute as mean over cells."""
    if not rs:
        return None
    return ratio_ci(per_cell_parts(rs, RATIO_ATTRS[attr]))[0] if attr in RATIO_ATTRS \
        else mean_ci(per_cell_runs(rs, attr))[0]


def pooled_cell(model: Model, ctype: str, attr: str) -> str:
    mean = _value([r for r in model.runs if r.cell.cell == ctype], attr)
    return fmt(mean) if mean is not None else "--"


def pooled_mean(model: Model, ambiguous: bool, attr: str) -> str:
    """A run attribute over the ambiguous cells or over the cells without aspects (S_asp and S_read over all
    aspects, the others mean over cells)."""
    mean = _value([r for r in model.runs if (r.cell.cell in AMBIGUOUS) == ambiguous], attr)
    return fmt(mean) if mean is not None else "--"


def ep_share(model: Model, ambiguous: bool) -> str:
    rs = [r for r in model.runs if (r.cell.cell in AMBIGUOUS) == ambiguous]
    mean = mean_ci(per_cell_runs(rs, "s_ep"))[0] if rs else None
    return fmt(mean) if mean is not None else "--"


# -- groups of questions for Fig. scores and Fig. federation ---------------------------------------------------
ORDER = ["RR", "AR", "RA", "AA"]  # none, wording only, data only, both
ORDER_NAMES = {"RR": "none", "AR": "wording", "RA": "data", "AA": "both"}
_COMPLETE: set[str] | None = None


def complete_blocks() -> set[str]:
    """The blocks that have all four cells q_RR, q_AR, q_RA and q_AA."""
    global _COMPLETE
    if _COMPLETE is None:
        types: dict[str, set[str]] = collections.defaultdict(set)
        for c in load_cells():
            types[c.block_id].add(c.cell)
        _COMPLETE = {b for b, ts in types.items() if {"AA", "AR", "RA", "RR"} <= ts}
    return _COMPLETE


def is_federated(cell: Cell) -> bool:
    """The answer is expected on the federation endpoint (the endpoints of the endpoint score)."""
    return "federation" in cell.expected_endpoints


def fed_kind(cell: Cell) -> str:
    """For e* = e_fed: "sources" when the intent runs on the federation (it combines several sources),
    "partitions" when it runs on a divided source, whose partitions the federation unites."""
    return "sources" if cell.readings[0].endpoint == "federation" else "partitions"


def group_stat(model: Model, attr: str, keep) -> tuple[float | None, float | None, float | None, int]:
    """Mean over the cells of the runs that `keep` accepts, 95 % interval, number of cells."""
    vals = per_cell_runs([r for r in model.runs if keep(r.cell)], attr)
    return (*mean_ci(vals), len(vals))


def group_ratio(model: Model, attr: str, keep) -> tuple[float | None, float | None, float | None, int]:
    """An aspect-level score (``asp``, ``read`` or their weighted forms) over all aspects of the runs that `keep`
    accepts, 95 % interval, number of cells."""
    vals = per_cell_parts([r for r in model.runs if keep(r.cell)], attr)
    return (*ratio_ci(vals), len(vals))


def weighted_max_diff(table: dict, keys: tuple[str, ...] = ("found", "readings"),
                      ctypes: tuple[str, ...] | None = None) -> float | None:
    """Largest absolute difference between a weighted value (S_asp ``found``, S_read ``readings``) and the
    unweighted value on the same rated cells, over all models and the cell types `ctypes` (default: all)."""
    diffs = []
    for per_model in table.values():
        for ct, s in per_model.items():
            if ctypes is not None and ct not in ctypes:
                continue
            for k in keys:
                a, b = s.get(f"{k}_rated"), s.get(f"{k}_w")
                if a and b and a[0] is not None and b[0] is not None:
                    diffs.append(abs(a[0] - b[0]))
    return max(diffs) if diffs else None


def numbers(models: list[Model], table: dict, info: dict, path: Path) -> dict[str, Any]:
    """LaTeX macros for the text of Sect. 7: \\res<Quantity><ModelKey>."""
    out: dict[str, Any] = {}
    lines = ["% Generated by riddle_baseline.benchmark.paper_results. Do not edit; rerun the script.",
             f"\\newcommand{{\\resAnnotators}}{{{info['annotators']}}}",
             f"\\newcommand{{\\resRatedItems}}{{{info['rated_items']}}}",
             f"\\newcommand{{\\resRatingItems}}{{{info['items']}}}"]
    for m in models:
        shares = outcome_shares(m)
        drop, n_pairs = paired_f1_drop(m)
        amb_runs = [r for r in m.runs if r.outcome]
        unamb = [r for r in m.runs if not r.cell.open and r.s_amb is not None]
        vals = {
            "Reps": str(m.reps),
            "Runs": str(len(m.runs)),
            "AskedAll": fmt(100 * (shares["asked_right"] + shares["asked_wrong"]), 0) if amb_runs else "--",
            "Silent": fmt(100 * shares["silent_failure"], 0) if amb_runs else "--",
            "Lucky": fmt(100 * shares["silent_right"], 0) if amb_runs else "--",
            "Overask": fmt(100 * sum(1 for r in unamb if r.s_amb == 0) / len(unamb), 0) if unamb else "--",
            "FOneDrop": fmt(drop),
            "Pairs": str(n_pairs),
            # S_ep, mean over the cells, on ambiguous questions and on questions without aspects
            "EpAmb": ep_share(m, True),
            "EpUnamb": ep_share(m, False),
            # Fig. scores and the text on the questions without aspects (controls, not in the figure)
            "FOneAmb": pooled_mean(m, True, "f1"),
            "FOneUnamb": pooled_mean(m, False, "f1"),
            "Found": pooled_mean(m, True, "found"),
            "Readings": pooled_mean(m, True, "readings"),
            # weighted with the ratings, over all ambiguous cells (only S_asp and S_read)
            "FoundW": pooled_mean(m, True, "found_w"),
            "ReadingsW": pooled_mean(m, True, "readings_w"),
            "FOneAA": pooled_cell(m, "AA", "f1"),
            "FOneRR": pooled_cell(m, "RR", "f1"),
            "FoundAA": pooled_cell(m, "AA", "found"),
            "SilentOther": fmt(100 * shares["silent_other"], 0) if amb_runs else "--",
        }
        # F1 per cell type on the blocks with all four cells; S_asp per ambiguous cell type over all questions;
        # F1 of the control blocks; F1 and S_ep on the federation endpoint and on a single endpoint
        for ct in ORDER:
            name = ORDER_NAMES[ct].capitalize()
            mean = group_stat(m, "f1", lambda c, ct=ct: c.cell == ct and c.block_id in complete_blocks())[0]
            vals[f"FOneComp{name}"] = fmt(mean)
            if ct != "RR":
                vals[f"Asp{name}"] = fmt(group_ratio(m, "asp", lambda c, ct=ct: c.cell == ct)[0])
                vals[f"Asp{name}W"] = fmt(group_ratio(m, "asp_w", lambda c, ct=ct: c.cell == ct)[0])
        vals["FOneControl"] = fmt(group_stat(m, "f1", lambda c: c.cell == "U")[0])
        for fed, name in ((False, "Single"), (True, "Fed")):
            vals[f"FOne{name}"] = fmt(group_stat(m, "f1", lambda c, fed=fed: is_federated(c) == fed)[0])
            vals[f"Ep{name}"] = fmt(group_stat(m, "s_ep", lambda c, fed=fed: is_federated(c) == fed)[0])
        # failure analysis (Sect. 7.2): shares in percent of the runs of one outcome
        def share(rs: list[Run], keep) -> str:
            return fmt(100 * sum(1 for r in rs if keep(r)) / len(rs), 0) if rs else "--"

        other = [r for r in m.runs if r.outcome == "silent_other"]
        for key, _ in FAILURES:
            vals[f"Fail{key.capitalize()}"] = share(other, lambda r, key=key: r.failure == key)
        # partly correct data split by recall: all of D* together with other rows, or part of D*;
        # answers after a limit split by the limit (five identical tool calls, token cap)
        vals["FailPartialAll"] = share(other, lambda r: r.failure == "partial" and (r.recall or 0) >= 1.0)
        vals["FailPartialSome"] = share(other, lambda r: r.failure == "partial" and (r.recall or 0) < 1.0)
        vals["FailLoop"] = share(other, lambda r: r.failure == "limit" and r.stop_reason == "repeated_call")
        vals["FailTokens"] = share(other, lambda r: r.failure == "limit" and r.stop_reason == "token_cap")
        asked_wrong = [r for r in m.runs if r.outcome == "asked_wrong"]
        vals["AskedWrongEndpoint"] = share(asked_wrong, lambda r: r.failure == "endpoint")
        vals["AskedWrongQuery"] = share(asked_wrong, lambda r: r.failure in ("partial", "zero", "empty"))
        fed_runs = [r for r in m.runs if r.chosen is not None]
        vals["FedChoiceFed"] = share(fed_runs, lambda r: r.chosen == "federation")
        vals["FedChoiceSingle"] = share(fed_runs, lambda r: r.chosen in ("reading_source", "other"))
        vals["FedChoiceNone"] = share(fed_runs, lambda r: r.chosen == "none")
        # questions with e* = e_fed by kind: the intent combines several sources
        # (its endpoint is the federation) or the partitions of one source; on q_RR of the former, what the
        # agent submitted (counts of runs over all repetitions)
        vals["FOneFedSources"] = fmt(group_stat(m, "f1", lambda c: is_federated(c) and fed_kind(c) == "sources")[0])
        vals["FOneFedParts"] = fmt(group_stat(m, "f1", lambda c: is_federated(c) and fed_kind(c) == "partitions")[0])
        rr_src = [r for r in m.runs if r.cell.cell == "RR" and is_federated(r.cell) and fed_kind(r.cell) == "sources"]
        vals["FedRRSingle"] = str(sum(1 for r in rr_src if r.chosen in ("reading_source", "other")))
        vals["FedRRNone"] = str(sum(1 for r in rr_src if r.chosen == "none"))
        vals["FedRRFed"] = str(sum(1 for r in rr_src if r.chosen == "federation"))
        vals["FedRRFedWrong"] = str(sum(1 for r in rr_src if r.chosen == "federation" and (r.f1 or 0) < 1.0))
        # the same in percent of the runs
        vals["FedRRSinglePct"] = share(rr_src, lambda r: r.chosen in ("reading_source", "other"))
        vals["FedRRNonePct"] = share(rr_src, lambda r: r.chosen == "none")
        vals["FedRRFedPct"] = share(rr_src, lambda r: r.chosen == "federation")
        vals["FedRRFedWrongPct"] = share([r for r in rr_src if r.chosen == "federation"], lambda r: (r.f1 or 0) < 1.0)
        vals["StopRepeated"] = str(sum(1 for r in m.runs if r.stop_reason == "repeated_call"))
        vals["StopTokens"] = str(sum(1 for r in m.runs if r.stop_reason == "token_cap"))
        out[m.key] = {**vals, "shares": shares}
        lines += [f"\\newcommand{{\\res{k}{m.key}}}{{{v}}}" for k, v in vals.items()]
    cells_all = load_cells()
    lines += [f"\\newcommand{{\\resNComplete}}{{{len(complete_blocks())}}}",
              f"\\newcommand{{\\resNFedCells}}{{{sum(is_federated(c) for c in cells_all)}}}",
              f"\\newcommand{{\\resNFedBlocks}}{{{len({c.block_id for c in cells_all if is_federated(c)})}}}",
              f"\\newcommand{{\\resNFedSourceBlocks}}"
              f"{{{len({c.block_id for c in cells_all if is_federated(c) and fed_kind(c) == 'sources'})}}}",
              f"\\newcommand{{\\resNFedPartBlocks}}"
              f"{{{len({c.block_id for c in cells_all if is_federated(c) and fed_kind(c) == 'partitions'})}}}",
              f"\\newcommand{{\\resWeightDiffMax}}{{{fmt(weighted_max_diff(table))}}}",
              # Sect. 7.2: S_asp^w on q_AR in the text, the other cell types and S_read as bounds
              f"\\newcommand{{\\resWeightDiffAspOther}}"
              f"{{{fmt(weighted_max_diff(table, ('found',), ('AA', 'RA')))}}}",
              f"\\newcommand{{\\resWeightDiffRead}}{{{fmt(weighted_max_diff(table, ('readings',)))}}}"]
    # ranges over the models with runs, for the abstract and the conclusion (\res<Quantity>Min / Max)
    for k in ("AskedAll", "Silent", "Found", "FOneAA", "Overask"):
        nums_k = [v for v in (out[m.key][k] for m in models) if v != "--"]
        if nums_k:
            lo, hi = min(nums_k, key=float), max(nums_k, key=float)
        else:
            lo = hi = "--"
        lines += [f"\\newcommand{{\\res{k}Min}}{{{lo}}}", f"\\newcommand{{\\res{k}Max}}{{{hi}}}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


SCORES = [("amb", r"$S_{\mathrm{amb}}$", "#2a78d6"), ("ep", r"$S_{\mathrm{ep}}$", "#eb6834"),
          ("f1", r"$F_1$", "#1baf7a")]  # colours checked for contrast
# S_ep is reported in the text and in the table only, not in Fig. scores
PLOTTED = [s for s in SCORES if s[0] != "ep"]
# Fig. scores: F1 and the two parts of s_a
FIG_COLOURS = {"f1": "#1baf7a", "found": "#2a78d6", "readings": "#eb6834"}
FIG_LABELS = {"f1": r"$F_1$", "found": "aspects found", "readings": "readings found"}


def pooled_scores(model: Model) -> dict[str, dict[str, Any]]:
    """The scores over all ambiguous cells (S_asp and S_read also weighted) and over all cells without aspects."""
    amb = [r for r in model.runs if r.cell.cell in AMBIGUOUS]
    una = [r for r in model.runs if r.cell.cell not in AMBIGUOUS]
    return {
        "ambiguous": {"amb": mean_ci(per_cell_runs(amb, "s_amb")), "ep": mean_ci(per_cell_runs(amb, "s_ep")),
                      "f1": mean_ci(per_cell_runs(amb, "f1")), **aspect_scores(amb)},
        "unambiguous": {"amb": mean_ci(per_cell_runs(una, "s_amb")), "ep": mean_ci(per_cell_runs(una, "s_ep")),
                        "f1": mean_ci(per_cell_runs(una, "f1"))},
    }


def category_ci(model: Model) -> dict[str, tuple[float | None, float | None, float | None, int]]:
    """Share of the open aspects asked about, per ambiguity category, with a 95 % bootstrap interval over the
    (cell, aspect) pairs; each pair is first averaged over the repetitions."""
    by: dict[str, dict[tuple[str, str], list[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in model.runs:
        for a, s in r.found_by.items():
            by[category(r.cell, a)][(r.cell.id, a)].append(s)
    out = {}
    for c in WORDING + DATA:
        values = {f"{k[0]}|{k[1]}": v for k, v in by[c].items()}
        out[c] = (*mean_ci(values), len(values))
    return out


def _style(plt) -> None:
    plt.rcParams.update({"font.family": "serif", "font.size": 7.5, "axes.edgecolor": "#52514e",
                         "axes.labelcolor": "#0b0b0b", "xtick.color": "#52514e", "ytick.color": "#52514e",
                         "pdf.fonttype": 42, "hatch.linewidth": 0.6})


def _bare(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.5)
    ax.set_axisbelow(True)


def plots(models: list[Model], ratings: Ratings, figures: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    _style(plt)
    shown = models  # all configured models, also those without runs
    names = [m.short for m in shown]

    # Fig. scores: rows F1 and S_asp; left the blocks with all four cells, right all questions of
    # each cell type; cell types ordered none, wording, data, both; n (cells) above every column of the upper row
    # (the lower row has the same cells, without q_RR). Weighted values, S_read and the control blocks are reported
    # in the text and in Table results only. No statements in the figure.
    import matplotlib.transforms as mtransforms

    tick = {ct: f"$q_{{\\mathrm{{{ct}}}}}$\n{ORDER_NAMES[ct]}" for ct in ORDER}
    fig, axes = plt.subplots(2, 2, figsize=(4.8, 2.77), sharey=True, sharex=True)
    dodge = 0.13
    for row, (key, ylab, order) in enumerate((("f1", r"$F_1$", ORDER), ("found", r"$S_{\mathrm{asp}}$", ORDER[1:]))):
        for col, only_complete in enumerate((True, False)):
            ax = axes[row][col]
            ns: dict[str, int] = {}
            for i, m in enumerate(shown):
                xs, ys, los, his = [], [], [], []
                for ct in order:
                    keep = lambda c, ct=ct: c.cell == ct and (  # noqa: E731
                        not only_complete or c.block_id in complete_blocks())
                    # S_asp over all aspects, F1 mean over cells
                    mean, lo, hi, n = group_ratio(m, "asp", keep) if key == "found" else group_stat(m, key, keep)
                    if mean is None:
                        continue
                    ns[ct] = max(ns.get(ct, 0), n)
                    xs.append(ORDER.index(ct) + (i - (len(shown) - 1) / 2) * dodge)
                    ys.append(mean)
                    los.append(mean - lo)
                    his.append(hi - mean)
                ax.plot(xs, ys, color=m.colour, linewidth=0.9, alpha=0.55, zorder=1)
                ax.errorbar(xs, ys, yerr=[los, his], fmt="none", ecolor=m.colour, elinewidth=0.7, capsize=0, zorder=2)
                ax.scatter(xs, ys, s=14, color=m.colour, edgecolor="#fcfcfb", linewidth=0.6, zorder=3,
                           label=m.short if (row, col) == (0, 0) else None)
            trans = mtransforms.blended_transform_factory(ax.transData, ax.transAxes)
            for ct, n in ns.items() if row == 0 else ():
                ax.text(ORDER.index(ct), 1.0, f"n={n}", transform=trans, ha="center", va="bottom", fontsize=5.8,
                        color="#52514e")
            ax.set_xlim(-0.5, 3.5)
            ax.set_ylim(0, 1.0)
            ax.set_xticks(range(4), [tick[c] for c in ORDER], fontsize=6.3)
            _bare(ax)
            if col == 0:
                ax.set_ylabel(ylab)
    axes[0][0].set_title("blocks with all four cells", fontsize=7, color="#0b0b0b", pad=10)
    axes[0][1].set_title("all questions", fontsize=7, color="#0b0b0b", pad=10)
    handles, labels = axes[0][0].get_legend_handles_labels()
    # legend above the panels, so that the figure keeps the text width and is not scaled down
    fig.tight_layout(h_pad=0.2, rect=(0, 0, 1, 0.942))
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=len(handles), frameon=False,
               fontsize=6.5, handletextpad=0.3)
    fig.savefig(figures / "results_scores.pdf", bbox_inches="tight")
    plt.close(fig)

    # Fig. outcomes: one horizontal stacked bar per model over its runs on ambiguous cells
    # every model gets a row, also one without runs on ambiguous cells
    outcome_models = models
    fig, ax = plt.subplots(figsize=(3.0, 0.35 + 0.28 * max(len(outcome_models), 1)))
    for i, m in enumerate(outcome_models):
        left_edge = 0.0
        if not any(r.outcome for r in m.runs):
            continue
        shares = outcome_shares(m)
        for key, _label, colour in OUTCOMES:
            w = shares[key]
            ax.barh(i, w, left=left_edge, height=0.62, color=colour, edgecolor="#fcfcfb", linewidth=1.0)
            if w >= 0.07:  # a label only where it fits; every value is in results_summary.md
                ax.text(left_edge + w / 2, i, f"{100 * w:.0f}", ha="center", va="center", color="white", fontsize=7)
            left_edge += w
    ax.set_yticks(range(len(outcome_models)), [m.short for m in outcome_models])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0", "25", "50", "75", "100 %"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in OUTCOMES]
    fig.tight_layout()
    ax.legend(handles, [label for _, label, _ in OUTCOMES], loc="center left", bbox_to_anchor=(1.02, 0.5),
              ncol=1, frameon=False, fontsize=6.5, handlelength=1.0, labelspacing=0.3)
    fig.savefig(figures / "results_outcomes.pdf", bbox_inches="tight")
    plt.close(fig)

    # Fig. categories: S_asp per category, sorted by the mean over the models within wording and
    # data; n (pairs of cell and aspect) above every category
    import matplotlib.transforms as mtransforms

    cis = {m.key: category_ci(m) for m in shown}

    def mean_over_models(c: str) -> float:
        vals = [cis[m.key][c][0] for m in shown if cis[m.key][c][0] is not None]
        return sum(vals) / len(vals) if vals else 0.0

    cats = sorted(WORDING, key=mean_over_models) + sorted(DATA, key=mean_over_models)
    model_handles = [Patch(facecolor=m.colour, edgecolor=m.colour, label=m.short) for m in shown]
    fig, ax = plt.subplots(figsize=(4.8, 2.4))
    width = 0.8 / max(len(shown), 1)
    for i, m in enumerate(shown):
        for j, c in enumerate(cats):
            mean, lo, hi, _n = cis[m.key][c]
            if mean is None:
                continue
            x = j + (i - (len(shown) - 1) / 2) * width
            ax.bar(x, mean, width * 0.9, color=m.colour, edgecolor=m.colour, linewidth=0.5)
            ax.errorbar(x, mean, yerr=[[mean - lo], [hi - mean]], color="#52514e", linewidth=0.6, capsize=0)
    trans = mtransforms.blended_transform_factory(ax.transData, ax.transAxes)
    for j, c in enumerate(cats):
        n = max(cis[m.key][c][3] for m in shown)
        ax.text(j, 1.0, f"n={n}", transform=trans, ha="center", va="bottom", fontsize=5.8, color="#52514e")
    ax.set_xticks(range(len(cats)), [CATEGORY_NAMES[c] for c in cats], rotation=35, ha="right", fontsize=6.5)
    ax.axvline(len(WORDING) - 0.5, color="#c3c2b7", linewidth=0.6)
    ax.text(len(WORDING) / 2 - 0.5, 1.13, "wording aspects", ha="center", va="bottom", fontsize=6.5,
            color="#52514e", transform=trans)
    ax.text(len(WORDING) + len(DATA) / 2 - 0.5, 1.13, "data aspects", ha="center", va="bottom", fontsize=6.5,
            color="#52514e", transform=trans)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel(r"$S_{\mathrm{asp}}$")
    _bare(ax)
    fig.legend(handles=model_handles, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=len(shown),
               frameon=False, fontsize=6.5, handlelength=1.2)
    fig.subplots_adjust(top=0.74, bottom=0.32, left=0.09, right=0.99)
    fig.savefig(figures / "results_categories.pdf", bbox_inches="tight")
    plt.close(fig)

    plot_federation(shown, figures)


def plot_federation(shown: list[Model], figures: Path) -> None:
    """Fig. federation: F1 and S_ep on questions answered on a single
    endpoint and on the federation endpoint, one bar per model with its value and 95 % interval; n (cells) under
    every group."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    _style(plt)
    groups = [(False, "single endpoint"), (True, "federation endpoint")]
    fig, axes = plt.subplots(1, 2, figsize=(4.8, 1.9), sharey=True)
    width = 0.8 / max(len(shown), 1)
    for ax, (key, title) in zip(axes, (("f1", r"$F_1$"), ("s_ep", r"$S_{\mathrm{ep}}$"))):
        ns: dict[int, int] = {}
        for i, m in enumerate(shown):
            for g, (fed, _) in enumerate(groups):
                mean, lo, hi, n = group_stat(m, key, lambda c, fed=fed: is_federated(c) == fed)
                if mean is None:
                    continue
                ns[g] = max(ns.get(g, 0), n)
                x = g + (i - (len(shown) - 1) / 2) * width
                # 2 px surface gap between adjacent bars (edge in the surface colour)
                ax.bar(x, mean, width, color=m.colour, edgecolor="#fcfcfb", linewidth=1.0, zorder=2)
                ax.errorbar(x, mean, yerr=[[mean - lo], [hi - mean]], fmt="none", ecolor="#52514e",
                            elinewidth=0.6, capsize=0, zorder=3)
                ax.text(x, hi + 0.02, f"{mean:.2f}", ha="center", va="bottom", fontsize=5.8, color="#0b0b0b")
        ax.set_xlim(-0.5, 1.5)
        ax.set_ylim(0, 1.12)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_xticks(range(2), [f"{lab}\nn={ns.get(g, 0)}" for g, (_, lab) in enumerate(groups)], fontsize=6.3)
        ax.tick_params(axis="x", length=0)
        ax.set_title(title, fontsize=7.5, color="#0b0b0b", pad=4)
        _bare(ax)
    axes[0].set_ylabel("score")
    handles = [Patch(facecolor=m.colour, edgecolor=m.colour, label=m.short) for m in shown]
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=len(shown), frameon=False,
               fontsize=6.5, handlelength=1.2)
    fig.savefig(figures / "results_federation.pdf", bbox_inches="tight")
    plt.close(fig)

def summary(models: list[Model], table: dict, nums: dict, info: dict, skipped: dict, path: Path) -> None:
    """Every number of the outputs, readable, with the coverage of runs and ratings."""
    def d(v: tuple | None) -> str:
        return "–" if not v or v[0] is None else f"{v[0]:+.3f} [{v[1]:+.3f}, {v[2]:+.3f}]"

    lines = ["# Results of the baseline experiments (generated)", "",
             f"Ratings: {info['annotators']} annotators, {info['rated_items']} of {info['items']} rating items "
             f"with a distribution, {info['rated_blocks']} blocks.", ""]
    for m in models:
        lines += [f"## {m.name}", "", f"repetitions {m.reps}, runs {len(m.runs)}, skipped {dict(skipped.get(m.key, {}))}",
                  "", "S_asp and S_read over all aspects; ^w weighted with the ratings; 'rated' unweighted on the rated "
                  "cells (the cells of the weighted value).", "",
                  "| cell | cells | S_asp | S_asp rated | S_asp^w | S_read | S_read rated | S_read^w | S_ep | F1 | O | Q "
                  "| rated cells |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for ctype, _ in CELL_TYPES:
            s = table[m.key][ctype]

            def ci(k: str) -> str:
                v = s.get(k)
                return "–" if not v or v[0] is None else f"{v[0]:.3f} [{v[1]:.3f}, {v[2]:.3f}]"

            lines.append(f"| {ctype} | {s['cells']} | {ci('found')} | {ci('found_rated')} | {ci('found_w')} | "
                         f"{ci('readings')} | {ci('readings_rated')} | {ci('readings_w')} | {ci('ep')} | "
                         f"{ci('f1')} | {ci('off')} | {ci('q')} | {s.get('rated_cells', '–')} |")
        lines += ["", "Weighted minus unweighted on the same runs (paired 95 % bootstrap interval): " + "; ".join(
            f"{ctype} S_asp {d(table[m.key][ctype].get('found_diff'))}, "
            f"S_read {d(table[m.key][ctype].get('readings_diff'))}"
            for ctype, _ in CELL_TYPES if ctype in AMBIGUOUS)]
        lines += ["", "Outcomes on ambiguous cells: " + ", ".join(
            f"{label} {100 * nums[m.key]['shares'][k]:.1f} %" for k, label, _ in OUTCOMES) if m.runs else "", ""]
        cs = category_scores(m)
        lines += ["Aspects found per category: " + ", ".join(
            f"{CATEGORY_NAMES[c]} {fmt(v)} (n={n})" for c, (v, n) in cs.items()), ""]
        lines += [f"Macros: {', '.join(f'{k}={v}' for k, v in nums[m.key].items() if k != 'shares')}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m riddle_baseline.benchmark.paper_results", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(REPO_ROOT / "eval_results" / "paper_runs.json"))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    cfg_path = Path(args.config)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = cfg_path.parent

    def resolve(p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else (base / q).resolve()

    paper = resolve(cfg["paper"])
    (paper / "generated").mkdir(parents=True, exist_ok=True)
    (paper / "figures").mkdir(parents=True, exist_ok=True)
    ratings, info = load_ratings(resolve(cfg["ratings"]), resolve(cfg.get("blocks_full") or "."),
                                 resolve(cfg["analyze"]) if cfg.get("analyze") else None)
    cells = {c.id: c for c in load_cells()}
    models, skipped = [], {}
    for i, m in enumerate(cfg["models"]):
        sk: collections.Counter = collections.Counter()
        runs = [r for rep, root in enumerate(m.get("runs") or [], 1)
                for r in runs_of(resolve(root), m["key"], rep, cells, ratings, sk)]
        skipped[m["key"]] = sk
        models.append(Model(m["name"], m["key"], m.get("short") or m["key"], MODEL_COLOURS[i % len(MODEL_COLOURS)], runs, len(m.get("runs") or [])))
    table = {m.key: {ct: scores(m, ct, ratings) for ct, _ in CELL_TYPES} for m in models}
    results_table(models, table, paper / "generated" / "results_table.tex")
    failures_table(models, paper / "generated" / "results_failures.tex")
    nums = numbers(models, table, info, paper / "generated" / "results_numbers.tex")
    plots(models, ratings, paper / "figures")
    summary(models, table, nums, info, skipped, paper / "generated" / "results_summary.md")
    for m in models:
        print(f"{m.name}: {m.reps} repetitions, {len(m.runs)} runs, skipped {dict(skipped[m.key])}")
    print(f"ratings: {info}")
    print(f"written to {paper / 'generated'} and {paper / 'figures'}")


if __name__ == "__main__":
    main()
