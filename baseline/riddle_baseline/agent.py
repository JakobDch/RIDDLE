"""The single agent: one LLM with direct access to the catalogue, schema search,
data value search, free SPARQL and the user.

It works alone: reads the catalogue, finds the relevant classes, properties and
data values, writes the SPARQL query, tests it and submits it together with the
endpoint it is to run on. A ranker orders search candidates (see
:mod:`riddle_baseline.rankers`) and a user proxy answers its questions (a person, the
benchmark's simulated user, or nobody); the agent cannot tell them apart. The
baseline ranker shows no probabilities and no competing candidates, and the prompt
then leaves out the paragraph on them (:func:`system_prompt`).
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from riddle_baseline.agent_tools import EventCallback, RunState, build_tools
from riddle_baseline.config import get_settings
from riddle_baseline.rankers.base import Ranker
from riddle_baseline.reconnect import areconnecting
from riddle_baseline.schema import SchemaStore
from riddle_baseline.users import UserProxy

TOOL_RESULT_MAX_CHARS = 12_000
_CUT_NOTE = "\n[The result is longer and was cut here. Narrow the request to see the rest.]"


def _fit(content: str) -> str:
    """A tool result as the model gets it: whole, or cut with a note that says so."""
    if len(content) <= TOOL_RESULT_MAX_CHARS:
        return content
    return content[:TOOL_RESULT_MAX_CHARS - len(_CUT_NOTE)] + _CUT_NOTE
# A model can fall into repeating one call; from the third identical call on, it gets a note
# instead of the same result again.
MAX_IDENTICAL_CALLS = 2
# When the model keeps repeating the call after the note, the run cannot progress: the working
# phase ends (stop_reason "repeated_call") instead of burning the rest of its budget.
STUCK_AFTER_IDENTICAL_CALLS = 5
# A run has a budget of LLM tokens. It has no time cap unless one is asked for: how long the
# endpoints take to answer is not the model's doing. When the working phase ends without an
# answer, whatever ended it, the model gets ONE closing turn in which it can only submit; that
# turn's model call may take this long.
CLOSING_LLM_SECONDS = 120
_CLOSING_REASON = {
    "time_cap": "Your time for this task is used up.",
    "token_cap": "Your token budget for this task is used up.",
    "repeated_call": "The same call has been repeated without a new result, so the work on this task ends here.",
}
_CLOSING_REQUEST = (" This is your last turn: call submit_answer now with the best query you have "
                    "and the endpoint it runs on.")

# What the task is, and the data space it is set in. A benchmark states both for every system alike and
# hands its statement in (``SingleAgent(task_statement=...)``); this is the wording when there is none.
DEFAULT_TASK = """You answer questions of domain experts over a data space.

The user is a domain expert. They know their field, not the data: they never speak in
class names, property names, prefixes or endpoints. You may ask the user what they mean. Ask
when the question can be read in more than one way and the readings give different answers,
and only then.

The user cannot know which readings the data allow. When you ask, offer the readings you
found as answers to pick from, each in the user's words: the user picks the one they mean,
or says that none of them is. The one exception is where a vague measure draws the line:
there is nothing to offer, so ask for the value. The user answers at most six questions.

Your answer is a pair: the endpoint and the SPARQL query to run on it.

## The result table

The result table holds what the user asks for. Which values it shows, how each thing in it
is described (a name, a code, an identifier), and whether each value is a single total or a
list, is the user's choice: ask the user, together with any other open point.

## The data space

Many organisations publish data through their own SPARQL endpoints. A catalogue describes
every endpoint in its publisher's words: what it holds, who publishes it, which vocabulary
it uses. An entry is a short summary that tells roughly what the endpoint is about; an
endpoint often holds more than its entry names, and its schema shows everything it holds.
Every endpoint holds only what its own publisher publishes. The federation endpoint spans
all endpoints and answers questions that need the data of several of them. Which endpoint a
question is about is part of the answer, and the catalogue is where you find out.
"""

# What a ranker's scores mean: the one thing the prompt adds to the task, and only where the tools show scores.
_PROMPT_SIGNAL = """## Probabilities and competing candidates

Every find_* result lists candidates with probabilities. When a result contains
`competing`, several endpoints, schema elements or values fit your term about equally
well. Treat that as a finding to check: would these candidates give the user different
answers? If yes, the choice is the user's intent — ask.
"""


def _budget_text(time_cap_seconds: float | None, token_cap: int) -> str:
    parts = []
    if time_cap_seconds is not None:
        minutes = time_cap_seconds / 60
        parts.append(f"{minutes:g} minute{'' if minutes == 1 else 's'}")
    if token_cap:
        parts.append(f"{token_cap:,} tokens")
    if not parts:
        raise ValueError("A run needs a budget: a token cap, a time cap or both.")
    text = " and ".join(parts) + " for this task"
    if token_cap:
        text += "; everything you read and write counts towards the tokens"
    return ("## Budget\n\n"
            f"You have {text}. When the budget is used up, you get one last turn, in which you submit\n"
            "the best query you have.")


def system_prompt(signal: bool = True, time_cap_seconds: float | None = None, token_cap: int | None = None,
                  task: str | None = None) -> str:
    """The agent's prompt: the task, what a ranker's scores mean (left out for the baseline, whose tools show
    none), and the run's budget. What each tool does is said in the tool's own description.

    ``task`` is the benchmark's statement, word for word, or ``DEFAULT_TASK``.

    The prompt ends with the run's budget, so a run with another budget has another prompt. ``token_cap``:
    ``None`` takes the configured cap (``RIDDLE_RUN_TOKEN_CAP``), 0 means the run has no token cap.
    ``time_cap_seconds``: ``None`` means the run has no time cap.
    """
    if token_cap is None:
        token_cap = get_settings().run_token_cap
    parts = [(task or DEFAULT_TASK).strip()]
    if signal:
        parts.append(_PROMPT_SIGNAL.strip())
    parts.append(_budget_text(time_cap_seconds, token_cap))
    return "\n\n".join(parts)


SYSTEM_PROMPT = system_prompt()


def _call_record(response: Any, seconds: float) -> dict:
    usage = getattr(response, "usage_metadata", None) or {}
    tokens_in, tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    tokens = {"input": tokens_in, "output": tokens_out, "total": usage.get("total_tokens") or tokens_in + tokens_out}
    # what the provider bills apart (prompt cache, reasoning), for the cost of a run; the budget counts "total"
    details_in = usage.get("input_token_details") or {}
    details_out = usage.get("output_token_details") or {}
    for key, value in (("cache_read", details_in.get("cache_read")), ("cache_write", details_in.get("cache_creation")),
                       ("cache_write_5m", details_in.get("ephemeral_5m_input_tokens")),
                       ("reasoning", details_out.get("reasoning"))):
        if value:
            tokens[key] = value
    return {"seconds": round(seconds, 3), "tokens": tokens}


class SingleAgent:
    def __init__(self, llm: Any, ranker: Ranker, store: SchemaStore | None = None,
                 task_statement: str | None = None):
        self.llm = llm
        self.ranker = ranker
        self.store = store or SchemaStore()
        self.task_statement = task_statement  # the benchmark's wording of the task; None: DEFAULT_TASK

    async def run(self, question: str, user: UserProxy, *, time_cap_seconds: float | None = None,
                  token_cap: int | None = None, on_event: EventCallback | None = None) -> dict:
        """Answer one question. Returns a plain dict (see ``RunResult`` keys below).

        The run has a budget: ``token_cap`` LLM tokens (``None``: the configured
        ``RIDDLE_RUN_TOKEN_CAP``; 0: no token cap) and, only if asked for, ``time_cap_seconds`` of
        wall-clock time (``None``: no time cap). The model is told the budget in its prompt. When the working phase ends without an answer (time, tokens, or a call
        repeated ``STUCK_AFTER_IDENTICAL_CALLS`` times) the model gets one closing turn in which it
        can only submit. ``stop_reason`` says what ended the working phase (``answered``,
        ``time_cap``, ``token_cap``, ``repeated_call``); ``outcome`` says what came of the run
        (``answered``, ``submitted_at_limit``, ``no_answer``).

        ``on_event`` receives progress events (``llm_call``, ``tool_call``,
        ``tool_result``, ``ask_user``, ``user_answer``, ``final``) as they happen.
        """
        if token_cap is None:
            token_cap = get_settings().run_token_cap
        state = RunState(ranker=self.ranker, user=user, store=self.store, on_event=on_event)
        tools = build_tools(state)
        by_name = {t.name: t for t in tools}
        llm = self.llm.bind_tools(tools)
        messages: list = [SystemMessage(system_prompt(self.ranker.scored, time_cap_seconds, token_cap,
                                                      self.task_statement)),
                          HumanMessage(question)]
        llm_calls: list[dict] = []
        repeats: dict[tuple[str, str], int] = {}  # identical tool calls (name, args) -> how often
        started = time.perf_counter()
        tokens_used = 0
        limit: str | None = None  # what ended the working phase before an answer was submitted

        while state.final is None and limit is None:
            if time_cap_seconds is not None and time.perf_counter() - started > time_cap_seconds:
                limit = "time_cap"
                break
            if token_cap and tokens_used >= token_cap:
                limit = "token_cap"
                break
            t0 = time.perf_counter()

            async def call_model():
                nonlocal t0
                t0 = time.perf_counter()  # a wait for a lost connection is not the model's time
                return await llm.ainvoke(messages)

            response = await areconnecting(call_model, "agent model")
            call_rec = _call_record(response, time.perf_counter() - t0)
            tokens_used += call_rec["tokens"]["total"]
            llm_calls.append(call_rec)
            messages.append(response)
            calls = getattr(response, "tool_calls", None) or []
            unreadable = _answer_unreadable_calls(response, messages)
            await state.emit({"type": "llm_call", "seconds": call_rec["seconds"], "tokens": call_rec["tokens"],
                              "text": _text_of(response), "n_tool_calls": len(calls),
                              "n_unreadable_tool_calls": unreadable})
            if not calls:
                if not unreadable:
                    messages.append(HumanMessage(
                        "Continue with a tool call. When the query is ready, call submit_answer."))
                continue
            for position, call in enumerate(calls):
                tool = by_name.get(call["name"])
                await state.emit({"type": "tool_call", "tool": call["name"], "args": call["args"]})
                t1 = time.perf_counter()
                signature = (call["name"], json.dumps(call["args"], sort_keys=True, default=str))
                repeats[signature] = repeats.get(signature, 0) + 1
                if tool is None:
                    result: Any = {"error": f"Unknown tool {call['name']!r}. Available: {sorted(by_name)}"}
                elif repeats[signature] > MAX_IDENTICAL_CALLS and call["name"] != "submit_answer":
                    result = {"note": "You made exactly this call before; its result is above and has not changed. "
                                      "Build on it and take the next step."}
                else:
                    try:
                        result = await tool.ainvoke(call["args"])
                    except httpx.TransportError:
                        raise  # endpoint down: abort the run loudly instead of letting the agent retry
                    except Exception as exc:  # noqa: BLE001 — tool errors go back to the agent
                        result = {"error": f"{type(exc).__name__}: {exc}"}
                content = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
                await state.emit({"type": "tool_result", "tool": call["name"],
                                  "seconds": round(time.perf_counter() - t1, 3),
                                  "result": _result_view(result),
                                  "preview": content[:2000], "truncated": len(content) > 2000})
                messages.append(ToolMessage(content=_fit(content), tool_call_id=call["id"], name=call["name"]))
                if state.final is not None:
                    break
                if repeats[signature] >= STUCK_AFTER_IDENTICAL_CALLS and call["name"] != "submit_answer":
                    limit = "repeated_call"  # the note did not break the repetition: the run cannot progress
                    for skipped in calls[position + 1:]:  # every call of the turn needs a result before the next turn
                        messages.append(ToolMessage(content='{"note": "Not run: the work on this task ended first."}',
                                                    tool_call_id=skipped["id"], name=skipped["name"]))
                    break

        closing = None
        if state.final is None and limit is not None:
            closing = await self._closing_turn(limit, messages, by_name["submit_answer"], state, llm_calls)

        stop_reason = limit or "answered"
        outcome = "no_answer" if state.final is None else ("submitted_at_limit" if limit else "answered")
        result = {
            "final": state.final,
            "tool_log": state.tool_log,
            "llm_calls": llm_calls,
            "clarifications": state.clarifications,
            "timed_out": state.final is None,  # no answer, whatever ended the run
            "stop_reason": stop_reason,
            "outcome": outcome,
            "closing_turn": closing,
            "budget": {"time_cap_seconds": time_cap_seconds, "token_cap": token_cap,
                       "tokens_used": sum(c["tokens"]["total"] for c in llm_calls)},
            "n_messages": len(messages),
            "transcript": transcript(messages),
            "wall_seconds": round(time.perf_counter() - started, 1),
            "ranker": self.ranker.name,
            "ranker_stats": self.ranker.stats(),
            "user": user.name,
        }
        await state.emit({"type": "final", "timed_out": result["timed_out"], "stop_reason": stop_reason,
                          "outcome": outcome, "final": state.final, "wall_seconds": result["wall_seconds"]})
        return result

    async def _closing_turn(self, limit: str, messages: list, submit_tool: Any, state: RunState,
                            llm_calls: list[dict]) -> dict:
        """The one turn after the working phase ended without an answer: the model can only submit.

        Returns ``{"submitted": bool, "error": str | None}``. A failing model call or endpoint aborts
        the run like anywhere else; only a model that takes longer than ``CLOSING_LLM_SECONDS``,
        submits nothing or submits a failing query ends the run without an answer.
        """
        messages.append(HumanMessage(_CLOSING_REASON[limit] + _CLOSING_REQUEST))
        llm = self.llm.bind_tools([submit_tool], tool_choice="submit_answer")
        t0 = time.perf_counter()

        async def call_model():  # the time limit starts again after a wait for a lost connection
            nonlocal t0
            t0 = time.perf_counter()
            return await asyncio.wait_for(llm.ainvoke(messages), CLOSING_LLM_SECONDS)

        try:
            response = await areconnecting(call_model, "agent model (closing turn)")
        except asyncio.TimeoutError:
            return {"submitted": False, "error": f"the model took longer than {CLOSING_LLM_SECONDS} s"}
        call_rec = {**_call_record(response, time.perf_counter() - t0), "closing_turn": True}
        llm_calls.append(call_rec)
        messages.append(response)
        calls = getattr(response, "tool_calls", None) or []
        await state.emit({"type": "llm_call", "seconds": call_rec["seconds"], "tokens": call_rec["tokens"],
                          "text": _text_of(response), "n_tool_calls": len(calls)})
        call = next((c for c in calls if c["name"] == "submit_answer"), None)
        if call is None:
            return {"submitted": False, "error": "the model did not call submit_answer"}
        await state.emit({"type": "tool_call", "tool": call["name"], "args": call["args"]})
        t1 = time.perf_counter()
        try:
            result: Any = await submit_tool.ainvoke(call["args"])
        except httpx.TransportError:
            raise  # endpoint down: abort the run loudly
        except Exception as exc:  # noqa: BLE001 — a submission the tool rejects is the model's error
            result = {"error": f"{type(exc).__name__}: {exc}"}
        content = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
        await state.emit({"type": "tool_result", "tool": call["name"], "seconds": round(time.perf_counter() - t1, 3),
                          "result": _result_view(result), "preview": content[:2000], "truncated": len(content) > 2000})
        messages.append(ToolMessage(content=_fit(content), tool_call_id=call["id"], name=call["name"]))
        if state.final is None:
            return {"submitted": False, "error": content[:300]}
        return {"submitted": True, "error": None}


_UNREADABLE_CALL = ('{"error": "The arguments of this call could not be read: they are cut off or not valid JSON. '
                    'Make the call again, complete, and shorter if it was long."}')


def _answer_unreadable_calls(response: Any, messages: list) -> int:
    """A tool call whose arguments are not valid JSON (typically cut off at the output limit) is not among
    ``tool_calls``, but it is part of the assistant message, and the provider rejects the next request unless
    every call of the message has a result. Each gets one that says what happened. Returns how many there were."""
    unreadable = getattr(response, "invalid_tool_calls", None) or []
    for call in unreadable:
        if not call.get("id"):
            raise RuntimeError("the model returned an unreadable tool call without an id; the conversation cannot "
                               "be continued")
        messages.append(ToolMessage(content=_UNREADABLE_CALL, tool_call_id=call["id"],
                                    name=call.get("name") or "unreadable_call"))
    return len(unreadable)


def transcript(messages: list) -> list[dict[str, Any]]:
    """The conversation exactly as the model saw it: role, text, tool calls, tool results (for analysis)."""
    out = []
    for m in messages:
        entry: dict[str, Any] = {"role": getattr(m, "type", type(m).__name__), "content": _text_of(m)}
        if getattr(m, "invalid_tool_calls", None):
            entry["unreadable_tool_calls"] = [{"name": c.get("name"), "args": str(c.get("args"))[:2000],
                                               "id": c.get("id")} for c in m.invalid_tool_calls]
        if getattr(m, "tool_calls", None):
            entry["tool_calls"] = [{"name": c["name"], "args": c["args"], "id": c.get("id")} for c in m.tool_calls]
        if getattr(m, "tool_call_id", None):
            entry["tool_call_id"] = m.tool_call_id
            entry["name"] = getattr(m, "name", None)
        out.append(entry)
    return out


def _text_of(response: Any) -> str:
    content = getattr(response, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(c.get("text", "")) if isinstance(c, dict) else str(c) for c in content)
    return str(content)


RESULT_ROWS_IN_FRAME = 20


def _result_view(result: Any) -> Any:
    """The structured tool result for the event stream: dicts as they are (long row lists cut),
    text results as ``{"text": ...}``. Consumers of the event stream read this, not the preview."""
    if isinstance(result, str):
        return {"text": result[:4000]}
    if isinstance(result, dict):
        view = dict(result)
        if isinstance(view.get("rows"), list) and len(view["rows"]) > RESULT_ROWS_IN_FRAME:
            view["rows"] = view["rows"][:RESULT_ROWS_IN_FRAME]
        if "model" in view and isinstance(view["model"], str):
            view["model"] = view["model"][:4000]
        return view
    return result
