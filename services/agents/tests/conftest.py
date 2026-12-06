from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from agents.config import Settings
from agents.main import create_app
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[3]
E1, E2, E3 = "card_aaaaaaaa#c0", "card_bbbbbbbb#c1", "card_cccccccc#c2"
PROFILE = {"skills": ["python"], "hours_per_week": 10, "weeks_available": 10, "team_size": 2,
           "compute": "laptop", "goal": "portfolio", "interests": ["education"]}
EVIDENCE = [{"id": E1, "source": "hackernews", "quote": "booking lab gear is painful"},
            {"id": E2, "source": "github", "quote": "no calendar for shared equipment"}]


def settings() -> Settings:
    return Settings(kb_url="http://kb", tools_url="http://tools", prompts_dir=REPO / "prompts",
                    effort_config=REPO / "config" / "effort.yaml", agent_model="m",
                    timeout_s=5.0, max_ideas=6, dup_similarity=0.85, effort_slack=1.2,
                    fallback_model="openai/gpt-oss-20b")


class Net:
    def __init__(self) -> None:
        self.llm: list[str] = []
        self.llm_calls: list[dict[str, Any]] = []
        self.similar: list[dict[str, Any]] = []
        self.complaints = [{"evidence_id": E1, "source": "hackernews", "quote": "q1"},
                           {"evidence_id": E2, "source": "github", "quote": "q2"}]
        self.down: set[str] = set()

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else {}
        host, path = req.url.host, req.url.path
        if host in self.down:
            return httpx.Response(503, json={})
        if host == "tools":
            self.llm_calls.append(body)
            return httpx.Response(200, json={"model": "m", "content": self.llm.pop(0),
                                             "tokens_in": 1, "tokens_out": 1, "cost_usd": 0,
                                             "latency_ms": 1})
        if path == "/similar":
            return httpx.Response(200, json={"items": self.similar})
        if path == "/search":
            return httpx.Response(200, json={"items": self.complaints})
        return httpx.Response(200, json={"status": "ok"})


def idea(title="LabSlot", ids=None, comps=None, user="lab managers") -> dict[str, Any]:
    return {"title": title, "one_liner": "Book shared lab gear", "target_user": user,
            "core_features": ["calendar", "reminders", "approvals"], "why_now": "labs grow",
            "gap_evidence_ids": [E1] if ids is None else ids,
            "est_components": comps or [{"name": "ui", "size": "M"}, {"name": "sync", "size": "M"}]}


def reply(**kw: Any) -> str:
    return json.dumps(kw)


@pytest.fixture
def net() -> Net:
    return Net()


@pytest.fixture
def client(net: Net) -> TestClient:
    return TestClient(create_app(settings(), httpx.AsyncClient(transport=httpx.MockTransport(net))))


def ideate_body(**kw: Any) -> dict[str, Any]:
    return {"run_id": "r1", "profile": PROFILE, "niches": ["education tools"],
            "gaps": [{"text": "booking is painful", "evidence_ids": [E1]}],
            "evidence": EVIDENCE, **kw}
