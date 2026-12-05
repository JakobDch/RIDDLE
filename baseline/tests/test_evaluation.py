from __future__ import annotations

from riddle_baseline.benchmark.evaluation import projected_match, row_set


def b(**cols):
    return {k: {"value": str(v)} for k, v in cols.items()}


def test_row_set_normalises_numbers_and_ignores_helper_columns():
    rows = [b(n="56.0", _label="x"), b(n="56")]
    assert row_set(rows) == {frozenset({"56"})}


def test_projected_match_ignores_extra_columns_and_order():
    gt = [b(well="W-1", depth="100"), b(well="W-2", depth="200")]
    got = [b(iri="i2", depth="200.0", well="W-2"), b(iri="i1", depth="100", well="W-1")]
    assert projected_match(gt, got) is True
    assert projected_match(gt, got[:1]) is False

