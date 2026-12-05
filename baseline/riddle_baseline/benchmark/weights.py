"""Weights from the annotators' ratings (paper, appendix "Weights").

The annotators distributed 100 points over the readings of every open aspect of every ambiguous cell. The
analysis of the ratings is a JSON file with one row per (block, aspect, cell) (``block``, ``passage``,
``cell``) holding the pooled distribution ``pooled``, the mean share of the intended reading ``p_intent``
("none of these" counts 0 for it, "unclear" is left out) and the ambiguity ``ambiguity`` =
(1 - max p) / (1 - 1/k). This module reads that file and weights runs:

``aspect weight``    alpha_a = ambiguity of the aspect in the cell; the weighted ambiguity score of a run is
                     sum(alpha_a * s_a) / sum(alpha_a) over its open aspects.
``F1 weight``        w = 1 - prod_a p(r_a*) over the open aspects of the cell: the probability that the
                     annotators would not choose the intent; the readings of different aspects are taken as
                     chosen independently. Aggregated as sum(w * F1) / sum(w).
``endpoint weight``  weighted only when the cell has an open source aspect and its readings are not rated
                     evenly, else 1. For a source aspect: (1 - p(r_a*)) / (1 - 1/k), which is 1 when the points
                     are distributed evenly, below 1 when the intended endpoint is the likely one and above 1
                     when it is an unlikely one (as for the F1 weight, a less likely intent counts more).

Cells without open aspects (RR, control blocks) are not rated: they have no aspect or F1 weight (``None``)
and enter only the unweighted values; their endpoint weight is 1.
"""

from __future__ import annotations

import json
from math import prod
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

    def f1_weight(self, cell: Cell) -> float | None:
        """w = 1 - prod p(r_a*) over the open aspects; None when the cell has none or one is unrated."""
        rows = [self.row(cell, a) for a in cell.open]
        if not rows or any(r is None or r.get("p_intent") is None for r in rows):
            return None
        return round(1 - prod(float(r["p_intent"]) for r in rows), 4)

    def endpoint_weight(self, cell: Cell) -> float:
        """1 unless the cell has an open source aspect whose readings are not rated evenly."""
        sources = [a for a in cell.open if cell.axes[a].type == "source"]
        weights = []
        for a in sources:
            r = self.row(cell, a)
            if r is None or r.get("p_intent") is None:
                continue
            k = len(r["pooled"])
            weights.append((1 - float(r["p_intent"])) / (1 - 1 / k))
        return round(prod(weights), 4) if weights else 1.0


def weighted_ambiguity(aspect_scores: dict[str, float] | None, weights: dict[str, float] | None) -> float | None:
    """sum(alpha_a * s_a) / sum(alpha_a); None without scores, weights or any weight above 0."""
    if not aspect_scores or not weights:
        return None
    total = sum(weights.get(a, 0.0) for a in aspect_scores)
    if total <= 0:
        return None
    return round(sum(weights.get(a, 0.0) * s for a, s in aspect_scores.items()) / total, 3)


def weighted_mean(pairs: list[tuple[float | None, float | None]]) -> float | None:
    """sum(w * x) / sum(w) over the pairs (x, w) where both are known."""
    known = [(x, w) for x, w in pairs if x is not None and w is not None]
    total = sum(w for _, w in known)
    return round(sum(x * w for x, w in known) / total, 3) if total > 0 else None


def run_weights(cell: Cell, ambiguity: dict[str, Any], ratings: Ratings) -> dict[str, Any]:
    """The weights of one run and its weighted ambiguity score."""
    alphas = ratings.aspect_weights(cell)
    return {"aspect_weights": alphas, "f1_weight": ratings.f1_weight(cell),
            "endpoint_weight": ratings.endpoint_weight(cell),
            "weighted_ambiguity": weighted_ambiguity(ambiguity.get("aspect_scores"), alphas)}
