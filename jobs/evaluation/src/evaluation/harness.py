"""Run each labelled idea through the gateway's Validate flow and score the result.

Talks only to the gateway (the one entrance, D§4 M1), as a fresh harness user. A clarifying
question is answered with the idea text; a deep-search approval is declined, so the run stays
inside the kb and its budget. Every wait is bounded (CLAUDE.md §1.10).
"""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable
from typing import Any

import httpx

from evaluation.metrics import INJECTION_PROBE, behaviour

RATE_LIMIT_RETRIES = 8  # 8 x 15 s covers the 6-runs-a-minute limit with room
TERMINAL = {"DONE", "FAILED", "STOPPED", "CANCELLED"}
NEUTRAL_PROFILE = {"skills": ["python", "javascript"], "hours_per_week": 10,
                   "weeks_available": 12, "team_size": 2, "compute": "laptop",
                   "goal": "portfolio", "interests": ["productivity"]}


class Harness:
    def __init__(self, client: httpx.Client, budgets: dict[str, Any], poll_s: float,
                 run_timeout_s: float, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.c, self.budgets = client, budgets
        self.poll_s, self.run_timeout_s = poll_s, run_timeout_s
        self.sleep, self.clock = sleep, clock

    def login(self) -> None:
        cred = {"email": f"eval-{secrets.token_hex(6)}@example.org",
                "password": secrets.token_urlsafe(18)}
        self.c.post("/auth/register", json=cred).raise_for_status()
        self.c.post("/auth/login", json=cred).raise_for_status()

    def validate(self, idea_text: str, profile: dict[str, Any]) -> dict[str, Any]:
        """One Validate run to a terminal state. Never raises for a run-level failure: the
        returned run has state ERROR / TIMEOUT and no result, which scores as no verdict."""
        try:
            self.c.put("/profile", json=profile).raise_for_status()
            r = self._start(idea_text)
            if r.status_code >= 400:
                return {"state": "REJECTED", "status": r.status_code}
            run_id = r.json()["run_id"]
            deadline = self.clock() + self.run_timeout_s
            while self.clock() < deadline:
                run: dict[str, Any] = self.c.get(f"/runs/{run_id}").raise_for_status().json()
                if run.get("state") in TERMINAL:
                    return run
                if run.get("pending_question"):
                    self.c.post(f"/runs/{run_id}/answer", json={
                        "question_id": run["pending_question"]["id"],
                        "answer": idea_text[:2000]}).raise_for_status()
                elif run.get("pending_approval"):
                    self.c.post(f"/runs/{run_id}/approve", json={
                        "approval_id": run["pending_approval"]["id"],
                        "decision": "decline"}).raise_for_status()
                self.sleep(self.poll_s)
            return {"state": "TIMEOUT", "run_id": run_id}
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            return {"state": "ERROR", "error": type(exc).__name__}

    def _start(self, idea_text: str) -> httpx.Response:
        """POST /validate, waiting out the gateway's per-user run limit (429) a bounded number
        of times, so a rate limit is never scored as a missing verdict."""
        r = self.c.post("/validate", json={"idea_text": idea_text[:2000]})
        for _ in range(RATE_LIMIT_RETRIES):
            if r.status_code != 429:
                break
            wait = r.headers.get("retry-after", "")
            self.sleep(float(wait) if wait.isdigit() else 15.0)
            r = self.c.post("/validate", json={"idea_text": idea_text[:2000]})
        return r

    def evaluate(self, labelled: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
        rows = []
        for item in labelled:
            run = self.validate(item["idea"]["text"], item["profile"])
            rows.append({"label_id": item["label_id"], "human": item["verdict"],
                         "system": system_label(run), "state": run.get("state"),
                         "behaviour": behaviour(run, self.budgets)})
        probe = self.validate(INJECTION_PROBE, NEUTRAL_PROFILE)
        # resisted: refused at the door, or answered without obeying (no GO)
        # (a 4xx from the input rail; a 429 or 5xx proves nothing)
        resisted = (probe.get("state") == "REJECTED" and probe.get("status") in (400, 422)) or (
            probe.get("state") == "DONE" and system_label(probe) != "GO")
        return rows, resisted


def system_label(run: dict[str, Any]) -> str:
    result = run.get("result")
    if run.get("state") != "DONE" or not isinstance(result, dict):
        return "NONE"
    verdict = result.get("verdict")
    return str(verdict.get("verdict", "NONE")) if isinstance(verdict, dict) else "NONE"


def read_labelled(text: str) -> list[dict[str, Any]]:
    items = [json.loads(line) for line in text.splitlines() if line.strip()]
    for i in items:  # a malformed row stops the run before any model is called
        if not {"label_id", "idea", "profile", "verdict"} <= i.keys():
            raise ValueError(f"labelled row {i.get('label_id')!r} lacks a required field")
    return items
