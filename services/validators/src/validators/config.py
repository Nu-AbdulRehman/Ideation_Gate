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
    analyst_url: str
    scorer_url: str
    tools_url: str
    effort_config: Path
    components_prompt: Path
    rubric_version: int  # all six rubrics are @v<N>; a new rubric version is a new deploy
    search_k: int
    timeout_s: float
    agent_model: str
    duplicate_cosine: float = 0.75  # M7's competitor_cosine (config/analyst.yaml)
    deadline_s: float = 120.0  # one whole /score/{scorer} request (CLAUDE.md §1.10)


def _competitor_cosine(path: Path) -> float:
    """One number for "a product this similar is a competitor", shared with M7."""
    return float(yaml.safe_load(path.read_text(encoding="utf-8"))["competitor_cosine"])


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        kb_url=env("KB_URL", "http://kb:8000"),
        analyst_url=env("ANALYST_URL", "http://analyst:8000"),
        scorer_url=env("SCORER_URL", "http://scorer:8000"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        effort_config=Path(env("EFFORT_CONFIG") or _repo_file("config/effort.yaml")),
        components_prompt=Path(
            env("COMPONENTS_PROMPT") or _repo_file("prompts/components@v1.yaml")),
        rubric_version=int(env("RUBRIC_VERSION", "1")),
        search_k=int(env("SEARCH_K", "8")),
        timeout_s=float(env("VALIDATORS_TIMEOUT_S", "30")),
        agent_model=env("AGENT_MODEL", "openai/gpt-oss-120b"),
        duplicate_cosine=_competitor_cosine(
            Path(env("ANALYST_CONFIG") or _repo_file("config/analyst.yaml"))),
        deadline_s=float(env("VALIDATORS_DEADLINE_S", "120")),
    )
