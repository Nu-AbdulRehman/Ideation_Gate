from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _repo_file(name: str) -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / name).is_file():
            return parent / name
    return Path(name)


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    validators_url: str
    verdict_url: str
    critic_url: str
    kb_url: str
    tools_url: str
    scouts_url: str
    analyst_url: str
    agents_url: str
    agentops_url: str | None
    budgets_config: Path
    verdict_config: Path
    intake_prompt: Path
    rubric_set_version: str
    agent_model: str
    timeouts: dict[str, float]  # seconds, per M3 design §8


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        database_url=env("APP_DATABASE_URL", ""),
        redis_url=env("REDIS_URL", "redis://redis:6379/0"),
        validators_url=env("VALIDATORS_URL", "http://validators:8000"),
        verdict_url=env("VERDICT_URL", "http://verdict:8000"),
        critic_url=env("CRITIC_URL", "http://critic:8000"),
        kb_url=env("KB_URL", "http://kb:8000"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        scouts_url=env("SCOUTS_URL", "http://scouts:8000"),
        analyst_url=env("ANALYST_URL", "http://analyst:8000"),
        agents_url=env("AGENTS_URL", "http://agents:8000"),
        agentops_url=env("AGENTOPS_URL"),
        budgets_config=Path(env("BUDGETS_CONFIG") or _repo_file("config/budgets.yaml")),
        verdict_config=Path(env("VERDICT_CONFIG_PATH") or _repo_file("config/verdict.yaml")),
        intake_prompt=Path(env("INTAKE_PROMPT") or _repo_file("prompts/intake@v1.yaml")),
        rubric_set_version=env("RUBRIC_SET_VERSION", "r1"),
        agent_model=env("AGENT_MODEL", "openai/gpt-oss-120b"),
        timeouts={"scorer": 60.0, "llm": 60.0, "search": 5.0, "verdict": 5.0, "scout": 60.0,
                  "default": 30.0},
    )
