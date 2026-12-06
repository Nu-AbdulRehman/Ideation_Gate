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
    wait_timeout_s: float = 900.0
    scout_estimate_pages: int = 6
    max_questions: int = 2
    max_budget_extensions: int = 2


def load_settings() -> Settings:
    env = os.environ.get
    tun = yaml.safe_load(Path(
        env("ORCHESTRATOR_CONFIG") or _repo_file("config/orchestrator.yaml")
    ).read_text(encoding="utf-8"))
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
        timeouts={k: float(v) for k, v in tun["timeouts_s"].items()},
        wait_timeout_s=float(tun["wait_timeout_s"]),
        scout_estimate_pages=int(tun["scout_estimate_pages"]),
        max_questions=int(tun["max_questions"]),
        max_budget_extensions=int(tun["max_budget_extensions"]),
    )
