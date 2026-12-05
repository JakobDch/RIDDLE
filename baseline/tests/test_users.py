from __future__ import annotations

import asyncio

import pytest

from riddle_baseline.users import AUTO_RESPONSE, AutoProxy, HumanProxy, UserProxy


async def test_auto_proxy_is_a_user_proxy():
    proxy = AutoProxy()
    assert isinstance(proxy, UserProxy)
    answer = await proxy.ask("metres or feet?")
    assert answer.text == AUTO_RESPONSE and answer.record["kind"] == "auto"


async def test_human_proxy_parks_the_agent_until_answered():
    proxy = HumanProxy()
    assert isinstance(proxy, UserProxy)
    assert proxy.answer("too early") is False

    task = asyncio.create_task(proxy.ask("metres or feet?"))
    pending = await proxy.next_question()
    assert pending.question == "metres or feet?"
    assert proxy.pending is pending and not task.done()

    assert proxy.answer("metres") is True
    answer = await task
    assert answer.text == "metres" and answer.record["kind"] == "human"
    assert answer.record["answered_at"] >= answer.record["asked_at"]
    assert proxy.pending is None
    assert proxy.answer("again") is False


async def test_human_proxy_cancel_unblocks_the_agent():
    proxy = HumanProxy()
    task = asyncio.create_task(proxy.ask("?"))
    await proxy.next_question()
    proxy.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

