"""Embedding-based ranker.

Query and candidate descriptions are embedded with the configured embedding
model (``OPENAI_EMBEDDING_MODEL``); candidates are ranked by cosine similarity.
Cosine values are not probabilities, so the top candidates are passed through a
softmax with a fixed temperature (``RIDDLE_LOCAL_RANKER_TEMPERATURE``) to obtain
comparable scores for the ``competing`` signal. The baseline
(:class:`riddle_baseline.rankers.base.UnscoredRanker`) shows neither, only the
order.

Embeddings are cached on disk per model, so a data space of ~800 classes is
embedded once.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from array import array
from collections.abc import Callable, Sequence
from pathlib import Path

from riddle_baseline.config import cache_dir, get_settings
from riddle_baseline.rankers.base import Ranked

EmbedFn = Callable[[Sequence[str]], list[list[float]]]
BATCH = 256


def _openai_embedder(model: str, api_key: str, fallback_key: str = "") -> EmbedFn:
    from langchain_openai import OpenAIEmbeddings

    # the second key takes over when the first one's budget is used up (key_fallback)
    extra = {}
    if fallback_key:
        from riddle_baseline.key_fallback import http_clients
        extra = http_clients(api_key, fallback_key, 120)
    client = OpenAIEmbeddings(model=model, api_key=api_key, **extra)
    return client.embed_documents


class EmbeddingCache:
    """Text -> vector, persisted as JSON lines keyed by a hash of the text.

    The file is read line by line, and each vector is kept as an array of C doubles (8 bytes per value). A cache of
    ~120,000 vectors of 3,072 values then takes ~3 GB of memory instead of ~20 GB as lists of Python floats. The
    values are the same doubles, so the similarities are the same.
    """

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._vectors: dict[str, array] = {}
        if path.is_file():
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        rec = json.loads(line)
                        self._vectors[rec["k"]] = array("d", rec["v"])

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def get_many(self, texts: Sequence[str]) -> tuple[dict[str, Sequence[float]], list[str]]:
        found: dict[str, Sequence[float]] = {}
        missing: list[str] = []
        with self._lock:
            for t in texts:
                v = self._vectors.get(self.key(t))
                if v is None:
                    missing.append(t)
                else:
                    found[t] = v
        return found, missing

    def put_many(self, texts: Sequence[str], vectors: Sequence[list[float]]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                for t, v in zip(texts, vectors, strict=False):
                    k = self.key(t)
                    if k in self._vectors:
                        continue
                    self._vectors[k] = array("d", v)
                    fh.write(json.dumps({"k": k, "v": list(v)}) + "\n")


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def softmax(scores: Sequence[float], temperature: float) -> list[float]:
    if not scores:
        return []
    m = max(scores)
    exps = [math.exp((s - m) / temperature) for s in scores]
    total = sum(exps)
    return [e / total for e in exps]


class LocalRanker:
    name = "local"
    scored = True

    def __init__(self, embed: EmbedFn | None = None, *, model: str | None = None,
                 temperature: float | None = None, cache_path: Path | None = None):
        settings = get_settings()
        self.model = model or settings.openai_embedding_model
        self.temperature = temperature if temperature is not None else settings.local_ranker_temperature
        if embed is None:
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is not set; the local ranker needs it for embeddings.")
            embed = _openai_embedder(self.model, settings.openai_api_key, settings.openai_api_key_fallback)
        self._embed = embed
        safe_model = self.model.replace("/", "_")
        self.cache = EmbeddingCache(cache_path or cache_dir() / f"embeddings_{safe_model}.jsonl")
        self.calls = 0
        self.embedded_texts = 0

    def embed(self, texts: Sequence[str]) -> dict[str, list[float]]:
        found, missing = self.cache.get_many(texts)
        for start in range(0, len(missing), BATCH):
            batch = missing[start:start + BATCH]
            vectors = self._embed(batch)
            self.calls += 1
            self.embedded_texts += len(batch)
            self.cache.put_many(batch, vectors)
            found.update(zip(batch, vectors, strict=False))
        return found

    def rank(self, query: str, instructions: str, options: dict[str, str], *, min_p: float, top_k: int) -> Ranked:
        if not options:
            return []
        texts = [query, *options.values()]
        vectors = self.embed(texts)
        q = vectors[query]
        scored = sorted(((k, _cosine(q, vectors[d])) for k, d in options.items()), key=lambda kv: -kv[1])
        head = scored[:max(top_k, 10)]
        probs = softmax([s for _, s in head], self.temperature)
        ranked = [(k, p) for (k, _), p in zip(head, probs, strict=False) if p >= min_p]
        return ranked[:top_k]

    def stats(self) -> dict:
        return {"ranker": self.name, "model": self.model, "temperature": self.temperature,
                "calls": self.calls, "embedded_texts": self.embedded_texts}
