"""The only environment reader in the analyst service (CLAUDE.md §3)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    kb_database_url: str
    analyst_config: Path = Path("/etc/ideagate/analyst.yaml")
    model_cache: Path = Path("/opt/models")  # baked into the image: no internet at runtime
    embed_model: str = "BAAI/bge-small-en-v1.5"
    log_level: str = "INFO"


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return data


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
