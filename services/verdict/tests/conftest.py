from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from verdict.engine import VerdictConfig, load_config, parse_config
from verdict.schemas import DIMENSIONS, VerdictInput

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"

# D§5.4 worked example (portfolio goal).
WORKED = {
    "demand_pain": 3.5,
    "competition": 2.0,
    "differentiation": 3.0,
    "feasibility": 4.0,
    "risk": 3.5,
    "learning": 4.5,
}


@pytest.fixture(scope="session")
def cfg() -> VerdictConfig:
    return load_config(CONFIG_PATH)


def raw_config() -> dict[str, Any]:
    data = yaml.safe_load(CONFIG_PATH.read_text())
    assert isinstance(data, dict)
    return data


def config_with(**overrides: Any) -> VerdictConfig:
    """Repo config with top-level sections merged: config_with(confidence={"w_mean": 0.5})."""
    raw = raw_config()
    for key, val in overrides.items():
        raw[key] = {**raw[key], **val} if isinstance(val, dict) else val
    return parse_config(raw)


def make_input(
    scores: dict[str, float | None] | None = None,
    conf: dict[str, float] | float = 0.8,
    goal: str = "portfolio",
    **features: Any,
) -> VerdictInput:
    scores = {**WORKED, **(scores or {})}
    confs = conf if isinstance(conf, dict) else {}
    default_conf = conf if isinstance(conf, float) else 0.8
    feats: dict[str, Any] = {
        "n_sources": 5,
        "n_platforms": 3,
        "effort_hours": 100,
        "available_hours": 240,
    }
    feats.update(features)
    return VerdictInput.model_validate(
        {
            "idea_id": "idea_5",
            "version": 1,
            "run_id": "run_90",
            "rubrics_version": "r1",
            "profile": {"goal": goal, "hours_per_week": 10, "weeks_available": 12, "team_size": 2},
            "features": feats,
            "scores": [
                {
                    "dimension": d,
                    "score": scores[d],
                    "confidence": confs.get(d, default_conf),
                    "evidence_ids": [] if scores[d] is None else [f"card_{i}#c0"],
                    "rubric_version": f"{d}@v1",
                    "model": "scorer-lora@v1",
                }
                for i, d in enumerate(DIMENSIONS)
            ],
        }
    )


def worked_input() -> VerdictInput:
    # Competition least confident, so the score +/-1 run moves the weak dimension.
    return make_input(conf={**dict.fromkeys(DIMENSIONS, 0.8), "competition": 0.6})
