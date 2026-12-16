"""The ranker contract shared by all variants."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

# Offline measurement on property aspects: TPR 0.62 / FPR 0.36 at 0.3.
COMPETING_RATIO = 0.3

Ranked = list[tuple[str, float]]


@runtime_checkable
class Ranker(Protocol):
    """Ranks candidate options for a query text.

    ``options`` maps an option key to its description. The result lists
    ``(key, probability)`` pairs, best first, at most ``top_k`` of them and none
    below ``min_p``. Probabilities of one call are comparable with each other;
    that is all the ``competing`` signal needs.

    ``scored`` is False only for the baseline: the tools then show the candidates
    in rank order but without probabilities and without ``competing``.
    """

    name: str
    scored: bool

    def rank(self, query: str, instructions: str, options: dict[str, str], *,
             min_p: float, top_k: int) -> Ranked: ...

    def stats(self) -> dict: ...


def competing(ranked: Ranked, label: Callable[[str], str], ratio: float = COMPETING_RATIO) -> dict | None:
    """The agent's ambiguity cue: candidates whose probability is within ``ratio`` of the best."""
    if len(ranked) < 2 or ranked[0][1] <= 0 or ranked[1][1] / ranked[0][1] < ratio:
        return None
    cut = ranked[0][1] * ratio
    return {
        "candidates": [label(k) for k, p in ranked if p >= cut],
        "note": "These fit the term about equally well. If they would give the user "
                "different answers, the user's intent decides — ask which one is meant.",
    }


class UnscoredRanker:
    """The baseline: another ranker's candidates and order, with the ambiguity signal withheld.

    The tools see ``scored = False`` and drop probabilities and ``competing``; the agent's
    prompt drops the paragraph on them. Retrieval is the wrapped ranker's, so the baseline
    and that ranker differ in the signal only.
    """

    scored = False

    def __init__(self, inner: Ranker, name: str = "baseline"):
        self.inner = inner
        self.name = name

    def rank(self, query: str, instructions: str, options: dict[str, str], *, min_p: float, top_k: int) -> Ranked:
        return self.inner.rank(query, instructions, options, min_p=min_p, top_k=top_k)

    def stats(self) -> dict:
        return {**self.inner.stats(), "ranker": self.name, "retrieval": self.inner.name}
