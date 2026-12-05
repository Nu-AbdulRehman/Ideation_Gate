from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from validators.config import Settings
from validators.main import create_app

REPO = Path(__file__).resolve().parents[3]
E = [f"card_{c * 8}#c0" for c in "abcdef"]


def settings() -> Settings:
    return Settings(kb_url="http://kb", analyst_url="http://analyst", scorer_url="http://scorer",
                    tools_url="http://tools", effort_config=REPO / "config" / "effort.yaml",
                    components_prompt=REPO / "prompts" / "components@v1.yaml", rubric_version=1,
                    search_k=8, timeout_s=5.0, agent_model="openai/gpt-oss-120b")


class Fakes:
    """Stands in for kb, analyst, scorer and tools. Records every request by service."""

    def __init__(self) -> None:
        self.calls: dict[str, list[Any]] = {"kb": [], "analyst": [], "scorer": [], "tools": []}
        self.down: set[str] = set()
        self.search_items: dict[str, list[dict[str, Any]]] = {
            "default": [item(E[0], "hackernews", "I lose hours booking lab gear"),
                        item(E[1], "github", "no calendar for shared lab equipment")],
            "complaint": [item(E[1], "github", "no calendar for shared lab equipment")],
        }
        self.analyst: dict[str, Any] = {
            "n_sources": 2, "n_platforms": 2, "trend_growth": 0.3, "niche_label": "rising",
            "n_competitors": 1, "max_similarity": 0.8,
            "nearest_product": {"card_id": "card_99999999", "name": "LabBook",
                                "cosine": 0.8, "customer": "university lab managers"}}
        self.scorer_answer: Callable[[dict[str, Any]], dict[str, Any]] = default_score
        self.llm_content = json.dumps({"components": [{"name": "booking UI", "size": "M"},
                                                      {"name": "calendar sync", "size": "L"}]})
        self.llm_queue: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        host, path = req.url.host, req.url.path
        body = json.loads(req.content) if req.content else {}
        name = {"kb": "kb", "analyst": "analyst", "scorer": "scorer", "tools": "tools"}[host]
        self.calls[name].append((path, body))
        if name in self.down:
            return httpx.Response(503, json={"error": "down"})
        if name == "kb":
            kind = (body.get("filters") or {}).get("kind")
            return httpx.Response(200, json={"items": self.search_items[
                "complaint" if kind == ["complaint"] else "default"]})
        if name == "analyst":
            return httpx.Response(200, json=self.analyst)
        if name == "scorer":
            return httpx.Response(200, json=self.scorer_answer(body))
        content = self.llm_queue.pop(0) if self.llm_queue else self.llm_content
        return httpx.Response(200, json={"model": "m", "content": content, "tokens_in": 1,
                                         "tokens_out": 1, "cost_usd": 0, "latency_ms": 1})


def item(eid: str, source: str, quote: str) -> dict[str, Any]:
    return {"evidence_id": eid, "card_id": eid.split("#")[0], "quote": quote, "source": source,
            "url": "http://example.com/x", "retrieved_at": "2026-12-05T00:00:00Z"}


def default_score(body: dict[str, Any]) -> dict[str, Any]:
    return {"dimension": body["dimension"], "score": 3.0, "confidence": 0.8,
            "evidence_ids": [body["evidence"][0]["id"]], "features": {}, "reason": "ok",
            "rubric_version": body["rubric_version"], "model": "scorer-lora"}


PROFILE = {"skills": ["python"], "hours_per_week": 10, "weeks_available": 10, "team_size": 2,
           "compute": "laptop", "goal": "portfolio", "interests": ["education"]}


def request(**kw: Any) -> dict[str, Any]:
    base = {"idea": {"title": "LabSlot", "summary": "Books shared lab instruments"},
            "profile": PROFILE, "customer": "university lab managers", "run_id": "run1",
            "step_id": 3}
    return {**base, **kw}


@pytest.fixture
def fakes() -> Fakes:
    return Fakes()


@pytest.fixture
def client(fakes: Fakes) -> TestClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(fakes))
    return TestClient(create_app(settings(), http))
