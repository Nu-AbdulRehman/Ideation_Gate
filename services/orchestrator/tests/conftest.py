from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from httpx import ASGITransport
from orchestrator.config import Settings
from orchestrator.main import create_app

REPO = Path(__file__).resolve().parents[3]
E = [f"card_{c * 8}#c0" for c in "abcdef"]
PROFILE = {"skills": ["python"], "hours_per_week": 10, "weeks_available": 10, "team_size": 2,
           "compute": "laptop", "goal": "portfolio", "interests": []}
START = {"run_id": "run_1", "kind": "validate", "user_id": "u1", "idea_id": "idea_1",
         "version": 1, "idea_text": "LabSlot: books shared lab instruments\nfor university labs",
         "profile": PROFILE, "profile_version": 1}


def settings() -> Settings:
    return Settings(
        database_url="", redis_url="", validators_url="http://validators",
        verdict_url="http://verdict", critic_url="http://critic", kb_url="http://kb",
        tools_url="http://tools", scouts_url="http://scouts", analyst_url="http://analyst", agents_url="http://agents",
        agentops_url=None, budgets_config=REPO / "config" / "budgets.yaml",
        verdict_config=REPO / "config" / "verdict.yaml",
        intake_prompt=REPO / "prompts" / "intake@v1.yaml", rubric_set_version="r1",
        agent_model="m", timeouts={"scorer": 5, "llm": 5, "search": 5, "verdict": 5, "scout": 5,
                                   "default": 5})


class FakeStore:
    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {
            "run_1": {"id": "run_1", "user_id": "u1", "kind": "validate", "state": "PENDING",
                      "idea_id": "idea_1", "version": 1, "spent": {}},
            "run_2": {"id": "run_2", "user_id": "u1", "kind": "challenge", "state": "PENDING",
                      "idea_id": "idea_1", "version": 1, "spent": {}},
            "run_3": {"id": "run_3", "user_id": "u1", "kind": "whatif", "state": "PENDING",
                      "idea_id": "idea_1", "version": 2, "spent": {}},
        }
        self.states: list[str] = []
        self.steps: list[tuple[str, str]] = []
        self.events: list[tuple[str, str, dict[str, Any]]] = []
        self.verdicts: list[tuple[str, int, dict[str, Any]]] = []
        self.struct: dict[tuple[str, int], dict[str, Any]] = {}
        self.generated: list[tuple[str, str, str, str]] = []
        self.texts: dict[tuple[str, int], str] = {}  # idea text per version, set by the tests
        self.changed = asyncio.Event()  # set on every emitted event; tests wait on it, not sleep

    async def ping(self) -> None: ...

    async def run(self, run_id: str) -> dict[str, Any] | None:
        return self.runs.get(run_id)

    async def update_run(self, run_id: str, **fields: Any) -> None:
        self.runs[run_id].update(fields)
        if "state" in fields:
            self.states.append(fields["state"])

    async def step(self, run_id: str, step_id: int, state: str, agent: str | None,
                   status: str) -> None:
        self.steps.append((state, status))

    async def idea_text(self, idea_id: str, version: int) -> str | None:
        return self.texts.get((idea_id, version))

    async def structured(self, idea_id: str, version: int) -> dict[str, Any] | None:
        return self.struct.get((idea_id, version))

    async def set_structured(self, idea_id: str, version: int, doc: dict[str, Any]) -> None:
        self.struct[(idea_id, version)] = doc

    async def save_verdict(self, idea_id: str, version: int, run_id: str,
                           verdict: dict[str, Any]) -> int:
        self.verdicts.append((idea_id, version, verdict))
        return len(self.verdicts)

    async def emit(self, run_id: str, event: str, data: dict[str, Any]) -> None:
        self.events.append((run_id, event, data))
        self.changed.set()

    async def fail_in_flight(self, reason: str) -> list[str]:
        return []

    async def create_generated(self, user_id: str, idea_id: str, run_id: str, title: str,
                               text: str, profile_version: int | None) -> None:
        self.runs[run_id] = {"id": run_id, "user_id": user_id, "kind": "validate",
                             "state": "PENDING", "idea_id": idea_id, "version": 1, "spent": {}}
        self.generated.append((idea_id, run_id, title, text))

    def names(self, event: str) -> list[dict[str, Any]]:
        return [d for _, e, d in self.events if e == event]


def card(i: int, source: str, quote: str = "a quote") -> dict[str, Any]:
    return {"evidence_id": E[i], "card_id": E[i].split("#")[0], "quote": quote,
            "source": source, "url": f"http://x/{i}"}


class Net:
    """Stands in for every upstream service; tests change the attributes they care about."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.down: set[str] = set()
        self.limited: set[str] = set()  # hosts that answer 429 (a hosted model's rate limit)
        self.search_items = [card(0, "hackernews"), card(1, "github"), card(2, "producthunt")]
        self.intake = {"problem": "booking is slow", "customer": "lab managers"}
        self.intake_raw: list[str] = []
        self.gate = {"decision": "ok", "remaining": {}, "reason": ""}
        self.check_supported = True
        self.rounds: list[list[str]] = [["Alpha", "Beta"]]  # idea titles per /ideate call
        self.attacks: dict[str, list[dict[str, Any]]] = {}
        self.usage: dict[str, Any] | None = None  # reported by scorers, agents and the checker
        self.objections = [{"objection_id": "o1", "dimension": "demand_pain",
                            "claim": "only forum posts", "evidence_ids": [E[0]]}]

    def scorer(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        dims = {"demand": ["demand_pain"], "compdiff": ["competition", "differentiation"],
                "feasibility": ["feasibility", "learning"], "risk": ["risk"]}[name]
        scores = [{"dimension": d, "score": 3.0, "confidence": 0.8, "evidence_ids": [E[0]],
                   "features": {}, "reason": "ok", "rubric_version": f"{d}@v1", "model": "m"}
                  for d in dims]
        extras: dict[str, Any] = {}
        if name == "feasibility":
            extras = {"effort_hours": 84.5, "available_hours": 200.0, "components": []}
        if name == "compdiff":
            extras = {"duplicate_candidate": {"product_name": "LabBook", "card_id": "card_9",
                                              "similarity": 0.8, "same_customer": True}}
        if name == "risk":
            extras = {"risk_flags": [{"flag": "legal", "evidence_ids": [E[0], "card_ffffffff#c9"],
                                      "note": "n"}]}
        out = {"scores": scores, "extras": extras, "evidence_ids": [E[0], E[1]]}
        if self.usage:
            out["usage"] = self.usage
        return out

    def __call__(self, req: httpx.Request) -> httpx.Response:
        host, path = req.url.host, req.url.path
        body = json.loads(req.content) if req.content else {}
        self.calls.append((host, path, body))
        if host in self.down:
            return httpx.Response(503, json={})
        if host in self.limited:
            return httpx.Response(429, headers={"Retry-After": "7"}, json={"error": "rate_limited"})
        if host == "tools":
            raw = self.intake_raw.pop(0) if self.intake_raw else json.dumps(self.intake)
            return httpx.Response(200, json={"model": "m", "content": raw, "tokens_in": 10,
                                             "tokens_out": 5, "cost_usd": 0.0001,
                                             "latency_ms": 1})
        if host == "kb" and path == "/search":
            return httpx.Response(200, json={"items": self.search_items})
        if host == "kb":
            wanted = set(body["ids"])
            return httpx.Response(200, json={
                "items": [c for c in self.search_items if c["evidence_id"] in wanted],
                "missing": []})
        if host == "validators":
            return httpx.Response(200, json=self.scorer(path.rsplit("/", 1)[1], body))
        if host == "verdict" and path == "/verdict":
            return httpx.Response(200, json=self.verdict(body))
        if host == "verdict":  # /challenge-apply
            v = self.verdict(body["verdict_input"])
            v["scores"][0]["score"] = 2.5
            return httpx.Response(200, json={"verdict": v, "applied": ["o1"], "ignored": []})
        if host == "critic" and path == "/budget-gate":
            return httpx.Response(200, json=self.gate)
        if host == "critic":
            cid = body["claims"][0]["id"]
            out = {"results": [{
                "id": cid, "supported": self.check_supported,
                "verdict": "supported" if self.check_supported else "unsupported",
                "reason": "r", "valid_ids": body["claims"][0]["evidence_ids"]}]}
            if self.usage:
                out["usage"] = self.usage
            return httpx.Response(200, json=out)
        if host == "scouts":
            return httpx.Response(200, json={"max_pages": 6, "results": []})
        if host == "analyst" and path == "/niches":
            return httpx.Response(200, json={"items": [{"id": 1, "name": "education tools"}]})
        if host == "analyst":
            return httpx.Response(200, json={"items": [
                {"id": 1, "title": "booking is painful", "evidence_ids": [E[0], E[1]]}]})
        if host == "agents" and path == "/ideate":
            return httpx.Response(200, json=self.metered(self.ideate(body)))
        if host == "agents" and path == "/gaps":
            return httpx.Response(200, json=self.metered({"results": [
                {"idea_id": i["id"], "added_gaps": [], "missing_features": []}
                for i in body["ideas"]]}))
        if host == "agents" and "ideas" in body:
            return httpx.Response(200, json=self.metered({"results": [
                {"idea_id": i["id"], "objections": self.attacks.get(i["title"], [])}
                for i in body["ideas"]]}))
        if host == "agents":
            out = {"objections": self.objections}
            if self.usage:
                out["usage"] = self.usage
            return httpx.Response(200, json=out)
        raise AssertionError(f"unexpected call {host}{path}")

    def metered(self, out: dict[str, Any]) -> dict[str, Any]:
        return {**out, "usage": self.usage} if self.usage else out

    def ideate(self, body: dict[str, Any]) -> dict[str, Any]:
        titles = self.rounds.pop(0) if len(self.rounds) > 1 else self.rounds[0]
        return {"ideas": [{"title": t, "one_liner": f"{t} one-liner", "target_user": "students",
                           "core_features": ["a", "b", "c"], "why_now": "now",
                           "gap_evidence_ids": [E[0]], "est_components": [],
                           "effort_hours": 40.0} for t in titles], "dropped": []}

    @staticmethod
    def verdict(vin: dict[str, Any]) -> dict[str, Any]:
        return {"idea_id": vin["idea_id"], "version": vin["version"], "run_id": vin["run_id"],
                "verdict": "GO", "stability": "STABLE", "score": 70.5, "confidence": 0.8,
                "gates": {"evidence": "pass", "feasibility": "pass", "risk": "pass",
                          "duplicate": "pass"},
                "weights": {}, "thresholds": {"T_go": 70, "T_no": 50, "floor": 1.5},
                "scores": [dict(s) for s in vin["scores"]],
                "what_would_make_go": [{"change": "raise competition to 3",
                                        "changes": [{"dimension": "competition", "from_score": 3.0,
                                                     "to_score": 4.0}],
                                        "new_verdict": "GO", "stable": True}],
                "sensitivity": {"runs": 14, "flipped": 0, "flips": []},
                "versions": {"engine": "m11@v1", "rubrics": "r1", "profile_weights": "w1"},
                "weakest_dimension": "competition"}


@pytest.fixture
def net() -> Net:
    return Net()


@pytest.fixture
def store() -> FakeStore:
    return FakeStore()


@pytest.fixture
async def api(net: Net, store: FakeStore) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings(), store, httpx.AsyncClient(transport=httpx.MockTransport(net)))
    async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://o") as c:
        c.runner = app.state.runner  # type: ignore[attr-defined]
        yield c


async def finish(api: httpx.AsyncClient) -> None:
    await asyncio.gather(*list(api.runner.tasks.values()))  # type: ignore[attr-defined]
