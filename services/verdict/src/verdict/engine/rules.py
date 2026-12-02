"""Loading and validating `config/verdict.yaml` (the ConfigMap). Every tunable lives here."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from verdict.schemas import DIMENSIONS, Dimension, Goal

HUNDRED = Decimal(100)


class ConfigError(ValueError):
    """The verdict config is missing or invalid; /ready reports it."""


class _Cfg(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ThresholdRules(_Cfg):
    T_go: Decimal
    T_no: Decimal
    floor: Decimal = Field(ge=0, le=5)
    floor_dims: tuple[Dimension, ...]

    @model_validator(mode="after")
    def _ordered(self) -> ThresholdRules:
        if not Decimal(0) <= self.T_no <= self.T_go <= HUNDRED:
            raise ValueError("need 0 <= T_no <= T_go <= 100")
        return self


class ConfidenceRules(_Cfg):
    cutoff: Decimal = Field(ge=0, le=1)
    w_mean: Decimal = Field(ge=0, le=1)
    w_sources: Decimal = Field(ge=0, le=1)
    sources_full: int = Field(gt=0)

    @model_validator(mode="after")
    def _weights_sum_to_one(self) -> ConfidenceRules:
        if self.w_mean + self.w_sources != 1:
            raise ValueError("confidence w_mean + w_sources must equal 1")
        return self


class EvidenceGateRules(_Cfg):
    min_sources: int = Field(ge=1)
    min_platforms: int = Field(ge=1)


class DuplicateGateRules(_Cfg):
    min_differentiation: Decimal = Field(ge=0, le=5)


class ChallengeRules(_Cfg):
    score_penalty: Decimal = Field(gt=0)
    max_penalty: Decimal = Field(gt=0)
    conf_penalty: Decimal = Field(ge=0, le=1)


class SensitivityRules(_Cfg):
    weight_delta: Decimal = Field(gt=0, lt=1)
    score_delta: Decimal = Field(gt=0, le=5)


class WhatIfRules(_Cfg):
    step: Decimal = Field(gt=0)
    max_raise: Decimal = Field(gt=0, le=5)
    max_results: int = Field(ge=1)


class VerdictConfig(_Cfg):
    engine_version: str = Field(min_length=1)
    weights_version: str = Field(min_length=1)
    presets: dict[Goal, tuple[Decimal, ...]]
    thresholds: ThresholdRules
    confidence: ConfidenceRules
    evidence_gate: EvidenceGateRules
    duplicate_gate: DuplicateGateRules
    blocker_flags: tuple[str, ...]
    challenge: ChallengeRules
    sensitivity: SensitivityRules
    whatif: WhatIfRules

    @field_validator("presets")
    @classmethod
    def _presets_valid(cls, v: dict[Goal, tuple[Decimal, ...]]) -> dict[Goal, tuple[Decimal, ...]]:
        for goal in ("startup", "portfolio", "course_project"):
            if goal not in v:
                raise ValueError(f"missing weight preset for goal {goal!r}")
        for goal, weights in v.items():
            if len(weights) != len(DIMENSIONS):
                raise ValueError(f"preset {goal!r} needs {len(DIMENSIONS)} weights")
            if any(w < 0 for w in weights):
                raise ValueError(f"preset {goal!r} has a negative weight")
            if sum(weights) != HUNDRED:
                raise ValueError(f"preset {goal!r} weights sum to {sum(weights)}, not 100")
        return v

    @model_validator(mode="after")
    def _perturbed_weights_stay_valid(self) -> VerdictConfig:
        # Sensitivity scales one weight by (1 + weight_delta) and takes the difference from the
        # others; above 100 the others would go negative.
        top = max(max(ws) for ws in self.presets.values())
        if top * (1 + self.sensitivity.weight_delta) > HUNDRED:
            raise ValueError(
                f"a weight of {top} x (1 + {self.sensitivity.weight_delta}) is over 100; "
                "lower the weight or sensitivity.weight_delta"
            )
        return self

    def weights_for(self, goal: Goal) -> dict[Dimension, Decimal]:
        return dict(zip(DIMENSIONS, self.presets[goal], strict=True))


def _exact(value: Any) -> Any:
    """YAML floats become strings so Decimal gets 0.7, not 0.6999999999999999556."""
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, dict):
        return {k: _exact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_exact(v) for v in value]
    return value


def parse_config(raw: Any) -> VerdictConfig:
    try:
        return VerdictConfig.model_validate(_exact(raw))
    except ValidationError as exc:
        raise ConfigError(f"invalid verdict config: {exc.error_count()} error(s): {exc}") from exc


def load_config(path: str | Path) -> VerdictConfig:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read verdict config at {path}: {exc}") from exc
    return parse_config(raw)
