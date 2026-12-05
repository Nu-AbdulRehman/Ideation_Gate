"""The only environment reader in this service (CLAUDE.md §3)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    config_path: str


def load_settings() -> Settings:
    # Path of the mounted `verdict-config` ConfigMap; not an address, so a default is fine.
    return Settings(config_path=os.environ.get("VERDICT_CONFIG_PATH", "/etc/verdict/verdict.yaml"))
