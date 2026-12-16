"""The benchmark's 2×2 ambiguity blocks (``blocks/blocks.yaml``) as runnable cells.

A block is one intended request written up to four times; each wording is a
*cell* (``AA``, ``AR``, ``RA``, ``RR``, or ``U`` for an unambiguous control).
Two axes can be open: the **frame** axis (the sentence itself is ambiguous) and
the **data** axis (the wording fits several schema elements, sources or values).
The cell's name says which are open: the first letter is the frame axis, the
second the data axis (``A`` ambiguous, ``R`` resolved). See
``blocks/BLOCKS_SPEC.md`` in the RIDDLE repository.

A block may also name further **aspects** (``aspects``): a choice outside the
2×2 design, open only in the cells listed in its ``open_in`` and settled in the
wording of the others. An open aspect counts like an open axis (the agent has to
ask about it, the simulated user answers it, the ambiguity score counts it).

The simulated user picks among the answers the agent offers, and everything it
goes by is the block's ground truth: per open axis the **alternatives** the
agent has to put on the table (:meth:`Cell.alternatives`: the intent and every
reading that departs from it on that axis alone, each with its gloss and its
query), and for the answer's form what the intent returns (``answer.returns``
and the intent's query). No answer is written for it in advance. The one thing
a user says that the agent cannot offer is where a vague measure draws the line
(a **value axis**, :attr:`Axis.asks_value`); that value stands in the intent's
query and is read off it when the agent asks (:attr:`Axis.value`).

A cell is identified as ``<block id>.<cell>``, e.g.
``blk_adventureworks_reseller_threshold.AA``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import yaml

from riddle_baseline.config import get_settings

logger = logging.getLogger(__name__)

AXES = ("frame", "data")
CELLS = ("AA", "AR", "RA", "RR", "U")
# Frame phenomena whose alternatives are values the user has in mind and the data do not hold (where "large"
# begins): the agent cannot offer them as answers, so the user states the value when asked about it.
VALUE_PHENOMENA = frozenset({"GRD"})

try:  # the catalogue is 1.4 MB; the C loader reads it in a fraction of the time
    _Loader: Any = yaml.CSafeLoader
except AttributeError:  # pragma: no cover
    _Loader = yaml.SafeLoader


@dataclass(frozen=True)
class Axis:
    """One axis of a block that can be open."""

    name: str  # frame | data | an aspect's name
    trigger: str  # the words that carry the ambiguity
    gloss: str  # what the readings are (frame.gloss, data.basis)
    phenomenon: str = ""  # frame: ATT SCO COL ANA DEI GRD MSU
    locus: str = ""  # data: vocabulary | data
    type: str = ""  # data: class | property | source | value
    #: a value axis: where the user draws the line, in the user's words, when the block states it
    #: (``frame.value``); "" otherwise, and the simulated user then reads the value off the intent's query.
    #: A block can also give a value on a frame axis of another phenomenon, when the one thing the user can say
    #: is a value the agent cannot offer (who "my" is, as in pair_synthea_my_stay_cost_001)
    value: str = ""

    @property
    def label(self) -> str:
        return self.phenomenon if self.name == "frame" else f"{self.locus} · {self.type}"

    @property
    def asks_value(self) -> bool:
        """The user states a value of their own on this axis (``VALUE_PHENOMENA``, or a value the block states);
        on every other axis they pick among the answers the agent offers."""
        return self.phenomenon in VALUE_PHENOMENA or bool(self.value)


@dataclass(frozen=True)
class Reading:
    id: str
    axis: str  # "" for the intent, else frame | data | both, or axes joined by "+" (aspects)
    gloss: str
    sparql: str
    endpoint: str
    result: Any = None

    @property
    def covers(self) -> frozenset[str]:
        """The axes on which this reading departs from the intent."""
        if not self.axis:
            return frozenset()
        return frozenset(AXES) if self.axis == "both" else frozenset(self.axis.split("+"))


@dataclass(frozen=True)
class Cell:
    block_id: str
    cell: str
    nl: str
    kind: str  # 2x2 | unambiguous
    #: the cell's readings, the intent first
    readings: tuple[Reading, ...]
    #: every axis of the block that is not ``none``, open in this cell or not
    axes: dict[str, Axis]
    #: the axes this cell leaves open
    open: tuple[str, ...]
    #: ``form`` (open | fixed), ``returns``, ``key``
    answer_form: dict[str, Any] = field(default_factory=dict)
    #: deviations of the catalogue entry from BLOCKS_SPEC.md, shown with the cell
    notes: tuple[str, ...] = ()
    #: the endpoints offered to the agent on which the answer is to be given, when the intent's own endpoint is
    #: not offered (a dataset split into partitions: the partition that holds the intent's rows, else the
    #: federation; block field ``answer_endpoints``). Empty: the intent's endpoint.
    answer_endpoints: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return f"{self.block_id}.{self.cell}"

    @property
    def intent(self) -> Reading:
        return self.readings[0]

    @property
    def endpoint(self) -> str:
        return self.intent.endpoint

    @property
    def expected_endpoints(self) -> tuple[str, ...]:
        """The endpoints an answer has to be given on for the endpoint metric."""
        return self.answer_endpoints or (self.endpoint,)

    @property
    def open_axes(self) -> list[Axis]:
        return [self.axes[a] for a in self.open]

    @property
    def option_axes(self) -> tuple[str, ...]:
        """The open axes whose alternatives the agent has to offer for the user to pick from."""
        return tuple(a for a in self.open if not self.axes[a].asks_value)

    @property
    def value_axes(self) -> tuple[str, ...]:
        """The open axes on which the user states a value of their own."""
        return tuple(a for a in self.open if self.axes[a].asks_value)

    def alternatives(self, axis: str) -> tuple[Reading, ...]:
        """What the user can mean on one axis: the intent, then every reading of the cell that departs from
        it on this axis alone. A reading that departs on several axes combines sides that are listed here
        under each of its axes."""
        return (self.intent, *(r for r in self.readings[1:] if r.covers == {axis}))

    @property
    def intended_form(self) -> str:
        """The form the user wants the answer in, in words (``answer.returns``); "" when the block does not
        say. What the answer holds is in any case what the intent's query returns."""
        return str(self.answer_form.get("returns") or "").strip()

    @property
    def form_open(self) -> bool:
        """The wording does not fix the shape of the answer (``answer.form: open``)."""
        return self.answer_form.get("form") == "open"

    def axes_without_alternative(self) -> list[str]:
        """The open axes that no reading of the cell departs on alone: nothing could be offered for them, so
        the simulated user could not tell what an offered answer stands for."""
        return [a for a in self.open if len(self.alternatives(a)) < 2]

    def public_view(self) -> dict[str, Any]:
        """For choosing a cell: the wording and which kind of choice is open, never a reading or a value.
        ``simulatable`` is always true: the simulated user can answer on every cell."""
        return {"id": self.id, "block": self.block_id, "cell": self.cell, "nl": self.nl, "kind": self.kind,
                "open": [{"axis": a.name, "label": a.label, "phenomenon": a.phenomenon, "locus": a.locus,
                          "type": a.type, "trigger": a.trigger, "asks_value": a.asks_value}
                         for a in self.open_axes],
                "answer_form_open": self.form_open,
                "simulatable": True, "notes": list(self.notes)}

    def researcher_view(self) -> dict[str, Any]:
        """Everything a researcher needs to play or check the user: glosses, alternatives, readings, endpoint.
        ``answer`` is the value a block states for a value axis; ``form`` is always empty."""
        return {**self.public_view(), "endpoint": self.endpoint,
                "axes": [{"axis": a.name, "label": a.label, "trigger": a.trigger, "gloss": a.gloss,
                          "answer": a.value, "asks_value": a.asks_value, "open": a.name in self.open,
                          "alternatives": [{"id": r.id, "gloss": r.gloss} for r in self.alternatives(a.name)]
                          if a.name in self.open else []} for a in self.axes.values()],
                "answer_form": self.answer_form, "form": [],
                "readings": [{"id": r.id, "axis": r.axis, "gloss": r.gloss, "endpoint": r.endpoint}
                             for r in self.readings]}


RESERVED = (*AXES, "both", "none", "form")


def _aspects(block: dict[str, Any]) -> tuple[dict[str, Axis], dict[str, tuple[str, ...]]]:
    """The block's aspects and, per aspect, the cells in which it is open."""
    axes: dict[str, Axis] = {}
    open_in: dict[str, tuple[str, ...]] = {}
    for name, a in (block.get("aspects") or {}).items():
        name = str(name)
        if name in RESERVED or "+" in name:
            raise ValueError(f"block {block['id']}: aspect name {name!r} is reserved")
        cells = tuple(str(c) for c in a["open_in"])
        if not set(cells) <= set(CELLS) - {"RR", "U"}:
            raise ValueError(f"block {block['id']}: aspect {name} open in {cells}; only ambiguous cells may leave it open")
        axes[name] = Axis(name, str(a["trigger"]), str(a["basis"]).strip(), locus=str(a["locus"]),
                          type=str(a["type"]))
        open_in[name] = cells
    return axes, open_in


def _axes(block: dict[str, Any]) -> dict[str, Axis]:
    out: dict[str, Axis] = {}
    frame = block.get("frame") or {}
    if frame.get("phenomenon") not in (None, "none"):
        phenomenon = str(frame["phenomenon"])
        value = str(frame.get("value") or "").strip()
        out["frame"] = Axis("frame", str(frame.get("trigger", "")), str(frame.get("gloss", "")).strip(),
                            phenomenon=phenomenon, value=value)
    data = block.get("data") or {}
    if data.get("aspects"):
        # several ambiguities on the data side: each is an axis of its own, all open where the data axis is
        for a in data["aspects"]:
            name = str(a.get("name") or "")
            if not name or name in RESERVED or "+" in name:
                raise ValueError(f"block {block['id']}: data aspect needs a name that is not reserved, got {name!r}")
            out[name] = Axis(name, str(a["trigger"]), str(a["basis"]).strip(), locus=str(a["locus"]),
                             type=str(a["type"]))
    elif data.get("locus") not in (None, "none"):
        out["data"] = Axis("data", str(data.get("trigger", "")), str(data.get("basis", "")).strip(),
                           locus=str(data["locus"]), type=str(data.get("type", "")))
    return out


def _data_axes(block: dict[str, Any]) -> tuple[str, ...]:
    """The axes a ``A`` in the data position of a cell's name opens."""
    data = block.get("data") or {}
    if data.get("aspects"):
        return tuple(str(a["name"]) for a in data["aspects"])
    return ("data",)


def _open_axes(cell: str) -> tuple[str, ...]:
    if cell == "U":
        return ()
    return tuple(a for a, flag in zip(AXES, cell, strict=True) if flag == "A")


def _parse_block(block: dict[str, Any]) -> list[Cell]:
    """The cells of one block."""
    bid = str(block["id"])
    axes = _axes(block)
    data_axes = _data_axes(block)
    aspects, aspect_cells = _aspects(block)
    if set(aspects) & set(axes):
        raise ValueError(f"block {bid}: aspect names {sorted(set(aspects) & set(axes))} also name data aspects")
    axes.update(aspects)

    def axis_of(r: dict[str, Any]) -> str:
        a = r.get("axis") or ""
        out = "+".join(str(x) for x in a) if isinstance(a, list) else str(a)
        unknown = [x for x in out.split("+") if x and x not in (*RESERVED[:3], *aspects, *data_axes)]
        if unknown:
            raise ValueError(f"block {bid}: reading names unknown axes {unknown}")
        if data_axes != ("data",) and any(x in ("data", "both") for x in out.split("+")):
            raise ValueError(f"block {bid}: reading axis {out!r}; name the data aspects it departs on")
        return out

    readings = {rid: Reading(id=rid, axis=axis_of(r), gloss=str(r.get("gloss", "")).strip(),
                             sparql=str(r["sparql"]).strip(), endpoint=str(r.get("endpoint") or block["endpoint"]),
                             result=r.get("result"))
                for rid, r in (block.get("readings") or {}).items()}
    if "intent" not in readings:
        raise ValueError(f"block {bid} has no intent reading")
    cells = []
    for name, c in (block.get("cells") or {}).items():
        if name not in CELLS:
            raise ValueError(f"block {bid}: unknown cell {name!r}")
        flagged = tuple(x for a in _open_axes(name) for x in (data_axes if a == "data" else (a,)))
        open_ = tuple(a for a in flagged if a in axes) + tuple(a for a, cs in aspect_cells.items() if name in cs)
        notes = [f"cell {name} marks the {a} axis ambiguous, but the block has none; scored as {a} resolved"
                 for a in flagged if a not in axes]
        ids = list(c.get("readings") or ["intent"])
        unknown = [r for r in ids if r not in readings]
        if unknown:
            raise ValueError(f"block {bid}.{name} names unknown readings {unknown}")
        if bool(open_) != (len(ids) > 1):
            notes.append(f"cell {name} has {len(ids)} reading(s) but {len(open_)} open axis/axes")
        for note in notes:
            logger.warning("%s.%s: %s", bid, name, note)
        ordered = ["intent", *[r for r in ids if r != "intent"]]
        cells.append(Cell(block_id=bid, cell=name, nl=str(c["nl"]).strip(),
                          kind=str(block.get("kind") or "2x2"),
                          readings=tuple(readings[r] for r in ordered), axes=axes, open=open_,
                          answer_form=dict(block.get("answer") or {}), notes=tuple(notes),
                          answer_endpoints=tuple(str(e) for e in block.get("answer_endpoints") or ())))
    return cells


def blocks_path():
    return get_settings().blocks_file


@lru_cache(maxsize=1)
def load_cells() -> tuple[Cell, ...]:
    """Every cell of every block, in catalogue order. Raises rather than returning nothing."""
    path = blocks_path()
    if not path.is_file():
        raise FileNotFoundError(f"Block catalogue not found at {path}. Check RIDDLE_ROOT.")
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    cells = [c for b in (data.get("blocks") or []) for c in _parse_block(b)]
    if not cells:
        raise ValueError(f"No cells parsed from {path}")
    logger.info("loaded %d cells", len(cells))
    return tuple(cells)


def get_cell(cell_id: str) -> Cell | None:
    return next((c for c in load_cells() if c.id == cell_id), None)


def reload_cells() -> None:
    """Re-read the blocks (after editing ``blocks.yaml``)."""
    load_cells.cache_clear()
