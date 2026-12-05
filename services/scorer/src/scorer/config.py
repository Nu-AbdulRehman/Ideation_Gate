"""Settings from the environment (CLAUDE.md §1.3: no secrets here; Groq's key lives in M5)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    backend: str  # "ollama" (default) or "llamacpp"
    ollama_url: str
    ollama_model: str
    gguf_path: str
    tools_url: str  # M5: the only route to Groq
    rubrics_dir: Path
    timeout_s: float
    fallback_model: str


def _rubrics_dir(configured: str | None) -> Path:
    """`RUBRICS_DIR` in the image; the repo's rubrics/ folder when run from a checkout."""
    if configured:
        return Path(configured)
    for parent in Path(__file__).resolve().parents:
        if (parent / "rubrics").is_dir():
            return parent / "rubrics"
    return Path("rubrics")


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        backend=env("SCORER_BACKEND", "ollama"),
        ollama_url=env("OLLAMA_URL", "http://ollama:11434"),
        ollama_model=env("SCORER_MODEL", "scorer-lora"),
        gguf_path=env("SCORER_GGUF", "/models/scorer.gguf"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        rubrics_dir=_rubrics_dir(env("RUBRICS_DIR")),
        timeout_s=float(env("SCORER_TIMEOUT_S", "60")),
        fallback_model=env("SCORER_FALLBACK_MODEL", "openai/gpt-oss-120b"),
    )
