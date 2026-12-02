"""The only environment reader in the scouts service (CLAUDE.md §3). Scouts hold no API keys:
M5 adds credentials per domain."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    kb_database_url: str
    tools_url: str
    sources_config: Path = Path("/etc/ideagate/sources.yaml")
    log_level: str = "INFO"
    on_demand_max_pages: int = 5  # cap for POST /scout (Validate step 2, U4)
    backoff_max_seconds: float = 30.0


def load_sources(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return data


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
