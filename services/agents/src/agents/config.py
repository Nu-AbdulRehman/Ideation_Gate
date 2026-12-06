from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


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
    copy_without_customer: float = 0.92  # the copy line when the product has no customer
    fallback_model: str | None = None  # second hosted model when the first gives no usable answer
    max_objections: int = 3
    prompts: dict[str, str] = field(default_factory=lambda: {
        "ideator": "ideator@v2", "gap_analyst": "gap_analyst@v1", "skeptic": "skeptic@v1"})


def _roles(path: Path) -> tuple[str, str]:
    """(agents primary, cheap primary) hosted model ids from config/models.yaml (§3). M5 serves
    only hosted models, so the cheap model is the fallback for a failing agent turn."""
    roles = yaml.safe_load(path.read_text(encoding="utf-8"))["roles"]
    return (str(roles["agents"]["primary"]).split(":", 1)[1],
            str(roles["cheap"]["primary"]).split(":", 1)[1])


def load_settings() -> Settings:
    env = os.environ.get
    tun = yaml.safe_load(Path(env("AGENTS_CONFIG") or _repo_path("config/agents.yaml"))
                         .read_text(encoding="utf-8"))
    primary, cheap = _roles(Path(env("MODELS_CONFIG") or _repo_path("config/models.yaml")))
    return Settings(
        kb_url=env("KB_URL", "http://kb:8000"),
        tools_url=env("TOOLS_URL", "http://tools:8000"),
        prompts_dir=Path(env("PROMPTS_DIR") or _repo_path("prompts")),
        effort_config=Path(env("EFFORT_CONFIG") or _repo_path("config/effort.yaml")),
        agent_model=env("AGENT_MODEL") or primary,
        fallback_model=env("AGENT_FALLBACK_MODEL") or cheap,
        timeout_s=float(env("AGENTS_TIMEOUT_S", "60")),
        max_ideas=int(tun["max_ideas"]),
        dup_similarity=float(tun["dup_similarity"]),
        effort_slack=float(tun["effort_slack"]),
        copy_without_customer=float(tun["copy_without_customer"]),
        max_objections=int(tun["max_objections"]),
        prompts={str(k): str(v) for k, v in tun["prompts"].items()},
    )
