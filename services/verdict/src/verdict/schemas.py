"""Request and response models for M11 (G§2.2, G§2.3).

The shared records (DimensionScore and the Dimension/Goal/VerdictLabel/Stability/GateStatus
types) come from `libs/contracts` (CLAUDE.md §3). `Verdict` here is M11's full response: it
keeps the shared `contracts.Verdict` fields with the same names and adds typed details (G§1
allows additions); `tests/test_api.py` checks every response validates as `contracts.Verdict`.
"""

from __future__ import annotations

from contracts import DIMENSIONS as DIMENSIONS
from contracts import Dimension as Dimension
from contracts import DimensionScore as DimensionScore
from contracts import GateStatus as GateStatus
from contracts import Goal as Goal
from contracts import Stability as Stability
from contracts import VerdictLabel as VerdictLabel
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Request size caps: generous for real runs, but a request can't make the engine loop forever.
MAX_IDS = 100
MAX_ITEMS = 50


class _In(BaseModel):
    # Upstream may add fields (G§1: field lists are minimums), so extras are ignored.
    model_config = ConfigDict(frozen=True, extra="ignore", allow_inf_nan=False)


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------- inputs ----------


class Profile(_In):
    goal: Goal
    hours_per_week: float = Field(ge=0)
    weeks_available: float = Field(ge=0)
    team_size: int = Field(ge=1)


class RiskFlag(_In):
    flag: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1, max_length=MAX_IDS)
    note: str = ""


class DuplicateCandidate(_In):
    product_name: str = Field(min_length=1)
    card_id: str = Field(min_length=1)
    similarity: float = Field(ge=0, le=1)
    same_customer: bool


class Features(_In):
    """Numbers computed in code by M9 from the knowledge base (design §6)."""

    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)
    effort_hours: float = Field(ge=0)
    available_hours: float = Field(ge=0)
    risk_flags: list[RiskFlag] = Field(default_factory=list, max_length=MAX_ITEMS)
    duplicate_candidate: DuplicateCandidate | None = None


class VerdictInput(_In):
    idea_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    run_id: str = Field(min_length=1)
    profile: Profile
    scores: list[DimensionScore]
    features: Features
    rubrics_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one_score_per_dimension(self) -> VerdictInput:
        seen = [s.dimension for s in self.scores]
        if sorted(seen) != sorted(DIMENSIONS):
            raise ValueError(
                f"scores must hold each of {list(DIMENSIONS)} exactly once; got {seen}"
            )
        return self

    def score_map(self) -> dict[Dimension, DimensionScore]:
        return {s.dimension: s for s in self.scores}

    def with_scores(self, updates: dict[Dimension, DimensionScore]) -> VerdictInput:
        merged = self.score_map() | updates
        return self.model_copy(update={"scores": [merged[d] for d in DIMENSIONS]})


class ScoreChange(_In):
    dimension: Dimension
    score: float = Field(ge=0, le=5)


class WhatIfRequest(_In):
    verdict_input: VerdictInput
    change: ScoreChange


class Objection(_In):
    objection_id: str = Field(min_length=1)
    dimension: Dimension
    # Only objections the critic (M12) accepted as evidence-backed reach the engine (D§5.3).
    evidence_ids: list[str] = Field(min_length=1, max_length=MAX_IDS)
    claim: str = ""


class ChallengeRequest(_In):
    verdict_input: VerdictInput
    accepted_objections: list[Objection] = Field(max_length=MAX_ITEMS)


# ---------- outputs ----------


class Gates(_Out):
    evidence: GateStatus
    feasibility: GateStatus
    risk: GateStatus
    duplicate: GateStatus


class Thresholds(_Out):
    T_go: float
    T_no: float
    floor: float


class Flip(_Out):
    change: str
    score: float | None  # null when the changed input fails a gate (no score, like the verdict)
    verdict: VerdictLabel


class Sensitivity(_Out):
    runs: int
    flipped: int
    flips: list[Flip]


class RaisedScore(_Out):
    dimension: Dimension
    from_score: float
    to_score: float


class WhatIfOption(_Out):
    # Numbers only; M3 maps each dimension to advice text ("narrow the segment") from the agents.
    change: str
    changes: list[RaisedScore]
    total_raise: float
    new_score: float
    new_verdict: VerdictLabel
    stable: bool


class Versions(_Out):
    engine: str
    rubrics: str
    profile_weights: str


class Verdict(_Out):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictLabel
    stability: Stability | None  # null when a gate or low confidence decided (no sensitivity run)
    score: float | None  # null when a gate failed: only an idea that passes every gate is scored
    confidence: float
    gates: Gates
    gate_details: dict[str, str]
    missing: str | None  # what was missing, for INSUFFICIENT_EVIDENCE (U10)
    weights: dict[str, float]
    thresholds: Thresholds
    scores: list[DimensionScore]
    abstained: list[Dimension]
    weakest_dimension: Dimension | None
    floor_breaches: list[Dimension]
    what_would_make_go: list[WhatIfOption]
    what_would_make_go_note: str | None
    sensitivity: Sensitivity
    versions: Versions


class IgnoredObjection(_Out):
    objection_id: str
    reason: str


class ChallengeResult(_Out):
    verdict: Verdict
    applied: list[str]
    ignored: list[IgnoredObjection]
