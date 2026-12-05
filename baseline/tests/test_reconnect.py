"""A lost connection is waited for and the request sent again; everything else keeps its meaning."""

from __future__ import annotations

import httpx
import openai
import pytest

from riddle_baseline import reconnect
from riddle_baseline.benchmark.infrastructure import wait_for_memory, wait_for_quiet

REQ = httpx.Request("POST", "http://localhost:8080/sparql")


def _lost():
    return httpx.ReadError("[WinError 10054] connection closed by the remote host", request=REQ)


def test_what_counts_as_a_lost_connection():
    assert reconnect.is_connection_lost(_lost())
    assert reconnect.is_connection_lost(httpx.ConnectError("refused", request=REQ))
    assert reconnect.is_connection_lost(openai.APIConnectionError(request=httpx.Request("POST", "https://x.ai/v1")))
    # too slow is not lost: the agent is told to make the query cheaper, the model call ends as before
    assert not reconnect.is_connection_lost(httpx.ReadTimeout("slow", request=REQ))
    assert not reconnect.is_connection_lost(openai.APITimeoutError(request=httpx.Request("POST", "https://x.ai/v1")))
    assert not reconnect.is_connection_lost(ValueError("no tool call"))
    wrapped = RuntimeError("outer")
    wrapped.__cause__ = _lost()
    assert reconnect.is_connection_lost(wrapped)


def test_the_request_is_sent_again_once_the_other_side_answers():
    reconnect.take_waits()
    outcomes = iter([_lost(), "rows"])
    probes = iter([False, True])
    probed = []

    def call():
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    def probe(origin):
        probed.append(origin)
        return next(probes)

    assert reconnect.reconnecting(call, "SPARQL query", probe=probe, sleep=lambda s: None) == "rows"
    assert probed == ["http://localhost:8080/", "http://localhost:8080/"]
    waits = reconnect.take_waits()
    assert len(waits) == 1 and waits[0]["what"] == "SPARQL query" and "ReadError" in waits[0]["error"]
    assert reconnect.take_waits() == []


def test_other_errors_are_raised_at_once():
    calls = []

    def call():
        calls.append(1)
        raise httpx.ReadTimeout("slow", request=REQ)

    with pytest.raises(httpx.ReadTimeout):
        reconnect.reconnecting(call, "q", probe=lambda o: True, sleep=lambda s: None)
    assert len(calls) == 1


def test_it_gives_up_loudly():
    def call():
        raise _lost()

    # the other side does not come back in time: the original error, as before
    with pytest.raises(httpx.ReadError):
        reconnect.reconnecting(call, "q", probe=lambda o: False, sleep=lambda s: None, max_wait=0)
    # it comes back, but the request keeps failing (e.g. a result the endpoint breaks off): at most MAX_REPEATS
    calls = []

    def failing():
        calls.append(1)
        raise _lost()

    with pytest.raises(httpx.ReadError):
        reconnect.reconnecting(failing, "q", probe=lambda o: True, sleep=lambda s: None)
    assert len(calls) == reconnect.MAX_REPEATS + 1
    reconnect.take_waits()


async def test_the_async_form_waits_too():
    outcomes = iter([openai.APIConnectionError(request=httpx.Request("POST", "https://openrouter.ai/api/v1")), "ok"])

    async def call():
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    assert await reconnect.areconnecting(call, "agent model", probe=lambda o: o == "https://openrouter.ai/",
                                         sleep=lambda s: None) == "ok"
    assert reconnect.take_waits()[0]["origin"] == "https://openrouter.ai/"


def test_the_server_checks_are_asked_again_while_the_command_fails():
    readings = iter([RuntimeError("could not be read: Permission denied"), 50.0])

    def read(command):
        r = next(readings)
        if isinstance(r, Exception):
            raise r
        return r

    slept = []
    assert wait_for_memory("cmd", 30.0, read=read, sleep=slept.append) == 50.0 and len(slept) == 1
    counts = iter([RuntimeError("could not be read"), 0])

    def count(command):
        r = next(counts)
        if isinstance(r, Exception):
            raise r
        return r

    assert wait_for_quiet("cmd", read=count, sleep=lambda s: None) == 0


def _busy(status=429, text="qwen/qwen3.8-27b is temporarily rate-limited upstream", retry="7"):
    resp = httpx.Response(status, headers={"retry-after": retry} if retry else {},
                          request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))
    cls = openai.RateLimitError if status == 429 else openai.NotFoundError
    return cls(text, response=resp, body=None)


def test_a_busy_provider_is_waited_for_as_long_as_it_asks():
    reconnect.take_waits()
    outcomes = iter([_busy(), _busy(404, "No endpoints found for qwen/qwen3.8-27b.", retry=None), "answer"])
    slept = []

    def call():
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    assert reconnect.reconnecting(call, "agent model", sleep=slept.append) == "answer"
    assert slept == [7.0, reconnect.BUSY_PAUSE] and len(reconnect.take_waits()) == 2


def test_a_provider_busy_for_too_long_ends_the_run_as_before():
    def call():
        raise _busy(retry="60")

    slept = []
    with pytest.raises(openai.RateLimitError):
        reconnect.reconnecting(call, "agent model", sleep=slept.append)
    assert sum(slept) <= reconnect.BUSY_MAX_WAIT and len(slept) == int(reconnect.BUSY_MAX_WAIT // 60)
    # a 404 that is not about a missing endpoint is an ordinary error
    assert reconnect.busy_wait(_busy(404, "model not found", retry=None)) is None
    reconnect.take_waits()


async def test_the_async_form_waits_for_a_busy_provider():
    outcomes = iter([_busy(), "ok"])
    slept = []

    async def call():
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    assert await reconnect.areconnecting(call, "agent model", sleep=slept.append) == "ok" and slept == [7.0]
    reconnect.take_waits()


def test_frontier_models_get_no_temperature():
    from riddle_baseline.benchmark.llm import takes_temperature

    assert takes_temperature("deepseek-chat") and takes_temperature("openrouter/qwen/qwen3.8-27b")
    assert not takes_temperature("gpt-6.2-sol") and not takes_temperature("claude-opus-5-5")
