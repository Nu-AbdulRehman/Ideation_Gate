"""Local query embedder (fastembed ONNX, loaded from the image's model cache)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class Embed(Protocol):
    def __call__(self, text: str) -> list[float]: ...


class FastEmbedQuery:
    def __init__(self, model: str, cache: Path) -> None:
        from fastembed import TextEmbedding

        self.m = TextEmbedding(model, cache_dir=str(cache), local_files_only=True)

    def __call__(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self.m.query_embed(text)))]
