"""Keep infrastructure failures out of the results.

A run starts only into a data space that works: before it, :func:`wait_healthy` waits until the server has
room, no query of an earlier run is still running in the databases and every endpoint it is about answers.

What goes wrong during the run is then told apart by its cause (the agent has to work with what it gets, as
long as the data space worked when the run started):

* an **outage** of the data space (a database that restarts, an endpoint that cannot be reached, a gateway
  error, the model API gone) is no mistake of the system under test: the run is not scored and is repeated
  (:func:`run_failures`, signs in ``OUTAGE``);
* **load** the run's own queries put on an endpoint (its connection pool exhausted, the database out of
  connections, the endpoint out of memory) is part of the run: the agent sees the error like any other, the
  run is scored as it ends, and the errors are recorded next to the score (:func:`load_errors`, signs in
  ``LOAD``). The reference queries alone never cause such load (they run one at a time, each in well under
  the time a query may take).
"""

from __future__ import annotations

import re
import shlex
import subprocess
import time
from collections.abc import Iterable
from typing import Any

import httpx

from riddle_baseline.benchmark.endpoints import get_endpoint
from riddle_baseline.config import get_settings

# What an endpoint says when the data space failed under the run: an outage, not the run's doing.
OUTAGE = re.compile("|".join((
    r"in recovery mode", r"database system is (starting up|shutting down)",
    r"terminating connection", r"server closed the connection", r"Connection refused", r"Connection reset",
    r"Connection is closed", r"No route to host",
    # the PostgreSQL driver of an endpoint when the database went away under a running query
    r"I/O error occurred while sending to the backend", r"This connection has been closed",
    r"The connection attempt failed",
    r"current transaction is aborted",
    r"HTTP 50[234]", r"Bad Gateway", r"Service Unavailable", r"Gateway Time-?out",
    r"No space left on device",
    # a used-up API budget (model or embeddings of the search tools): the tool could not work at all
    r"insufficient_quota", r"no credits remaining", r"exceed your available credits", r"Error code: 402",
    # the federation could not ask a member endpoint during source selection
    r"Error checking results for endpoint",
)), re.IGNORECASE)

# What an endpoint says when the queries sent to it ask more than it can give at once: load. Before a run
# starts, every endpoint answers and nothing else runs in the databases, so within a run this load is the
# run's own (abandoned slow queries still holding the endpoint's few connections, a query too large for it).
LOAD = re.compile("|".join((
    r"PoolExhaustedException", r"Pool empty", r"Unable to acquire JDBC", r"Connection is not available",
    r"too many clients", r"remaining connection slots",
    r"OutOfMemoryError", r"Java heap space",
)), re.IGNORECASE)


def _tool_errors(record: dict[str, Any]):
    for event in record.get("events") or []:
        result = event.get("result")
        if event.get("type") == "tool_result" and isinstance(result, dict) and "error" in result:
            yield event.get("tool"), str(result["error"])


def run_failures(record: dict[str, Any]) -> list[str]:
    """The outages a recorded run met: the run broke off, or a tool got an error with a sign of one. Empty when
    the run is valid. An error that is a sign of load and of no outage is no failure (:func:`load_errors`)."""
    found: list[str] = []
    if "error" in record:  # the run itself broke off (endpoint or model API unreachable, ...)
        found.append(f"run aborted: {str(record['error'])[:200]}")
    for tool, error in _tool_errors(record):
        sign = OUTAGE.search(error)
        if sign and not LOAD.search(error):
            found.append(f"{tool}: {sign.group(0)} — {error[:160]}")
    return found


def load_errors(record: dict[str, Any]) -> list[str]:
    """The errors of a run that its own load on an endpoint caused: part of the run, recorded with its score."""
    found: list[str] = []
    for tool, error in _tool_errors(record):
        sign = LOAD.search(error)
        if sign:
            found.append(f"{tool}: {sign.group(0)} — {error[:160]}")
    return found


def scoring_failures(record: dict[str, Any]) -> list[str]:
    """Reference queries that could not be run when the answer was scored. Empty when the score stands."""
    found: list[str] = []
    if "score_error" in record:
        found.append(f"scoring failed: {str(record['score_error'])[:200]}")
    score = record.get("score") or {}
    data = score.get("data") or {}
    if data.get("error"):
        found.append(f"scoring: {str(data['error'])[:200]}")
    for reading, message in (data.get("reading_errors") or {}).items():
        found.append(f"scoring: reading {reading} failed: {str(message)[:160]}")
    return found


def touched_endpoints(record: dict[str, Any]) -> set[str]:
    """Catalogue identifiers of the endpoints a run sent queries to."""
    out: set[str] = set()
    for call in record.get("tool_log") or []:
        args = call.get("args") or {}
        if isinstance(args.get("endpoint"), str):
            out.add(args["endpoint"])
        out.update(e for e in args.get("endpoints") or [] if isinstance(e, str))
    return out


def answers(url: str, timeout: float = 30.0) -> str | None:
    """``None`` when the endpoint answers a trivial query, else what went wrong."""
    try:
        r = httpx.post(url, data={"query": "ASK { ?s ?p ?o }"}, timeout=timeout,
                       headers={"Accept": "application/sparql-results+json"})
    except httpx.TransportError as exc:
        return f"{type(exc).__name__}: {exc}"
    return None if r.status_code == 200 else f"HTTP {r.status_code}: {r.text[:160]}"


def server_memory_gb(command: str, run=subprocess.run) -> float:
    """What the server of the data space can still give, in GB: available memory plus free swap, read from the
    server's /proc/meminfo as ``command`` prints it. Raises ``RuntimeError`` when the command fails or prints
    something else: a watch that cannot see must not look like a server with room."""
    try:
        done = run(shlex.split(command), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"the server's memory could not be read ({command!r}): {type(exc).__name__}: {exc}") from exc
    if done.returncode != 0:
        raise RuntimeError(f"the server's memory could not be read ({command!r}): exit {done.returncode}: "
                           f"{(done.stderr or '').strip()[:200]}")
    kb = {m.group(1): int(m.group(2)) for m in re.finditer(r"^(MemAvailable|SwapFree):\s+(\d+) kB", done.stdout, re.M)}
    if "MemAvailable" not in kb:
        raise RuntimeError(f"the server's memory could not be read ({command!r}): no MemAvailable in the output")
    return (kb["MemAvailable"] + kb.get("SwapFree", 0)) / 1048576


def wait_for_memory(command: str | None = None, minimum_gb: float | None = None, max_wait: float = 1800.0,
                    pause: float = 60.0, read=server_memory_gb, sleep=time.sleep) -> float | None:
    """Block while the server of the data space has less than ``minimum_gb`` left (available memory plus free
    swap); returns what it has, or ``None`` when no command is set or it says "off". Raises ``RuntimeError``
    when the server is still short after ``max_wait`` seconds: a run started into a full server is ended by
    the server, not by the system under test."""
    settings = get_settings()
    command = settings.server_memory_command if command is None else command
    minimum_gb = settings.server_min_memory_gb if minimum_gb is None else minimum_gb
    if not command.strip() or command.strip().lower() == "off":
        return None
    started = time.monotonic()
    while True:
        free = _read_patiently(read, command, sleep)
        if free >= minimum_gb:
            return free
        if time.monotonic() - started >= max_wait:
            raise RuntimeError(f"the server has {free:.1f} GB left (available memory plus free swap), "
                               f"less than the {minimum_gb:g} GB a run needs, after {max_wait:.0f} s of waiting")
        print(f"  the server has {free:.1f} GB left, waiting for {minimum_gb:g} GB before the next run", flush=True)
        sleep(pause)


def running_queries(command: str, run=subprocess.run) -> int:
    """How many queries run in the databases of the data space, as ``command`` prints it. Raises
    ``RuntimeError`` when the command fails or prints something else: a watch that cannot see must not look
    like quiet databases."""
    try:
        done = run(shlex.split(command), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"the running queries could not be read ({command!r}): {type(exc).__name__}: {exc}") from exc
    out = (done.stdout or "").strip()
    if done.returncode != 0 or not out.isdigit():
        raise RuntimeError(f"the running queries could not be read ({command!r}): exit {done.returncode}: "
                           f"{out[:100]!r} {(done.stderr or '').strip()[:200]}")
    return int(out)


READ_WAIT = 900.0
READ_PAUSE = 30.0


def _read_patiently(read, command: str, sleep, max_wait: float | None = None, pause: float | None = None):
    """``read(command)``, asked again while it cannot be read (e.g. a command over a connection that dropped for
    a moment); raises the last ``RuntimeError`` when it still cannot be read after ``max_wait`` seconds. A watch
    that cannot see still never counts as a server with room or as quiet databases."""
    max_wait = READ_WAIT if max_wait is None else max_wait
    pause = READ_PAUSE if pause is None else pause
    started = time.monotonic()
    while True:
        try:
            return read(command)
        except RuntimeError as exc:
            if time.monotonic() - started >= max_wait:
                raise
            print(f"  {exc}; asking again in {pause:.0f} s", flush=True)
            sleep(pause)


def containers_of(urls: Iterable[str]) -> list[str]:
    """The containers of the endpoints with these SPARQL URLs (unknown URLs are skipped)."""
    from riddle_baseline.benchmark.endpoints import load_endpoints

    by_url = {e.url: e.container for e in load_endpoints().values() if e.container}
    return sorted({by_url[u] for u in urls if u in by_url})


def wait_for_quiet(command: str | None = None, max_wait: float = 3600.0, pause: float = 30.0,
                   read=running_queries, sleep=time.sleep, containers: Iterable[str] = ()) -> int | None:
    """Block while queries of an earlier run still run in the databases; returns how many ran when the wait
    began, or ``None`` when no command is set or it says "off". Raises ``RuntimeError`` when they still run
    after ``max_wait`` seconds. A run must not start into endpoints whose connections an earlier run holds:
    the load it then met would not be its own. With ``containers`` only the queries those endpoints sent count
    (batches side by side on disjoint endpoints do not wait for each other)."""
    command = get_settings().server_busy_command if command is None else command
    if not command.strip() or command.strip().lower() == "off":
        return None
    if containers:
        command = " ".join([command, *sorted(containers)])
    started = time.monotonic()
    first = None
    from riddle_baseline.query_slots import quiet_cap

    while True:
        n = _read_patiently(read, command, sleep)
        first = n if first is None else first
        if n == 0:
            return first
        cap = quiet_cap()  # read on every round: the file can be set while a batch waits
        if cap is not None and time.monotonic() - started >= cap:
            print(f"  {n} queries still run after {cap:.0f} s (QUIET_MAX_WAIT in the query slots directory); "
                  "going on", flush=True)
            return first
        if time.monotonic() - started >= max_wait:
            raise RuntimeError(f"{n} queries of an earlier run still run in the databases after {max_wait:.0f} s "
                               "of waiting; the next run would meet their load")
        print(f"  {n} queries of an earlier run still run in the databases, waiting before the next run", flush=True)
        sleep(pause)


def wait_healthy(urls: Iterable[str], max_wait: float = 900.0, pause: float = 20.0, check=answers,
                 sleep=time.sleep, memory=wait_for_memory, quiet=wait_for_quiet) -> float:
    """Block until the server has room, no query of an earlier run still runs and every endpoint answers;
    returns the seconds waited. Raises ``RuntimeError`` when one is still failing after ``max_wait`` seconds:
    a batch must not go on against a broken data space."""
    started = time.monotonic()
    urls = sorted(set(urls))
    memory()
    from riddle_baseline.query_slots import abandoned_recently, slots_dir

    if quiet is wait_for_quiet and slots_dir() is not None and not abandoned_recently():
        # batches side by side: a query of an earlier run can only still be running if this process gave up on it
        # (time limit); the queries of the other batches are their load, which query_slots keeps from deciding
        # an outcome
        pass
    elif quiet is wait_for_quiet:
        quiet(containers=containers_of(urls))
    else:
        quiet()
    pending = urls
    while True:
        problems = {url: problem for url in pending if (problem := check(url)) is not None}
        if not problems:
            return time.monotonic() - started
        if time.monotonic() - started >= max_wait:
            raise RuntimeError(f"endpoints still failing after {max_wait:.0f} s: {problems}")
        pending = sorted(problems)
        sleep(pause)


def urls_of(names: Iterable[str]) -> list[str]:
    """SPARQL URLs of endpoints given by benchmark name or catalogue identifier (unknown ones are skipped)."""
    from riddle_baseline.benchmark.endpoints import internal_id

    out = []
    for name in names:
        ep = get_endpoint(internal_id(name))
        if ep is not None:
            out.append(ep.url)
    return out
