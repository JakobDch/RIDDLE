"""Waiting for a lost connection or a busy model provider instead of ending the run.

A request whose connection broke waits until the other side can be reached again (at most ``MAX_WAIT``
seconds) and is then sent again unchanged. The agent and the simulated user see the same answer as without the
interruption; the run only takes longer.

Only a lost connection is waited for: a query that takes too long (``httpx.ReadTimeout``), a model that does not
answer in time (``openai.APITimeoutError``) and every HTTP error keep their meaning. A request is sent again at
most ``MAX_REPEATS`` times; after that, or when the other side is still out of reach after ``MAX_WAIT`` seconds,
the original error is raised, and the run is ended and repeated by the batch.

A provider that says it is busy (HTTP 429, or an OpenRouter HTTP 404 "No endpoints found" while a provider is
rate-limited) is waited for as long as it asks (``Retry-After``, else ``BUSY_PAUSE``), for at most
``BUSY_MAX_WAIT`` seconds per request. The failed request returned nothing, so the agent and the simulated user
see nothing of it. A used-up API budget is not waited for.

Every wait is noted in ``WAITS`` (the batch stores it with the run).
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import httpx

T = TypeVar("T")

MAX_WAIT = 900.0
PAUSE = 15.0
MAX_REPEATS = 3
BUSY_PAUSE = 60.0
BUSY_MAX_WAIT = 1800.0

WAITS: list[dict[str, Any]] = []
_lock = threading.Lock()


def _chain(exc: BaseException):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def is_connection_lost(exc: BaseException) -> bool:
    """The connection broke or could not be made (not: too slow, an HTTP error)."""
    for e in _chain(exc):
        if isinstance(e, httpx.ReadTimeout):
            return False
        if isinstance(e, (httpx.NetworkError, httpx.ConnectTimeout, httpx.WriteTimeout, httpx.PoolTimeout,
                          httpx.RemoteProtocolError)):
            return True
        try:
            import openai
        except ImportError:  # pragma: no cover
            continue
        if isinstance(e, openai.APITimeoutError):
            return False
        if isinstance(e, openai.APIConnectionError):
            return True
    return False


def busy_wait(exc: BaseException) -> float | None:
    """Seconds the provider asks to wait when ``exc`` says it is busy (rate limit, no endpoint free), else None."""
    try:
        import openai
    except ImportError:  # pragma: no cover
        return None
    from riddle_baseline.key_fallback import QUOTA_CODES

    for e in _chain(exc):
        if any(code in str(e) for code in QUOTA_CODES):
            return None  # a used-up budget does not come back by waiting
        if isinstance(e, openai.RateLimitError) or (
                isinstance(e, openai.NotFoundError) and "No endpoints found" in str(e)):
            retry = None
            try:
                retry = (e.response.headers.get("retry-after") if e.response is not None else None)
            except Exception:  # noqa: BLE001
                retry = None
            if retry is None:
                import re
                m = re.search(r"retry_after_seconds'?\"?:\s*(\d+)", str(e))
                retry = m.group(1) if m else None
            try:
                return max(5.0, min(float(retry), 300.0)) if retry is not None else BUSY_PAUSE
            except ValueError:
                return BUSY_PAUSE
    return None


def _note(what: str, exc: BaseException, origin: str | None, waited: float) -> None:
    with _lock:
        WAITS.append({"what": what, "error": f"{type(exc).__name__}: {str(exc)[:200]}", "origin": origin,
                      "waited_seconds": round(waited, 1)})


def _origin(exc: BaseException) -> str | None:
    """Scheme, host and port of the request that failed."""
    for e in _chain(exc):
        try:
            request = getattr(e, "request", None)
        except RuntimeError:  # httpx raises when the error carries no request
            request = None
        url = getattr(request, "url", None)
        if url is not None:
            u = httpx.URL(str(url))
            return f"{u.scheme}://{u.netloc.decode()}/"
    return None


def reachable(origin: str, timeout: float = 10.0) -> bool:
    """Any HTTP answer from ``origin`` (also an error status): the connection is there again."""
    try:
        httpx.get(origin, timeout=timeout)
    except httpx.TransportError:
        return False
    return True


def wait_for_connection(exc: BaseException, what: str, *, max_wait: float | None = None, pause: float | None = None,
                        probe: Callable[[str], bool] = reachable, sleep=time.sleep) -> float:
    """Block until the other side of the failed request can be reached; returns the seconds waited. Raises
    ``exc`` when it cannot be reached after ``max_wait`` seconds."""
    max_wait = MAX_WAIT if max_wait is None else max_wait
    pause = PAUSE if pause is None else pause
    origin = _origin(exc)
    started = time.monotonic()
    print(f"  connection lost ({what}: {type(exc).__name__}); waiting for {origin or 'it'} to answer again",
          flush=True)
    while True:
        sleep(pause)
        if origin is None or probe(origin):
            waited = time.monotonic() - started
            _note(what, exc, origin, waited)
            return waited
        if time.monotonic() - started >= max_wait:
            raise exc


def reconnecting(call: Callable[[], T], what: str, **wait: Any) -> T:
    """``call()``, sent again after a lost connection came back (at most ``MAX_REPEATS`` times) or after the
    provider asked to wait (for at most ``BUSY_MAX_WAIT`` seconds)."""
    repeats, busy = 0, 0.0
    sleep = wait.get("sleep", time.sleep)
    while True:
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 — only a lost connection or a busy provider is caught
            pause = busy_wait(exc)
            if pause is not None and busy + pause <= BUSY_MAX_WAIT:
                print(f"  provider busy ({what}: {type(exc).__name__}); sending again in {pause:.0f} s", flush=True)
                sleep(pause)
                busy += pause
                _note(what, exc, None, pause)
                continue
            if repeats == MAX_REPEATS or not is_connection_lost(exc):
                raise
            repeats += 1
            wait_for_connection(exc, what, **wait)


async def areconnecting(call: Callable[[], Awaitable[T]], what: str, **wait: Any) -> T:
    """``await call()``, sent again like ``reconnecting`` does."""
    repeats, busy = 0, 0.0
    while True:
        try:
            return await call()
        except Exception as exc:  # noqa: BLE001 — only a lost connection or a busy provider is caught
            pause = busy_wait(exc)
            if pause is not None and busy + pause <= BUSY_MAX_WAIT:
                print(f"  provider busy ({what}: {type(exc).__name__}); sending again in {pause:.0f} s", flush=True)
                sleep = wait.get("sleep")
                if sleep is None:
                    await asyncio.sleep(pause)
                else:
                    sleep(pause)
                busy += pause
                _note(what, exc, None, pause)
                continue
            if repeats == MAX_REPEATS or not is_connection_lost(exc):
                raise
            repeats += 1
            await asyncio.to_thread(wait_for_connection, exc, what, **wait)


def take_waits() -> list[dict[str, Any]]:
    """The waits noted since the last call (one run at a time per process)."""
    with _lock:
        out = list(WAITS)
        WAITS.clear()
    return out
