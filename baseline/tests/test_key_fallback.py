"""The second OpenAI key takes over when the first one's budget is used up."""

from __future__ import annotations

import httpx

from riddle_baseline import key_fallback as kf

QUOTA = b'{"error": {"message": "You exceeded your current quota", "type": "insufficient_quota", "code": "insufficient_quota"}}'


class _Fake(httpx.BaseTransport):
    def __init__(self, empty_key):
        self.empty_key, self.seen = empty_key, []

    def handle_request(self, request):
        key = request.headers["Authorization"].split()[-1]
        self.seen.append(key)
        if key == self.empty_key:
            return httpx.Response(429, content=QUOTA, request=request)
        return httpx.Response(200, json={"ok": True}, request=request)




def test_the_fallback_key_takes_over_for_good(monkeypatch):
    monkeypatch.setitem(kf._state, "label", "primary")
    fake = _Fake(empty_key="first")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda self, req: fake.handle_request(req))
    t = kf.SwitchingTransport("first", "second")
    kf.take_used()
    req = lambda: httpx.Request("POST", "https://api.openai.com/v1/responses", content=b"{}")  # noqa: E731
    assert t.handle_request(req()).status_code == 200
    assert t.handle_request(req()).status_code == 200
    assert fake.seen == ["first", "second", "second"]  # the same request again with the second key, then only that
    assert kf.current_label() == "fallback" and kf.take_used() == ["fallback"]


def test_without_a_fallback_key_the_error_stays(monkeypatch):
    monkeypatch.setitem(kf._state, "label", "primary")
    fake = _Fake(empty_key="first")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda self, req: fake.handle_request(req))
    t = kf.SwitchingTransport("first", "")
    assert t.handle_request(httpx.Request("POST", "https://x", content=b"{}")).status_code == 429
    assert kf.current_label() == "primary"


def test_a_rate_limit_is_no_used_up_budget():
    assert kf.is_quota_exhausted(429, QUOTA)
    assert not kf.is_quota_exhausted(429, b'{"error": {"code": "rate_limit_exceeded"}}')
    assert not kf.is_quota_exhausted(200, QUOTA)


def test_a_used_up_budget_is_not_waited_for():
    import openai

    from riddle_baseline.reconnect import busy_wait

    resp = httpx.Response(429, content=QUOTA, request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    assert busy_wait(openai.RateLimitError("You exceeded your current quota (insufficient_quota)", response=resp,
                                           body=None)) is None
