from __future__ import annotations

import pytest

from riddle_baseline.schema import SchemaStore


def test_loads_classes_and_properties(tiny_dataspace):
    store = SchemaStore()
    assert store.datasets == ("TINY",)
    classes = store.classes("tiny")
    assert set(classes) == {"ex:Well", "ex:Company", "ex:Field"}
    well = classes["ex:Well"]
    kinds = {p.qname: p.is_object for p in well.properties}
    assert kinds == {"ex:name": False, "ex:depth": False, "ex:operatedBy": True}
    assert "Links: ex:operatedBy -> ex:Company" in well.describe()


def test_find_class_by_local_name_and_iri(tiny_dataspace):
    store = SchemaStore()
    assert store.find_class("Well", "TINY").qname == "ex:Well"
    assert store.find_class("http://example.org/ont#Company", "TINY").qname == "ex:Company"
    with pytest.raises(KeyError):
        store.find_class("Pipeline", "TINY")


def test_string_properties_prefer_names(tiny_dataspace):
    store = SchemaStore()
    props = store.string_properties("TINY")
    assert "http://example.org/ont#name" in props
    assert "http://example.org/ont#depth" not in props
    # name-bearing properties come first
    assert props[0].endswith(("name", "label"))


def test_compact_options_cover_all_datasets(tiny_dataspace):
    store = SchemaStore()
    options, lookup = store.compact_class_options()
    assert options["TINY ex:Well"] == "Well (TINY)"
    assert lookup["TINY ex:Well"].iri == "http://example.org/ont#Well"


def test_find_path_bfs_and_prefixes(tiny_dataspace):
    store = SchemaStore()
    res = store.find_path(["Well", "Field"], "TINY")
    assert res["connected"] is True
    assert [e["property"] for e in res["path"]] == ["ex:operatedBy", "ex:owns"]
    assert res["triples"] == ["ex:Well ex:operatedBy ex:Company .", "ex:Company ex:owns ex:Field ."]
    assert "PREFIX ex: <http://example.org/ont#>" in res["prefixes"]
    # reverse direction works too
    assert store.find_path(["Field", "Well"], "TINY")["connected"] is True


def test_find_path_reports_unknown_class(tiny_dataspace):
    store = SchemaStore()
    res = store.find_path(["Well", "Pipeline"], "TINY")
    assert res["connected"] is False and "Pipeline" in res["error"]


def test_shorten_uses_dataset_prefixes(tiny_dataspace):
    store = SchemaStore()
    assert store.shorten("http://example.org/ont#Well", "TINY") == "ex:Well"
    assert store.shorten("http://www.w3.org/2000/01/rdf-schema#label", "TINY") == "rdfs:label"
