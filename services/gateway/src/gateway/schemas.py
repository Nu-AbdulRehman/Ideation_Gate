"""Public request bodies of the gateway (G§3, M1 design §3). Shared records (profile,
verdict, ...) are imported from libs/contracts, never redefined here."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from contracts import Dimension


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Credentials(_In):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class ValidateIn(_In):
    idea_text: str | None = Field(default=None, min_length=10, max_length=2000)
    idea_id: str | None = Field(default=None, pattern=r"^idea_[0-9a-f]{1,32}$")


class DiscoverIn(_In):
    niche: str | None = Field(default=None, max_length=200)
    count: int = Field(default=5, ge=1, le=10)


class AnswerIn(_In):
    question_id: str = Field(min_length=1, max_length=64)
    answer: str = Field(min_length=1, max_length=1000)


class ApproveIn(_In):
    approval_id: str = Field(min_length=1, max_length=64)
    decision: Literal["approve", "decline"]


class ChallengeIn(_In):
    version: int = Field(ge=1)
    dimension: Dimension
    claim_index: int = Field(ge=0, le=50)


class WhatIfIn(_In):
    version: int = Field(ge=1)
    change_index: int = Field(ge=0, le=20)
