"""Entity search through the SPARQL endpoint: what it could not search is said, a dead endpoint raises."""

from __future__ import annotations

import re

import httpx
import pytest

from riddle_baseline import entities
from riddle_baseline.catalog import get_catalog
from riddle_baseline.entities import MAX_SLOW_PROPERTIES, SparqlEntitySearch, search_entities
from riddle_baseline.schema import SchemaStore

PROPS = [f"http://example.org/p{i}" for i in range(6)]
WELL = "http://example.org/Well"


class _Response:
    def __init__(self, bindings=(), status=200):
        self.status_code = status
        self._bindings = list(bindings)

    def json(self):
        return {"results": {"bindings": self._bindings}}


def _endpoint(monkeypatch, behaviour, classes=WELL):
    """``behaviour``: property IRI -> names, an HTTP status or an exception; the default is no match.
    ``classes``: the class every bearer has, or an exception the class lookup meets."""
    asked: list[str] = []

    def get(url, params, headers, timeout):
        query = params["query"]
        if "VALUES ?s" in query:  # the class lookup for the bearers found
            if isinstance(classes, Exception):
                raise classes
            bearers = re.findall(r"<([^>]+)>", query.split("VALUES ?s")[1].split("}")[0])
            return _Response({"s": {"value": s}, "cls": {"value": classes}} for s in bearers)
        prop = next(p for p in PROPS if f"<{p}>" in query)
        asked.append(prop)
        what = behaviour.get(prop, ())
        if isinstance(what, Exception):
            raise what
        if isinstance(what, int):
            return _Response(status=what)
        return _Response({"s": {"value": f"http://example.org/s{i}"}, "o": {"value": v}} for i, v in enumerate(what))

    monkeypatch.setattr(entities.httpx, "get", get)
    return asked


def test_matches_are_grouped_by_class_and_property(monkeypatch):
    _endpoint(monkeypatch, {PROPS[1]: ["ACME Drilling", "ACME Drilling", "Acme Ltd"]})
    matches, unsearched = SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")
    assert unsearched == 0 and len(matches) == 1
    assert matches[0].property_uri == PROPS[1] and matches[0].class_uri == WELL and matches[0].n_entities == 3
    assert matches[0].value_counts == {"ACME Drilling": 2, "Acme Ltd": 1}


def test_the_class_is_asked_for_the_bearers_found_and_never_together_with_the_name(monkeypatch):
    """Asked together with the name, a virtual endpoint joins the name with every class it serves (10 to more
    than 75 s on the largest endpoints, where the name alone takes 1 to 2.5 s)."""
    queries: list[str] = []

    def get(url, params, headers, timeout):
        queries.append(params["query"])
        if "VALUES ?s" in params["query"]:
            return _Response([{"s": {"value": "http://example.org/s0"}, "cls": {"value": WELL}}])
        if f"<{PROPS[1]}>" in params["query"]:
            return _Response([{"s": {"value": "http://example.org/s0"}, "o": {"value": "ACME"}}])
        return _Response()

    monkeypatch.setattr(entities.httpx, "get", get)
    matches, _ = SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")
    lookups = [q for q in queries if "VALUES ?s" in q]
    assert len(lookups) == 1 and "<http://example.org/s0>" in lookups[0] and "?s a ?cls" in lookups[0]
    assert not any("OPTIONAL" in q or (" a ?cls" in q and "VALUES" not in q) for q in queries)
    assert len(queries) == len(PROPS) + 1  # one query per property, one lookup for the one property with a match
    assert matches[0].class_uri == WELL


def test_a_bearer_whose_class_does_not_come_in_time_is_kept_without_a_class(monkeypatch):
    _endpoint(monkeypatch, {PROPS[1]: ["ACME Drilling"]}, classes=httpx.ReadTimeout("timed out"))
    matches, unsearched = SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")
    assert unsearched == 0 and len(matches) == 1  # the name was found: that is what the search is for
    assert matches[0].class_uri == "" and matches[0].value_counts == {"ACME Drilling": 1}


def test_a_bearer_is_looked_up_once_and_a_lookup_without_answer_is_the_last(monkeypatch):
    """On some endpoints the class of a bound bearer alone takes longer than a query gets (uk_charity)."""
    found = {PROPS[0]: ["s0"], PROPS[1]: ["s0"], PROPS[2]: ["s1"], PROPS[3]: ["s2"]}
    lookups: list[str] = []

    def get(url, params, headers, timeout):
        query = params["query"]
        if "VALUES ?s" in query:
            lookups.append(query)
            if len(lookups) == 2:
                raise httpx.ReadTimeout("timed out")
            bearers = re.findall(r"<([^>]+)>", query.split("VALUES ?s")[1].split("}")[0])
            return _Response({"s": {"value": s}, "cls": {"value": WELL}} for s in bearers)
        prop = next(p for p in PROPS if f"<{p}>" in query)
        return _Response({"s": {"value": f"http://example.org/{b}"}, "o": {"value": "ACME"}} for b in found.get(prop, []))

    monkeypatch.setattr(entities.httpx, "get", get)
    matches, unsearched = SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")
    # p0 looks s0 up; p1 finds s0 again and asks nothing; p2 looks s1 up and gets no answer; p3 asks no more
    assert len(lookups) == 2 and unsearched == 0
    assert {m.property_uri: m.class_uri for m in matches} == {PROPS[0]: WELL, PROPS[1]: WELL, PROPS[2]: "", PROPS[3]: ""}


def test_slow_and_failing_properties_are_counted_and_the_search_stops_after_two_slow_ones(monkeypatch):
    slow = httpx.ReadTimeout("timed out")
    asked = _endpoint(monkeypatch, {PROPS[0]: 500, PROPS[1]: slow, PROPS[2]: ["ACME"], PROPS[3]: slow})
    matches, unsearched = SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")
    assert MAX_SLOW_PROPERTIES == 2 and asked == PROPS[:4]  # the properties after the second slow one are not asked
    assert unsearched == 5 and [m.property_uri for m in matches] == [PROPS[2]]


def test_a_dead_endpoint_raises(monkeypatch):
    _endpoint(monkeypatch, {PROPS[0]: httpx.ConnectError("connection refused")})
    with pytest.raises(httpx.ConnectError):
        SparqlEntitySearch("tiny", "http://fake/sparql", PROPS).search("acme")


def test_the_result_names_what_was_not_searched(tiny_catalogued, monkeypatch):
    store = SchemaStore()
    props = store.string_properties("TINY")
    assert props, "the tiny schema needs a text property for this test"

    def get(url, params, headers, timeout):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(entities.httpx, "get", get)
    text = search_entities(store, get_catalog(), "ACME", ["tiny", "federation"])
    assert "COULD NOT SEARCH: federation" in text
    assert f"NOT SEARCHED, because the endpoint did not answer in time: tiny ({len(props)} of {len(props)} text" in text
    assert 'No match for "ACME"' in text
