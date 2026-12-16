"""A second OpenAI key for when the budget of the first is used up.

Requests use ``OPENAI_API_KEY`` while its budget lasts. When OpenAI says the budget is used up
(``insufficient_quota``, ``billing_hard_limit_reached``, ``billing_not_active``) and
``OPENAI_API_KEY_FALLBACK`` is set, the same request is sent again with the second key, and every later request
of the process uses it. It is the same model at the same provider, so the run does not change; only the key is
switched, inside the HTTP transport, below the model client.

Which key served the requests is noted by label ("primary", "fallback"), never the key itself.
"""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx

QUOTA_CODES = ("insufficient_quota", "billing_hard_limit_reached", "billing_not_active")

_lock = threading.Lock()
_state: dict[str, Any] = {"label": "primary", "switched": None}
USED: set[str] = set()


def is_quota_exhausted(status: int, body: bytes | str) -> bool:
    if status not in (400, 401, 403, 429):
        return False
    text = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
    try:
        code = (json.loads(text).get("error") or {}).get("code") or ""
    except (ValueError, AttributeError):
        code = ""
    return code in QUOTA_CODES or any(c in text for c in QUOTA_CODES)


def current_label() -> str:
    return _state["label"]


def take_used() -> list[str]:
    """The labels of the keys used since the last call (one run at a time per process)."""
    with _lock:
        out = sorted(USED) or [_state["label"]]
        USED.clear()
    return out


class _Switch:
    def __init__(self, primary: str, fallback: str):
        self.keys = {"primary": primary, "fallback": fallback}

    def _prepare(self, request: httpx.Request) -> str:
        label = _state["label"]
        request.headers["Authorization"] = f"Bearer {self.keys[label]}"
        return label

    def _switch(self, failed_label: str, status: int) -> bool:
        with _lock:
            if failed_label == "fallback" or not self.keys["fallback"]:
                return False
            if _state["label"] == "primary":
                _state["label"] = "fallback"
                _state["switched"] = status
                print(f"  OpenAI budget of the primary key used up (HTTP {status}): the fallback key takes over",
                      flush=True)
            return True


class SwitchingTransport(httpx.HTTPTransport, _Switch):
    def __init__(self, primary: str, fallback: str, **kw):
        httpx.HTTPTransport.__init__(self, **kw)
        _Switch.__init__(self, primary, fallback)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        label = self._prepare(request)
        response = super().handle_request(request)
        if response.status_code in (400, 401, 403, 429):
            body = response.read()
            if is_quota_exhausted(response.status_code, body) and self._switch(label, response.status_code):
                response.close()
                return self.handle_request(request)
        with _lock:
            USED.add(label)
        return response


class AsyncSwitchingTransport(httpx.AsyncHTTPTransport, _Switch):
    def __init__(self, primary: str, fallback: str, **kw):
        httpx.AsyncHTTPTransport.__init__(self, **kw)
        _Switch.__init__(self, primary, fallback)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        label = self._prepare(request)
        response = await super().handle_async_request(request)
        if response.status_code in (400, 401, 403, 429):
            body = await response.aread()
            if is_quota_exhausted(response.status_code, body) and self._switch(label, response.status_code):
                await response.aclose()
                return await self.handle_async_request(request)
        with _lock:
            USED.add(label)
        return response


def http_clients(primary: str, fallback: str, timeout: float) -> dict[str, Any]:
    """``http_client`` / ``http_async_client`` for a LangChain OpenAI client that switches keys as above."""
    return {"http_client": httpx.Client(transport=SwitchingTransport(primary, fallback), timeout=timeout),
            "http_async_client": httpx.AsyncClient(transport=AsyncSwitchingTransport(primary, fallback),
                                                   timeout=timeout)}
