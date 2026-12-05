"""The endpoint registry of the public layout: catalogue plus the container list of the setup."""

from __future__ import annotations

from riddle_baseline.benchmark import endpoints
from riddle_baseline.benchmark.endpoints import _name_of_container


def test_benchmark_names_follow_from_the_container_names():
    assert _name_of_container("eia860-ontop", "endpoints/eia860") == "eia860"
    assert _name_of_container("agribalyse-lci-ontop", "endpoints/agribalyse_lci") == "agribalyse_lci"
    assert _name_of_container("off-ontop", "endpoints/openfoodfacts") == "off"
    assert _name_of_container("p-eia860-aes", "endpoints/eia860") == "eia860__aes"
    assert _name_of_container("p-eea-industrial-other", "endpoints/eea_industrial") == "eea_industrial__other"


def test_the_container_list_adds_endpoints_the_catalogue_does_not_offer(tiny_catalogued):
    from tests.conftest import _reset_caches

    listing = tiny_catalogued / "benchmark" / "endpoints"
    listing.mkdir()
    (listing / "endpoints.tsv").write_text(
        "container\tport\taliases\tendpoint_dir\n"
        "tiny-ontop\t19901\t\tendpoints/tiny\n"
        "p-tiny-acme\t19902\t\tendpoints/tiny\n"
        "whole-ontop\t19903\t\tendpoints/whole\n", encoding="utf-8")
    _reset_caches()
    eps = endpoints.load_endpoints()
    assert eps["whole"].url == "http://127.0.0.1:19903/sparql"  # only in the list
    assert eps["tiny__acme"].url == "http://127.0.0.1:19902/sparql" and eps["tiny__acme"].container == "p-tiny-acme"
    assert eps["federation"].url == "http://127.0.0.1:19900/sparql"  # only in the catalogue
