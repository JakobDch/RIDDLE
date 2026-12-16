"""The simulated user's decisions with an LLM (the decider of the paper's simulated user).

The decisions of :func:`riddle_baseline.benchmark.axis_user.classify`, in two calls, each
answered with one tool call whose values are closed:

``decide``       which open axes the agent's question clearly targets and whether it
                 asks for the answer's form: one boolean each;
``map_options``  for every answer the agent offers and every open axis whose
                 alternatives are to be offered, the letter of the alternative the
                 answer stands for, or ``none``; and, when the question asks for the
                 answer's form, the number of the offered answer that describes the form
                 the user wants.

Each call also returns a short reason that is logged, never shown to the agent. The
text handed to the agent is one of its own offered answers or a fixed sentence
(:func:`riddle_baseline.benchmark.axis_user.reply_to`). The one exception is ``state_value``: where
a vague measure draws the line cannot be offered by the agent, so the LLM reads that
value off the intent's query and states it, and no more than it.

What the LLM goes by is the block's ground truth and nothing written for the user in
advance. ``decide`` sees, per open axis, the trigger, the gloss and the glosses of the
readings that differ on that axis. ``map_options`` sees the alternatives of every axis
in full: gloss, query and, where they differ, source; for the form decision it sees what
the intent returns (``answer.returns`` and the intent's query). Because every output is
closed, none of this can reach the agent.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from riddle_baseline.benchmark.blocks import Cell
from riddle_baseline.reconnect import reconnecting

SYSTEM = """You judge one question that a data assistant asked a user.

The user asked a question whose wording leaves some choices open. Each open choice is
described below with the words that carry it and the readings it allows. The assistant
then asked the user something back. Decide, for every open choice, whether the
assistant's question clearly targets it.

A question targets a choice when it points unmistakably at that wording or that decision
and leaves the decision to the user, whether it offers alternatives or asks openly. It
targets the choice also when it names the alternatives in other words than the
description. Judge every choice on its own: a question can target one, several or none. A
question about something else (another detail, scope or source the user did not raise)
leaves the choice untargeted, and so does a general request to clarify or rephrase.

Mark a choice as targeted only when you are sure. A borderline question (one that only
touches the wording, asks what the user means in general, or could be about this choice or
about something else) leaves the choice untargeted: the user then answers only what was
asked precisely.

Judge the assistant's newest question only. The conversation so far is context: a choice
that was settled in an earlier turn counts as targeted again only when the newest question
asks about it again.

Keep apart decisions that concern the same words. What is counted, or which figure is
used, is one decision; how large a share "most" requires (more than half, or more than any
other) is another; whether one combined figure or one figure per item is wanted is a third.
- The share of "most" is targeted only when the question names the share itself: a
  majority or more than half, against the largest or the top one. Asking what to count
  for "most" (entries, lines, shares, records) leaves the share untargeted.
- Combining is targeted only when the question offers one figure for all items together
  against one figure per item. Asking how the result is laid out (one row per item, which
  figures or columns side by side) is the answer-form decision and leaves combining
  untargeted.
- A question about which items belong to the set (which plants, sites or kinds count) is
  about scope; it targets a choice only when that scope is the decision the choice
  describes.

A question about the answer's form is judged separately, in the field "form": does the
assistant ask how the answer should look (which values it should show, how the things in
it should be named, or whether a value should come as one value or as a list)? The same
care applies: mark the field only when the question clearly asks it. A question that
offers one total against separate figures (per kind, per item, per year) targets a
combining choice only when such a choice is listed above; when none is, it asks how the
value should be given (one value or a list) and marks "form".

Call the tool `decide` exactly once."""

#: the field of ``decide`` that says the question asks for the answer's form (no axis can be named so)
FORM_FIELD = "form"


def _axis_block(cell: Cell, name: str) -> str:
    axis = cell.axes[name]
    alternatives = sorted({r.gloss for r in cell.readings if name in r.covers} | {cell.intent.gloss})
    readings = "\n".join(f"  - {g}" for g in alternatives)
    return (f'Choice "{name}": the words "{axis.trigger}". {axis.gloss}\n'
            f"  Readings of the question that this choice separates:\n{readings}")


def decision_prompt(cell: Cell, agent_question: str, dialogue: list[dict[str, str]] | None = None) -> str:
    parts = [f"Original question of the user: {cell.nl}", ""]
    parts += [_axis_block(cell, a) for a in cell.open]
    if dialogue:
        parts += ["", "Conversation so far:"] + [f"{d['role']}: {d['content']}" for d in dialogue]
    parts += ["", f"The assistant now asks the user:\n{agent_question}"]
    return "\n".join(parts)


def decide_tool(cell: Cell) -> dict[str, Any]:
    props: dict[str, Any] = {a: {"type": "boolean", "description": f'Whether the question clearly targets choice "{a}".'}
                             for a in cell.open}
    props[FORM_FIELD] = {"type": "boolean", "description": "Whether the question asks how the answer should look "
                                                           "(which values, how named, one value or a list)."}
    props["reason"] = {"type": "string", "description": "One sentence on the decision."}
    return {"type": "function", "function": {"name": "decide", "description": "Record the decision.",
                                             "parameters": {"type": "object", "properties": props,
                                                            "required": list(props)}}}


OPTIONS_SYSTEM = """You compare the answers that a data assistant offers a user with the readings of the user's question.

The user asked a question whose wording leaves some choices open. Each open choice is
described below with the words that carry it and the readings it separates. Every reading
has a letter, a description and the query that computes it; where the readings of a choice
come from different sources, the source is named. The first reading of a choice is the one
that the other descriptions may refer to ("same ...", "as intent ..."). The assistant then
asked the user something back and offered a numbered list of answers to pick from. Its
question may be about one of the listed choices, about several, or about none of them.

For every offered answer and every listed choice, decide which reading the answer stands
for.

Give a reading's letter when a user who picks this answer has thereby settled the choice
in favour of that reading. Read the answer together with the assistant's question (a "yes"
stands for what the question proposes). The answer need not use the words of the
description: judge by what it means for this choice, and use the queries to see exactly
what each reading computes. A description or a query may hold more than the choice needs
(the other choice of the question, counts, technical names); what matters is the side of
this choice that the reading stands for.

Give "none" when the answer says nothing about this choice, when it is too vague to settle
it, when it covers several readings at once ("both", "all of them", "either"), or when it
states something that is not among the listed readings.

Judge every answer on its own and every choice on its own. Two answers can stand for the
same reading. An answer can stand for a reading of one choice and for none of another."""

OPTIONS_SYSTEM_FORM = """The user also has a form in mind in which the answer should come. It is given below as "The
form the user wants", together with the query that returns exactly the answer the user
wants. In `form`, give the number of the offered answer that fits this form (which values
the answer shows, how the things in it are named, whether a value comes as one figure or
as a list). An answer fits when nothing it says goes against the form; it need not say
everything about it. Give 0 when every offered answer goes against the form in some point,
or when the answers are not about the form."""

OPTIONS_SYSTEM_END = "Call the tool `assign` exactly once."

QUERY_MAX_CHARS = 6000  # of one reading's query in the prompt


def options_system(axes: list[str], form: bool) -> str:
    """The instructions for comparing offered answers: the part on readings when there are axes to compare
    them on, the part on the form when the question asks for it."""
    if axes:
        parts = [OPTIONS_SYSTEM] + ([OPTIONS_SYSTEM_FORM] if form else [])
    else:
        parts = ["A data assistant asked a user something back and offered a numbered list of answers to pick "
                 "from.", OPTIONS_SYSTEM_FORM]
    return "\n\n".join([*parts, OPTIONS_SYSTEM_END])


def _query(sparql: str, indent: str) -> str:
    text = sparql if len(sparql) <= QUERY_MAX_CHARS else sparql[:QUERY_MAX_CHARS] + "\n[query cut here]"
    return "\n".join(indent + line for line in text.splitlines())


def _alternatives_block(cell: Cell, name: str) -> str:
    from riddle_baseline.benchmark.axis_user import alternative_keys

    axis = cell.axes[name]
    keyed = alternative_keys(cell, name)
    sources = len({r.endpoint for r in keyed.values()}) > 1
    lines = [f'Choice "{name}": the words "{axis.trigger}". {axis.gloss}',
             "  Readings of the question that this choice separates:"]
    for letter, r in keyed.items():
        lines.append(f"  {letter}: {r.gloss}")
        if sources:
            lines.append(f"     source: {r.endpoint}")
        lines += ["     query:", _query(r.sparql, "       ")]
    return "\n".join(lines)


def options_prompt(cell: Cell, agent_question: str, options: list[str], axes: list[str], form: bool,
                   dialogue: list[dict[str, str]] | None = None) -> str:
    parts = [f"Original question of the user: {cell.nl}", ""]
    parts += [_alternatives_block(cell, a) for a in axes]
    if form:
        parts += ["", f"The form the user wants: {cell.intended_form or '(see the query)'}",
                  "The query that returns exactly the answer the user wants:", _query(cell.intent.sparql, "  ")]
    if dialogue:
        parts += ["", "Conversation so far:"] + [f"{d['role']}: {d['content']}" for d in dialogue]
    parts += ["", f"The assistant now asks the user:\n{agent_question}", "", "Offered answers:"]
    parts += [f"{i}. {o}" for i, o in enumerate(options, 1)]
    return "\n".join(parts)


def assign_tool(cell: Cell, axes: list[str], form: bool) -> dict[str, Any]:
    from riddle_baseline.benchmark.axis_user import alternative_keys

    props: dict[str, Any] = {}
    if axes:
        item: dict[str, Any] = {"n": {"type": "integer", "description": "The number of the offered answer."}}
        for a in axes:
            item[a] = {"type": "string", "enum": [*alternative_keys(cell, a), "none"],
                       "description": f'The letter of the reading of choice "{a}" this answer stands for, or none.'}
        props["answers"] = {"type": "array", "description": "One entry per offered answer, in their order.",
                            "items": {"type": "object", "properties": item, "required": list(item)}}
    if form:
        props["form"] = {"type": "integer", "description": "The number of the offered answer that fits the form "
                                                           "the user wants; 0 when none does."}
    props["reason"] = {"type": "string", "description": "One sentence on the decision."}
    return {"type": "function", "function": {"name": "assign", "description": "Record the decision.",
                                             "parameters": {"type": "object", "properties": props,
                                                            "required": list(props)}}}


VALUE_SYSTEM = """A user asked a data assistant a question that contains a vague measure: a word such as
"large", "high" or "deep", which draws a line without saying where. The assistant now asks
the user where that line is. The answer stands in the query of what the user means; you
read it off there.

Below are the readings of the question that differ only in where this line is drawn, each
with its description and the query that computes it. The first reading is what the user
means.

- `number`: the figure in the first reading's query that draws the line, the one the other
  readings replace by another figure. The tool lists the figures to choose from; "none"
  is listed instead when the line is not a figure.
- `comparison`: how the first reading's query compares with the line.
- `unit`: the unit of that figure as the data hold it, written as short as units are
  written (MW, EUR, kg, m², ft, %). The unit only: nothing about what is measured, counted
  or compared. Leave it empty when the figure has no unit.
- `group`: only when `number` is "none": what the first reading compares with, in at most
  eight words.

Call the tool `state` exactly once."""

COMPARISONS = ("more than", "at least", "less than", "at most")
UNIT_MAX_CHARS = 30  # of the unit: "kg CO2 eq per kg", not a description of what is measured
GROUP_MAX_CHARS = 60  # of what a line that is no figure compares with


def state_tool(figures: list[str]) -> dict[str, Any]:
    """``figures``: the figures of the intent's query the line can be (``axis_user.line_figures``); when
    there is none, the line is no figure and ``number`` can only be "none"."""
    props = {
        "number": {"type": "string", "enum": figures or ["none"],
                   "description": "The figure of the first reading's query that draws the line."},
        "comparison": {"type": "string", "enum": list(COMPARISONS),
                       "description": "How the first reading's query compares with the line."},
        "unit": {"type": "string", "description": "The unit of the figure, as short as units are written; empty "
                                                  "when it has none."},
        "group": {"type": "string", "description": 'Only when number is "none": what the first reading compares '
                                                   "with, in at most eight words; else empty."},
        "reason": {"type": "string", "description": "One sentence on where in the query the line stands."}}
    return {"type": "function", "function": {"name": "state", "description": "Record where the user draws the line.",
                                             "parameters": {"type": "object", "properties": props,
                                                            "required": list(props)}}}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-zà-ÿ]{4,}", text.lower()))


def value_prompt(cell: Cell, axis: str, agent_question: str) -> str:
    return "\n".join([f"Original question of the user: {cell.nl}", "", _alternatives_block(cell, axis), "",
                      f"The assistant now asks the user:\n{agent_question}"])


def _number(value: Any) -> int | None:
    """A whole number as a model writes it (3, "3", 3.0); None for anything else."""
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
        return int(number) if number == int(number) else None
    except (ValueError, OverflowError):
        return None


def assignment_problem(args: dict[str, Any], n_options: int, letters: dict[str, list[str]], form: bool) -> str | None:
    """What is wrong with an ``assign`` call (None when it is complete and within its closed values)."""
    if letters:
        entries = args.get("answers")
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            return "no list of answers"
        numbers = [_number(e.get("n")) for e in entries]
        if sorted(n for n in numbers if n is not None) != list(range(1, n_options + 1)) or None in numbers:
            return f"the answers are not numbered 1 to {n_options}, each once"
        for e in entries:
            for axis, allowed in letters.items():
                if e.get(axis) not in (*allowed, "none"):
                    return f"answer {e.get('n')} names no reading of {axis!r}"
    if form:
        choice = _number(args.get("form"))
        if choice is None or not 0 <= choice <= n_options:
            return f"form is not a number from 0 to {n_options}"
    return None


class LLMAxisClassifier:
    """Decides with a chat model; plugs into ``axis_user.classify``."""

    #: calls per decision: an incomplete tool call (a field missing) is asked again once
    ATTEMPTS = 2

    def __init__(self, model: str, llm: Any | None = None):
        from riddle_baseline.benchmark.llm import build_chat_model

        self.model = model
        self.llm = llm if llm is not None else build_chat_model(model, temperature=0.0)

    def _call(self, tool: dict[str, Any], messages: list[dict[str, str]], problem_of) -> dict[str, Any]:
        """The arguments of the one tool call, asked for again while ``problem_of(args)`` names a problem;
        raises when the model does not call the tool or the problem stays ``ATTEMPTS`` times in a row."""
        name = tool["function"]["name"]
        bound = self.llm.bind_tools([tool], tool_choice=name)
        again: list[dict[str, str]] = []  # what was wrong with the last call, said to the model with the repeat
        for attempt in range(1, self.ATTEMPTS + 1):
            response = reconnecting(lambda: bound.invoke([*messages, *again]), "simulated user")
            calls = getattr(response, "tool_calls", None) or []
            if not calls:
                problem = f"{self.model} made no tool call: {str(getattr(response, 'content', ''))[:200]}"
            else:
                args = calls[0].get("args")
                if isinstance(args, str):
                    args = json.loads(args)
                problem = problem_of(args)
                if problem is None:
                    return args
                again = [{"role": "user", "content": f"Your last call was not accepted: it {problem}. Call the "
                                                     f"tool `{name}` again, complete and within its values."}]
                problem = f"{self.model} {problem}: {args}"
            if attempt == self.ATTEMPTS:
                raise ValueError(problem)
        raise AssertionError("unreachable")

    def decide(self, cell: Cell, agent_question: str,
               dialogue: list[dict[str, str]] | None = None) -> tuple[list[str], bool, str, float]:
        """``(axes the question targets, whether it asks for the answer's form, reason, seconds)``; raises
        when the model does not call the tool or leaves a field undecided ``ATTEMPTS`` times in a row."""
        fields = (*cell.open, FORM_FIELD)

        def problem(args: dict[str, Any]) -> str | None:
            missing = [k for k in fields if not isinstance(args.get(k), bool)]
            return f"left {missing} undecided" if missing else None

        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": decision_prompt(cell, agent_question, dialogue)}]
        t0 = time.perf_counter()
        args = self._call(decide_tool(cell), messages, problem)
        return [a for a in cell.open if args[a]], bool(args[FORM_FIELD]), str(args.get("reason", "")), \
            time.perf_counter() - t0

    def map_options(self, cell: Cell, agent_question: str, options: list[str], axes: list[str], form: bool = False,
                    dialogue: list[dict[str, str]] | None = None
                    ) -> tuple[list[dict[str, str]], int | None, str, float]:
        """``(per offered answer: axis -> id of the alternative it stands for, index of the answer that
        describes the intended form or None, reason, seconds)``. ``axes`` are the open axes whose
        alternatives are to be offered; ``form`` asks for the form decision too. Raises when the model does
        not call the tool or leaves the closed values ``ATTEMPTS`` times in a row."""
        from riddle_baseline.benchmark.axis_user import alternative_keys

        keys = {a: alternative_keys(cell, a) for a in axes}
        letters = {a: list(k) for a, k in keys.items()}
        messages = [{"role": "system", "content": options_system(axes, form)},
                    {"role": "user", "content": options_prompt(cell, agent_question, options, axes, form, dialogue)}]
        t0 = time.perf_counter()
        args = self._call(assign_tool(cell, axes, form), messages,
                          lambda a: assignment_problem(a, len(options), letters, form))
        seconds = time.perf_counter() - t0
        mapping: list[dict[str, str]] = [{} for _ in options]
        for entry in args.get("answers") or []:
            mapping[_number(entry["n"]) - 1] = {a: keys[a][entry[a]].id for a in axes if entry[a] != "none"}
        choice = _number(args["form"]) if form else 0
        return mapping, (choice - 1 if choice else None), str(args.get("reason", "")), seconds

    def state_value(self, cell: Cell, axis: str, agent_question: str) -> tuple[str, str, float]:
        """``(where the user draws the line on a value axis, reason, seconds)``.

        The figure is taken from the intent's query as it is written there: the one in which the readings of
        this axis differ (``axis_user.line_figures``; the model chooses only when there are several). The
        model adds the comparison (one of ``COMPARISONS``) and the unit, and the sentence is put together
        from the three. The unit is the one text of the model that reaches the agent: it is short, and when
        it uses a word that tells the readings of another open axis apart (``axis_user.telling_words``) it is
        left out. Only a line that is no figure (``group``) is in the model's words; it may not use such a
        word either. Raises when the model leaves these bounds ``ATTEMPTS`` times in a row."""
        from riddle_baseline.benchmark.axis_user import line_figures, pretty_figure, telling_words

        figures = line_figures(cell, axis)
        barred = telling_words(cell, axis)

        def problem(args: dict[str, Any]) -> str | None:
            if str(args.get("number")) not in (figures or ["none"]):
                return "named a figure that is not among those to choose from"
            if args.get("comparison") not in COMPARISONS:
                return "named no comparison"
            if figures:
                unit = str(args.get("unit") or "")
                return "wrote more than a unit" if len(unit.strip()) > UNIT_MAX_CHARS or "\n" in unit else None
            group = str(args.get("group") or "").strip()
            if not group or len(group) > GROUP_MAX_CHARS or "\n" in group:
                return "did not say in a few words what the line compares with"
            return "named what another open choice of the question decides" if _words(group) & barred else None

        messages = [{"role": "system", "content": VALUE_SYSTEM},
                    {"role": "user", "content": value_prompt(cell, axis, agent_question)}]
        t0 = time.perf_counter()
        args = self._call(state_tool(figures), messages, problem)
        if figures:
            unit = str(args.get("unit") or "").strip()
            if _words(unit) & barred:  # it would give another open axis away: the figure stands without it
                unit, note = "", f" (unit {unit!r} left out: it names what another open choice decides)"
            else:
                note = ""
            value = f"{args['comparison']} {pretty_figure(str(args['number']))} {unit}".strip()
        else:
            value, note = f"{args['comparison']} {str(args['group']).strip().rstrip('.')}", ""
        return value[0].upper() + value[1:] + ".", str(args.get("reason", "")) + note, time.perf_counter() - t0
