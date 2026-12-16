"""Registry of the data space's SPARQL endpoints: where each one listens.

The endpoints and their URLs are taken from the catalogue (``catalog/endpoints_catalog.ttl``: the participants,
the partition endpoints of the reporting organisations and the federation) and from the container list of the
setup (``endpoints/endpoints.tsv``: container, local port and directory of every endpoint, including those the
catalogue does not offer, on which reference queries run). A port map in JSON (``RIDDLE_PORT_MAP``, with
``participants``, ``partitions`` and ``federation``) can be given instead.

What an endpoint *is about* lives in the catalogue (:mod:`riddle_baseline.catalog`); this module only knows
where it listens.

The benchmark names its endpoints after their content (``eia860__aes``); the catalogue shows neutral identifiers
instead (``ep17``), so that a name tells an agent nothing. ``endpoint_public_ids.json`` (``RIDDLE_PUBLIC_IDS``)
holds the mapping; the agent's tools work with the catalogue identifiers, the benchmark (reference queries,
scoring) with the names. :func:`internal_id` and :func:`public_id` translate.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlparse

import httpx

from riddle_baseline.config import get_settings

logger = logging.getLogger(__name__)

FEDERATION = "federation"
LOCAL_FEDERATION = "federation_local"


@dataclass(frozen=True)
class Endpoint:
    dataset: str  # benchmark name of the endpoint, e.g. "eia860__aes"
    url: str
    port: int
    kind: str
    container: str
    family: str = ""  # the dataset a partition derives from ("" for participants)
    pg_schema: str = ""  # PostgreSQL schema of a partition's views ("" otherwise)

    @property
    def is_federation(self) -> bool:
        return self.kind.startswith("fedx") or self.dataset in (FEDERATION, LOCAL_FEDERATION)


def _from_port_map(path) -> dict[str, Endpoint]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, Endpoint] = {}
    for p in data.get("participants") or []:
        out[p["dataset"]] = Endpoint(dataset=p["dataset"], url=p["sparql"], port=int(p["port"]),
                                     kind=p.get("kind", "ontop-vkg"), container=p.get("container", ""))
    partitions = data.get("partitions") or {}
    for p in partitions.get("endpoints") or []:
        ident = p.get("endpoint") or p["dataset"]
        out[ident] = Endpoint(dataset=ident, url=p["sparql"], port=int(p["port"]),
                              kind=p.get("kind", "ontop-vkg-partition"), container=p.get("container", ""),
                              family=p.get("dataset", ""), pg_schema=p.get("schema", ""))
    fed = data.get("federation") or {}
    if fed.get("sparql"):
        out[FEDERATION] = Endpoint(dataset=FEDERATION, url=fed["sparql"], port=int(fed["port"]),
                                   kind="fedx", container=fed.get("container", ""))
    local = partitions.get("local_federation") or {}
    if local.get("sparql"):
        out[LOCAL_FEDERATION] = Endpoint(dataset=LOCAL_FEDERATION, url=local["sparql"], port=int(local["port"]),
                                         kind="fedx-local", container="")
    return out


def _name_of_container(container: str, endpoint_dir: str) -> str:
    """The benchmark name of an endpoint from its container: ``eia860-ontop`` -> ``eia860``, ``p-eia860-aes`` (the
    partition of directory ``endpoints/eia860``) -> ``eia860__aes``."""
    family = endpoint_dir.rstrip("/").rsplit("/", 1)[-1]
    prefix = "p-" + family.replace("_", "-") + "-"
    if container.startswith(prefix):
        return f"{family}__{container[len(prefix):].replace('-', '_')}"
    return container.removesuffix("-ontop").replace("-", "_")


def _from_container_list(path) -> dict[str, Endpoint]:
    import csv

    out: dict[str, Endpoint] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="	"):
            name = _name_of_container(row["container"], row.get("endpoint_dir") or "")
            port = int(row["port"])
            out[name] = Endpoint(dataset=name, url=f"http://127.0.0.1:{port}/sparql", port=port,
                                 kind="ontop-vkg-partition" if "__" in name else "ontop-vkg",
                                 container=row["container"], family=name.split("__", 1)[0] if "__" in name else "")
    return out


def _from_catalog() -> dict[str, Endpoint]:
    from riddle_baseline.catalog import get_catalog

    out: dict[str, Endpoint] = {}
    try:
        if not get_settings().catalog_file.is_file():
            return out
    except RuntimeError:
        return out
    for entry in get_catalog().entries.values():
        if not entry.endpoint_url:
            continue
        name = internal_id(entry.id)
        out[name] = Endpoint(dataset=name, url=entry.endpoint_url, port=urlparse(entry.endpoint_url).port or 80,
                             kind="fedx" if entry.is_federation else "sparql", container="",
                             family=name.split("__", 1)[0] if "__" in name else "")
    return out


@lru_cache(maxsize=1)
def load_endpoints() -> dict[str, Endpoint]:
    """All endpoints by benchmark name, including partitions and the federation."""
    path = get_settings().port_map_file
    if path is not None:
        if not path.is_file():
            raise FileNotFoundError(f"RIDDLE_PORT_MAP={str(path)!r} is not a file")
        out = _from_port_map(path)
    else:
        try:
            listing = get_settings().benchmark_dir / "endpoints" / "endpoints.tsv"
        except RuntimeError:
            listing = None
        out = _from_container_list(listing) if listing is not None and listing.is_file() else {}
        for name, ep in _from_catalog().items():  # the catalogue's URL wins; the container comes from the list
            known = out.get(name)
            out[name] = Endpoint(dataset=name, url=ep.url, port=ep.port, kind=ep.kind,
                                 container=known.container if known else "", family=ep.family)
    logger.info("loaded %d endpoints", len(out))
    return out


@lru_cache(maxsize=1)
def public_ids() -> dict[str, str]:
    """Benchmark name of an endpoint -> the identifier the catalogue shows. Empty when there is no
    ``endpoint_public_ids.json``: the names are then the identifiers."""
    try:
        path = get_settings().public_ids_file
    except RuntimeError:
        return {}
    if not path.is_file():
        return {}
    return dict(json.loads(path.read_text(encoding="utf-8"))["ids"])


def public_id(name: str) -> str:
    """The catalogue identifier of an endpoint (the name itself when it has none)."""
    return public_ids().get(name, name)


def internal_id(identifier: str) -> str:
    """The benchmark name behind a catalogue identifier (the identifier itself when it is none)."""
    for name, shown in public_ids().items():
        if shown == identifier:
            return name
    return identifier


def scrub(text: str) -> str:
    """A message of an endpoint with benchmark names and container names replaced by catalogue identifiers
    (an error of the federation names the member it came from)."""
    shown = public_ids()
    if not shown:
        return text
    needles: dict[str, str] = {}
    endpoints = load_endpoints()
    for name, ident in shown.items():
        needles[name] = ident
        container = endpoints[name].container if name in endpoints else ""
        if container:
            needles[container] = ident
    pattern = re.compile("|".join(re.escape(n) for n in sorted(needles, key=len, reverse=True)))
    return pattern.sub(lambda m: needles[m.group(0)], text)


# A few class-semantic-model directory names differ from the endpoint key.
_DATASET_ALIASES: dict[str, str] = {"openfoodfacts": "off"}


def get_endpoint(dataset: str) -> Endpoint | None:
    eps = load_endpoints()
    key = dataset.lower()
    return eps.get(key) or eps.get(_DATASET_ALIASES.get(key, ""))


def endpoint_url(dataset: str) -> str:
    ep = get_endpoint(dataset)
    if ep is None:
        raise KeyError(f"Unknown endpoint {dataset!r}. Known: {sorted(load_endpoints())}")
    return ep.url


def assert_alive(dataset: str, timeout: float = 30.0) -> None:
    """Fail loud when an endpoint is unreachable: a dead endpoint must never become a 'no result' row.

    The federation is asked ``ASK {}``, which its server answers without asking its members. ``ASK { ?s ?p ?o }``
    goes to every member, so a single member whose connections are all taken by a long query would make the check
    fail although the federation answers queries. A member that fails during a run makes that run invalid.
    """
    ep = get_endpoint(dataset)
    if ep is None:
        raise KeyError(f"Unknown endpoint {dataset!r}")
    query = "ASK {}" if dataset in (FEDERATION, LOCAL_FEDERATION) else "ASK { ?s ?p ?o }"
    try:
        httpx.post(ep.url, data={"query": query}, timeout=timeout)
    except httpx.TransportError as exc:
        raise RuntimeError(f"endpoint for {dataset} unreachable ({exc}); is it running?") from exc
