"""Who answers when the agent asks.

The agent has exactly one way to involve the user: the ``ask_user`` tool, which
calls :meth:`UserProxy.ask`. Implementations of that interface:

``AxisUserProxy``  the simulated user of the benchmark: it picks among the answers
                   the agent offers (:mod:`riddle_baseline.benchmark.axis_user`).
``HumanProxy``     a real person: the question is queued, the caller delivers it
                   and later supplies the answer.
``AutoProxy``      nobody: a fixed reply telling the agent to proceed with its
                   best reading.

Because the agent cannot tell them apart, a run with a person and a run with the
simulated user differ in nothing but who answered.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# The fixed choice every structured question offers besides the agent's options,
# and what the agent is told when the user picks it.
DONT_KNOW = "I don't know."
DONT_KNOW_RESPONSE = (
    "The user does not know. Proceed with your best interpretation of the original question, "
    "state the assumption you made in the explanation, and continue."
)

AUTO_RESPONSE = (
    "No user is available to clarify. Proceed with your best interpretation of the "
    "original question, state the assumption you made in the explanation, and continue."
)


@dataclass
class Answer:
    text: str
    record: dict[str, Any] = field(default_factory=dict)


def with_options(question: str, options: list[str] | None) -> str:
    """A question as one text: the question, then the answers the agent offers, numbered."""
    if not options:
        return question
    return question + "\n\nOffered answers:\n" + "\n".join(f"{i}. {o}" for i, o in enumerate(options, 1))


@runtime_checkable
class UserProxy(Protocol):
    name: str

    async def ask(self, question: str, options: list[str] | None = None) -> Answer:
        """``options``: the answers the agent offers to pick from; None or empty for an open question."""
        ...


class AutoProxy:
    name = "auto"

    def __init__(self, response: str = AUTO_RESPONSE):
        self.response = response

    async def ask(self, question: str, options: list[str] | None = None) -> Answer:
        return Answer(self.response, {"kind": "auto"})


@dataclass
class PendingQuestion:
    question: str
    asked_at: float
    future: asyncio.Future[str]
    options: list[str] = field(default_factory=list)


class HumanProxy:
    """A real person on the other end of a queue.

    ``ask`` parks the agent until :meth:`answer` is called. The caller reads
    pending questions with :meth:`next_question`, shows them to the person and
    passes the reply to :meth:`answer`.
    """

    name = "human"

    def __init__(self) -> None:
        self._queue: asyncio.Queue[PendingQuestion] = asyncio.Queue()
        self._pending: PendingQuestion | None = None
        self._lock = asyncio.Lock()

    async def ask(self, question: str, options: list[str] | None = None) -> Answer:
        loop = asyncio.get_running_loop()
        pending = PendingQuestion(question, time.time(), loop.create_future(), list(options or []))
        async with self._lock:
            self._pending = pending
        await self._queue.put(pending)
        text = await pending.future
        async with self._lock:
            self._pending = None
        return Answer(text, {"kind": "human", "asked_at": pending.asked_at, "answered_at": time.time()})

    async def next_question(self) -> PendingQuestion:
        """Block until the agent asks something."""
        return await self._queue.get()

    @property
    def pending(self) -> PendingQuestion | None:
        return self._pending

    def answer(self, text: str) -> bool:
        """Deliver the person's answer. Returns False if nothing is pending."""
        pending = self._pending
        if pending is None or pending.future.done():
            return False
        pending.future.set_result(text)
        return True

    def cancel(self, reason: str = "run cancelled") -> None:
        pending = self._pending
        if pending is not None and not pending.future.done():
            pending.future.set_exception(asyncio.CancelledError(reason))


USER_PROXIES = {"auto": AutoProxy, "human": HumanProxy}
