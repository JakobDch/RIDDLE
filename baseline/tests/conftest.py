"""Shared fixtures.

Unit tests run offline against a tiny synthetic data space written to a temp
directory (``RIDDLE_ROOT`` and ``RIDDLE_DATA_DIR`` point there).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from riddle_baseline import config

TINY_TTL_A = """\
@prefix ex: <http://example.org/ont#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

ex:Well ex:name xsd:string ;
        ex:depth xsd:decimal ;
        ex:operatedBy ex:Company .
"""

TINY_TTL_B = """\
@prefix ex: <http://example.org/ont#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

ex:Company ex:name xsd:string ;
           ex:country xsd:string ;
           ex:owns ex:Field .
"""

TINY_TTL_C = """\
@prefix ex: <http://example.org/ont#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

ex:Field ex:label xsd:string ;
         ex:discoveryYear xsd:integer .
"""


TINY_CATALOG_TTL = """\
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .

<urn:t:agent:agency> a foaf:Agent ; foaf:name "The Agency" .
<urn:t:agent:acme> a foaf:Agent ; foaf:name "ACME Drilling" .

<urn:t:dataset:tiny> a dcat:Dataset ;
    dct:identifier "tiny" ;
    dct:title "Well register of the agency, all operators" ;
    dct:description "Every well on the shelf with its depth and operator, as reported to the agency." ;
    dct:publisher <urn:t:agent:agency> ;
    dct:conformsTo <http://example.org/ont#> ;
    dcat:keyword "wells" ;
    dcat:theme <http://publications.europa.eu/resource/authority/data-theme/ENER> ;
    dcat:distribution [ a dcat:Distribution ; dcat:accessURL <http://127.0.0.1:19901/sparql> ;
                        dcat:accessService <urn:t:service:tiny> ] .
<urn:t:service:tiny> a dcat:DataService ; dct:identifier "tiny" ;
    dcat:endpointURL <http://127.0.0.1:19901/sparql> ; dcat:servesDataset <urn:t:dataset:tiny> .

<urn:t:dataset:tiny__acme> a dcat:Dataset ;
    dct:identifier "tiny__acme" ;
    dct:title "Wells operated by ACME Drilling" ;
    dct:description "The wells ACME Drilling reports to the agency: depth and status." ;
    dct:publisher <urn:t:agent:acme> ;
    dct:conformsTo <http://example.org/ont#> ;
    dcat:distribution [ a dcat:Distribution ; dcat:accessURL <http://127.0.0.1:19902/sparql> ;
                        dcat:accessService <urn:t:service:tiny__acme> ] .
<urn:t:service:tiny__acme> a dcat:DataService ; dct:identifier "tiny__acme" ;
    dcat:endpointURL <http://127.0.0.1:19902/sparql> ; dcat:servesDataset <urn:t:dataset:tiny__acme> .

<urn:t:service:federation> a dcat:DataService ; dct:identifier "federation" ;
    dct:title "Federation over the data space" ;
    dct:description "Joins across every endpoint." ;
    dcat:endpointURL <http://127.0.0.1:19900/sparql> ;
    dcat:servesDataset <urn:t:dataset:tiny>, <urn:t:dataset:tiny__acme> .
"""


def _reset_caches() -> None:
    from riddle_baseline import catalog
    from riddle_baseline.benchmark import endpoints

    config.reset_settings_cache()
    config.available_datasets.cache_clear()
    catalog.reset_catalog_cache()
    endpoints.load_endpoints.cache_clear()
    endpoints.public_ids.cache_clear()


@pytest.fixture()
def tiny_dataspace(tmp_path: Path, monkeypatch) -> Path:
    """A data space with one schema TINY holding Well -> Company -> Field and no catalogue file,
    so the schema is exposed as the single endpoint ``tiny``."""
    models = tmp_path / "datasets" / "TINY" / "class_semantic_models"
    models.mkdir(parents=True)
    (models / "Well.ttl").write_text(TINY_TTL_A, encoding="utf-8")
    (models / "Company.ttl").write_text(TINY_TTL_B, encoding="utf-8")
    (models / "Field.ttl").write_text(TINY_TTL_C, encoding="utf-8")
    (tmp_path / "benchmark" / "catalog").mkdir(parents=True)
    monkeypatch.setenv("RIDDLE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RIDDLE_ROOT", str(tmp_path / "benchmark"))
    monkeypatch.delenv("RIDDLE_PUBLIC_IDS", raising=False)
    monkeypatch.delenv("RIDDLE_PORT_MAP", raising=False)
    _reset_caches()
    yield tmp_path
    _reset_caches()


@pytest.fixture()
def tiny_catalogued(tiny_dataspace: Path) -> Path:
    """The tiny data space plus a DCAT catalogue: the agency's register, one operator's
    filing with the same schema, and a federation."""
    (tiny_dataspace / "benchmark" / "catalog" / "endpoints_catalog.ttl").write_text(TINY_CATALOG_TTL, encoding="utf-8")
    _reset_caches()
    return tiny_dataspace
