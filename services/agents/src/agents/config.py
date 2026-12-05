from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _repo_path(name: str) -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / name).exists():
            return parent / name
    return Path(name)


@dataclass(frozen=True)
class Settings:
    kb_url: str
    tools_url: str
    prompts_dir: Path
    effort_config: Path
    agent_model: str
    timeout_s: float
    max_ideas: int  # per round (M8 design §3)
    dup_similarity: float  # "renamed copy" line: cosine to an existing product
    effort_slack: float  # an idea may need up to this many times the available hours


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        kb_url=env("KB_URL", "http://kb:8000"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        prompts_dir=Path(env("PROMPTS_DIR") or _repo_path("prompts")),
        effort_config=Path(env("EFFORT_CONFIG") or _repo_path("config/effort.yaml")),
        agent_model=env("AGENT_MODEL", "openai/gpt-oss-120b"),
        timeout_s=float(env("AGENTS_TIMEOUT_S", "60")),
        max_ideas=int(env("MAX_IDEAS", "6")),
        dup_similarity=float(env("DUP_SIMILARITY", "0.85")),
        effort_slack=float(env("EFFORT_SLACK", "1.2")),
    )
