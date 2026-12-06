"""The only environment reader in the tools service (CLAUDE.md §3)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    redis_url: str
    sources_config: Path = Path("/etc/ideagate/sources.yaml")
    models_config: Path = Path("/etc/ideagate/models.yaml")
    budgets_config: Path = Path("/etc/ideagate/budgets.yaml")
    agentops_url: str | None = None
    log_level: str = "INFO"
    # Secret source-keys / llm-keys, mounted only into this pod (CLAUDE.md §1.1, §1.7).
    github_token: SecretStr | None = None
    producthunt_token: SecretStr | None = None
    reddit_token: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None

    def credential(self, name: str | None) -> str | None:
        secret = getattr(self, name.lower(), None) if name else None
        return secret.get_secret_value() if isinstance(secret, SecretStr) else None


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a mapping")
    return data


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
