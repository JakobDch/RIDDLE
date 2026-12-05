"""The simulated user for block cells: it picks among the answers the agent offers.

The agent asks a question and offers answers to pick from. The user knows what it
means, not the data: it cannot name the readings of its own question, it can only
recognise the one it means among those the agent puts on the table. Nothing is
written for it in advance; what it goes by is the block's ground truth (the
readings with their glosses and queries, what the intent returns). A decider (an
LLM, :mod:`riddle_baseline.benchmark.llm_axis`, or a client that answers closed choice
questions with a probability per option) makes two closed decisions about every question:

``targets``  which of the cell's open axes the question clearly targets (``frame``,
             ``data``, an aspect), and whether it asks for the answer's form (which
             values, how named, one value or a list);
``options``  for every offered answer and every open axis whose alternatives are to
             be offered, which alternative the answer stands for
             (:meth:`Cell.alternatives`: the intent and the readings that depart from
             it on this axis alone), or none; and, when the question asks for the
             answer's form, which offered answer describes what the intent returns.

The reply is then put together without a model (:func:`reply_to`):

- an offered answer is picked when it states the intended side of every axis it
  speaks about; it goes back verbatim, in the agent's own words (one answer per
  axis when the question bundles several);
- a *value axis* (``Axis.asks_value``: a vague measure, whose line is in the user's
  head and not in the data) is answered with the value itself, whether answers were
  offered or not. The value stands in the intent's query: it is the figure in which
  the readings of that axis differ (:func:`line_figures`), taken as it is written
  there. An LLM decider adds the two things the figure does not say, the comparison
  (one of four) and the unit (``state_value``); the sentence is put together from
  these. The unit is the one piece of text a model writes that reaches the agent: it
  is short, and it may not use a word that tells the readings of another open axis
  apart (:func:`telling_words`), else it is left out. A block may state the value in
  words instead (``frame.value``);
- a question about the answer's form gets the offered answer that describes the
  intended form, unless that answer states another than the intended side of an axis;
- when answers were offered on something that is open (an axis the question targets
  or the answers speak about, or the form) and none is picked, the reply is the
  fixed "none of these"; the user never says what it means instead;
- anything else (a question beside the point, an open question on an axis whose
  alternatives the agent would have to name) gets the fixed refusal.

Which axes a question *targets* is what the ambiguity score counts; which answer is
*picked* follows from what the offered answers stand for alone, so an answer that
states the intended reading is picked however the question was judged.

Apart from that unit, nothing the decider writes is used as text.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from riddle_baseline.benchmark.blocks import Cell, Reading
from riddle_baseline.config import get_settings
from riddle_baseline.users import Answer, with_options

logger = logging.getLogger(__name__)

AXIS_INSTRUCTIONS = (
    "The user asked the original question; the assistant now asks the user something back. "
    "Which open choice of the original question does the assistant's question clearly target? "
    "A question targets a choice when it points at that wording or that decision and leaves the "
    "decision to the user, whether or not it offers alternatives. A general request to clarify "
    "or rephrase, or a question about anything else, targets none."
)
FORM_INSTRUCTIONS = (
    "Does the assistant ask how the answer should look: which values it should show, how the things in "
    "it should be named (a name, a number, a code, an identifier), or whether a value should be given as "
    "one value or as a list?"
)


def option_instructions(option: str, trigger: str, gloss: str) -> str:
    return (f'The assistant offers the user this answer to pick from: "{option}". One open choice of the '
            f'original question is "{trigger}": {gloss} Which reading of that choice does a user settle on '
            "who picks this answer? Judge by what the answer means for this choice, not by its wording.")


def form_choice_instructions(form: str) -> str:
    return (f"The user wants the answer in this form: {form} Which of the answers the assistant offers "
            "describes this form (which values the answer shows, how the things in it are named, one value "
            "or a list)?")


NONE_OPTION = "None of the choices above, or the question is too vague to tell which."
NO_READING_OPTION = ("None of the readings above: the answer says nothing about this choice, is too vague to "
                     "settle it, combines several readings, or states something else.")
NO_FORM_OPTION = "None of them, or the answers are not about the form."
# A question counts for an axis only when it clearly targets it: the best option other than
# "none" needs at least this probability, else the decision is "none". The same holds for the
# reading an offered answer stands for.
MIN_AXIS_PROBABILITY = 0.5
BOTH_OPTION = "Both choices above."
DIALOGUE_TURNS = 4

# What the user says to a question beside the point, or to an open question on an axis whose alternatives the
# agent would have to name.
CANNOT_HELP_RESPONSE = "I'm afraid I can't help you with that."
# What the user says when answers were offered on something that is open and none of them is what it means.
# Fixed, and silent on what it does mean.
NONE_OF_THESE_RESPONSE = "None of these is what I mean."
# What the user says once the agent has asked as many questions as a run allows (``max_questions``).
QUESTION_LIMIT_RESPONSE = "I have no time for further questions. Please go on with what you have."

#: ``AxisDecision.reply``: an offered answer or a value was given | fixed "none of these" | fixed refusal |
#: the question came after the run's last allowed one
REPLIES = ("answer", "none_of_these", "refused", "limit")


@dataclass
class AxisDecision:
    """One decision of the simulated user, logged for the agreement check."""

    question: str
    options: list[str] = field(default_factory=list)  # the answers the agent offered
    axes: list[str] = field(default_factory=list)  # the open axes the question targets
    answer_form: bool = False  # the question asks for the answer's form
    axis_probabilities: dict[str, float] = field(default_factory=dict)
    form_probabilities: dict[str, float] = field(default_factory=dict)
    #: per offered answer, in the order of ``options``: axis -> id of the alternative it stands for
    option_readings: list[dict[str, str]] = field(default_factory=list)
    #: per axis the question targets or the offered answers speak about: the alternatives they cover
    offered: dict[str, list[str]] = field(default_factory=dict)
    #: the offered answers the user picked (numbers, from 1)
    chosen: list[int] = field(default_factory=list)
    #: the offered answer that describes the intended form (number, from 1), when the user picked it
    form_choice: int | None = None
    #: the axes this reply settles: a picked answer states their intended side, or the user stated the value
    settled: list[str] = field(default_factory=list)
    #: per value axis the question targets: the value the user stated
    values: dict[str, str] = field(default_factory=dict)
    #: ... and whether a number it names stands in the intent's query (``value_check``)
    value_checks: dict[str, str] = field(default_factory=dict)
    value_reason: str = ""  # an LLM decider's sentence on where in the query it read the value
    reply: str = "refused"  # one of REPLIES
    response_text: str = ""
    model: str = ""
    reason: str = ""  # an LLM decider's one-sentence reason for the targets (logged, never shown to the agent)
    option_reason: str = ""  # ... and for the readings of the offered answers
    seconds: float = 0.0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "axis_selector", **asdict(self)}


def axis_options(cell: Cell) -> dict[str, str]:
    """The options of the ``axis`` question: the cell's open axes, ``both`` when two are open, ``none``."""
    opts = {a.name: f'"{a.trigger}": {a.gloss}' for a in cell.open_axes}
    if len(opts) == 2:
        opts["both"] = BOTH_OPTION
    opts["none"] = NONE_OPTION
    return opts


def axis_yes_no_instructions(axis_name: str, cell: Cell) -> str:
    a = cell.axes[axis_name]
    return (f'{AXIS_INSTRUCTIONS} Does it clearly target this choice: "{a.trigger}": {a.gloss}')


def decision_state(cell: Cell, agent_question: str, dialogue: list[dict[str, str]] | None = None) -> str:
    history = ""
    if dialogue:
        turns = "\n".join(f"{d['role']}: {d['content']}" for d in dialogue[-DIALOGUE_TURNS:])
        history = f"Conversation so far:\n{turns}\n\n"
    return f"Original question: {cell.nl}\n\n{history}The assistant asks the user:\n{agent_question}"


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?")


def _numbers(text: str) -> set[float]:
    out = set()
    for match in _NUMBER.findall(text):
        with contextlib.suppress(ValueError):  # a run of digits and commas that is no number
            out.add(float(match.replace(",", "")))
    return out


def value_check(cell: Cell, value: str) -> str:
    """Whether a stated value can be found in the intent's query: ``in_query`` when a number it names is a
    literal of the query, ``not_in_query`` when it names numbers and none of them is (a converted unit, or a
    wrong value: look at it), ``no_number`` when it names none (a group that is compared with, a number in
    words)."""
    named = _numbers(value)
    if not named:
        return "no_number"
    return "in_query" if named & _numbers(cell.intent.sparql) else "not_in_query"


_TYPED_NUMBER = re.compile(r'"([+-]?\d[\d.]*(?:[eE][+-]?\d+)?)"\^\^(?:xsd:|<http://www\.w3\.org/2001/XMLSchema#)'
                           r"(?:decimal|integer|int|long|double|float)")
_QUOTED = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
_IRI = re.compile(r"<[^<>\s]*>")
_COMMENT = re.compile(r"#.*$", re.MULTILINE)
_NAME = re.compile(r"[?$]\w+|[A-Za-z_][\w.-]*:[\w.%-]*")  # variables and prefixed names
_FIGURE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?!\w)")


def query_figures(sparql: str) -> list[str]:
    """The numeric literals of a query as they are written, in their order, each once: bare numbers and
    typed numeric strings; not the digits in IRIs, names, variables, other strings or comments."""
    typed = _TYPED_NUMBER.findall(sparql)
    text = _QUOTED.sub(" ", sparql)
    for pattern in (_IRI, _COMMENT, _NAME):
        text = pattern.sub(" ", text)
    return list(dict.fromkeys([*typed, *_FIGURE.findall(text)]))


def line_figures(cell: Cell, axis: str) -> list[str]:
    """Where a value axis can draw its line: the figures of the intent's query that another alternative of
    the axis does not have. The readings of such an axis differ in that figure, so this is as a rule exactly
    one; none when the line is no figure (a group that is compared with)."""
    others = [{float(f) for f in query_figures(r.sparql)} for r in cell.alternatives(axis)[1:]]
    return [f for f in query_figures(cell.intent.sparql) if any(float(f) not in o for o in others)]


def pretty_figure(figure: str) -> str:
    """A figure of a query as a person writes it: whole numbers with thousands separators."""
    value = float(figure)
    return f"{int(value):,}" if value.is_integer() and abs(value) < 1e15 else figure


def telling_words(cell: Cell, axis: str) -> set[str]:
    """The words that tell the alternatives of the *other* open axes apart (in some of their glosses, not in
    all): a stated value that used one of them would give that axis away."""
    out: set[str] = set()
    for other in cell.option_axes:
        if other == axis:
            continue
        words = [set(re.findall(r"[a-zà-ÿ]{4,}", r.gloss.lower())) for r in cell.alternatives(other)]
        out |= set.union(*words) - set.intersection(*words)
    return out


def alternative_keys(cell: Cell, axis: str) -> dict[str, Reading]:
    """The alternatives of an axis under the letters a decider names them by (A, B, ...). The intent comes
    first because other glosses may refer to it ("same ...", "as intent ..."); nothing says it is the one meant."""
    return {chr(ord("A") + i): r for i, r in enumerate(cell.alternatives(axis))}


def _targets_closed(cell: Cell, asked: str, client: Any, dialogue: list[dict[str, str]] | None,
                    decision: AxisDecision) -> None:
    """Which open axes the question targets and whether it asks for the answer's form, by a client that answers
    closed choice questions (``client.ask(state, questions)`` -> probabilities per option)."""
    questions: dict[str, Any] = {}
    per_axis = len(cell.open) > 2  # a choice question cannot pick a subset of three: one yes/no each
    if per_axis:
        for a in cell.open:
            questions[f"axis:{a}"] = {"type": "choice", "instructions": axis_yes_no_instructions(a, cell),
                                      "criteria": {"yes": "Yes, it clearly targets this choice.", "no": "No."}}
    elif cell.open:
        questions["axis"] = {"type": "choice", "instructions": AXIS_INSTRUCTIONS, "criteria": axis_options(cell)}
    questions["form"] = {"type": "choice", "instructions": FORM_INSTRUCTIONS,
                         "criteria": {"yes": "Yes, it asks this.", "no": "No."}}
    answers, seconds, model = client.ask(decision_state(cell, asked, dialogue), questions)
    decision.seconds += seconds
    decision.model = model
    if "axis" in answers:
        probs = answers["axis"]
        decision.axis_probabilities = probs
        best = max(probs, key=probs.get)
        if best != "none" and probs[best] < MIN_AXIS_PROBABILITY:
            best = "none"
        decision.axes = list(cell.open) if best == "both" else ([] if best == "none" else [best])
    if per_axis:
        decision.axis_probabilities = {a: answers[f"axis:{a}"].get("yes", 0.0) for a in cell.open}
        decision.axes = [a for a, p in decision.axis_probabilities.items() if p >= MIN_AXIS_PROBABILITY]
    yes = answers["form"].get("yes", 0.0)
    decision.form_probabilities = {"form": yes}
    decision.answer_form = yes >= MIN_AXIS_PROBABILITY


def _options_closed(cell: Cell, agent_question: str, options: list[str], axes: list[str], form: bool, client: Any,
                    dialogue: list[dict[str, str]] | None,
                    decision: AxisDecision) -> tuple[list[dict[str, str]], int | None]:
    """Which alternative every offered answer stands for on every axis in ``axes``, and (``form``) which
    offered answer describes the intended form, by a closed-choice client: one choice question each. The client
    compares glosses; it does not read the queries."""
    questions: dict[str, Any] = {}
    letters = {a: alternative_keys(cell, a) for a in axes}
    for i, option in enumerate(options):
        for a in axes:
            axis = cell.axes[a]
            questions[f"o{i}:{a}"] = {
                "type": "choice", "instructions": option_instructions(option, axis.trigger, axis.gloss),
                "criteria": {**{k: r.gloss for k, r in letters[a].items()}, "none": NO_READING_OPTION}}
    form = form and bool(cell.intended_form)  # this model goes by the form in words; without them it cannot tell
    if form:
        questions["form_choice"] = {
            "type": "choice", "instructions": form_choice_instructions(cell.intended_form),
            "criteria": {**{f"o{i}": o for i, o in enumerate(options)}, "none": NO_FORM_OPTION}}
    answers, seconds, _ = client.ask(decision_state(cell, with_options(agent_question, options), dialogue), questions)
    decision.seconds += seconds

    def best(name: str) -> str:
        probs = answers[name]
        key = max(probs, key=probs.get)
        return key if key != "none" and probs[key] >= MIN_AXIS_PROBABILITY else "none"

    mapping = [{a: letters[a][k].id for a in axes if (k := best(f"o{i}:{a}")) != "none"} for i in range(len(options))]
    choice = best("form_choice") if form else "none"
    return mapping, (int(choice[1:]) if choice != "none" else None)


def reply_to(cell: Cell, decision: AxisDecision, mapping: list[dict[str, str]],
             form_choice: int | None) -> AxisDecision:
    """Puts the reply together from the two decisions: which offered answers the user picks, which values it
    states, or which fixed sentence it says. ``mapping`` holds, per offered answer, the alternative it stands
    for on each open axis it speaks about; ``form_choice`` the index of the answer that describes the intended
    form."""
    options = decision.options
    mapping = [{a: r for a, r in m.items() if r} for m in mapping] or [{} for _ in options]
    # the axes that are on the table: the question targets them, or an offered answer speaks about them
    on_table = [a for a in cell.option_axes if a in decision.axes or any(a in m for m in mapping)]
    values = [a for a in decision.axes if a in decision.values]  # the value axes whose value the user states
    decision.option_readings = mapping
    decision.offered = {a: [r.id for r in cell.alternatives(a) if any(m.get(a) == r.id for m in mapping)]
                        for a in on_table}

    def meant(i: int) -> bool:  # the answer speaks about an axis and states the intended side of all it speaks about
        return bool(mapping[i]) and all(r == cell.intent.id for r in mapping[i].values())

    chosen: list[int] = []
    covered: set[str] = set()
    for i in sorted(range(len(options)), key=lambda i: (-len(mapping[i]), i)):  # the answer that settles most first
        if meant(i) and not set(mapping[i]) <= covered:
            chosen.append(i)
            covered |= set(mapping[i])
    decision.settled = [a for a in cell.open if a in covered or a in values]

    # the answer that describes the intended form, unless it states another than the intended side of an axis
    if decision.answer_form and form_choice is not None and (not mapping[form_choice] or meant(form_choice)):
        decision.form_choice = form_choice + 1
        if form_choice not in chosen:
            chosen.append(form_choice)

    decision.chosen = sorted(i + 1 for i in chosen)
    parts = [options[i - 1] for i in decision.chosen] + [decision.values[a] for a in values]
    if parts:
        decision.reply, decision.response_text = "answer", "\n".join(parts)
    elif options and (on_table or decision.answer_form):
        decision.reply, decision.response_text = "none_of_these", NONE_OF_THESE_RESPONSE
    else:
        decision.reply, decision.response_text = "refused", CANNOT_HELP_RESPONSE
    return decision


def classify(cell: Cell, agent_question: str, client: Any, dialogue: list[dict[str, str]] | None = None,
             options: list[str] | None = None, values: dict[str, str] | None = None) -> AxisDecision:
    """Decide what the question targets and what the offered answers stand for, and put the reply together.

    ``options`` are the answers the agent offers. ``values`` holds the values the user has stated in this
    run, per value axis: one that is there is said again word for word, a new one is added. Blocking: one
    request for the targets, a second one for the offered answers when there is something to compare them
    with (an open axis whose alternatives are to be offered, or the form the question asks for), and one per
    value axis the question targets for the first time. Raises on a failed call.
    """
    options = [str(o).strip() for o in options or [] if str(o).strip()]
    decision = AxisDecision(question=agent_question, options=options, model=client.model)
    asked = with_options(agent_question, options)
    llm = hasattr(client, "decide")  # an LLM decider (riddle_baseline.benchmark.llm_axis)
    if llm:
        decision.axes, decision.answer_form, decision.reason, seconds = client.decide(cell, asked, dialogue)
        decision.seconds += seconds
        decision.axis_probabilities = {a: float(a in decision.axes) for a in cell.open}
        decision.form_probabilities = {"form": float(decision.answer_form)}
    else:
        _targets_closed(cell, asked, client, dialogue, decision)

    for a in decision.axes:  # where the user draws the line on a value axis the question targets
        if a not in cell.value_axes:
            continue
        value = (values or {}).get(a) or cell.axes[a].value
        if not value and hasattr(client, "state_value"):
            value, decision.value_reason, seconds = client.state_value(cell, a, agent_question)
            decision.seconds += seconds
        if value:
            decision.values[a] = value
            decision.value_checks[a] = value_check(cell, value)
            if values is not None:
                values[a] = value

    axes = list(cell.option_axes)
    mapping: list[dict[str, str]] = []
    form_choice = None
    if options and (axes or decision.answer_form):
        if llm:
            mapping, form_choice, decision.option_reason, seconds = client.map_options(
                cell, agent_question, options, axes, decision.answer_form, dialogue)
            decision.seconds += seconds
        else:
            mapping, form_choice = _options_closed(cell, agent_question, options, axes, decision.answer_form, client,
                                                   dialogue, decision)
    decision.seconds = round(decision.seconds, 3)
    return reply_to(cell, decision, mapping, form_choice)


def build_classifier(name: str | None = None) -> Any:
    """The simulated user's decider: an LLM of that name
    (:class:`riddle_baseline.benchmark.llm_axis.LLMAxisClassifier`). Default ``RIDDLE_SIMULATED_USER``."""
    name = name or get_settings().simulated_user
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    return LLMAxisClassifier(name)


DecisionCallback = Callable[[AxisDecision], Awaitable[None]]


class AxisUserProxy:
    """The simulated user of a block cell (a :class:`riddle_baseline.users.UserProxy`).

    A failed decision call is never silent: the agent gets the fixed refusal,
    and the record carries the error, which the score reports as an invalid run.

    ``shadows`` are further deciders that judge every question too, on the same
    dialogue, without answering; their decisions go into the record under
    ``shadow`` (for comparing deciders on identical questions).

    ``max_questions``: how many questions the user answers in one run; every further one gets the fixed
    ``QUESTION_LIMIT_RESPONSE`` and is not judged. ``None`` takes the configured limit
    (``RIDDLE_USER_QUESTION_LIMIT``), 0 means there is none.
    """

    name = "selector"

    def __init__(self, cell: Cell, client: Any | None = None, on_decision: DecisionCallback | None = None,
                 shadows: dict[str, Any] | None = None, max_questions: int | None = None):
        self.cell = cell
        self.client = client or build_classifier()
        unstated = [a for a in cell.value_axes if not cell.axes[a].value]
        if unstated and not hasattr(self.client, "state_value"):
            raise ValueError(f"{cell.id}: the value of {unstated} has to be read off the intent's query, which "
                             f"{self.client.model} cannot do; use an LLM decider, or state it in the block (frame.value)")
        self.on_decision = on_decision
        self.shadows = shadows or {}
        self.max_questions = get_settings().user_question_limit if max_questions is None else max_questions
        self.asked = 0
        self.dialogue: list[dict[str, str]] = []
        self.settled: list[str] = []  # the axes settled so far in this run
        #: the values stated so far, per decider (the answering one and each shadow) and value axis: a value is
        #: read off the query once in a run and said again word for word
        self._values: dict[int, dict[str, str]] = {}

    async def _decide(self, client: Any, question: str, options: list[str],
                      dialogue: list[dict[str, str]]) -> AxisDecision:
        values = self._values.setdefault(id(client), {})
        try:
            return await asyncio.to_thread(classify, self.cell, question, client, dialogue, options, values)
        except Exception as exc:  # noqa: BLE001 — recorded, reported by the score
            logger.exception("simulated user (%s) failed on %s", client.model, self.cell.id)
            return AxisDecision(question=question, options=options, model=client.model,
                                response_text=CANNOT_HELP_RESPONSE, error=f"{type(exc).__name__}: {exc}")

    async def ask(self, question: str, options: list[str] | None = None) -> Answer:
        options = list(options or [])
        self.asked += 1
        if self.max_questions and self.asked > self.max_questions:
            decisions = [AxisDecision(question=question, options=options, model=self.client.model, reply="limit",
                                      response_text=QUESTION_LIMIT_RESPONSE)]
        else:
            dialogue = list(self.dialogue)
            decisions = await asyncio.gather(
                self._decide(self.client, question, options, dialogue),
                *(self._decide(c, question, options, dialogue) for c in self.shadows.values()))
        decision = decisions[0]
        self.settled += [a for a in decision.settled if a not in self.settled]
        self.dialogue.extend([{"role": "assistant", "content": with_options(question, options)},
                              {"role": "user", "content": decision.response_text}])
        logger.info("simulated user[%s] %s -> axes=%s chosen=%s reply=%s", self.cell.id,
                    question[:70].replace("\n", " "), decision.axes, decision.chosen, decision.reply)
        record = decision.to_dict()
        if len(decisions) > 1:
            record["shadow"] = {name: d.to_dict() for name, d in zip(self.shadows, decisions[1:], strict=True)}
        if self.on_decision is not None:
            await self.on_decision(decision)
        return Answer(decision.response_text, record)
