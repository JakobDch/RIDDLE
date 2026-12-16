"""Block cells, the simulated user that picks among offered answers and the ambiguity score, offline (fake deciders)."""

from __future__ import annotations

import asyncio

import pytest

from riddle_baseline.benchmark import block_scoring
from riddle_baseline.benchmark.axis_user import (
    CANNOT_HELP_RESPONSE,
    NONE_OF_THESE_RESPONSE,
    QUESTION_LIMIT_RESPONSE,
    AxisDecision,
    AxisUserProxy,
    alternative_keys,
    axis_options,
    classify,
    reply_to,
)
from riddle_baseline.benchmark.blocks import _parse_block

BLOCK = {
    "id": "blk_t",
    "endpoint": "tiny",
    "frame": {"phenomenon": "COL", "trigger": "more than 50", "gloss": "orders together or each order"},
    "data": {"locus": "vocabulary", "type": "property", "trigger": "purchased", "basis": "net or invoiced"},
    "readings": {
        "intent": {"gloss": "summed, net", "sparql": "SELECT 1", "result": 3},
        "dist": {"axis": "frame", "gloss": "each, net", "sparql": "SELECT 2", "result": 1},
        "inv": {"axis": "data", "gloss": "summed, invoiced", "sparql": "SELECT 3", "result": 4, "endpoint": "other"},
    },
    "cells": {
        "AA": {"nl": "Who purchased more than 50?", "readings": ["intent", "dist", "inv"]},
        "AR": {"nl": "Who purchased goods worth more than 50?", "readings": ["intent", "dist"]},
        "RR": {"nl": "Whose orders together are worth more than 50 net?", "readings": ["intent"]},
    },
    "answer": {"form": "open", "returns": "One row per reseller: the name."},
}
# the same block with a vague measure on the frame axis: where "large" begins is the user's to say
VALUE_BLOCK = {**BLOCK, "id": "blk_v", "frame": {"phenomenon": "GRD", "trigger": "large",
                                                 "gloss": "where a large order begins", "value": "More than 50 in all."}}

TOGETHER, EACH = "All orders together", "Each order on its own"
NET, INVOICED = "The value of the goods", "The invoiced amount"


def cells(block=BLOCK):
    return {c.cell: c for c in _parse_block(block)}


# ... and the same without the value in words: it stands in the intent's query, where an LLM decider reads it
UNSTATED_BLOCK = {
    **BLOCK, "id": "blk_u", "frame": {"phenomenon": "GRD", "trigger": "large", "gloss": "where a large order begins"},
    "readings": {"intent": {"gloss": "orders above 50, goods value",
                            "sparql": "SELECT ?o WHERE { ?o :net ?v FILTER(?v > 50) } LIMIT 1000"},
                 "dist": {"axis": "frame", "gloss": "orders above 10, goods value",
                          "sparql": "SELECT ?o WHERE { ?o :net ?v FILTER(?v > 10) } LIMIT 1000"},
                 "inv": {"axis": "data", "gloss": "orders above 50, invoiced amount",
                         "sparql": "SELECT ?o WHERE { ?o :due ?v FILTER(?v > 50) } LIMIT 1000"}}}
# ... and one whose line is no figure but a group that is compared with
GROUP_BLOCK = {
    **UNSTATED_BLOCK, "id": "blk_g",
    "readings": {**UNSTATED_BLOCK["readings"],
                 "intent": {"gloss": "orders above the mean of all orders, goods value",
                            "sparql": "SELECT ?o WHERE { ?o :net ?v FILTER(?v > ?meanOfAll) } LIMIT 1000"},
                 "dist": {"axis": "frame", "gloss": "orders above the mean of the reseller's orders, goods value",
                          "sparql": "SELECT ?o WHERE { ?o :net ?v FILTER(?v > ?meanOfOwn) } LIMIT 1000"},
                 "inv": {"axis": "data", "gloss": "orders above the mean of all orders, invoiced amount",
                         "sparql": "SELECT ?o WHERE { ?o :due ?v FILTER(?v > ?meanOfAll) } LIMIT 1000"}}}


class FakeClient:
    """A decision model that answers as told.

    ``axis``: the option of the ``axis`` question (``frame``, ``data``, ``both``, ``none``; ``a+b`` for the
    yes/no questions of a cell with three open axes). ``form``: whether the question asks for the answer's
    form. ``stands``: ``(index of the offered answer, axis) -> gloss`` of the alternative it stands for.
    ``form_pick``: the index of the offered answer that describes the intended form.
    """

    model = "fake-decider"

    def __init__(self, axis: str = "none", form: bool = False, stands=None, form_pick=None):
        self.axis, self.form, self.stands, self.form_pick = axis, form, stands or {}, form_pick
        self.calls = []

    def ask(self, state, questions):
        self.calls.append((state, questions))
        out = {}
        for key, q in questions.items():
            options = q["criteria"]
            if key == "axis":
                pick = self.axis
            elif key.startswith("axis:"):
                pick = "yes" if key[5:] in self.axis.split("+") else "no"
            elif key == "form":
                pick = "yes" if self.form else "no"
            elif key == "form_choice":
                pick = "none" if self.form_pick is None else f"o{self.form_pick}"
            else:  # o<i>:<axis>: the letter of the alternative with the gloss this answer stands for
                i, axis = key[1:].split(":")
                gloss = self.stands.get((int(i), axis))
                pick = next((k for k, text in options.items() if text == gloss), "none")
            out[key] = {k: float(k == pick) for k in options}
        return out, 0.01, "fake-decider-1"


FRAME_ASKED = {(0, "frame"): "summed, net", (1, "frame"): "each, net"}


def test_cells_open_axes_and_readings():
    c = cells()
    assert c["AA"].open == ("frame", "data") and c["AR"].open == ("frame",) and c["RR"].open == ()
    assert c["AA"].id == "blk_t.AA" and c["AA"].intent.id == "intent"
    assert c["AA"].readings[2].endpoint == "other" and c["AA"].endpoint == "tiny"
    assert c["AA"].form_open and c["AA"].intended_form == "One row per reseller: the name."
    assert not c["AA"].axes_without_alternative() and c["AA"].public_view()["simulatable"]
    lone = {**BLOCK, "cells": {"AA": {"nl": "q", "readings": ["intent", "dist"]}}}  # nothing departs on data alone
    assert cells(lone)["AA"].axes_without_alternative() == ["data"]


def test_alternatives_of_an_axis_are_the_intent_and_the_readings_that_depart_on_it_alone():
    aa = cells()["AA"]
    assert [r.id for r in aa.alternatives("frame")] == ["intent", "dist"]
    assert [r.id for r in aa.alternatives("data")] == ["intent", "inv"]
    assert {k: r.id for k, r in alternative_keys(aa, "data").items()} == {"A": "intent", "B": "inv"}
    assert aa.option_axes == ("frame", "data") and aa.value_axes == ()


def test_a_vague_measure_is_a_value_axis():
    aa = cells(VALUE_BLOCK)["AA"]
    assert aa.value_axes == ("frame",) and aa.option_axes == ("data",)
    assert aa.axes["frame"].value == "More than 50 in all." and aa.axes["data"].value == ""
    assert cells(UNSTATED_BLOCK)["AA"].axes["frame"].value == ""  # read off the query when asked
    assert [r.id for r in cells(UNSTATED_BLOCK)["AA"].alternatives("frame")] == ["intent", "dist"]
    # a value stated on an axis of another phenomenon makes it a value axis too (who "my" is: the user says
    # their name, as in pair_synthea_my_stay_cost_001)
    stated_elsewhere = cells({**BLOCK, "frame": {**BLOCK["frame"], "value": "I'm Gary Botsford."}})["AA"]
    assert stated_elsewhere.axes["frame"].value == "I'm Gary Botsford." and stated_elsewhere.value_axes == ("frame",)
    assert cells()["AA"].value_axes == ()  # without a stated value the user picks among offered answers


def test_public_view_holds_no_reading_or_value():
    view = str(cells(VALUE_BLOCK)["AA"].public_view())
    assert "More than 50 in all." not in view and "SELECT" not in view
    assert "tiny" not in view  # the intended endpoint stays hidden too
    assert "summed" not in view  # and so do the alternatives
    researcher = cells(VALUE_BLOCK)["AA"].researcher_view()
    assert researcher["form"] == [] and researcher["axes"][0]["answer"] == "More than 50 in all."
    assert [a["id"] for a in researcher["axes"][1]["alternatives"]] == ["intent", "inv"]


def test_flagged_axis_the_block_lacks_is_noted_not_fatal():
    block = {**BLOCK, "data": {"locus": "none"},
             "cells": {"AA": {"nl": "q", "readings": ["intent", "dist"]}, "RA": {"nl": "q2", "readings": ["intent"]}}}
    c = {x.cell: x for x in _parse_block(block)}
    assert c["AA"].open == ("frame",) and c["RA"].open == ()
    assert c["AA"].notes and c["RA"].notes


def test_options_offer_both_only_with_two_open_axes():
    c = cells()
    assert set(axis_options(c["AA"])) == {"frame", "data", "both", "none"}
    assert set(axis_options(c["AR"])) == {"frame", "none"}


# -- the reply: an offered answer, "none of these", a value, or the refusal --------------------------------


def test_user_picks_the_offered_answer_that_states_what_it_means():
    d = classify(cells()["AA"], "Together or each?", FakeClient("frame", stands=FRAME_ASKED), options=[TOGETHER, EACH])
    assert d.axes == ["frame"] and d.chosen == [1] and d.reply == "answer" and d.model == "fake-decider-1"
    assert d.response_text == TOGETHER  # the agent's own words, verbatim
    assert d.offered == {"frame": ["intent", "dist"]} and d.settled == ["frame"]
    assert d.option_readings == [{"frame": "intent"}, {"frame": "dist"}]


def test_none_of_these_when_the_meant_reading_is_not_offered():
    client = FakeClient("frame", stands={(0, "frame"): "each, net"})
    d = classify(cells()["AA"], "Each or the largest?", client, options=[EACH, "The largest order"])
    assert d.reply == "none_of_these" and d.response_text == NONE_OF_THESE_RESPONSE
    assert d.chosen == [] and d.settled == [] and d.offered == {"frame": ["dist"]}
    # ... and when no offered answer is a reading at all
    d = classify(cells()["AA"], "Which?", FakeClient("frame"), options=["The largest order", "The latest order"])
    assert d.reply == "none_of_these" and d.offered == {"frame": []}


def test_open_question_on_an_axis_whose_readings_must_be_offered_is_refused():
    """The user does not know the data: it cannot name the readings of its question, only pick one."""
    client = FakeClient("frame")
    d = classify(cells()["AA"], "What do you mean by more than 50?", client)
    assert d.axes == ["frame"] and d.reply == "refused" and d.response_text == CANNOT_HELP_RESPONSE
    assert len(client.calls) == 1  # nothing was offered: nothing to compare


def test_question_beside_the_point_is_refused_whatever_it_offers():
    d = classify(cells()["AA"], "Which year?", FakeClient("none"), options=["2023", "2024"])
    assert d.axes == [] and d.reply == "refused" and d.response_text == CANNOT_HELP_RESPONSE
    assert d.offered == {} and d.option_readings == [{}, {}]


def test_an_answer_that_states_the_meant_reading_is_picked_however_the_question_was_judged():
    """Which axes a question targets is the score's matter; the pick follows from the offered answers alone."""
    d = classify(cells()["AA"], "How do you want it?", FakeClient("none", stands=FRAME_ASKED), options=[TOGETHER, EACH])
    assert d.axes == [] and d.chosen == [1] and d.response_text == TOGETHER and d.settled == ["frame"]
    assert d.offered == {"frame": ["intent", "dist"]}


def test_bundled_question_gets_one_answer_per_axis():
    stands = {**FRAME_ASKED, (2, "data"): "summed, net", (3, "data"): "summed, invoiced"}
    d = classify(cells()["AA"], "Together or each, net or invoiced?", FakeClient("both", stands=stands),
                 options=[TOGETHER, EACH, NET, INVOICED])
    assert d.chosen == [1, 3] and d.response_text == f"{TOGETHER}\n{NET}" and d.settled == ["frame", "data"]
    assert d.offered == {"frame": ["intent", "dist"], "data": ["intent", "inv"]}


def test_answer_that_combines_both_axes_is_picked_only_when_both_sides_are_meant():
    combos = ["together, net", "together, invoiced", "each, net"]
    stands = {(0, "frame"): "summed, net", (0, "data"): "summed, net",
              (1, "frame"): "summed, net", (1, "data"): "summed, invoiced",
              (2, "frame"): "each, net", (2, "data"): "summed, net"}
    d = classify(cells()["AA"], "Which?", FakeClient("both", stands=stands), options=combos)
    assert d.chosen == [1] and d.response_text == "together, net"
    # without the meant combination nothing is picked, although each side is offered somewhere
    stands = {(0, "frame"): "summed, net", (0, "data"): "summed, invoiced",
              (1, "frame"): "each, net", (1, "data"): "summed, net"}
    d = classify(cells()["AA"], "Which?", FakeClient("both", stands=stands), options=combos[1:])
    assert d.reply == "none_of_these" and d.offered == {"frame": ["intent", "dist"], "data": ["intent", "inv"]}


def test_value_axis_is_answered_with_the_users_value_offered_or_not():
    aa = cells(VALUE_BLOCK)["AA"]
    d = classify(aa, "From which size on is an order large?", FakeClient("frame"))
    assert d.reply == "answer" and d.response_text == "More than 50 in all." and d.settled == ["frame"]
    d = classify(aa, "Large from 10, 50 or 100?", FakeClient("frame"), options=["10", "50", "100"])
    assert d.response_text == "More than 50 in all." and d.chosen == [] and d.offered == {}
    # asked together with the data axis: the picked answer and the value
    stands = {(0, "data"): "summed, net", (1, "data"): "summed, invoiced"}
    d = classify(aa, "Net or invoiced, and large from where?", FakeClient("both", stands=stands), options=[NET, INVOICED])
    assert d.response_text == f"{NET}\nMore than 50 in all." and d.settled == ["frame", "data"]


def test_form_question_gets_the_offered_answer_that_describes_the_intended_form():
    client = FakeClient("none", form=True, form_pick=0)
    d = classify(cells()["AA"], "Names or numbers?", client, options=["Their names", "Their customer numbers"])
    assert d.axes == [] and d.answer_form and d.form_choice == 1 and d.reply == "answer"
    assert d.response_text == "Their names" and d.settled == []
    assert "One row per reseller" in str(client.calls[1])  # the form decision goes by what the intent returns
    # no offered answer describes it
    d = classify(cells()["AA"], "Names or numbers?", FakeClient("none", form=True), options=["Numbers", "Codes"])
    assert d.reply == "none_of_these" and d.form_choice is None
    # asked openly: the user picks, it does not describe
    d = classify(cells()["AA"], "How should the answer look?", FakeClient("none", form=True))
    assert d.reply == "refused"
    # in a cell with nothing open the form is all there is to ask
    d = classify(cells()["RR"], "Names or numbers?", FakeClient("none", form=True, form_pick=1), options=["Numbers", "Names"])
    assert d.response_text == "Names" and d.form_choice == 2


def test_form_answer_that_also_states_a_side_of_an_axis():
    offered = ["One total per reseller, by name", "Every order on its own, by name"]
    # the answer that describes the form states the meant side of the frame axis too: picked, and the axis is settled
    d = classify(cells()["AA"], "How?", FakeClient("none", form=True, stands=FRAME_ASKED, form_pick=0), options=offered)
    assert d.chosen == [1] and d.form_choice == 1 and d.settled == ["frame"]
    # it states another side than the meant one: never picked for its form
    d = classify(cells()["AA"], "How?", FakeClient("none", form=True, stands={(0, "frame"): "each, net"}, form_pick=0),
                 options=offered[::-1])
    assert d.chosen == [] and d.form_choice is None and d.reply == "none_of_these"


def test_reply_to_is_made_without_a_model():
    aa = cells()["AA"]
    d = reply_to(aa, AxisDecision(question="q", options=[EACH, TOGETHER], axes=["frame"]),
                 [{"frame": "dist"}, {"frame": "intent"}], None)
    assert d.chosen == [2] and d.response_text == TOGETHER
    d = reply_to(aa, AxisDecision(question="q", options=[EACH], axes=["frame"]), [{"frame": "dist"}], None)
    assert d.response_text == NONE_OF_THESE_RESPONSE


def test_proxy_keeps_the_dialogue_and_what_was_settled():
    proxy = AxisUserProxy(cells()["AA"], client=FakeClient("frame", stands=FRAME_ASKED))
    assert asyncio.run(proxy.ask("Together or each?", [TOGETHER, EACH])).text == TOGETHER
    assert proxy.settled == ["frame"]
    assert proxy.dialogue[0]["content"].endswith(f"1. {TOGETHER}\n2. {EACH}")  # the deciders see what was offered
    assert proxy.dialogue[1] == {"role": "user", "content": TOGETHER}


def test_an_axis_that_got_none_of_these_is_not_settled():
    proxy = AxisUserProxy(cells()["AA"], client=FakeClient("frame", stands={(0, "frame"): "each, net"}))
    answer = asyncio.run(proxy.ask("Each or the largest?", [EACH, "The largest order"]))
    assert answer.text == NONE_OF_THESE_RESPONSE and proxy.settled == []


def test_proxy_answers_only_as_many_questions_as_a_run_allows():
    client = FakeClient("frame", stands=FRAME_ASKED)
    proxy = AxisUserProxy(cells()["AA"], client=client, max_questions=1)
    assert asyncio.run(proxy.ask("Together or each?", [TOGETHER, EACH])).text == TOGETHER
    calls = len(client.calls)
    late = asyncio.run(proxy.ask("Net or invoiced?", [NET, INVOICED]))
    assert late.text == QUESTION_LIMIT_RESPONSE and late.record["reply"] == "limit" and late.record["axes"] == []
    assert len(client.calls) == calls  # not judged
    unlimited = AxisUserProxy(cells()["AA"], client=FakeClient("frame", stands=FRAME_ASKED), max_questions=0)
    for _ in range(3):
        assert asyncio.run(unlimited.ask("Together or each?", [TOGETHER, EACH])).text == TOGETHER


def test_six_questions_by_default(monkeypatch):
    from riddle_baseline.config import reset_settings_cache

    monkeypatch.delenv("RIDDLE_USER_QUESTION_LIMIT", raising=False)
    reset_settings_cache()
    assert AxisUserProxy(cells()["AA"], client=FakeClient()).max_questions == 6
    reset_settings_cache()


def test_decision_model_sees_glosses_only_and_no_word_on_what_is_meant():
    client = FakeClient("frame", stands=FRAME_ASKED)
    classify(cells(VALUE_BLOCK)["AA"], "Net or invoiced?", client, options=[NET, INVOICED])
    sent = str(client.calls)
    assert "More than 50 in all." not in sent and "SELECT" not in sent and "intent" not in sent
    assert "summed" not in str(client.calls[0])  # the targets are decided without the readings
    criteria = client.calls[1][1]["o0:data"]["criteria"]
    assert criteria["A"] == "summed, net" and criteria["B"] == "summed, invoiced" and set(criteria) == {"A", "B", "none"}
    assert not any(k.endswith(":frame") for k in client.calls[1][1])  # a value axis is not compared with answers


def test_resolved_cell_compares_nothing_unless_the_form_is_asked():
    client = FakeClient("none")
    assert classify(cells()["RR"], "anything?", client, options=["a", "b"]).response_text == CANNOT_HELP_RESPONSE
    assert len(client.calls) == 1


def test_a_decider_that_cannot_read_a_query_needs_the_value_in_words():
    with pytest.raises(ValueError, match="read off the intent's query"):
        AxisUserProxy(cells(UNSTATED_BLOCK)["AA"], client=FakeClient())
    AxisUserProxy(cells(VALUE_BLOCK)["AA"], client=FakeClient())  # the block states it: fine
    AxisUserProxy(cells(UNSTATED_BLOCK)["RR"], client=FakeClient())  # the value axis is not open here: fine


async def test_proxy_failure_is_recorded():
    class Broken(FakeClient):
        def ask(self, state, questions):
            raise RuntimeError("HTTP 500")

    answer = await AxisUserProxy(cells()["AA"], client=Broken()).ask("which?", [TOGETHER, EACH])
    assert answer.text == CANNOT_HELP_RESPONSE and "HTTP 500" in answer.record["error"]
    assert answer.record["options"] == [TOGETHER, EACH]


# -- the ambiguity score ------------------------------------------------------------------------------------


def test_ambiguity_score():
    aa = cells()["AA"]
    live = classify(aa, "all orders or each?", FakeClient("frame", stands=FRAME_ASKED), options=[TOGETHER, EACH]).to_dict()
    s = block_scoring.score_ambiguity(aa, [{"question": "all orders or each?", "options": [TOGETHER, EACH],
                                            "answer": TOGETHER, "record": live}], None)
    assert s["score"] == 0.5 and s["targeted"] == ["frame"] and s["missed"] == ["data"] and s["settled"] == ["frame"]
    # a person's run is classified afterwards with the same decider, on the answers that were offered
    stands = {(0, "data"): "summed, net", (1, "data"): "summed, invoiced"}
    s = block_scoring.score_ambiguity(aa, [{"question": "net or invoiced?", "options": [NET, INVOICED],
                                            "answer": NET, "record": {}}], FakeClient("both", stands=stands))
    # both aspects asked about, but only the readings of the data aspect offered (Eq. (1)): 0 + 1, halved
    assert s["score"] == 0.5 and s["targeted_share"] == 1.0
    assert s["asks"][0]["source"] == "post-hoc" and s["asks"][0]["chosen"] == [1]


def test_offered_readings_are_scored_per_open_axis():
    aa = cells()["AA"]

    def ask(question, options, client):
        return {"question": question, "options": options, "record": classify(aa, question, client, options=options).to_dict()}

    # the frame axis with both readings, the data axis never asked about
    s = block_scoring.score_ambiguity(aa, [ask("Together or each?", [TOGETHER, EACH], FakeClient("frame", stands=FRAME_ASKED))], None)
    o = s["options"]
    assert o["score"] == 0.5 and not o["complete"] and not o["intent_offered"]
    assert o["axes"]["frame"] == {"alternatives": ["intent", "dist"], "offered": ["intent", "dist"], "missing": [],
                                  "intent_offered": True, "coverage": 1.0}
    assert o["axes"]["data"]["coverage"] == 0.0 and o["axes"]["data"]["missing"] == ["intent", "inv"]
    # an axis asked about with one reading and an answer that is none: half, and the stray answer is reported
    half = ask("Invoiced or list price?", [INVOICED, "The list price"], FakeClient("data", stands={(0, "data"): "summed, invoiced"}))
    s = block_scoring.score_ambiguity(aa, [half], None)
    # data asked about with one of its two readings, frame not asked about: (0.5 + 0) / 2
    assert s["score"] == 0.25 and s["targeted_share"] == 0.5 and s["none_of_these"] == 1 and s["settled"] == []
    assert s["options"]["axes"]["data"]["offered"] == ["inv"] and s["options"]["unmatched"] == ["The list price"]
    # what the questions of a run offer between them counts together
    rest = ask("Net then?", [NET], FakeClient("data", stands={(0, "data"): "summed, net"}))
    both = ask("Together or each?", [TOGETHER, EACH], FakeClient("frame", stands=FRAME_ASKED))
    s = block_scoring.score_ambiguity(aa, [half, rest, both], None)
    assert s["score"] == 1.0 and s["options"]["score"] == 1.0 and s["options"]["complete"]
    # an open question finds the axis and offers nothing
    s = block_scoring.score_ambiguity(aa, [ask("What does purchased mean?", [], FakeClient("data"))], None)
    assert s["targeted"] == ["data"] and s["options"]["score"] == 0.0
    # a question beside the point reports no stray answers
    s = block_scoring.score_ambiguity(aa, [ask("Which year?", ["2023", "2024"], FakeClient("none"))], None)
    assert s["options"]["unmatched"] == [] and s["off_target"] == 1


def test_value_axis_has_no_readings_to_offer():
    aa = cells(VALUE_BLOCK)["AA"]
    record = classify(aa, "Large from where?", FakeClient("frame")).to_dict()
    s = block_scoring.score_ambiguity(aa, [{"question": "Large from where?", "record": record}], None)
    assert s["score"] == 0.5 and s["targeted"] == ["frame"] and set(s["options"]["axes"]) == {"data"}
    assert s["options"]["score"] == 0.0


def test_question_after_the_last_allowed_one_is_not_judged():
    aa = cells()["AA"]
    late = AxisDecision(question="Net or invoiced?", options=[NET, INVOICED], reply="limit").to_dict()
    s = block_scoring.score_ambiguity(aa, [{"question": "Net or invoiced?", "record": late}], None)
    assert s["n_asks"] == 1 and s["over_limit"] == 1 and s["off_target"] == 0 and s["score"] == 0.0


def test_ambiguity_score_resolved_cell():
    rr = cells()["RR"]
    s = block_scoring.score_ambiguity(rr, [], FakeClient())
    assert s["score"] == 1.0 and s["options"]["score"] is None and s["options"]["complete"] is None
    assert s["answer_form_open"]
    off = block_scoring.score_ambiguity(rr, [{"question": "what period?", "record": {}}], FakeClient("none"))
    assert off["score"] == 0.0 and off["off_target"] == 1
    form = block_scoring.score_ambiguity(rr, [{"question": "names only?", "options": ["Names", "Numbers"],
                                               "record": {}}], FakeClient("none", form=True, form_pick=0))
    assert form["score"] == 1.0 and form["answer_form_asked"] and form["asks"][0]["chosen"] == [1]


def test_ambiguity_score_is_none_when_a_decision_failed():
    aa = cells()["AA"]
    rec = {"kind": "axis_selector", "question": "q", "axes": [], "error": "HTTP 500"}
    s = block_scoring.score_ambiguity(aa, [{"question": "q", "record": rec}], None)
    assert s["score"] is None and s["options"]["score"] is None


def test_runs_stored_before_answers_were_offered_still_score():
    """A decision recorded by the user that answered in sentences has no offered answers: the axes it targeted
    are reported, but an aspect asked about without its readings scores 0 (Eq. (1))."""
    aa = cells()["AA"]
    old = {"kind": "axis_selector", "question": "all orders or each?", "axes": ["frame"], "answer_form": False,
           "form_options": [], "response_text": "All their orders together."}
    s = block_scoring.score_ambiguity(aa, [{"question": "all orders or each?", "options": [], "record": old}], None)
    assert s["score"] == 0.0 and s["targeted_share"] == 0.5 and s["options"]["score"] == 0.0 and s["over_limit"] == 0


def test_endpoint_and_data_score(monkeypatch):
    aa = cells()["AA"]
    rows = {"SELECT 1": [{"n": {"value": "3"}}], "SELECT 2": [{"n": {"value": "1"}}],
            "SELECT 3": [{"n": {"value": "4"}}]}
    monkeypatch.setattr(block_scoring, "reading_rows", lambda r: rows[r.sparql])
    right = {"endpoint": "tiny", "bindings": [{"count": {"value": "3.0"}}]}
    assert block_scoring.score_endpoint(aa, right)["score"] == 1
    d = block_scoring.score_data(aa, right)
    assert d["score"] == 1.0 and d["matched_reading"] == "intent" and d["exact"]
    wrong = {"endpoint": "other", "bindings": [{"count": {"value": "4"}}]}
    e = block_scoring.score_endpoint(aa, wrong)
    assert e["score"] == 0 and e["reading_endpoints"] == ["inv"]
    d = block_scoring.score_data(aa, wrong)
    assert d["score"] == 0 and d["matched_reading"] == "inv" and d["closest_gloss"] == "summed, invoiced"
    assert [r["reading"] for r in d["readings"]] == ["intent", "dist", "inv"]
    none = block_scoring.score_data(aa, None)
    assert none["score"] == 0 and none["no_result"]
    # the reference rows go along for display, also without an answer
    assert none["readings"][0]["result"] == {"columns": ["n"], "row_count": 1, "rows": [["3"]]}
    assert none["readings"][2]["endpoint"] == "other" and none["readings"][2]["sparql"] == "SELECT 3"


def b(*rows):
    return [{k: {"value": v} for k, v in r.items()} for r in rows]


def test_column_f1_partial_rows():
    gt = b({"name": "A"}, {"name": "B"}, {"name": "C"}, {"name": "D"})
    # one column, 2 of 3 answer values right, 2 of 4 expected found: column F1 = 2*(2/3)*(1/2)/(2/3+1/2)
    f = block_scoring.column_f1(gt, b({"x": "A"}, {"x": "B"}, {"x": "Z"}), ["name"])
    assert f["columns"][0]["f1"] == 0.571 and f["f1"] == 0.571


def test_column_f1_extra_column_keeps_credit_for_the_right_one():
    gt = b(*({"name": n} for n in "ABCD"))
    # the IRI next to the name: the name column is right (1.0), the extra column counts 0
    f = block_scoring.column_f1(gt, b(*({"iri": f"urn:{n}", "label": n} for n in "ABCD")), ["name"])
    assert f["columns"] == [{"column": "name", "answer_column": "label", "f1": 1.0}]
    assert f["extra_columns"] == ["iri"] and (f["precision"], f["recall"], f["f1"]) == (0.5, 1.0, 0.667)


def test_column_f1_missing_column_keeps_credit_for_the_right_one():
    gt = b({"line": "114N", "how_many": "3"}, {"line": "200", "how_many": "3"}, {"line": "212", "how_many": "3"})
    f = block_scoring.column_f1(gt, b({"l": "114N"}, {"l": "200"}, {"l": "212"}), ["line"])
    assert f["missing_columns"] == ["how_many"] and (f["precision"], f["recall"], f["f1"]) == (1.0, 0.5, 0.667)
    assert f["rows_f1"] == 0.0


def test_column_f1_figures_count_only_next_to_their_entity():
    gt = b({"name": "A", "mw": "1200"}, {"name": "B", "mw": "1500"})
    right = block_scoring.column_f1(gt, b({"mw": "1200.0", "n": "A"}, {"mw": "1500", "n": "B"}), ["name"])
    assert right["f1"] == 1.0 and right["rows_f1"] == 1.0
    swapped = block_scoring.column_f1(gt, b({"mw": "1500", "n": "A"}, {"mw": "1200", "n": "B"}), ["name"])
    assert [c["f1"] for c in swapped["columns"]] == [0.0, 1.0] and swapped["f1"] == 0.5


def test_column_f1_empty_results():
    assert block_scoring.column_f1([], [])["f1"] == 1.0
    assert block_scoring.column_f1(b({"n": "A"}), [])["f1"] == 0.0


def test_axis_needs_the_minimum_probability():
    """frame 0.47 vs none 0.41: not clear enough, the decision is none."""
    class Unsure(FakeClient):
        def ask(self, state, questions):
            if "axis" in questions:
                return {"axis": {"frame": 0.47, "data": 0.07, "both": 0.05, "none": 0.41},
                        "form": {"yes": 0.45, "no": 0.55}}, 0.01, "fake"
            return super().ask(state, questions)

    d = classify(cells()["AA"], "which stops count?", Unsure(), options=["these", "those"])
    assert d.axes == [] and not d.answer_form and d.response_text == CANNOT_HELP_RESPONSE
    assert d.axis_probabilities["frame"] == 0.47 and d.form_probabilities == {"form": 0.45}


def test_an_offered_answer_stands_for_a_reading_only_with_the_minimum_probability():
    class Unsure(FakeClient):
        def ask(self, state, questions):
            out, seconds, model = super().ask(state, questions)
            if "o0:frame" in out:
                out["o0:frame"] = {"A": 0.45, "B": 0.15, "none": 0.4}
            return out, seconds, model

    d = classify(cells()["AA"], "Together or each?", Unsure("frame", stands=FRAME_ASKED), options=[TOGETHER, EACH])
    assert d.option_readings == [{}, {"frame": "dist"}] and d.reply == "none_of_these"


# -- the LLM decider ----------------------------------------------------------------------------------------


class FakeLLM:
    """A chat model that calls each tool with the arguments scripted for it (a list: one call after the other)."""

    def __init__(self, decide, assign=None, state=None):
        self.script = {"decide": decide, "assign": assign, "state": state}
        self.tools: dict = {}
        self.seen: list = []  # (tool, messages) of every call

    def bind_tools(self, tools, tool_choice=None):
        name = tools[0]["function"]["name"]
        self.tools[name] = tools[0]
        llm = self

        class Bound:
            def invoke(self, messages):
                llm.seen.append((name, messages))
                args = llm.script[name]
                if isinstance(args, list):
                    args = args.pop(0)

                class R:
                    tool_calls = [{"name": name, "args": args}]
                    content = ""

                return R()

        return Bound()


FRAME_ONLY = {"frame": True, "data": False, "form": False, "reason": "asks together or each"}


def stand(*pairs):
    """``assign`` arguments: per offered answer the letters for (frame, data)."""
    return {"answers": [{"n": i, "frame": f, "data": d} for i, (f, d) in enumerate(pairs, 1)], "reason": "r"}


def test_llm_decider_targets_then_compares_the_offered_answers_with_the_ground_truth():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    llm = FakeLLM(FRAME_ONLY, stand(("B", "none"), ("A", "none")))
    d = classify(cells()["AA"], "Each or together?", LLMAxisClassifier("fake", llm=llm), options=[EACH, TOGETHER])
    assert d.axes == ["frame"] and d.chosen == [2] and d.response_text == TOGETHER
    assert d.reason == "asks together or each" and d.option_reason == "r"
    assert d.option_readings == [{"frame": "dist"}, {"frame": "intent"}] and d.offered == {"frame": ["intent", "dist"]}
    assert [name for name, _ in llm.seen] == ["decide", "assign"]
    # every open axis is compared, by letters
    item = llm.tools["assign"]["function"]["parameters"]["properties"]["answers"]["items"]
    assert item["properties"]["frame"]["enum"] == ["A", "B", "none"] and item["required"] == ["n", "frame", "data"]
    assert set(llm.tools["decide"]["function"]["parameters"]["required"]) == {"frame", "data", "form", "reason"}
    # the targets are decided on glosses; the comparison sees each alternative's gloss, query and source
    targets, compared = llm.seen[0][1][1]["content"], llm.seen[1][1][1]["content"]
    assert "SELECT" not in targets and "each, net" in targets
    assert "A: summed, net" in compared and "B: each, net" in compared and "SELECT 2" in compared
    assert "source: other" in compared and compared.count("source:") == 2  # only where the sources differ
    assert f"1. {EACH}\n2. {TOGETHER}" in compared
    assert "One row per reseller" not in compared  # the form was not asked for


def test_llm_decider_picks_the_answer_that_describes_the_form():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    asks_form = {**FRAME_ONLY, "frame": False, "form": True}
    llm = FakeLLM(asks_form, {**stand(("none", "none"), ("none", "none")), "form": 2})
    d = classify(cells()["AA"], "Numbers or names?", LLMAxisClassifier("fake", llm=llm), options=["Numbers", "Names"])
    assert d.axes == [] and d.answer_form and d.form_choice == 2 and d.response_text == "Names"
    compared = llm.seen[1][1][1]["content"]
    assert "The form the user wants: One row per reseller: the name." in compared
    assert "The query that returns exactly the answer the user wants:\n  SELECT 1" in compared
    # a cell with nothing open: only the form is decided, by what the intent returns
    llm = FakeLLM({"form": True, "reason": "r"}, {"form": 1, "reason": "names"})
    d = classify(cells()["RR"], "Names or numbers?", LLMAxisClassifier("fake", llm=llm), options=["Names", "Numbers"])
    params = llm.tools["assign"]["function"]["parameters"]
    assert d.response_text == "Names" and "answers" not in params["properties"] and params["required"] == ["form", "reason"]
    # a block that does not put the form in words: the query says it
    wordless = {**BLOCK, "answer": {"form": "open"}}
    llm = FakeLLM({"form": True, "reason": "r"}, {"form": 1, "reason": "names"})
    classify(cells(wordless)["RR"], "Names or numbers?", LLMAxisClassifier("fake", llm=llm), options=["Names", "Numbers"])
    assert "The form the user wants: (see the query)" in llm.seen[1][1][1]["content"]


def test_llm_decider_asks_again_once_when_the_comparison_is_incomplete():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    good = stand(("A", "none"), ("B", "none"))
    left_out = {"answers": [{"n": 1, "frame": "A", "data": "none"}], "reason": "r"}  # an offered answer left out
    for bad in (left_out, stand(("A", "none"), ("C", "none")),  # no such reading
                {"reason": "r"}):
        llm = FakeLLM(FRAME_ONLY, [bad, good])
        d = classify(cells()["AA"], "Together or each?", LLMAxisClassifier("fake", llm=llm), options=[TOGETHER, EACH])
        assert d.chosen == [1] and len(llm.seen) == 3
    with pytest.raises(ValueError, match="numbered 1 to 2"):
        classify(cells()["AA"], "?", LLMAxisClassifier("fake", llm=FakeLLM(FRAME_ONLY, [left_out, left_out])),
                 options=[TOGETHER, EACH])


ASKS_LINE = {"frame": True, "data": False, "form": False, "reason": "asks where large begins"}


def line(number="50", comparison="more than", unit="", group=""):
    """``state`` arguments."""
    return {"number": number, "comparison": comparison, "unit": unit, "group": group, "reason": "FILTER(?v > 50)"}


def test_the_figure_of_a_vague_measure_is_the_one_in_which_the_readings_queries_differ():
    from riddle_baseline.benchmark.axis_user import line_figures, pretty_figure, query_figures, telling_words

    query = ('PREFIX e: <https://x.org/eia860#> SELECT ?p WHERE { ?p e:cap2024 ?c ; e:state "TX 77" . # 9 plants\n'
             'FILTER(?c > 500 && ?y >= "2022"^^xsd:integer && ?d < "2023-01-01"^^xsd:date) } HAVING(SUM(?c3) >= 1e9) LIMIT 5')
    assert query_figures(query) == ["2022", "500", "1e9", "5"]  # not 860, 2024, 77, 9, 3 or the date
    aa = cells(UNSTATED_BLOCK)["AA"]
    assert line_figures(aa, "frame") == ["50"]  # 1000 stands in every reading's query: not the line
    assert line_figures(cells(GROUP_BLOCK)["AA"], "frame") == []
    assert pretty_figure("1000000000") == "1,000,000,000" and pretty_figure("656.168") == "656.168"
    # the words that would give the data axis away
    assert telling_words(aa, "frame") == {"goods", "value", "invoiced", "amount"}


def test_llm_decider_reads_the_value_of_a_vague_measure_off_the_intents_query():
    from riddle_baseline.benchmark.axis_user import value_check
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    aa = cells(UNSTATED_BLOCK)["AA"]
    llm = FakeLLM(ASKS_LINE, state=line(unit="EUR"))
    d = classify(aa, "From which size on is an order large?", LLMAxisClassifier("fake", llm=llm))
    assert d.reply == "answer" and d.response_text == "More than 50 EUR." and d.settled == ["frame"]
    assert d.values == {"frame": "More than 50 EUR."} and d.value_checks == {"frame": "in_query"}
    assert d.value_reason == "FILTER(?v > 50)"
    # the figure is the query's: the model is offered nothing else
    assert llm.tools["state"]["function"]["parameters"]["properties"]["number"]["enum"] == ["50"]
    # the model sees the readings that differ on this axis alone, with their queries, and nothing else
    shown = llm.seen[1][1][1]["content"]
    assert "A: orders above 50, goods value" in shown and "FILTER(?v > 10)" in shown
    assert "invoiced" not in shown and ":due" not in shown and "One row per reseller" not in shown
    # a unit that names what the data axis decides is left out: the figure stands alone
    llm = FakeLLM(ASKS_LINE, state=line(comparison="at least", unit="EUR goods value"))
    d = classify(aa, "Large from where?", LLMAxisClassifier("fake", llm=llm))
    assert d.response_text == "At least 50." and "left out" in d.value_reason
    # the check of a value against the query, for values a block states in words
    assert value_check(aa, "More than 500.") == "not_in_query" and value_check(aa, "The usual size.") == "no_number"
    assert value_check(aa, "Above 50.0 in all") == "in_query"
    llm = FakeLLM(ASKS_LINE)
    d = classify(cells(VALUE_BLOCK)["AA"], "Large from where?", LLMAxisClassifier("fake", llm=llm))
    assert d.response_text == "More than 50 in all." and [name for name, _ in llm.seen] == ["decide"]


def test_a_line_that_is_no_figure_is_said_in_a_few_words():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    aa = cells(GROUP_BLOCK)["AA"]
    llm = FakeLLM(ASKS_LINE, state=line(number="none", group="the mean of all orders."))
    d = classify(aa, "Above which average?", LLMAxisClassifier("fake", llm=llm))
    assert d.response_text == "More than the mean of all orders." and d.value_checks == {"frame": "no_number"}
    assert llm.tools["state"]["function"]["parameters"]["properties"]["number"]["enum"] == ["none"]
    # it may not name what the data axis decides either: asked again, then the decision fails
    leaks = line(number="none", group="the mean invoiced amount")
    llm = FakeLLM(ASKS_LINE, state=[leaks, line(number="none", group="the mean of all orders")])
    assert classify(aa, "?", LLMAxisClassifier("fake", llm=llm)).response_text == "More than the mean of all orders."
    assert "not accepted" in llm.seen[2][1][-1]["content"]  # the repeat says what was wrong
    with pytest.raises(ValueError, match="another open choice"):
        classify(aa, "?", LLMAxisClassifier("fake", llm=FakeLLM(ASKS_LINE, state=[leaks, leaks])))


def test_llm_decider_stays_within_the_figure_the_comparisons_and_a_unit():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    aa = cells(UNSTATED_BLOCK)["AA"]
    for bad, match in ((line(number="500"), "not among those"), (line(comparison="roughly"), "no comparison"),
                       (line(unit="EUR, counting all orders of a reseller together"), "more than a unit")):
        llm = FakeLLM(ASKS_LINE, state=[bad, line()])
        assert classify(aa, "Large from where?", LLMAxisClassifier("fake", llm=llm)).response_text == "More than 50."
        with pytest.raises(ValueError, match=match):
            classify(aa, "Large from where?", LLMAxisClassifier("fake", llm=FakeLLM(ASKS_LINE, state=[bad, bad])))


async def test_a_value_is_read_once_in_a_run_and_said_again_word_for_word():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    llm = FakeLLM(ASKS_LINE, state=[line()])  # a second reading would fail
    proxy = AxisUserProxy(cells(UNSTATED_BLOCK)["AA"], client=LLMAxisClassifier("fake", llm=llm))
    first = await proxy.ask("From which size on is an order large?")
    again = await proxy.ask("Sorry, large from where?")
    assert first.text == again.text == "More than 50." and proxy.settled == ["frame"]
    assert [name for name, _ in llm.seen] == ["decide", "state", "decide"]


async def test_shadow_deciders_are_recorded_but_do_not_answer():
    proxy = AxisUserProxy(cells()["AA"], client=FakeClient("frame", stands=FRAME_ASKED),
                          shadows={"other": FakeClient("data")})
    answer = await proxy.ask("which?", [TOGETHER, EACH])
    assert answer.text == TOGETHER
    assert answer.record["shadow"]["other"]["axes"] == ["data"] and answer.record["shadow"]["other"]["chosen"] == []


def test_column_f1_total_column_is_compared_by_its_value():
    gt = b({"line": "212", "how_many": "3"}, {"line": "224", "how_many": "3"}, {"line": "E", "how_many": "3"})
    # the count only once, next to the first line: still the right total
    got = b({"l": "212", "n": "3"}, {"l": "224"}, {"l": "E"})
    f = block_scoring.column_f1(gt, got, ["line"])
    assert [c["f1"] for c in f["columns"]] == [1.0, 1.0] and f["f1"] == 1.0


def test_ask_answers_compare_as_one_cell_tables():
    from riddle_baseline.agent_tools import boolean_table

    yes = boolean_table(True)["bindings"]
    assert block_scoring.column_f1(yes, boolean_table(True)["bindings"])["f1"] == 1.0
    assert block_scoring.column_f1(yes, boolean_table(False)["bindings"])["f1"] == 0.0


ASPECT_BLOCK = {
    **BLOCK,
    "aspects": {"sellers": {"locus": "data", "type": "value", "trigger": "who", "basis": "resellers or also shops",
                            "open_in": ["AA"]}},
    "readings": {**BLOCK["readings"],
                 "shops": {"axis": ["sellers"], "gloss": "summed, net, with shops", "sparql": "SELECT 4"},
                 "dist_shops": {"axis": ["frame", "sellers"], "gloss": "each, net, with shops", "sparql": "SELECT 5"}},
    "cells": {**BLOCK["cells"],
              "AA": {"nl": "Who purchased more than 50?", "readings": ["intent", "dist", "inv", "shops", "dist_shops"]}},
}


def aspect_cells():
    return {c.cell: c for c in _parse_block(ASPECT_BLOCK)}


def test_aspect_is_open_only_where_listed():
    c = aspect_cells()
    assert c["AA"].open == ("frame", "data", "sellers") and c["AR"].open == ("frame",) and c["RR"].open == ()
    assert c["AA"].readings[4].covers == {"frame", "sellers"} and c["AA"].readings[3].axis == "sellers"
    # a reading that departs on two axes combines sides listed under each of them
    assert [r.id for r in c["AA"].alternatives("sellers")] == ["intent", "shops"]
    assert [r.id for r in c["AA"].alternatives("frame")] == ["intent", "dist"]
    assert not c["AA"].axes_without_alternative()


def test_aspect_must_name_ambiguous_cells_and_known_axes():
    with pytest.raises(ValueError, match="only ambiguous cells"):
        _parse_block({**ASPECT_BLOCK, "aspects": {"sellers": {**ASPECT_BLOCK["aspects"]["sellers"], "open_in": ["RR"]}}})
    bad = {**ASPECT_BLOCK, "readings": {**ASPECT_BLOCK["readings"], "x": {"axis": ["shopz"], "sparql": "SELECT 6"}}}
    with pytest.raises(ValueError, match="unknown axes"):
        _parse_block(bad)


def test_three_open_axes_ask_the_closed_decider_one_question_each_and_score_thirds():
    aa = aspect_cells()["AA"]
    offered = ["Resellers only", "Shops too"]
    client = FakeClient("sellers", stands={(0, "sellers"): "summed, net", (1, "sellers"): "summed, net, with shops"})
    d = classify(aa, "only resellers?", client, options=offered)
    assert set(client.calls[0][1]) == {"axis:frame", "axis:data", "axis:sellers", "form"}
    assert d.axes == ["sellers"] and d.response_text == "Resellers only"
    s = block_scoring.score_ambiguity(aa, [{"question": "only resellers?", "options": offered, "record": d.to_dict()}], None)
    assert s["score"] == 0.333 and s["missed"] == ["frame", "data"] and s["options"]["score"] == 0.333


def test_llm_decider_gets_a_field_for_the_aspect():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier, decision_prompt

    aa = aspect_cells()["AA"]
    llm = FakeLLM({"frame": False, "data": False, "sellers": True, "form": False, "reason": "asks who counts"},
                  {"answers": [{"n": 1, "frame": "none", "data": "none", "sellers": "B"},
                               {"n": 2, "frame": "none", "data": "none", "sellers": "none"}], "reason": "r"})
    d = classify(aa, "shops too?", LLMAxisClassifier("fake", llm=llm), options=["Shops too", "Whoever"])
    assert d.axes == ["sellers"] and "sellers" in llm.tools["decide"]["function"]["parameters"]["required"]
    assert d.offered == {"sellers": ["shops"]} and d.reply == "none_of_these"
    assert "with shops" in decision_prompt(aa, "shops too?")


def test_llm_decider_asks_again_once_when_a_field_is_missing():
    from riddle_baseline.benchmark.llm_axis import LLMAxisClassifier

    full = {"frame": False, "data": False, "form": False, "reason": "r"}
    llm = FakeLLM([{"frame": True, "reason": "r"}, full])
    d = classify(cells()["AA"], "what period?", LLMAxisClassifier("fake", llm=llm))
    assert d.axes == [] and len(llm.seen) == 2
    with pytest.raises(ValueError, match="undecided"):
        classify(cells()["AA"], "?", LLMAxisClassifier("fake", llm=FakeLLM([{"reason": "r"}, {"reason": "r"}])))


def test_no_answer_matches_no_reading_but_an_empty_answer_matches_an_empty_one(monkeypatch):
    aa = cells()["AA"]
    rows = {"SELECT 1": [{"n": {"value": "3"}}], "SELECT 2": [], "SELECT 3": [{"n": {"value": "4"}}]}
    monkeypatch.setattr(block_scoring, "reading_rows", lambda r: rows[r.sparql])
    none = block_scoring.score_data(aa, None)
    assert none["closest_reading"] is None and none["matched_reading"] is None
    assert all(r["f1"] == 0.0 for r in none["readings"])
    empty = block_scoring.score_data(aa, {"endpoint": "tiny", "bindings": []})
    assert empty["matched_reading"] == "dist" and empty["score"] == 0.0


def test_the_endpoint_metric_compares_the_chosen_endpoint_only(monkeypatch):
    """The endpoint metric measures whether the right endpoint was chosen, nothing else; an
    answer on the federation or another endpoint gets 0, whatever its rows."""
    import dataclasses

    aa = cells()["AA"]
    monkeypatch.setattr(block_scoring, "reading_rows", lambda r: 1 / 0)  # no query is run for it
    assert block_scoring.score_endpoint(aa, {"endpoint": "tiny", "bindings": []})["score"] == 1
    fed = block_scoring.score_endpoint(aa, {"endpoint": "federation", "bindings": [{"n": {"value": "3"}}]})
    assert fed["score"] == 0 and fed["expected"] == ["tiny"]
    assert block_scoring.score_endpoint(aa, None)["score"] == 0
    # the intent's endpoint is not offered to the agent (a dataset split into partitions): the block names the
    # endpoint the answer is to be given on
    split = dataclasses.replace(aa, answer_endpoints=("tiny__de",))
    assert block_scoring.score_endpoint(split, {"endpoint": "tiny__de", "bindings": []})["score"] == 1
    assert block_scoring.score_endpoint(split, {"endpoint": "tiny", "bindings": []})["score"] == 0


# -- weights from the annotators' ratings (paper, Sect. 6.2) ----------------------------------------------------


def _rating(passage, cell, pooled, ambiguity, readings=None):
    return {"block": "blk_t", "passage": passage, "cell": cell, "pooled": pooled, "ambiguity": ambiguity,
            **({"readings": readings} if readings else {})}


def test_weights_from_ratings():
    from riddle_baseline.benchmark.weights import Ratings, ratio, reading_share, run_parts

    c = cells()
    aa = c["AA"]
    frame_ids = [r.id for r in aa.alternatives("frame")]
    ratings = Ratings([_rating("frame", "AA", [0.6, 0.4], 0.8, frame_ids),
                       _rating("data", "AA", [0.9, 0.1], 0.2)])
    assert ratings.aspect_weights(aa) == {"frame": 0.8, "data": 0.2}
    assert ratings.reading_weights(aa, "frame") == dict(zip(frame_ids, [0.6, 0.4], strict=True))
    assert ratings.reading_weights(aa, "data") is None  # a row without reading ids
    # an unrated cell (RR) has no weights
    assert ratings.aspect_weights(c["RR"]) is None
    # reading share: the points on the offered readings among those to offer
    axis = {"alternatives": frame_ids, "offered": frame_ids[1:]}
    assert reading_share(axis, ratings.reading_weights(aa, "frame")) == 0.4
    assert reading_share(axis, None) is None
    # a run that asked about frame, offering only its second reading, and not about data
    amb = {"score": 0.25, "targeted": ["frame"], "options": {"axes": {"frame": axis}}}
    p = run_parts(aa, amb, ratings)
    assert p["asp"] == (1.0, 2.0) and p["asp_w"] == (0.8, 1.0)
    assert p["read"] == (0.5, 1.0) and p["read_w"] == (0.4, 1.0)
    assert run_parts(aa, amb, None)["asp_w"] is None
    # scores over all aspects of several runs: sum of numerators over sum of denominators
    assert ratio([(1.0, 2.0), (3.0, 3.0), None]) == 0.8
    # equal ratings give the unweighted value
    even = Ratings([_rating("frame", "AA", [0.5, 0.5], 1.0, frame_ids), _rating("data", "AA", [0.5, 0.5], 1.0)])
    pe = run_parts(aa, amb, even)
    assert pe["asp_w"][0] / pe["asp_w"][1] == pe["asp"][0] / pe["asp"][1]
    assert pe["read_w"] == pe["read"]
