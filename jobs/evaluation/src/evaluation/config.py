"""The only environment reader in the harness (CLAUDE.md §3)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    base_url: str          # the gateway, by Service DNS (CLAUDE.md §1.19)
    labelled: Path         # eval/labelled/verdict_set.jsonl
    budgets: Path          # the same budgets.yaml M3 enforces
    baseline: Path         # eval/baselines/verdict.json (absent until a measured baseline)
    out_dir: Path
    poll_s: float
    run_timeout_s: float
    max_ideas: int


def load() -> Settings:
    env = os.environ.get
    return Settings(
        base_url=env("EVAL_BASE_URL", "http://gateway:8000").rstrip("/"),
        labelled=Path(env("EVAL_LABELLED", "eval/labelled/verdict_set.jsonl")),
        budgets=Path(env("BUDGETS_CONFIG", "config/budgets.yaml")),
        baseline=Path(env("EVAL_BASELINE", "eval/baselines/verdict.json")),
        out_dir=Path(env("EVAL_OUT_DIR", "eval/results")),
        poll_s=float(env("EVAL_POLL_S", "2")),
        run_timeout_s=float(env("EVAL_RUN_TIMEOUT_S", "300")),
        max_ideas=int(env("EVAL_MAX_IDEAS", "40")),
    )
