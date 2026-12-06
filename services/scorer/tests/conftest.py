from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from scorer.backends import BackendError
from scorer.config import Settings
from scorer.main import create_app

REPO = Path(__file__).resolve().parents[3]
EV1, EV2 = "card_aaaaaaaa#c0", "card_bbbbbbbb#c1"


class FakeBackend:
    """Returns queued answers (str) or raises queued BackendError; records every call."""

    name = "fake:scorer-lora"

    def __init__(self, answers: list[str | Exception]) -> None:
        self.answers = list(answers)
        self.calls: list[list[dict[str, str]]] = []
        self.warmed = 0
        self.up = True
        self.delay = 0.0

    async def generate(self, messages: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        self.calls.append(messages)
        if self.delay:
            await asyncio.sleep(self.delay)
        item = self.answers.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def warm_up(self) -> None:
        if not self.up:
            raise BackendError("down")
        self.warmed += 1

    async def ping(self) -> None:
        if not self.up:
            raise BackendError("down")


def good(score: float | None = 3.0, ids: list[str] | None = None, conf: float = 0.8) -> str:
    return json.dumps({"score": score, "confidence": conf,
                       "evidence_ids": [EV1] if ids is None else ids, "reason": f"cites {EV1}"})


def make_settings() -> Settings:
    return Settings(backend="ollama", ollama_url="http://x", ollama_model="scorer-lora",
                    gguf_path="", tools_url="http://tools", rubrics_dir=REPO / "rubrics",
                    timeout_s=5.0, fallback_model="openai/gpt-oss-120b")


class Hosted:
    """Stands in for M5 POST /llm."""

    def __init__(self, content: str | None = None, status: int = 200) -> None:
        self.content, self.status, self.requests = content, status, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":  # M5 /health, used by /ready
            return httpx.Response(self.status, json={"status": "ok"})
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "upstream_error"})
        return httpx.Response(200, json={"model": "openai/gpt-oss-120b", "content": self.content,
                                         "tokens_in": 1, "tokens_out": 1, "cost_usd": 0,
                                         "latency_ms": 1})


def body(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dimension": "demand_pain", "rubric_version": "demand_pain@v1",
        "idea": {"title": "LabSlot", "summary": "Books shared lab instruments"},
        "features": {"n_sources": 2},
        "evidence": [{"id": EV1, "source": "hackernews", "quote": "we lose hours booking"},
                     {"id": EV2, "source": "github", "quote": "no calendar for lab gear"}],
        "run_id": "run1",
    }
    return {**base, **kw}


@pytest.fixture
def make():
    def factory(answers: list[str | Exception], hosted: Hosted | None = None):
        be = FakeBackend(answers)
        h = hosted or Hosted(good(2.0))
        client = httpx.AsyncClient(transport=httpx.MockTransport(h))
        return TestClient(create_app(make_settings(), be, client)), be, h

    return factory


__all__ = ["BackendError"]
