"""Settings from the environment (CLAUDE.md §1.3: no secrets here; Groq's key lives in M5)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml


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
    deadline_s: float = 25.0  # whole /score request; shorter than M9's call timeout (30 s)


def _rubrics_dir(configured: str | None) -> Path:
    """`RUBRICS_DIR` in the image; the repo's rubrics/ folder when run from a checkout."""
    if configured:
        return Path(configured)
    for parent in Path(__file__).resolve().parents:
        if (parent / "rubrics").is_dir():
            return parent / "rubrics"
    return Path("rubrics")


def _models_config(configured: str | None) -> Path:
    """`MODELS_CONFIG` in the image; the repo's config/models.yaml from a checkout."""
    if configured:
        return Path(configured)
    for parent in Path(__file__).resolve().parents:
        if (parent / "config" / "models.yaml").is_file():
            return parent / "config" / "models.yaml"
    return Path("config/models.yaml")


def _role_models(path: Path) -> tuple[str, str]:
    """(local model, hosted fallback) of the `scorer` role in config/models.yaml (§3)."""
    role = yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]["scorer"]
    return role["primary"].split(":", 1)[1], role["fallback"].split(":", 1)[1]


def load_settings() -> Settings:
    env = os.environ.get
    local, hosted = _role_models(_models_config(env("MODELS_CONFIG")))
    return Settings(
        backend=env("SCORER_BACKEND", "ollama"),
        ollama_url=env("OLLAMA_URL", "http://ollama:11434"),
        ollama_model=env("SCORER_MODEL", local),
        gguf_path=env("SCORER_GGUF", "/models/scorer.gguf"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        rubrics_dir=_rubrics_dir(env("RUBRICS_DIR")),
        timeout_s=float(env("SCORER_TIMEOUT_S", "12")),  # one model call
        deadline_s=float(env("SCORER_DEADLINE_S", "25")),
        fallback_model=env("SCORER_FALLBACK_MODEL", hosted),
    )
