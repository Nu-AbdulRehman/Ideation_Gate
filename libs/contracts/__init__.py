"""Shared contracts (G§2, G§3). Each record is defined exactly once, here (CLAUDE.md §3).

Field lists follow G§2.1 to G§2.3; extra fields are allowed additions (G§1). Every module
imports these models and validates its inputs and outputs against them.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
DIMENSIONS: tuple[Dimension, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)
Source = Literal["hackernews", "github", "producthunt", "reddit"]
Compute = Literal["laptop", "free_gpu", "paid"]
Goal = Literal["startup", "portfolio", "course_project"]
VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]
GateStatus = Literal["pass", "fail"]
TraceKind = Literal["tool_call", "llm_call", "decision"]


class Contract(BaseModel):
    # Upstream may add fields (G§1: field lists are minimums), so extras are ignored, not lost.
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


# ---------- G§2.1 ----------


class IdeaCard(Contract):
    id: str = Field(pattern=r"^card_[0-9a-f]{8,}$")
    name: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=1000)
    problem: str = Field(default="", max_length=2000)
    customer: str = Field(default="", max_length=500)
    niche_tags: list[str] = Field(default_factory=list, max_length=30)
    stage: str = "unknown"
    funding_usd: int | None = Field(default=None, ge=0)
    source: Source
    url: str = Field(min_length=8, max_length=2000)
    published_at: date | None = None
    fetched_at: datetime
    text: str = Field(default="", max_length=20000)
    # additions (G§1)
    is_product: bool = False
    is_complaint: bool = False
    niche_id: int | None = None


class StudentProfile(Contract):
    user_id: str
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: float = Field(ge=0, le=104)
    team_size: int = Field(ge=1, le=10)
    compute: Compute
    goal: Goal
    interests: list[str] = Field(default_factory=list, max_length=50)
    version: int = Field(default=1, ge=1)


# ---------- G§2.2 ----------


class EvidenceItem(Contract):
    evidence_id: str = Field(pattern=r"^card_[0-9a-f]{8,}#c\d+$")
    card_id: str
    quote: str = Field(max_length=2000)
    source: Source
    url: str
    retrieved_at: datetime
    score: float | None = None  # retrieval score, addition (G§1)

    @model_validator(mode="after")
    def _id_matches_card(self) -> EvidenceItem:
        if self.evidence_id.split("#", 1)[0] != self.card_id:
            raise ValueError("evidence_id must start with its card_id")
        return self


class DimensionScore(Contract):
    dimension: Dimension
    score: float | None = Field(default=None, ge=0, le=5)  # null = abstained (D§4 M9)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)
    # Lists of strings too: skills_to_learn, components, regulated_keyword_hits (G§10 features).
    features: dict[str, float | int | str | bool | list[str] | None] = Field(
        default_factory=dict)
    reason: str = ""
    rubric_version: str
    model: str

    @model_validator(mode="after")
    def _score_needs_evidence(self) -> DimensionScore:
        # CLAUDE.md §1.4: no score without evidence ids; a scorer that can't cite abstains.
        if self.score is not None and not self.evidence_ids:
            raise ValueError(f"{self.dimension}: a score needs evidence_ids, else abstain")
        return self


# ---------- G§2.3 ----------


class Verdict(Contract):
    idea_id: str
    version: int = Field(ge=1)
    run_id: str
    verdict: VerdictLabel
    # null when a gate or low confidence decided: no sensitivity run, so no stability (M11).
    stability: Stability | None
    score: float | None
    confidence: float = Field(ge=0, le=1)
    gates: dict[str, GateStatus]
    weights: dict[str, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    weakest_dimension: str | None = None
    what_would_make_go: list[dict[str, Any]] = Field(default_factory=list)
    sensitivity: dict[str, Any] = Field(default_factory=dict)
    versions: dict[str, str]


class TraceRecord(Contract):
    run_id: str = Field(min_length=1, max_length=100)
    step_id: int = Field(ge=0)
    parent_step: int | None = None
    agent: str = Field(max_length=100)
    kind: TraceKind
    tool: str | None = None
    input: Any = None
    output: Any = None
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    latency_ms: float = Field(default=0.0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: datetime
    # additions (M13 design §2)
    provider: str | None = None
    fallback: bool = False
    prompt_version: str | None = None
    rubric_version: str | None = None


# ---------- G§3 internal endpoints owned by Member 1 ----------


class FetchRequest(Contract):
    url: str = Field(min_length=8, max_length=2000)
    method: Literal["GET", "POST"] = "GET"
    params: dict[str, str | int] | None = None
    json_body: dict[str, Any] | None = None
    source: Source
    run_id: str | None = None
    step_id: int | None = Field(default=None, ge=0)  # caller's step, for the trace tree
    parent_step: int | None = Field(default=None, ge=0)
    purpose: str = Field(default="scout", max_length=100)


class FetchResponse(Contract):
    status: int
    content_type: str
    body: Any  # sanitised JSON value or sanitised text
    cached: bool
    sanitised_count: int
    fetched_at: datetime


class LLMMessage(Contract):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=60000)


class LLMRequest(Contract):
    role: str = Field(max_length=50)  # agent role, e.g. "scorer", "ideator"
    model: str | None = None
    messages: list[LLMMessage] = Field(min_length=1, max_length=50)
    response_format: dict[str, Any] | None = None
    temperature: float = Field(default=0.0, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=1, le=8192)
    run_id: str | None = None
    step_id: int | None = Field(default=None, ge=0)
    parent_step: int | None = Field(default=None, ge=0)
    fallback: bool = False


class LLMResponse(Contract):
    model: str
    content: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: float


class SearchFilters(Contract):
    source: list[Source] | None = None
    niche: list[int] | None = None
    date_from: date | None = None
    date_to: date | None = None
    kind: list[Literal["product", "complaint"]] | None = None


class SearchRequest(Contract):
    query: str = Field(min_length=1, max_length=1000)
    k: int = Field(default=10, ge=1, le=50)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    rerank: bool = True


class SearchResponse(Contract):
    items: list[EvidenceItem]
    cache_hit: bool = False
    index_ver: int = 0
