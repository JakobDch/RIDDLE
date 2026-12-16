"""Comparing result tables: value normalisation and row sets.

Correctness compares result sets, not query text. Numbers are compared to four significant digits; the column
by column F1 of the paper is in :func:`riddle_baseline.benchmark.block_scoring.column_f1`.
"""

from __future__ import annotations

from itertools import permutations


def _norm(v: str) -> str:
    try:
        return f"{float(v):.4g}"
    except ValueError:
        return v.strip()


def row_set(bindings: list[dict]) -> set[frozenset]:
    return {frozenset(_norm(x["value"]) for k, x in b.items() if not k.startswith("_") and isinstance(x, dict))
            for b in bindings}


def projected_match(gt_bindings: list[dict], got_bindings: list[dict]) -> bool:
    """True if some choice of the answer's columns reproduces the intent's rows exactly
    (extra helper columns such as labels or IRIs are ignored)."""
    gt_cols = sorted({k for b in gt_bindings for k in b if not k.startswith("_")})
    got_cols = sorted({k for b in got_bindings for k in b if not k.startswith("_")})
    if not gt_cols or len(got_cols) < len(gt_cols) or len(got_cols) > 8:
        return False

    def rows(bs, cols):
        return {tuple(_norm(b[c]["value"]) if c in b else None for c in cols) for b in bs}

    target = rows(gt_bindings, gt_cols)
    return any(rows(got_bindings, list(perm)) == target for perm in permutations(got_cols, len(gt_cols)))
