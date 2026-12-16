"""Batches side by side without disadvantage: a query that load could have spoilt is run again alone.

Load on the data space cannot change what a query returns, only how long it takes. It changes an outcome only
when a query does not finish: it hits its time limit, or an endpoint has no connection left for it
(``infrastructure.LOAD``). So every query runs at once, side by side with the queries of the other batches; only
when its outcome is one of those and a query of another batch ran at the same time is it run again **alone**:
the other batches send no query until it is done (their model turns go on), and it starts only when the
databases are quiet. The agent gets the outcome of that run alone, which is what it would have got in a batch of
its own. A query that failed while it ran alone keeps its outcome: it would have failed alone too.

The batches share a directory (``RIDDLE_QUERY_SLOTS_DIR``; all batches run on one machine): a marker file per
query in flight, a log of finished queries (to tell whether another batch's query overlapped), and a lock file
while a query runs alone. A file ``QUIET_MAX_WAIT`` in that directory (seconds) caps the wait for quiet
databases between runs (:func:`riddle_baseline.benchmark.infrastructure.wait_for_quiet`). Without the setting
nothing of this happens (one batch at a time).

Every repetition is noted in ``REPEATS`` (the batch stores it with the run).
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")

ENV = "RIDDLE_QUERY_SLOTS_DIR"
POLL = 0.5
QUIET_MAX_WAIT = 900.0

REPEATS: list[dict[str, Any]] = []
_lock = threading.Lock()


def slots_dir() -> Path | None:
    value = os.environ.get(ENV, "").strip()
    return Path(value) if value else None


def _alive(pid: int) -> bool:
    if pid == os.getpid():
        return True
    if sys.platform == "win32":  # os.kill on Windows would end the process
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _me() -> tuple[int, int]:
    """This process and thread. A run sends queries from several threads at once (the entity search asks
    endpoints side by side), so a query run alone holds off the other threads of its own process too."""
    return os.getpid(), threading.get_ident()


def _others_in_flight(root: Path, own_threads: bool = False) -> list[Path]:
    """Markers of queries other processes have in flight, with ``own_threads`` also those of the other threads
    of this process (markers of ended processes are removed)."""
    pid_me, tid_me = _me()
    out = []
    for marker in (root / "inflight").glob("*.json"):
        parts = marker.name.split("_")
        try:
            pid = int(parts[0])
            tid = int(parts[1]) if len(parts) > 2 else None
        except ValueError:
            continue
        if pid == pid_me and (not own_threads or tid == tid_me):
            continue
        if not _alive(pid):
            marker.unlink(missing_ok=True)
            continue
        out.append(marker)
    return out


def _alone_held_by_other(root: Path) -> bool:
    """Whether a query of another thread (of any process) runs alone."""
    lock = root / "alone.lock"
    try:
        text = lock.read_text().strip()
        pid_s, _, tid_s = text.partition(":")
        pid, tid = int(pid_s or 0), int(tid_s or 0)
    except (FileNotFoundError, ValueError):
        return False
    if (pid, tid) == _me():
        return False
    if not _alive(pid):
        lock.unlink(missing_ok=True)
        return False
    return True


@contextmanager
def _in_flight(root: Path):
    """A marker for this query, set only while no query of another batch runs alone."""
    (root / "inflight").mkdir(parents=True, exist_ok=True)
    pid, tid = _me()
    marker = root / "inflight" / f"{pid}_{tid}_{uuid.uuid4().hex}.json"
    while True:
        marker.write_text(json.dumps({"start": time.time()}))
        if not _alone_held_by_other(root):  # set first, then checked: a query alone waits for this marker
            break
        marker.unlink(missing_ok=True)
        time.sleep(POLL)
    started = time.time()
    others_at_start = bool(_others_in_flight(root))
    state = {"abandoned": False}
    try:
        yield (lambda: others_at_start), state
    finally:
        ended = time.time()
        marker.unlink(missing_ok=True)
        _log_finished(root, started, ended, state["abandoned"])


def _log_finished(root: Path, started: float, ended: float, abandoned: bool) -> None:
    with _lock, open(root / "finished.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({"pid": os.getpid(), "start": started, "end": ended, "abandoned": abandoned}) + "\n")


ABANDON_WINDOW = 330.0  # the databases' statement timeout (5 min, scripts/setup.py) and a margin


def abandoned_recently(root: Path | None = None, window: float = ABANDON_WINDOW) -> bool:
    """Whether this process gave up on a query (time limit) in the last ``window`` seconds: only then can a query
    of it still be running in the databases. Without the setting: True (the caller waits for quiet databases)."""
    root = slots_dir() if root is None else root
    if root is None:
        return True
    try:
        lines = (root / "finished.jsonl").read_text(encoding="utf-8").splitlines()[-5000:]
    except FileNotFoundError:
        return False
    now = time.time()
    for line in reversed(lines):
        try:
            q = json.loads(line)
        except ValueError:
            continue
        if q["end"] < now - window:
            break
        if q["pid"] == os.getpid() and q.get("abandoned"):
            return True
    return False


def quiet_cap() -> float | None:
    """The cap of the wait for quiet databases, from ``QUIET_MAX_WAIT`` in the slots directory (seconds)."""
    root = slots_dir()
    if root is None:
        return None
    cap_file = root / "QUIET_MAX_WAIT"
    if not cap_file.is_file():
        return None
    try:
        return float(cap_file.read_text().strip())
    except ValueError:
        return None


def _overlapped(root: Path, started: float, ended: float, others_at_start: bool) -> bool:
    """Whether a query of another process ran at some time between ``started`` and ``ended``."""
    if others_at_start or _others_in_flight(root):
        return True
    try:
        lines = (root / "finished.jsonl").read_text(encoding="utf-8").splitlines()[-5000:]
    except FileNotFoundError:
        return False
    for line in reversed(lines):
        try:
            q = json.loads(line)
        except ValueError:
            continue
        if q["pid"] != os.getpid() and q["end"] >= started and q["start"] <= ended:
            return True
    return False


@contextmanager
def _alone(root: Path, quiet: Callable[[], Any]):
    """No other query of any batch in flight, and the databases quiet, while the block runs."""
    lock = root / "alone.lock"
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            _alone_held_by_other(root)  # removes the lock of an ended process
            time.sleep(POLL)
            continue
        os.write(fd, "{}:{}".format(*_me()).encode())
        os.close(fd)
        break
    try:
        waited = time.time()
        while _others_in_flight(root, own_threads=True):
            time.sleep(POLL)
        not_quiet = None
        try:
            quiet()
        except RuntimeError as exc:  # still busy after the wait: noted with the repetition
            not_quiet = str(exc)[:200]
        yield {"waited_seconds": round(time.time() - waited, 1), "not_quiet": not_quiet}
    finally:
        lock.unlink(missing_ok=True)


def _quiet_databases() -> None:
    from riddle_baseline.benchmark.infrastructure import wait_for_quiet

    wait_for_quiet(max_wait=QUIET_MAX_WAIT)


def load_sensitive(outcome: Any) -> bool:
    """A time limit, or an endpoint without a free connection: what load can cause."""
    import httpx

    from riddle_baseline.benchmark.infrastructure import LOAD

    if isinstance(outcome, BaseException):
        return isinstance(outcome, httpx.TimeoutException) and not isinstance(outcome, httpx.ConnectTimeout)
    status = getattr(outcome, "status_code", None)
    return status is not None and status != 200 and bool(LOAD.search(getattr(outcome, "text", "") or ""))


def coordinated(call: Callable[[], T], what: str, *, sensitive: Callable[[Any], bool] = load_sensitive,
                quiet: Callable[[], Any] = _quiet_databases, root: Path | None = None) -> T:
    """``call()`` (one request to the data space), run again alone when load of another batch could have spoilt
    its outcome. Returns what ``call`` returned or raises what it raised (of the run alone, if there was one)."""
    root = slots_dir() if root is None else root
    if root is None:
        return call()

    def attempt():
        try:
            return call(), None
        except Exception as exc:  # noqa: BLE001 — judged below, raised again unchanged
            return None, exc

    import httpx

    with _in_flight(root) as (at_start, state):
        started = time.time()
        value, error = attempt()
        ended = time.time()
        others = at_start()
        state["abandoned"] = isinstance(error, httpx.TimeoutException)
    outcome = error if error is not None else value
    if not sensitive(outcome) or not _overlapped(root, started, ended, others):
        if error is not None:
            raise error
        return value
    first = (f"{type(error).__name__}: {str(error)[:150]}" if error is not None
             else f"HTTP {getattr(value, 'status_code', '?')}: {(getattr(value, 'text', '') or '')[:150]}")
    with _alone(root, quiet) as info:
        t0 = time.time()
        value, error = attempt()
        seconds = round(time.time() - t0, 1)
    if isinstance(error, httpx.TimeoutException):  # given up on again: it may still run in the databases
        _log_finished(root, t0, time.time(), True)
    outcome = error if error is not None else value
    with _lock:
        REPEATS.append({"what": what, "first": first, "alone_seconds": seconds, **info,
                        "alone_outcome": ("same kind" if sensitive(outcome) else "finished")})
    if error is not None:
        raise error
    return value


def take_repeats() -> list[dict[str, Any]]:
    """The repetitions noted since the last call (one run at a time per process)."""
    with _lock:
        out = list(REPEATS)
        REPEATS.clear()
    return out
