"""Infrastructure failures stay out of the results: they are recognised, the run is repeated, and a batch does
not go on against endpoints that do not answer."""

from __future__ import annotations

import pytest

from riddle_baseline.benchmark import cells_run
from riddle_baseline.benchmark.infrastructure import (
    load_errors,
    run_failures,
    running_queries,
    scoring_failures,
    server_memory_gb,
    touched_endpoints,
    wait_for_memory,
    wait_for_quiet,
    wait_healthy,
)


def _tool_error(text: str) -> dict:
    return {"type": "tool_result", "tool": "run_sparql", "result": {"error": text}}


def test_signs_of_an_infrastructure_failure_are_recognised():
    for text in ("HTTP 500: FATAL: the database system is in recovery mode",
                 "HTTP 503: Service Unavailable", "HTTP 500: ERROR: current transaction is aborted",
                 # what the federation says when PostgreSQL restarts under a running federated query
                 "HTTP 500: QueryEvaluationException: @ sparql_x-ontop:8080_sparql - it.unibz.inf.ontop.exception."
                 "OntopQueryEvaluationException: org.postgresql.util.PSQLException: An I/O error occurred while "
                 "sending to the backend.."):
        assert run_failures({"events": [_tool_error(text)]}), text
    assert run_failures({"error": "ConnectError: connection refused", "events": []})


def test_mistakes_of_the_system_are_not_infrastructure():
    for text in ("HTTP 400: MALFORMED QUERY: Encountered '}'", "The query took longer than 60 s and was stopped.",
                 "HTTP 500: OntopReformulationException: variable v73 does not appear in the columnIDs"):
        assert not run_failures({"events": [_tool_error(text)]}), text
    # a result row that happens to contain such words is data, not an error
    assert not run_failures({"events": [{"type": "tool_result", "tool": "run_sparql",
                                         "result": {"rows": [{"note": "Pool empty since 2019"}]}}]})


def test_load_of_the_run_itself_is_part_of_the_run():
    # the agent works with what it gets, as long as the data space worked when the run started
    for text in ("HTTP 500: OntopConnectionException: PoolExhaustedException: Timeout: Pool empty.",
                 # the federation names the member whose pool the run's queries exhausted
                 "HTTP 500: QueryEvaluationException: org.eclipse.rdf4j.federated.exception.OptimizationException: "
                 "Error checking results for endpoint sparql_ep20: Connection refused ... PoolExhaustedException",
                 "HTTP 500: FATAL: sorry, too many clients already", "HTTP 500: java.lang.OutOfMemoryError: Java heap space"):
        record = {"events": [_tool_error(text)]}
        assert not run_failures(record) and load_errors(record), text
    assert not load_errors({"events": [_tool_error("HTTP 503: Service Unavailable")]})


def test_failing_reference_queries_are_found_in_the_score():
    assert scoring_failures({"score_error": "ReadTimeout: timed out"})
    assert scoring_failures({"score": {"data": {"score": None, "error": "intent query failed: HTTP 500"}}})
    assert scoring_failures({"score": {"data": {"score": 0.5, "reading_errors": {"alt": "ReadTimeout"}}}})
    assert not scoring_failures({"score": {"endpoint": {"score": 1}, "data": {"score": 1.0, "reading_errors": {}}}})


def test_endpoints_a_run_touched():
    record = {"tool_log": [{"tool": "run_sparql", "args": {"query": "x", "endpoint": "ep07"}},
                           {"tool": "search_entities", "args": {"keyword": "k", "endpoints": ["ep01", "ep02"]}},
                           {"tool": "ask_user", "args": {"question": "?"}}]}
    assert touched_endpoints(record) == {"ep07", "ep01", "ep02"}


def test_wait_healthy_waits_and_gives_up_loudly():
    state = {"calls": 0}

    def check(url):
        state["calls"] += 1
        return None if state["calls"] > 2 else "HTTP 500: Pool empty"

    slept = []
    wait_healthy(["http://a"], check=check, sleep=slept.append, pause=5, memory=lambda: None, quiet=lambda: None)
    assert slept == [5, 5]
    with pytest.raises(RuntimeError, match="still failing"):
        wait_healthy(["http://a"], max_wait=0, check=lambda url: "down", sleep=lambda s: None, memory=lambda: None,
                     quiet=lambda: None)


def test_the_server_is_asked_for_room_and_quiet_databases_before_the_endpoints():
    order = []
    wait_healthy(["http://a"], check=lambda url: order.append("endpoint"), memory=lambda: order.append("memory"),
                 quiet=lambda: order.append("quiet"))
    assert order == ["memory", "quiet", "endpoint"]


def test_a_run_waits_for_queries_of_an_earlier_run_and_gives_up_loudly():
    counts = iter([3, 1, 0])
    slept = []
    assert wait_for_quiet("cmd", read=lambda command: next(counts), sleep=slept.append, pause=30) == 3
    assert slept == [30, 30]
    with pytest.raises(RuntimeError, match="still run in the databases"):
        wait_for_quiet("cmd", max_wait=0, read=lambda command: 2, sleep=lambda s: None)
    assert wait_for_quiet("off", read=lambda command: 1 / 0) is None
    assert running_queries("ssh s q", run=lambda argv, **kw: _Done(" 0 ")) == 0
    with pytest.raises(RuntimeError, match="could not be read"):  # a watch that cannot see is no quiet database
        running_queries("ssh s q", run=lambda argv, **kw: _Done("psql: error", returncode=2))


class _Done:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr


MEMINFO = """MemTotal:       253227132 kB
MemAvailable:   26214400 kB
SwapTotal:      67108860 kB
SwapFree:       52428800 kB
"""


def test_what_the_server_has_left_is_available_memory_plus_free_swap():
    asked = []
    left = server_memory_gb("ssh server cat /proc/meminfo", run=lambda argv, **kw: asked.append(argv) or _Done(MEMINFO))
    assert asked == [["ssh", "server", "cat", "/proc/meminfo"]] and left == 75.0  # 25 GB + 50 GB
    with pytest.raises(RuntimeError, match="exit 255"):
        server_memory_gb("ssh server cat /proc/meminfo", run=lambda argv, **kw: _Done(returncode=255, stderr="no route"))
    with pytest.raises(RuntimeError, match="no MemAvailable"):  # a watch that cannot see is no server with room
        server_memory_gb("echo hello", run=lambda argv, **kw: _Done("hello"))


def test_a_batch_waits_while_the_server_is_short_of_memory_and_gives_up_loudly():
    readings = iter([12.0, 18.0, 41.0])
    slept = []
    assert wait_for_memory("cmd", 30.0, read=lambda command: next(readings), sleep=slept.append, pause=60) == 41.0
    assert slept == [60, 60]
    with pytest.raises(RuntimeError, match="less than the 30 GB"):
        wait_for_memory("cmd", 30.0, max_wait=0, read=lambda command: 5.0, sleep=lambda s: None)
    # no command, or "off": the server is not watched, and the caller can tell
    assert wait_for_memory("", 30.0, read=lambda command: 1 / 0) is None
    assert wait_for_memory("off", 30.0, read=lambda command: 1 / 0) is None


async def test_a_run_that_met_an_infrastructure_failure_is_repeated(tmp_path):
    runs = iter([{"events": [_tool_error("HTTP 500: the database system is in recovery mode")],
                  "tool_log": [{"tool": "run_sparql", "args": {"endpoint": "ep07"}}], "score": {"data": {"score": 0.0}}},
                 {"events": [], "score": {"endpoint": {"score": 1}, "data": {"score": 1.0}}}])
    waited = []

    async def run():
        return next(runs)

    rec = await cells_run.run_until_valid(run, lambda also: sorted(also), tmp_path / "invalid", "cell.AA",
                                          healthy=waited.append)
    assert rec["attempt"] == 2 and "invalid" not in rec and cells_run.is_valid(rec)
    assert waited == [[], ["ep07"]]  # before the repeat, the endpoints the failed run touched must answer too
    kept = list((tmp_path / "invalid").glob("*.json"))
    assert [p.name for p in kept] == ["cell.AA.attempt1.json"]


async def test_a_run_that_met_its_own_load_is_scored(tmp_path):
    async def run():
        return {"events": [_tool_error("HTTP 500: PoolExhaustedException: Timeout: Pool empty.")],
                "score": {"endpoint": {"score": 1}, "data": {"score": 0.0}}}

    rec = await cells_run.run_until_valid(run, lambda also: [], tmp_path / "invalid", "cell.AA",
                                          healthy=lambda urls: None)
    assert rec["attempt"] == 1 and cells_run.is_valid(rec) and rec["load_errors"]


async def test_a_run_whose_reference_queries_fail_is_marked_not_scored(tmp_path):
    async def run():
        return {"events": [], "score": {"data": {"score": None, "error": "intent query failed: ReadTimeout"}}}

    rec = await cells_run.run_until_valid(run, lambda also: [], tmp_path / "invalid", "cell.AA",
                                          healthy=lambda urls: None)
    assert rec["invalid"]["reason"] == "reference queries failed" and rec["attempt"] == 1
    assert not cells_run.is_valid(rec)


async def test_three_failed_attempts_leave_the_run_invalid(tmp_path):
    async def run():
        return {"error": "ConnectError: connection refused", "events": []}

    rec = await cells_run.run_until_valid(run, lambda also: [], tmp_path / "invalid", "cell.AA",
                                          healthy=lambda urls: None)
    assert rec["attempt"] == cells_run.MAX_ATTEMPTS and rec["invalid"]["reason"] == "infrastructure"
    assert len(list((tmp_path / "invalid").glob("*.json"))) == cells_run.MAX_ATTEMPTS


def test_the_recorded_checksums_do_not_depend_on_the_line_ending_of_the_working_copy(tiny_dataspace):
    bench = tiny_dataspace / "benchmark"
    (bench / "blocks").mkdir()
    (bench / "blocks" / "blocks.yaml").write_bytes(b"blocks:\n- id: one\n")
    before = cells_run.provenance()
    for path in [*tiny_dataspace.glob("datasets/*/class_semantic_models/*.ttl"), bench / "blocks" / "blocks.yaml"]:
        unix = path.read_bytes().replace(b"\r\n", b"\n")
        path.write_bytes(unix.replace(b"\n", b"\r\n"))  # as git writes the file on a Windows checkout
    after = cells_run.provenance()
    assert after["class_semantic_models_sha256"] == before["class_semantic_models_sha256"]
    assert after["benchmark_files_sha256"] == before["benchmark_files_sha256"]
    assert after["benchmark_files_sha256"]["blocks/task_statement.md"] == "missing"  # a file that is not there
    model = next(iter(tiny_dataspace.glob("datasets/*/class_semantic_models/*.ttl")))
    model.write_bytes(model.read_bytes() + b"# changed\n")
    assert cells_run.provenance()["class_semantic_models_sha256"] != before["class_semantic_models_sha256"]


def test_the_wait_for_queries_of_an_earlier_run_can_be_limited_to_the_run_s_own_endpoints():
    # batches side by side on disjoint endpoints do not wait for each other's queries
    asked = []
    assert wait_for_quiet("ssh s count", read=lambda command: asked.append(command) or 0,
                          containers=["p-b", "a-ontop"]) == 0
    assert asked == ["ssh s count a-ontop p-b"]
    asked.clear()
    wait_for_quiet("ssh s count", read=lambda command: asked.append(command) or 0)
    assert asked == ["ssh s count"]
