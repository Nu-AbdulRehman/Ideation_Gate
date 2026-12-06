from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml


def _repo_file(name: str) -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / name).is_file():
            return parent / name
    return Path(name)


@dataclass(frozen=True)
class Settings:
    kb_url: str
    tools_url: str
    sources_config: Path  # injection_patterns, the same list M5's sanitiser uses
    budgets_config: Path
    claim_prompt: Path
    agent_model: str
    timeout_s: float


def _agent_model(path: Path) -> str:
    """The `agents` role's primary model in config/models.yaml (§3)."""
    role = yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]["agents"]
    return str(role["primary"]).split(":", 1)[1]


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        kb_url=env("KB_URL", "http://kb:8000"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        sources_config=Path(env("SOURCES_CONFIG") or _repo_file("config/sources.yaml")),
        budgets_config=Path(env("BUDGETS_CONFIG") or _repo_file("config/budgets.yaml")),
        claim_prompt=Path(env("CLAIM_PROMPT") or _repo_file("prompts/claim_check@v1.yaml")),
        agent_model=env("AGENT_MODEL")
        or _agent_model(Path(env("MODELS_CONFIG") or _repo_file("config/models.yaml"))),
        timeout_s=float(env("CRITIC_TIMEOUT_S", "30")),
    )
