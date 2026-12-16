"""The data space as seen by the agent: where an endpoint listens and how to
run a query there.

Endpoint URLs come from the catalogue (``catalog/endpoints_catalog.ttl``); an
endpoint can be named by its catalogue identifier or by its benchmark name
(:mod:`riddle_baseline.benchmark.endpoints`). SPARQL is the only access to the data.
"""

from __future__ import annotations

import httpx

from riddle_baseline.benchmark.endpoints import endpoint_url as _port_map_url
from riddle_baseline.benchmark.endpoints import public_id
from riddle_baseline.query_slots import coordinated
from riddle_baseline.reconnect import reconnecting

SPARQL_TIMEOUT = 90.0


def endpoint_url(endpoint: str) -> str:
    """SPARQL URL of an endpoint (catalogue identifier, case-insensitive, or benchmark name)."""
    from riddle_baseline.catalog import get_catalog

    catalog = get_catalog()
    entry = catalog.get(endpoint) or catalog.get(public_id(endpoint))
    if entry is not None and entry.endpoint_url:
        return entry.endpoint_url
    return _port_map_url(endpoint)


def sparql(endpoint: str, query: str, timeout: float = SPARQL_TIMEOUT) -> dict:
    """Run a query; return ``{"columns", "bindings"}``, ``{"boolean"}`` or ``{"error"}``."""
    try:
        # a lost connection is waited for and the query sent again (reconnect); with batches side by side, a
        # query whose time limit or lack of connections may come from another batch is run again alone
        # (query_slots)
        r = coordinated(lambda: reconnecting(lambda: httpx.post(endpoint, data={"query": query},
                                                                headers={"Accept": "application/sparql-results+json"},
                                                                timeout=timeout), "SPARQL query"), "SPARQL query")
    except httpx.ReadTimeout:
        # the endpoint is up but the query is too expensive: the agent can make it cheaper
        return {"error": f"The query took longer than {timeout:.0f} s and was stopped. Make it cheaper: "
                         "narrow it with filters, avoid unbounded joins, or count before listing."}
    except httpx.TransportError:
        raise  # endpoint still down after the wait: callers abort the run loudly
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:600]}"}
    body = r.json()
    if "boolean" in body:
        return {"boolean": body["boolean"]}
    return {"columns": body["head"].get("vars", []), "bindings": body["results"]["bindings"]}
