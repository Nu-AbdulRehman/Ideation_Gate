from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from critic.config import Settings
from critic.main import create_app
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
E1, E2, FAKE = "card_aaaaaaaa#c0", "card_bbbbbbbb#c1", "card_cccccccc#c2"


def settings() -> Settings:
    return Settings(kb_url="http://kb", tools_url="http://tools",
                    sources_config=REPO / "config" / "sources.yaml",
                    budgets_config=REPO / "config" / "budgets.yaml",
                    claim_prompt=REPO / "prompts" / "claim_check@v1.yaml",
                    agent_model="openai/gpt-oss-120b", timeout_s=5.0)


class Fakes:
    def __init__(self) -> None:
        self.kb_quotes = {E1: "I lose hours booking lab gear", E2: "no calendar for lab equipment"}
        self.answers: list[str] = []
        self.llm_calls: list[dict[str, Any]] = []
        self.down: set[str] = set()
        self.limited = 0  # this many /llm calls answer 429 first (M5's rate limit)
        self.retry_after = "7"

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        if req.url.host in self.down:
            return httpx.Response(503, json={})
        if req.url.host == "kb":
            items = [{"evidence_id": i, "quote": self.kb_quotes[i]}
                     for i in body["ids"] if i in self.kb_quotes]
            return httpx.Response(200, json={"items": items, "missing": []})
        self.llm_calls.append(body)
        if self.limited:
            self.limited -= 1
            return httpx.Response(429, headers={"Retry-After": self.retry_after},
                                  json={"error": "rate_limited"})
        content = self.answers.pop(0)
        return httpx.Response(200, json={"model": "m", "content": content, "tokens_in": 1,
                                         "tokens_out": 1, "cost_usd": 0, "latency_ms": 1})


def verdict(v: str, used: list[str], reason: str = "r") -> str:
    return json.dumps({"verdict": v, "quote_ids_used": used, "reason": reason})


@pytest.fixture
def fakes() -> Fakes:
    return Fakes()


@pytest.fixture
def client(fakes: Fakes) -> TestClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(fakes))
    app = create_app(settings(), http)
    app.state.slept = []

    async def no_wait(s: float) -> None:  # record the wait instead of sleeping (G§7)
        app.state.slept.append(s)
    app.state.checker.sleep = no_wait
    return TestClient(app)
