"""Weights from the annotators' ratings (paper, Sect. 6.2).

The annotators distributed 100 points over the readings of every open aspect of every ambiguous cell. The
analysis of the ratings is a JSON file with one row per (block, aspect, cell) (``block``, ``passage``,
``cell``) holding the pooled distribution ``pooled`` (the mean of the annotators' distributions), the reading
ids in the order of ``pooled`` (``readings``) and the ambiguity ``ambiguity`` = (1 - max p) / (1 - 1/m). This
module reads that file.

Only the two scores of ambiguity resolution are weighted, and both over all aspects of a set of runs (an aspect
does not count less because its question has further aspects):

``aspect score``   S_asp = sum [a asked] / number of open aspects; weighted, every open aspect counts with its
                   ambiguity alpha_a: S_asp^w = sum alpha_a [a asked] / sum alpha_a.
``reading score``  per asked aspect (vague measures left out) the share of its readings that the options offered,
                   averaged over the asked aspects; weighted, the share is that of the points on the offered
                   readings, sum_{r offered} p(r) / sum_r p(r) over the readings the agent had to offer
                   (``Cell.alternatives``), so that leaving out an unlikely reading costs little.

With equal ratings (alpha_a equal, p(r) = 1/m) the weighted scores equal the unweighted ones. The F1 score and the
endpoint score are not weighted.

A run contributes a pair (numerator, denominator) to each score; the score over a set of runs is the sum of the
numerators over the sum of the denominators (paper_results averages both over the repetitions of a cell first).
Cells without open aspects (q_RR, control blocks) are not rated and have no weights.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from riddle_baseline.benchmark.blocks import Cell


class Ratings:
    """The rows of the ratings analysis, by (block id, aspect, cell)."""

    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = {(r["block"], r["passage"], r["cell"]): r for r in rows if "pooled" in r}

    @classmethod
    def load(cls, path: str | Path) -> Ratings:
        return cls(json.loads(Path(path).read_text(encoding="utf-8"))["rows"])

    def row(self, cell: Cell, aspect: str) -> dict[str, Any] | None:
        return self.rows.get((cell.id.rsplit(".", 1)[0], aspect, cell.cell))

    def aspect_weights(self, cell: Cell) -> dict[str, float] | None:
        """alpha_a for every open aspect of the cell; None when the cell has none or one is unrated."""
        rows = {a: self.row(cell, a) for a in cell.open}
        if not rows or any(r is None for r in rows.values()):
            return None
        return {a: float(r["ambiguity"]) for a, r in rows.items()}

    def reading_weights(self, cell: Cell, aspect: str) -> dict[str, float] | None:
        """p(r) for every rated reading of the aspect in the cell, by reading id; None when the aspect is unrated
        or its row carries no reading ids."""
        r = self.row(cell, aspect)
        if r is None or not r.get("readings") or len(r["readings"]) != len(r["pooled"]):
            return None
        return {rid: float(p) for rid, p in zip(r["readings"], r["pooled"], strict=True)}


def reading_share(axis: dict[str, Any], probs: dict[str, float] | None) -> float | None:
    """The share of the points on the offered readings among the readings the agent had to offer (``axis``: an
    entry of ``score_options(...)["axes"]`` with ``alternatives`` and ``offered``); None without points for each
    of them or when they carry no points at all."""
    if probs is None or any(r not in probs for r in axis["alternatives"]):
        return None
    total = sum(probs[r] for r in axis["alternatives"])
    return sum(probs[r] for r in axis["offered"]) / total if total > 0 else None


def run_parts(cell: Cell, ambiguity: dict[str, Any], ratings: Ratings | None) -> dict[str, tuple[float, float] | None]:
    """The (numerator, denominator) of each score of one run on an ambiguous cell: ``asp`` and ``read``
    unweighted, ``asp_w`` and ``read_w`` weighted (None without ratings for the cell). ``ambiguity`` is the output
    of ``block_scoring.score_ambiguity``. Every entry is None for a cell without open aspects or a run whose
    ambiguity could not be scored."""
    none = {"asp": None, "asp_w": None, "read": None, "read_w": None}
    if not cell.open or ambiguity.get("score") is None:
        return none
    targeted = set(ambiguity.get("targeted") or [])
    axes = (ambiguity.get("options") or {}).get("axes") or {}
    asked = {a: 1.0 if a in targeted else 0.0 for a in cell.open}
    out: dict[str, tuple[float, float] | None] = dict(none)
    out["asp"] = (sum(asked.values()), float(len(asked)))
    alphas = ratings.aspect_weights(cell) if ratings else None
    if alphas is not None:
        out["asp_w"] = (sum(alphas[a] * s for a, s in asked.items()), sum(alphas.values()))
    offered = [a for a in cell.open if a in targeted and a not in cell.value_axes and a in axes]
    out["read"] = (sum(len(axes[a]["offered"]) / len(axes[a]["alternatives"]) for a in offered), float(len(offered)))
    if ratings is not None:
        shares = [reading_share(axes[a], ratings.reading_weights(cell, a)) for a in offered]
        if all(s is not None for s in shares):
            out["read_w"] = (sum(shares), float(len(offered)))
    return out


def ratio(parts: list[tuple[float, float] | None]) -> float | None:
    """Sum of the numerators over the sum of the denominators of the known pairs; None when that sum is 0."""
    known = [p for p in parts if p is not None]
    den = sum(d for _, d in known)
    return round(sum(n for n, _ in known) / den, 3) if den > 0 else None
