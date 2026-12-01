"""The only environment reader in the gateway (CLAUDE.md §3). Service addresses, versions
and rate limits come from the ConfigMap; the DSN and JWT secret from Secrets."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_database_url: SecretStr
    redis_url: str
    jwt_secret: SecretStr
    orchestrator_url: str
    critic_url: str
    # Versions that key the verdict cache (CLAUDE.md §1.11); set from the ConfigMap.
    rubric_set_version: str
    weights_version: str
    engine_version: str
    # Requests per minute (ConfigMap `gateway-config`).
    rate_user_per_min: int
    rate_ip_per_min: int
    rate_runs_per_min: int
    sse_max_seconds: int = 900
    session_hours: int = 24
    cookie_secure: bool = True  # compose over plain http sets false
    log_level: str = "INFO"
    agentops_url: str | None = None
    migrations_dir: Path = Path(__file__).resolve().parents[2] / "migrations"

    @field_validator("jwt_secret")
    @classmethod
    def _long_secret(cls, v: SecretStr) -> SecretStr:
        # HS256 needs >= 32 bytes of key (RFC 7518 §3.2); refuse to start with less.
        if len(v.get_secret_value().encode()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 bytes")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # fields come from the environment
