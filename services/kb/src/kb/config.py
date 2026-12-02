"""The only environment reader in the kb service (CLAUDE.md §3)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    kb_database_url: str
    redis_url: str
    model_cache: Path = Path("/opt/models")  # baked into the image: no internet at runtime
    embed_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    candidates: int = 50        # per retriever, before fusion
    rerank_top: int = 30        # fused candidates the cross-encoder re-scores
    search_cache_seconds: int = 86400
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
