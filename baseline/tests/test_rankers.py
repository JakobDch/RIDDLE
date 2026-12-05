from __future__ import annotations

import pytest

from riddle_baseline.rankers import build_ranker
from riddle_baseline.rankers.base import UnscoredRanker, competing
from riddle_baseline.rankers.local import LocalRanker, softmax


def word_embedding(texts):
    """Deterministic bag-of-words vectors over a fixed vocabulary."""
    vocab = ["well", "depth", "company", "operator", "field", "deep", "hole", "firm"]
    out = []
    for t in texts:
        words = t.lower().replace(",", " ").split()
        out.append([float(sum(1 for w in words if w == v)) for v in vocab])
    return out


def test_competing_flags_close_candidates():
    ranked = [("a", 0.5), ("b", 0.4), ("c", 0.05)]
    res = competing(ranked, lambda k: k.upper())
    assert res is not None and res["candidates"] == ["A", "B"]
    assert competing([("a", 0.9), ("b", 0.1)], lambda k: k) is None
    assert competing([("a", 0.9)], lambda k: k) is None


def test_softmax_sums_to_one():
    probs = softmax([0.9, 0.5, 0.1], temperature=0.1)
    assert abs(sum(probs) - 1) < 1e-9 and probs[0] > probs[1] > probs[2]


def test_local_ranker_ranks_by_similarity_and_caches(tmp_path):
    calls = {"n": 0}

    def embed(texts):
        calls["n"] += 1
        return word_embedding(texts)

    ranker = LocalRanker(embed=embed, model="fake", temperature=0.2, cache_path=tmp_path / "cache.jsonl")
    options = {"w": "well depth hole", "c": "company operator firm", "f": "field"}
    ranked = ranker.rank("deep well", "", options, min_p=0.0, top_k=3)
    assert ranked[0][0] == "w"
    assert abs(sum(p for _, p in ranked) - 1) < 1e-9
    n_before = calls["n"]
    ranker.rank("deep well", "", options, min_p=0.0, top_k=3)
    assert calls["n"] == n_before, "second call must be served from the cache"
    # a fresh ranker on the same cache file does not embed again
    again = LocalRanker(embed=embed, model="fake", temperature=0.2, cache_path=tmp_path / "cache.jsonl")
    again.rank("deep well", "", options, min_p=0.0, top_k=3)
    assert calls["n"] == n_before
    assert again.stats()["ranker"] == "local"


def test_local_ranker_respects_top_k_and_min_p(tmp_path):
    ranker = LocalRanker(embed=word_embedding, model="fake", temperature=0.05, cache_path=tmp_path / "cache.jsonl")
    options = {f"o{i}": "field" for i in range(20)} | {"w": "well"}
    ranked = ranker.rank("well", "", options, min_p=0.5, top_k=5)
    assert ranked == [("w", pytest.approx(ranked[0][1]))] and ranked[0][1] > 0.5


def test_build_ranker_rejects_unknown():
    with pytest.raises(ValueError):
        build_ranker("nope")


def test_unscored_ranker_keeps_order_and_withholds_signal(tmp_path):
    inner = LocalRanker(embed=word_embedding, model="fake", temperature=0.2, cache_path=tmp_path / "cache.jsonl")
    base = UnscoredRanker(inner)
    opts = {"w": "well", "c": "company"}
    assert base.scored is False and inner.scored is True
    assert base.rank("Search term: well", "", opts, min_p=0.0, top_k=5) == inner.rank(
        "Search term: well", "", opts, min_p=0.0, top_k=5)
    assert base.stats()["ranker"] == "baseline" and base.stats()["retrieval"] == "local"


def test_build_ranker_knows_the_baseline(tmp_path):
    from riddle_baseline.rankers import RANKERS
    assert {"baseline", "local"} <= set(RANKERS)
    base = build_ranker("baseline", embed=word_embedding, model="fake", cache_path=tmp_path / "cache.jsonl")
    assert base.scored is False and base.name == "baseline"
