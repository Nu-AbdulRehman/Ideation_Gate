"""Local ONNX models (fastembed): query embedder and cross-encoder reranker. Both are loaded
from the image's model cache; nothing is downloaded at runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

# Memory, measured 2026-12-02 on the 10,487-card kb (docs/report/resources.md): with the
# defaults (batch 64, full chunks, one ONNX thread per core) the pod grew to 1.67 GiB within
# ten searches and was OOM-killed at 768 Mi. Small batches, shorter rerank inputs and two
# threads keep the ONNX arenas small.
THREADS = 2
RERANK_BATCH = 8
RERANK_CHARS = 600  # the head (name + summary) and the start of the chunk


class Embed(Protocol):
    def __call__(self, text: str) -> list[float]: ...


class Rerank(Protocol):
    def __call__(self, query: str, docs: list[str]) -> list[float]: ...


class FastEmbedQuery:
    def __init__(self, model: str, cache: Path) -> None:
        from fastembed import TextEmbedding

        self.m = TextEmbedding(model, cache_dir=str(cache), local_files_only=True,
                               threads=THREADS)

    def __call__(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self.m.query_embed(text)))]


class FastRerank:
    def __init__(self, model: str, cache: Path) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.m = TextCrossEncoder(model, cache_dir=str(cache), local_files_only=True,
                                  threads=THREADS)

    def __call__(self, query: str, docs: list[str]) -> list[float]:
        short = [d[:RERANK_CHARS] for d in docs]
        return [float(s) for s in self.m.rerank(query, short, batch_size=RERANK_BATCH)]
