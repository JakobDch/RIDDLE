"""Rankers order the candidates of a search: which schema element or data value a term refers to.

The agent's tools hand a ranker a query text and a dict of candidate descriptions and get back the best
candidates, best first. The baseline of the paper (``baseline``) ranks by embedding similarity
(:class:`LocalRanker`) and shows the candidates in rank order only, without probabilities and without the
``competing`` signal (:class:`UnscoredRanker`).
"""

from collections.abc import Callable

from riddle_baseline.rankers.base import COMPETING_RATIO, Ranker, UnscoredRanker, competing
from riddle_baseline.rankers.local import LocalRanker

RANKERS: dict[str, Callable[..., Ranker]] = {
    "baseline": lambda **kw: UnscoredRanker(LocalRanker(**kw)),
    "local": LocalRanker,
}


def build_ranker(name: str, **kwargs) -> Ranker:
    try:
        factory = RANKERS[name]
    except KeyError:
        raise ValueError(f"Unknown ranker {name!r}. Choose one of {sorted(RANKERS)}.") from None
    return factory(**kwargs)


__all__ = ["COMPETING_RATIO", "LocalRanker", "RANKERS", "Ranker", "UnscoredRanker", "build_ranker", "competing"]
