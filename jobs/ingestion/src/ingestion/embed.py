"""fastembed (ONNX, CPU) wrapper. The model is baked into the image at build time, so the job
needs no internet at runtime (CLAUDE.md §1.7)."""

from __future__ import annotations

from pathlib import Path


class FastEmbedder:
    def __init__(self, model: str, cache_dir: Path) -> None:
        from fastembed import TextEmbedding  # heavy import: only when really embedding

        self.model = TextEmbedding(model, cache_dir=str(cache_dir), local_files_only=True)

    def __call__(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts, batch_size=64)]
