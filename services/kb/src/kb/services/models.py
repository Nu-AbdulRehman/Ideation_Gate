"""Local ONNX models (fastembed): query embedder and cross-encoder reranker. Both are loaded
from the image's model cache; nothing is downloaded at runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class Embed(Protocol):
    def __call__(self, text: str) -> list[float]: ...


class Rerank(Protocol):
    def __call__(self, query: str, docs: list[str]) -> list[float]: ...


class FastEmbedQuery:
    def __init__(self, model: str, cache: Path) -> None:
        from fastembed import TextEmbedding

        self.m = TextEmbedding(model, cache_dir=str(cache), local_files_only=True)

    def __call__(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self.m.query_embed(text)))]


class FastRerank:
    def __init__(self, model: str, cache: Path) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.m = TextCrossEncoder(model, cache_dir=str(cache), local_files_only=True)

    def __call__(self, query: str, docs: list[str]) -> list[float]:
        return [float(s) for s in self.m.rerank(query, docs)]
