"""The only environment reader in the ingestion job (CLAUDE.md §3)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    kb_database_url: str
    model_cache: Path = Path("/opt/models")  # fastembed weights baked into the image
    embed_model: str = "BAAI/bge-small-en-v1.5"
    batch_size: int = 500          # raw items per transaction
    analyst_url: str | None = None  # POST /rebuild after a run (failure is logged, not fatal)
    agentops_url: str | None = None  # POST /drift after a run
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
