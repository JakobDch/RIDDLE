"""Scoring a run on a block cell: endpoint, ambiguities, data.

``endpoint``    1 when the submitted endpoint is the one the answer is to be given on
                (``Cell.expected_endpoints``), else 0 (S_ep of the paper).
``ambiguity``   two things about the agent's questions, both as judged by the simulated
                user's decider. ``targeted_share``: the share of the cell's open axes the
                questions targeted (S_asp of the paper). ``options``: whether the answers
                it offered put the readings on the table: per open axis, the share of its
                alternatives (``Cell.alternatives``) that the offered answers covered
                (:func:`score_options`; S_read of the paper is computed from it in
                :mod:`riddle_baseline.benchmark.paper_results`). ``score`` combines both
                (mean of s_a); a cell with nothing open scores 1 when the agent asked
                nothing beyond the answer form. Runs answered by a person or by nobody
                are classified afterwards with the same decider, so every run is judged
                the same way.
``data``        F1 of the submitted table against the intent's, column by column
                (:func:`column_f1`); the intent and every other reading of the cell
                run live on their endpoints and get an F1 each, so a wrong answer is
                named by the reading it comes closest to.
"""

from __future__ import annotations

import logging
import threading
import time
from itertools import permutations
from math import perm
from typing import Any

import httpx

from riddle_baseline.agent_tools import boolean_table
from riddle_baseline.benchmark.axis_user import AxisDecision, classify
from riddle_baseline.benchmark.blocks import Cell, Reading
from riddle_baseline.benchmark.evaluation import projected_match, row_set
from riddle_baseline.dataspace import endpoint_url
from riddle_baseline.query_slots import coordinated
from riddle_baseline.reconnect import reconnecting

logger = logging.getLogger(__name__)

READING_TIMEOUT = 180.0
MAX_PAIRINGS = 5040  # 7! column pairings; wider tables are paired greedily
RESULT_ROWS_SHOWN = 100  # rows of each reading carried in the score frame for display

# Readings are fixed queries over fixed data: cache their rows for the lifetime of the process.
_rows_cache: dict[tuple[str, str], list[dict]] = {}
_cache_lock = threading.Lock()


def reading_rows(reading: Reading, timeout: float = READING_TIMEOUT) -> list[dict]:
    key = (reading.endpoint, reading.sparql)
    with _cache_lock:
        if key in _rows_cache:
            return _rows_cache[key]
    last = None
    for attempt in range(3):
        r = coordinated(lambda: reconnecting(lambda: httpx.post(
            endpoint_url(reading.endpoint), data={"query": reading.sparql},
            headers={"Accept": "application/sparql-results+json"}, timeout=timeout), "reference query"),
            "reference query")
        last = r.status_code
        if r.status_code == 200:
            body = r.json()
            # an ASK reading is a yes/no answer, compared as a one-cell table like the agent's (boolean_table)
            rows = boolean_table(body["boolean"])["bindings"] if "boolean" in body else body["results"]["bindings"]
            with _cache_lock:
                _rows_cache[key] = rows
            return rows
        if attempt < 2:
            time.sleep(2)
    raise RuntimeError(f"reading {reading.id} failed on {reading.endpoint} (HTTP {last})")


def _columns(bindings: list[dict]) -> list[str]:
    return sorted({k for b in bindings for k in b if not k.startswith("_")})


#: two numbers are equal when they differ only by floating-point error
FLOAT_REL_TOL = 1e-9
#: largest product of unmatched reference and answer values that is still compared pairwise
MAX_PAIRWISE = 4_000_000


def _val(v: str) -> str:
    return v.strip()


def _number(v: Any) -> float | None:
    if not isinstance(v, str):
        return None
    try:
        x = float(v)
    except ValueError:
        return None
    return x if x == x and x not in (float("inf"), float("-inf")) else None


def _canon(v: Any) -> Any:
    """Key under which equal values meet without a pairwise comparison: a number by its float value."""
    if isinstance(v, tuple):
        return tuple(_canon(x) for x in v)
    x = _number(v)
    return repr(x) if x is not None else v


def _numbers_equal(ref: float, got: float, got_text: str) -> bool:
    """Equal up to floating-point error, or the answer is the reference rounded to the answer's own number
    of decimal places (at least one; an integer answer to a fractional reference does not count)."""
    if abs(ref - got) <= FLOAT_REL_TOL * max(abs(ref), abs(got)):
        return True
    text = got_text.strip().lower()
    if "e" in text or "." not in text:
        return False
    decimals = len(text.split(".", 1)[1].rstrip("0"))  # "42.918000" is given to three places
    return decimals >= 1 and abs(round(ref, decimals) - got) <= FLOAT_REL_TOL * max(abs(ref), abs(got), 1.0)


def _equal(ref: Any, got: Any) -> bool:
    if isinstance(ref, tuple) and isinstance(got, tuple):
        return len(ref) == len(got) and all(_equal(r, g) for r, g in zip(ref, got, strict=True))
    if ref == got:
        return True
    r, g = _number(ref), _number(got)
    return r is not None and g is not None and _numbers_equal(r, g, got)


def _matches(ref: set, got: set) -> int:
    """How many reference values the answer matches one to one: equal keys first, then the rest pairwise."""
    by_key: dict[Any, list] = {}
    for g in got:
        by_key.setdefault(_canon(g), []).append(g)
    tp, rest_ref = 0, []
    for r in ref:
        bucket = by_key.get(_canon(r))
        if bucket:
            bucket.pop()
            tp += 1
        else:
            rest_ref.append(r)
    rest_got = [g for bucket in by_key.values() for g in bucket]
    if rest_ref and rest_got and len(rest_ref) * len(rest_got) <= MAX_PAIRWISE:
        free = list(rest_got)
        for r in rest_ref:
            for i, g in enumerate(free):
                if _equal(r, g):
                    del free[i]
                    tp += 1
                    break
    return tp


def _rows(bindings: list[dict], cols: tuple[str, ...]) -> set[tuple]:
    return {tuple(_val(b[c]["value"]) if c in b else None for c in cols) for b in bindings}


def _values(bindings: list[dict], col: str) -> set:
    return {_val(b[col]["value"]) for b in bindings if col in b}


def _keyed(bindings: list[dict], key: str, col: str) -> set:
    return {(_val(b[key]["value"]), _val(b[col]["value"])) for b in bindings if key in b and col in b}


def _set_f1(ref: set, got: set) -> float:
    if not ref and not got:
        return 1.0
    tp = _matches(ref, got)
    p, r = (tp / len(got) if got else 0.0), (tp / len(ref) if ref else 0.0)
    return 2 * p * r / (p + r) if p + r else 0.0


def _assign(scores: dict[tuple[str, str], float], gcols: list[str], acols: list[str]) -> dict[str, str]:
    """Reference column -> answer column, maximising the summed column F1 (each column used once)."""
    if not gcols or not acols:
        return {}
    k = min(len(gcols), len(acols))
    if perm(max(len(gcols), len(acols)), k) <= MAX_PAIRINGS:
        best: dict[str, str] = {}
        best_sum = -1.0
        if len(acols) >= len(gcols):
            for chosen in permutations(acols, k):
                total = sum(scores[(g, a)] for g, a in zip(gcols, chosen, strict=True))
                if total > best_sum:
                    best, best_sum = dict(zip(gcols, chosen, strict=True)), total
        else:
            for chosen in permutations(gcols, k):
                total = sum(scores[(g, a)] for g, a in zip(chosen, acols, strict=True))
                if total > best_sum:
                    best, best_sum = dict(zip(chosen, acols, strict=True)), total
        return best
    out: dict[str, str] = {}
    for (g, a), _ in sorted(scores.items(), key=lambda kv: -kv[1]):
        if g not in out and a not in out.values():
            out[g] = a
    return out


def column_f1(gt: list[dict], got: list[dict], key: list[str] | None = None) -> dict[str, Any]:
    """F1 of the answer against a reference, column by column.

    The reference columns are paired one to one with answer columns so that the summed column F1
    is maximal (tables wider than seven columns are paired greedily; column names are ignored;
    numbers are equal up to floating-point error or when the answer rounds the reference,
    :func:`_numbers_equal`), and every reference column gets an F1 of its own:
    the entity column (the block's answer ``key``) over its values, every other column over
    the pairs (entity, value), so a figure counts only next to the right entity; a column with
    the same value in every row (a total next to a list) is compared by that value. Precision is
    the summed column F1 over the answer's columns (an extra column counts 0), recall the sum
    over the reference's columns (a missing column counts 0); ``f1`` combines them. A correct
    column therefore keeps its credit when another column is wrong, missing or superfluous.
    ``rows_f1`` is the stricter F1 over whole rows (0 unless every reference column is paired).
    """
    gcols, acols = _columns(gt), _columns(got)
    base: dict[str, Any] = {"ref_rows": len(row_set(gt)), "got_rows": len(row_set(got)), "ref_columns": len(gcols),
                            "answer_columns": len(acols)}
    if not gt and not got:
        return {**base, "f1": 1.0, "precision": 1.0, "recall": 1.0, "rows_f1": 1.0, "columns": [], "key": None,
                "extra_columns": [], "missing_columns": []}
    gkey = next((k for k in (key or []) if k in gcols), None)
    akey = None
    if gkey and acols:
        akey = max(acols, key=lambda a: _set_f1(_values(gt, gkey), _values(got, a)))
        if _set_f1(_values(gt, gkey), _values(got, akey)) == 0:
            akey = None

    # a column with one value in every row is a single total (e.g. a count next to a list):
    # it is compared by its value, wherever and however often the answer repeats it
    totals = {g for g in gcols if len(gt) > 1 and len(_values(gt, g)) == 1}

    def score(g: str, a: str) -> float:
        if gkey and akey and g != gkey and a != akey and g not in totals:
            return _set_f1(_keyed(gt, gkey, g), _keyed(got, akey, a))
        return _set_f1(_values(gt, g), _values(got, a))

    if gkey and akey:
        rest_g, rest_a = [g for g in gcols if g != gkey], [a for a in acols if a != akey]
        pairing = {gkey: akey, **_assign({(g, a): score(g, a) for g in rest_g for a in rest_a}, rest_g, rest_a)}
    else:
        pairing = _assign({(g, a): score(g, a) for g in gcols for a in acols}, gcols, acols)
    columns = []
    for g in gcols:
        a = pairing.get(g)
        f = round(score(g, a), 3) if a else 0.0
        columns.append({"column": g, "answer_column": a if f > 0 else None, "f1": f})
    used = {c["answer_column"] for c in columns if c["answer_column"]}
    total = sum(c["f1"] for c in columns)
    p = total / len(acols) if acols else 0.0
    r = total / len(gcols) if gcols else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    matched = [(c["column"], c["answer_column"]) for c in columns if c["answer_column"]]
    rows_f1 = 0.0
    if matched and len(matched) == len(gcols):
        rows_f1 = _set_f1(_rows(gt, tuple(g for g, _ in matched)), _rows(got, tuple(a for _, a in matched)))
    return {**base, "f1": round(f1, 3), "precision": round(p, 3), "recall": round(r, 3), "rows_f1": round(rows_f1, 3),
            "columns": columns, "key": gkey, "extra_columns": [a for a in acols if a not in used],
            "missing_columns": [c["column"] for c in columns if not c["answer_column"]]}


def score_endpoint(cell: Cell, final: dict | None) -> dict[str, Any]:
    """1 when the answer was given on the endpoint it is to be given on (``Cell.expected_endpoints``: the
    intent's endpoint, or for an intent on an endpoint the agent is not offered the one fixed in the block), else
    0. The endpoint metric measures only whether the right endpoint was chosen; whether the answer's rows are
    right is the data metric's matter. ``reading_endpoints`` names the readings whose
    endpoint the answer was given on."""
    expected = list(cell.expected_endpoints)
    if not final:
        return {"score": 0, "expected": expected, "got": None}
    got = final["endpoint"]
    out: dict[str, Any] = {"score": int(got in expected), "expected": expected, "got": got}
    if got not in expected:
        out["reading_endpoints"] = sorted({r.id for r in cell.readings[1:] if r.endpoint == got})
    return out


def score_data(cell: Cell, final: dict | None) -> dict[str, Any]:
    """F1 against the intent; every reading's rows go along for display (also without an answer, when no
    reading counts as matched: an empty reading is met only by an answer that was submitted empty)."""
    got = final["bindings"] if final else []
    rows: dict[str, list[dict]] = {}
    errors: dict[str, str] = {}
    # one reading after the other: the endpoints share a small connection pool (Ontop: 3)
    for r in cell.readings:
        try:
            rows[r.id] = reading_rows(r)
        except Exception as exc:  # noqa: BLE001 — reported in the score, never as a wrong answer
            errors[r.id] = f"{type(exc).__name__}: {exc}"
    if "intent" not in rows:
        return {"score": None, "error": f"intent query failed: {errors.get('intent')}", "reading_errors": errors}
    gt = rows["intent"]
    by_id = {r.id: r for r in cell.readings}
    key = list(cell.answer_form.get("key") or [])
    readings = [{"reading": rid, "gloss": by_id[rid].gloss, "endpoint": by_id[rid].endpoint,
                 "sparql": by_id[rid].sparql, "result": result_table(rs), **column_f1(rs, got, key)}
                for rid, rs in rows.items()]
    if not final:  # no answer: shown for reference, but it matches no reading (not even an empty one)
        for x in readings:
            x.update(f1=0.0, precision=0.0, recall=0.0, rows_f1=0.0)
    intent = readings[0]
    closest = max(readings, key=lambda x: (x["f1"], x["reading"] == "intent"))
    exact = row_set(gt) == row_set(got)
    out: dict[str, Any] = {
        "score": intent["f1"], "precision": intent["precision"], "recall": intent["recall"],
        "rows_f1": intent["rows_f1"], "columns": intent["columns"], "key": intent["key"],
        "gt_rows": intent["ref_rows"], "got_rows": intent["got_rows"], "gt_columns": intent["ref_columns"],
        "answer_columns": intent["answer_columns"], "missing_columns": intent["missing_columns"],
        "extra_columns": intent["extra_columns"],
        "exact": exact, "projected": projected_match(gt, got),
        "closest_reading": closest["reading"] if closest["f1"] > 0 else None,
        "matched_reading": closest["reading"] if closest["f1"] == 1.0 else None,
        "readings": readings,
    }
    if out["closest_reading"] and out["closest_reading"] != "intent":
        out["closest_gloss"] = closest["gloss"]
    if errors:
        out["reading_errors"] = errors
    if not final:
        out.update(score=0.0, no_result=True)
    return out


def result_table(bindings: list[dict], limit: int = RESULT_ROWS_SHOWN) -> dict[str, Any]:
    """A reading's rows for display: columns, the first ``limit`` rows as value lists, the full count."""
    cols = _columns(bindings)
    return {"columns": cols, "row_count": len(bindings),
            "rows": [[b[c]["value"] if c in b else None for c in cols] for b in bindings[:limit]]}


def _decision_of(cell: Cell, clar: dict, client: Any | None) -> tuple[dict, str]:
    """The decision behind one of the agent's questions: the live one, or a post-hoc classification."""
    record = clar.get("record") or {}
    if record.get("kind") == "axis_selector":
        return record, "live"
    if client is None:
        return AxisDecision(question=clar["question"], error="no decision model for post-hoc classification").to_dict(), \
            "unclassified"
    question, options = clar["question"], list(clar.get("options") or [])
    try:
        return classify(cell, question, client, options=options).to_dict(), "post-hoc"
    except Exception as exc:  # noqa: BLE001
        return AxisDecision(question=question, options=options, error=f"{type(exc).__name__}: {exc}").to_dict(), \
            "unclassified"


def score_options(cell: Cell, asks: list[dict]) -> dict[str, Any]:
    """Whether the agent put the readings on the table for the user to pick from.

    Per open axis whose alternatives are to be offered (``Cell.option_axes``; a value axis is not among them):
    the share of its alternatives that the answers offered over all questions of the run stand for
    (``coverage``), which ones were left out (``missing``) and whether the intended one was on
    (``intent_offered``). ``score`` is the mean coverage over those axes; an axis the agent never asked about
    counts 0. ``complete`` says whether every alternative of every such axis was offered. ``unmatched`` lists
    the answers offered in a question about such an axis that stand for none of the alternatives: a reading
    the catalogue does not have, or no reading at all; they are reported, never counted against the agent. A
    cell without such an axis has no score here (``None``).
    """
    axes: dict[str, Any] = {}
    for a in cell.option_axes:
        alternatives = [r.id for r in cell.alternatives(a)]
        offered = {r for ask in asks for r in (ask["offered"].get(a) or [])} & set(alternatives)
        axes[a] = {"alternatives": alternatives, "offered": [r for r in alternatives if r in offered],
                   "missing": [r for r in alternatives if r not in offered],
                   "intent_offered": cell.intent.id in offered,
                   "coverage": round(len(offered) / len(alternatives), 3)}
    unmatched = []
    for ask in asks:
        if not ask["offered"]:  # the question put no such axis on the table
            continue
        for i, option in enumerate(ask["options"]):
            stands_for = ask["option_readings"][i] if i < len(ask["option_readings"]) else {}
            if not stands_for and ask["form_choice"] != i + 1:
                unmatched.append(option)
    if not axes:
        return {"score": None, "complete": None, "intent_offered": None, "axes": {}, "unmatched": unmatched}
    return {"score": round(sum(x["coverage"] for x in axes.values()) / len(axes), 3),
            "complete": all(not x["missing"] for x in axes.values()),
            "intent_offered": all(x["intent_offered"] for x in axes.values()),
            "axes": axes, "unmatched": unmatched}


def score_ambiguity(cell: Cell, clarifications: list[dict], client: Any | None) -> dict[str, Any]:
    asks = []
    for clar in clarifications:
        d, source = _decision_of(cell, clar, client)
        asks.append({"question": clar["question"], "options": clar.get("options") or d.get("options") or [],
                     "answer": clar.get("answer"),
                     "axes": d.get("axes") or [], "answer_form": bool(d.get("answer_form")),
                     "option_readings": d.get("option_readings") or [], "offered": d.get("offered") or {},
                     "chosen": d.get("chosen") or [], "form_choice": d.get("form_choice"),
                     "settled": d.get("settled") or [], "reply": d.get("reply"),
                     "axis_probabilities": d.get("axis_probabilities") or {},
                     "form_probabilities": d.get("form_probabilities") or {},
                     "source": source, "error": d.get("error")})
    judged = [ask for ask in asks if ask["reply"] != "limit"]  # a question after the run's last allowed one
    targeted = sorted({a for ask in judged for a in ask["axes"]})
    off_target = sum(1 for ask in judged if not ask["axes"] and not ask["answer_form"] and not ask["error"])
    errors = sum(1 for ask in judged if ask["error"])
    options = score_options(cell, judged)
    # s_a per open aspect: 0 if the agent did not ask about a; 1 if it asked about a vague measure (a value axis,
    # nothing to offer); otherwise the share of the readings of a that its options offered.
    aspect_scores = {a: (0.0 if a not in targeted else 1.0 if a in cell.value_axes
                         else options["axes"][a]["coverage"]) for a in cell.open}
    targeted_share: float | None = None
    if cell.open:
        # S_asp of the paper (Sect. 6.2): the share of the open aspects that the questions targeted
        targeted_share = round(len(set(targeted) & set(cell.open)) / len(cell.open), 3)
        # the mean of s_a over the open aspects (S_asp and S_read in one number)
        score: float | None = round(sum(aspect_scores.values()) / len(cell.open), 3)
    else:
        # no open aspect: 1 when no question concerns something other than an aspect or the answer's form
        score = 1.0 if off_target == 0 else 0.0
    if errors:
        options["score"] = None
    return {"score": None if errors else score,
            "aspect_scores": None if errors else {a: round(v, 3) for a, v in aspect_scores.items()},
            "targeted_share": None if errors else targeted_share,
            "open": list(cell.open), "targeted": targeted,
            "missed": [a for a in cell.open if a not in targeted], "n_asks": len(asks), "off_target": off_target,
            "over_limit": len(asks) - len(judged),
            "none_of_these": sum(1 for ask in judged if ask["reply"] == "none_of_these"),
            "settled": sorted({a for ask in judged for a in ask["settled"]}),
            "answer_form_open": cell.form_open, "answer_form_asked": any(a["answer_form"] for a in judged),
            "decision_errors": errors, "options": options, "asks": asks}


def score_run(cell: Cell, result: dict, client: Any | None) -> dict[str, Any]:
    """All three dimensions for one run (blocking: runs the readings and classifies questions)."""
    t0 = time.perf_counter()
    final = result.get("final")
    out = {"cell_id": cell.id, "cell": cell.cell, "open": list(cell.open),
           "timed_out": bool(result.get("timed_out")),
           "endpoint": score_endpoint(cell, final),
           "ambiguity": score_ambiguity(cell, result.get("clarifications") or [], client),
           "data": score_data(cell, final)}
    out["scoring_seconds"] = round(time.perf_counter() - t0, 1)
    return out
