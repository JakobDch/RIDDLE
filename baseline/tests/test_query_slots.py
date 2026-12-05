"""Batches side by side: a query that another batch's load could have spoilt is run again alone."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time

import httpx
import pytest

from riddle_baseline import query_slots as qs

REQ = httpx.Request("POST", "http://127.0.0.1:8080/sparql")


@pytest.fixture
def other_batch():
    """A live process standing for another batch."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    yield proc.pid
    proc.kill()


def _marker(root, pid):
    (root / "inflight").mkdir(parents=True, exist_ok=True)
    m = root / "inflight" / f"{pid}_x.json"
    m.write_text("{}")
    return m


def _sequence(*outcomes):
    it = iter(outcomes)

    def call():
        o = next(it)
        if isinstance(o, BaseException):
            raise o
        return o
    return call


def test_what_load_can_cause():
    assert qs.load_sensitive(httpx.ReadTimeout("slow", request=REQ))
    assert not qs.load_sensitive(httpx.ConnectTimeout("down", request=REQ))
    assert qs.load_sensitive(httpx.Response(500, text="PoolExhaustedException: Timeout: Pool empty.", request=REQ))
    assert not qs.load_sensitive(httpx.Response(500, text="OntopReformulationException", request=REQ))
    assert not qs.load_sensitive(httpx.Response(200, text="{}", request=REQ))


def test_without_the_setting_nothing_changes(monkeypatch):
    monkeypatch.delenv(qs.ENV, raising=False)
    assert qs.coordinated(_sequence("rows"), "q") == "rows"


def test_a_query_alone_keeps_its_outcome(tmp_path):
    qs.take_repeats()
    with pytest.raises(httpx.ReadTimeout):  # it would have hit the limit in a batch of its own too
        qs.coordinated(_sequence(httpx.ReadTimeout("slow", request=REQ)), "q", root=tmp_path, quiet=lambda: None)
    assert qs.take_repeats() == []


def test_a_finished_query_is_never_repeated(tmp_path, other_batch):
    _marker(tmp_path, other_batch)
    assert qs.coordinated(_sequence("rows", "again"), "q", root=tmp_path, quiet=lambda: None) == "rows"
    assert qs.take_repeats() == []


def test_a_time_limit_next_to_another_batch_is_run_again_alone(tmp_path, other_batch):
    qs.take_repeats()
    marker = _marker(tmp_path, other_batch)
    order = []

    def leave():  # the other batch's query ends a moment later; only then may the query run alone
        time.sleep(1.0)
        order.append("other done")
        marker.unlink()

    threading.Thread(target=leave).start()
    call = _sequence(httpx.ReadTimeout("slow", request=REQ), "rows")
    assert qs.coordinated(lambda: order.append("query") or call(), "SPARQL query", root=tmp_path,
                          quiet=lambda: order.append("quiet")) == "rows"
    assert order == ["query", "other done", "quiet", "query"]
    [rep] = qs.take_repeats()
    assert rep["what"] == "SPARQL query" and "ReadTimeout" in rep["first"] and rep["alone_outcome"] == "finished"
    assert not (tmp_path / "alone.lock").exists()


def test_an_overlap_is_found_in_the_log_of_finished_queries(tmp_path, other_batch):
    now = time.time()
    (tmp_path / "finished.jsonl").write_text(json.dumps({"pid": other_batch, "start": now - 5, "end": now + 5}) + "\n")
    assert qs._overlapped(tmp_path, now, now + 1, False)
    assert not qs._overlapped(tmp_path, now + 10, now + 11, False)


def test_no_query_starts_while_another_batch_runs_one_alone(tmp_path, other_batch):
    (tmp_path / "alone.lock").write_text(str(other_batch))
    started = []

    def release():
        time.sleep(1.0)
        (tmp_path / "alone.lock").unlink()

    threading.Thread(target=release).start()
    t0 = time.time()
    qs.coordinated(lambda: started.append(time.time()) or "rows", "q", root=tmp_path, quiet=lambda: None)
    assert started[0] - t0 >= 0.9


def test_markers_of_ended_batches_are_cleared(tmp_path):
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    _marker(tmp_path, proc.pid)
    assert qs._others_in_flight(tmp_path) == []


def test_a_query_alone_holds_off_the_other_threads_of_its_own_process(tmp_path):
    # the lock names the thread: the other threads of the same process wait too
    import os
    (tmp_path / "alone.lock").write_text(f"{os.getpid()}:1")  # another thread of this process runs a query alone
    started = []

    def release():
        time.sleep(1.0)
        (tmp_path / "alone.lock").unlink()

    threading.Thread(target=release).start()
    t0 = time.time()
    qs.coordinated(lambda: started.append(time.time()) or "rows", "q", root=tmp_path, quiet=lambda: None)
    assert started[0] - t0 >= 0.9


def test_a_query_alone_waits_for_the_other_threads_of_its_own_process(tmp_path):
    import os
    (tmp_path / "inflight").mkdir()
    other = tmp_path / "inflight" / f"{os.getpid()}_1_x.json"  # a query of another thread of this process
    other.write_text("{}")
    assert qs._others_in_flight(tmp_path) == []  # not load of another batch
    assert qs._others_in_flight(tmp_path, own_threads=True) == [other]


def test_a_batch_waits_for_leftovers_only_after_it_gave_up_on_a_query(tmp_path):
    import os
    assert not qs.abandoned_recently(tmp_path)
    with pytest.raises(httpx.ReadTimeout):
        qs.coordinated(_sequence(httpx.ReadTimeout("slow", request=REQ)), "q", root=tmp_path, quiet=lambda: None)
    assert qs.abandoned_recently(tmp_path)
    (tmp_path / "finished.jsonl").write_text(json.dumps({"pid": os.getpid(), "start": 0, "end": 1,
                                                          "abandoned": True}) + "\n")
    assert not qs.abandoned_recently(tmp_path)  # long ago: the databases have ended it
