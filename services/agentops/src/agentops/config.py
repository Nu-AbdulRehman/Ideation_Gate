"""The only environment reader in the agentops service (CLAUDE.md §3)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_database_url: str
    traces_dir: Path = Path("/data/traces")      # PVC: traces/YYYY-MM-DD.jsonl
    reports_dir: Path = Path("/data/reports")    # PVC: drift/<date>.md
    registry_root: Path = Path("/app/registry")  # holds prompts/ and rubrics/
    kb_url: str | None = None
    trace_days: int = 7  # how many daily files a run lookup or summary scans
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
