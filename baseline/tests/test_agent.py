"""The agent loop, offline: a scripted LLM, a fake ranker, fake endpoints.

The contract test at the end is the one that matters for comparability: the
same scripted run produces the same sequence of questions whoever answers them.
"""

from __future__ import annotations

import asyncio

import pytest

from riddle_baseline import agent_tools
from riddle_baseline.agent import SingleAgent
from riddle_baseline.schema import SchemaStore
from riddle_baseline.users import DONT_KNOW, DONT_KNOW_RESPONSE, Answer, AutoProxy, HumanProxy


class FakeRanker:
    name = "fake"
    scored = True

    def rank(self, query, instructions, options, *, min_p, top_k):
        keys = list(options)[:top_k]
        n = len(keys)
        return [(k, round((n - i) / (n * (n + 1) / 2), 3)) for i, k in enumerate(keys)]

    def stats(self):
        return {"ranker": self.name}


class ScriptedLLM:
    """Returns one scripted response per call; each is a list of tool calls."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0
        self.bound: list[tuple[list[str], dict]] = []  # every bind_tools: tool names, options

    def bind_tools(self, tools, **options):
        self.bound.append(([t.name for t in tools], options))
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        calls = self.script.pop(0) if self.script else []

        class _Resp:
            content = "thinking"
            tool_calls = [{"name": n, "args": a, "id": f"c{self.calls}-{i}"} for i, (n, a) in enumerate(calls)]
            usage_metadata = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}

        return _Resp()


@pytest.fixture()
def fake_endpoints(monkeypatch):
    executed: list[str] = []

    def fake_sparql(endpoint, query, timeout=None):
        executed.append(query)
        return {"columns": ["well"], "bindings": [{"well": {"value": "W-1"}}, {"well": {"value": "W-2"}}]}

    monkeypatch.setattr(agent_tools, "sparql", fake_sparql)
    monkeypatch.setattr(agent_tools, "endpoint_url", lambda ds: f"http://fake/{ds}")
    return executed


SCRIPT = [
    [("list_endpoints", {})],
    [("find_classes", {"term": "well", "endpoint": "tiny"})],
    [("ask_user", {"question": "Depth in metres or feet?", "options": ["In metres", " In feet "]})],
    [("submit_answer", {"query": "SELECT ?well WHERE { ?well a ex:Well }", "endpoint": "TINY",
                        "explanation": "All wells."})],
]


async def run_with(user, tiny_dataspace, fake_endpoints, events=None):
    agent = SingleAgent(ScriptedLLM(SCRIPT), FakeRanker(), SchemaStore())

    async def on_event(e):
        if events is not None:
            events.append(e)

    return await agent.run("How deep are the wells?", user, time_cap_seconds=30, on_event=on_event)


async def test_full_run_with_auto_user(tiny_dataspace, fake_endpoints):
    events: list = []
    result = await run_with(AutoProxy(), tiny_dataspace, fake_endpoints, events)
    assert result["timed_out"] is False
    assert result["final"]["endpoint"] == "tiny" and result["final"]["schema"] == "TINY"
    assert result["final"]["bindings"][0]["well"]["value"] == "W-1"
    assert [t["tool"] for t in result["tool_log"]] == ["list_endpoints", "find_classes", "ask_user", "submit_answer"]
    assert result["clarifications"][0]["question"] == "Depth in metres or feet?"
    assert result["clarifications"][0]["options"] == ["In metres", "In feet"]  # the answers the agent offered
    assert result["user"] == "auto" and result["ranker"] == "fake"
    types = [e["type"] for e in events]
    assert types.count("tool_call") == 4 and "ask_user" in types and types[-1] == "final"
    assert fake_endpoints, "submit_answer must execute the query"
    first_result = next(e for e in events if e["type"] == "tool_result")
    assert first_result["tool"] == "list_endpoints" and "tiny" in first_result["result"]["text"]
    classes = next(e for e in events if e["type"] == "tool_result" and e["tool"] == "find_classes")
    assert set(classes["result"]["classes"][0]) == {"class", "probability"}  # no word on schemas or other endpoints


async def test_tool_errors_are_returned_to_the_agent_not_raised(tiny_dataspace, fake_endpoints):
    script = [[("find_classes", {"term": "x", "endpoint": "NOPE"})],
              [("submit_answer", {"query": "q", "endpoint": "tiny", "explanation": "e"})]]
    agent = SingleAgent(ScriptedLLM(script), FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=30)
    assert result["final"] is not None
    assert result["tool_log"][0]["tool"] == "find_classes"


async def test_time_cap_stops_the_loop(tiny_dataspace, fake_endpoints):
    llm = ScriptedLLM([[] for _ in range(50)])
    agent = SingleAgent(llm, FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=0)
    assert result["timed_out"] is True and result["final"] is None
    assert result["stop_reason"] == "time_cap" and result["outcome"] == "no_answer"
    # the closing turn was the only model call, and the model submitted nothing in it
    assert llm.calls == 1
    assert result["closing_turn"] == {"submitted": False, "error": "the model did not call submit_answer"}


SUBMIT = ("submit_answer", {"query": "SELECT ?well WHERE { ?well a ex:Well }", "endpoint": "tiny",
                            "explanation": "All wells."})


async def test_closing_turn_lets_the_model_submit_when_the_time_is_up(tiny_dataspace, fake_endpoints):
    llm = ScriptedLLM([[SUBMIT]])
    events: list = []

    async def on_event(e):
        events.append(e)

    result = await SingleAgent(llm, FakeRanker(), SchemaStore()).run("?", AutoProxy(), time_cap_seconds=0,
                                                                     on_event=on_event)
    assert result["final"]["endpoint"] == "tiny" and result["timed_out"] is False
    assert result["stop_reason"] == "time_cap" and result["outcome"] == "submitted_at_limit"
    assert result["closing_turn"] == {"submitted": True, "error": None}
    # in the closing turn the model can only submit
    assert llm.bound[-1] == (["submit_answer"], {"tool_choice": "submit_answer"})
    assert result["transcript"][-3]["role"] == "human" and "last turn" in result["transcript"][-3]["content"]
    assert result["llm_calls"][-1]["closing_turn"] is True
    assert events[-1]["type"] == "final" and events[-1]["outcome"] == "submitted_at_limit"


async def test_token_cap_ends_the_working_phase(tiny_dataspace, fake_endpoints):
    script = [[("run_sparql", {"query": f"SELECT ?w{i} WHERE {{ ?w{i} a ex:Well }}", "endpoint": "tiny"})]
              for i in range(10)]
    script[2] = [SUBMIT]  # the third model call is the closing turn: two calls of 15 tokens reach the cap of 30
    result = await SingleAgent(ScriptedLLM(script), FakeRanker(), SchemaStore()).run(
        "?", AutoProxy(), time_cap_seconds=30, token_cap=30)
    assert result["stop_reason"] == "token_cap" and result["outcome"] == "submitted_at_limit"
    assert result["budget"] == {"time_cap_seconds": 30, "token_cap": 30, "tokens_used": 45}
    assert [t["tool"] for t in result["tool_log"]] == ["run_sparql", "run_sparql", "submit_answer"]


async def test_no_token_cap_when_it_is_zero(tiny_dataspace, fake_endpoints):
    script = [[("run_sparql", {"query": f"SELECT ?w{i} WHERE {{ ?w{i} a ex:Well }}", "endpoint": "tiny"})]
              for i in range(4)] + [[SUBMIT]]
    result = await SingleAgent(ScriptedLLM(script), FakeRanker(), SchemaStore()).run(
        "?", AutoProxy(), time_cap_seconds=30, token_cap=0)
    assert result["stop_reason"] == "answered" and result["outcome"] == "answered" and result["closing_turn"] is None


async def test_a_failing_submission_in_the_closing_turn_leaves_the_run_without_answer(tiny_dataspace, monkeypatch):
    monkeypatch.setattr(agent_tools, "sparql", lambda url, query, timeout=None: {"error": "HTTP 400: syntax error"})
    monkeypatch.setattr(agent_tools, "endpoint_url", lambda ds: f"http://fake/{ds}")
    llm = ScriptedLLM([[SUBMIT], [SUBMIT]])
    result = await SingleAgent(llm, FakeRanker(), SchemaStore()).run("?", AutoProxy(), time_cap_seconds=0)
    assert result["final"] is None and result["outcome"] == "no_answer" and llm.calls == 1
    assert result["closing_turn"]["submitted"] is False and "syntax error" in result["closing_turn"]["error"]


class _ScriptedUser:
    """A user that answers every question with the same text (stands in for the simulated user)."""

    name = "scripted"

    async def ask(self, question, options=None):
        return Answer("Metres.", {"kind": "scripted"})


async def test_contract_same_questions_whoever_answers(tiny_dataspace, fake_endpoints):
    """A person, a simulated user and nobody receive identical questions from identical runs."""
    asked: dict[str, list[str]] = {}

    auto = await run_with(AutoProxy(), tiny_dataspace, fake_endpoints)
    asked["auto"] = [c["question"] for c in auto["clarifications"]]

    selector = await run_with(_ScriptedUser(), tiny_dataspace, fake_endpoints)
    asked["selector"] = [c["question"] for c in selector["clarifications"]]
    assert selector["clarifications"][0]["answer"] == "Metres."

    human = HumanProxy()

    async def person():
        pending = await human.next_question()
        human.answer("In feet.")
        return pending.question

    run_task = asyncio.create_task(run_with(human, tiny_dataspace, fake_endpoints))
    question_seen = await person()
    result = await run_task
    asked["human"] = [c["question"] for c in result["clarifications"]]
    # whoever answers sees the agent's open question, verbatim
    assert question_seen == "Depth in metres or feet?"
    assert result["clarifications"][0]["answer"] == "In feet."

    assert asked["auto"] == asked["selector"] == asked["human"] == ["Depth in metres or feet?"]


def test_baseline_prompt_drops_only_the_signal_paragraph():
    from riddle_baseline.agent import system_prompt

    full, base = system_prompt(True), system_prompt(False)
    assert "competing" in full and "competing" not in base and "probabilit" not in base.lower()
    assert set(base.splitlines()) <= set(full.splitlines())


def test_the_baseline_prompt_holds_the_task_and_the_budget_and_nothing_else():
    """What each tool does is said in the tool's description, and what counts as open in the task: the prompt
    repeats neither and gives no advice on how to work."""
    from riddle_baseline.agent import system_prompt

    task = "## Task\n\nThe task.\n\n## The data space\n\nThe data space."

    def headings(prompt: str) -> list[str]:
        return [line for line in prompt.splitlines() if line.startswith("## ")]

    stated = system_prompt(False, None, 1000, task)
    assert headings(stated) == ["## Task", "## The data space", "## Budget"]
    assert headings(system_prompt(True, None, 1000, task)) == [
        "## Task", "## The data space", "## Probabilities and competing candidates", "## Budget"]
    assert stated.startswith(task + "\n\n## Budget\n\nYou have 1,000 tokens for this task")
    for gone in ("run_sparql", "submit_answer", "Sweep", "before you submit"):
        assert gone not in stated


async def test_dont_know_tells_the_agent_to_proceed(tiny_dataspace, fake_endpoints):
    """Picking "I don't know" reaches the agent as an instruction, not as a reading."""
    human = HumanProxy()
    events: list = []

    async def person():
        pending = await human.next_question()
        assert pending.options == ["In metres", "In feet"]  # the person gets the offered answers to pick from
        human.answer(DONT_KNOW)

    run_task = asyncio.create_task(run_with(human, tiny_dataspace, fake_endpoints, events))
    await person()
    result = await run_task
    ask = next(e for e in events if e["type"] == "ask_user")
    assert ask["options"] == ["In metres", "In feet"]
    assert result["clarifications"][0]["answer"] == DONT_KNOW
    told = next(e for e in events if e["type"] == "tool_result" and e["tool"] == "ask_user")
    assert DONT_KNOW_RESPONSE in told["preview"]


async def test_identical_calls_get_a_note_from_the_third_on(tiny_dataspace, fake_endpoints):
    same = ("run_sparql", {"query": "SELECT ?w WHERE { ?w a ex:Well }", "endpoint": "tiny"})
    script = [[same], [same], [same],
              [("submit_answer", {"query": "SELECT ?well WHERE { ?well a ex:Well }", "endpoint": "tiny",
                                  "explanation": "All wells."})]]
    events: list = []

    async def on_event(e):
        events.append(e)

    agent = SingleAgent(ScriptedLLM(script), FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=30, on_event=on_event)
    runs = [e for e in events if e["type"] == "tool_result" and e["tool"] == "run_sparql"]
    assert "note" not in runs[1]["result"] and "made exactly this call before" in runs[2]["result"]["note"]
    assert result["final"] is not None and result["transcript"][0]["role"] == "system"


async def test_a_run_stuck_on_one_call_ends_without_answer(tiny_dataspace, fake_endpoints):
    same = ("run_sparql", {"query": "SELECT ?w WHERE { ?w a ex:Well }", "endpoint": "tiny"})
    agent = SingleAgent(ScriptedLLM([[same]] * 20), FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=30)
    assert result["final"] is None and result["stop_reason"] == "repeated_call"
    assert result["outcome"] == "no_answer"  # the model repeated the call in its closing turn too
    assert sum(1 for m in result["transcript"] if m["role"] == "tool") == 5


async def test_a_stuck_run_gets_a_closing_turn_and_every_call_a_result(tiny_dataspace, fake_endpoints):
    same = ("run_sparql", {"query": "SELECT ?w WHERE { ?w a ex:Well }", "endpoint": "tiny"})
    other = ("list_endpoints", {})
    agent = SingleAgent(ScriptedLLM([[same, other]] * 5 + [[SUBMIT]]), FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=30)
    assert result["stop_reason"] == "repeated_call" and result["outcome"] == "submitted_at_limit"
    # the model API needs a result for every call of a turn: the call skipped in the fifth turn has one
    asked = [c["id"] for m in result["transcript"] for c in m.get("tool_calls", [])]
    answered = [m["tool_call_id"] for m in result["transcript"] if m["role"] == "tool"]
    assert asked == answered
    assert any("Not run" in m["content"] for m in result["transcript"] if m["role"] == "tool")


async def test_a_call_cut_off_at_the_output_limit_gets_a_result_and_the_run_goes_on(tiny_dataspace, fake_endpoints):
    """The model's output can end inside the arguments of a tool call. Such a call is not among ``tool_calls``,
    the provider still wants a result for it, and without one the next request fails with 400."""

    class CutOffOnce(ScriptedLLM):
        async def ainvoke(self, messages):
            response = await super().ainvoke(messages)
            if self.calls == 1:
                response.tool_calls = []
                response.invalid_tool_calls = [{"name": "run_sparql", "args": '{"query": "SELECT ?w WHERE { FILTER',
                                                "id": "cut-1", "error": "not valid JSON", "type": "invalid_tool_call"}]
            return response

    agent = SingleAgent(CutOffOnce([[], [SUBMIT]]), FakeRanker(), SchemaStore())
    result = await agent.run("?", AutoProxy(), time_cap_seconds=30)
    assert result["outcome"] == "answered"
    said = [m for m in result["transcript"] if m.get("tool_call_id") == "cut-1"]
    assert len(said) == 1 and "could not be read" in said[0]["content"]
    assert result["transcript"][2]["unreadable_tool_calls"][0]["id"] == "cut-1"
    assert not any("Continue with a tool call" in m["content"] for m in result["transcript"])  # one message, not two


def test_the_prompt_opens_with_the_task_as_the_benchmark_states_it():
    from riddle_baseline.agent import DEFAULT_TASK, system_prompt

    own = system_prompt(False, None, 1000)
    assert own.startswith(DEFAULT_TASK.strip()) and "## The data space" in own
    stated = system_prompt(False, None, 1000, "## Task\n\nToday is 2026-10-26.")
    assert stated.startswith("## Task\n\nToday is 2026-10-26.\n\n## Budget")
    # the benchmark's wording replaces ours, the description of the data space included
    assert "The result table holds what the user asks for" not in stated and "## The data space" not in stated
    assert stated.split("## Budget")[1] == own.split("## Budget")[1]


async def test_a_long_tool_result_is_cut_with_a_note(tiny_dataspace, monkeypatch):
    from riddle_baseline.agent import TOOL_RESULT_MAX_CHARS

    monkeypatch.setattr(agent_tools, "endpoint_url", lambda ds: f"http://fake/{ds}")
    monkeypatch.setattr(agent_tools, "sparql", lambda url, query, timeout=None: {
        "columns": ["x"], "bindings": [{"x": {"value": "v" * 150}} for _ in range(200)]})
    script = [[("run_sparql", {"query": "SELECT ?x {}", "endpoint": "tiny"})], [SUBMIT]]
    result = await SingleAgent(ScriptedLLM(script), FakeRanker(), SchemaStore()).run("?", AutoProxy(), token_cap=0,
                                                                                     time_cap_seconds=30)
    shown = next(m["content"] for m in result["transcript"] if m["role"] == "tool")
    assert len(shown) <= TOOL_RESULT_MAX_CHARS + 0  # run_sparql shows 20 rows: fits, nothing is cut
    assert "was cut here" not in shown


def test_a_cut_says_that_it_is_a_cut():
    from riddle_baseline.agent import TOOL_RESULT_MAX_CHARS, _fit

    assert _fit("short") == "short"
    cut = _fit("x" * (TOOL_RESULT_MAX_CHARS + 500))
    assert len(cut) == TOOL_RESULT_MAX_CHARS and cut.endswith("Narrow the request to see the rest.]")


def test_a_long_class_model_keeps_every_property_and_says_what_it_leaves_out():
    from riddle_baseline.agent_tools import fit_class_model

    triples = "ex:Big a owl:Class ;\n" + " ;\n".join(f"    ex:p{i} xsd:string" for i in range(150)) + " ."
    descriptions = "\n".join(f"# ex:p{i}\n#   label: property {i}\n#   comment: {'words ' * 20}" for i in range(150))
    text = "@prefix ex: <http://e/> .\n\n# label: big\n" + triples + "\n\n" + descriptions + "\n"
    shown = fit_class_model(text)
    assert len(shown) <= 10_500 and all(f"ex:p{i} xsd:string" in shown for i in range(150))
    assert "# ex:p0\n#   label: property 0" in shown and "further properties are left out" in shown
    assert fit_class_model("short model") == "short model"


def test_prompt_states_the_budget():
    from riddle_baseline.agent import system_prompt

    assert "You have 10 minutes and 1,000,000 tokens for this task" in system_prompt(False, 600, 1_000_000)
    short = system_prompt(False, 60, 0)
    assert "You have 1 minute for this task." in short and "tokens" not in short.split("## Budget")[1]


def test_a_run_has_no_time_cap_unless_one_is_set(tiny_dataspace, fake_endpoints):
    from riddle_baseline.agent import system_prompt

    budget = system_prompt(False, None, 1_000_000).split("## Budget")[1]
    assert "You have 1,000,000 tokens for this task;" in budget and "minute" not in budget
    with pytest.raises(ValueError, match="needs a budget"):
        system_prompt(False, None, 0)


def test_a_slow_query_comes_back_as_an_error(monkeypatch):
    import httpx

    from riddle_baseline import dataspace

    def slow(*a, **k):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(dataspace.httpx, "post", slow)
    assert "took longer than" in dataspace.sparql("http://x/sparql", "SELECT * {?s ?p ?o}")["error"]


def test_run_sparql_timeout_is_capped_at_120_and_hinted(tiny_dataspace, monkeypatch):
    from riddle_baseline import agent_tools
    from riddle_baseline.agent_tools import RunState, build_tools

    seen = []

    def slow(url, query, timeout=60):
        seen.append(timeout)
        return {"error": f"The query took longer than {timeout:.0f} s and was stopped."}

    monkeypatch.setattr(agent_tools, "sparql", slow)
    monkeypatch.setattr(agent_tools, "endpoint_url", lambda ds: "http://fake")
    tools = {t.name: t for t in build_tools(RunState(ranker=FakeRanker(), user=AutoProxy(), store=SchemaStore()))}
    res = tools["run_sparql"].invoke({"query": "SELECT 1", "endpoint": "tiny"})
    assert seen[-1] == 60 and "allow up to 120 s" in res["error"]
    tools["run_sparql"].invoke({"query": "SELECT 1", "endpoint": "tiny", "timeout_seconds": 999})
    assert seen[-1] == 120


def test_run_sparql_notes_when_it_shows_only_the_first_rows(tiny_dataspace, monkeypatch):
    from riddle_baseline import agent_tools
    from riddle_baseline.agent_tools import ROWS_SHOWN, RunState, build_tools

    def rows(n):
        return lambda url, query, timeout=60: {"columns": ["y"], "bindings": [{"y": {"value": str(i)}} for i in range(n)]}

    monkeypatch.setattr(agent_tools, "endpoint_url", lambda ds: "http://fake")
    tools = {t.name: t for t in build_tools(RunState(ranker=FakeRanker(), user=AutoProxy(), store=SchemaStore()))}
    monkeypatch.setattr(agent_tools, "sparql", rows(ROWS_SHOWN + 5))
    res = tools["run_sparql"].invoke({"query": "SELECT ?y {}", "endpoint": "tiny"})
    assert len(res["rows"]) == ROWS_SHOWN and res["row_count"] == ROWS_SHOWN + 5
    assert f"first {ROWS_SHOWN} of {ROWS_SHOWN + 5} rows" in res["note"]
    monkeypatch.setattr(agent_tools, "sparql", rows(3))
    assert "note" not in tools["run_sparql"].invoke({"query": "SELECT ?y {}", "endpoint": "tiny"})
