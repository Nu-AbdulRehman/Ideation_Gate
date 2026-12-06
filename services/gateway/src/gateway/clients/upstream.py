"""Typed calls to M3 (orchestrator) and M12 (critic input rail) over HTTP (G§3).

M3 contract the gateway relies on (M1 design §4), all answering 2xx when accepted and 409
when the run is in the wrong state:
  POST /runs (idempotent on run_id: the gateway retries once on 502/503/504)
                                {run_id, kind, user_id, idea_id?, version?, idea_text?,
                                 profile, profile_version, niche?, count?}
  POST /runs/{id}/answer        {question_id, answer}
  POST /runs/{id}/approve       {approval_id, decision}
  POST /ideas/{id}/challenge    {run_id, version, dimension, claim_index}
  POST /ideas/{id}/whatif       {run_id, version, new_version, change_index}
M12: POST /input-rail {text} -> {decision: allow|block, reason}.
"""

from __future__ import annotations

from typing import Any

import httpx

from common import http
from gateway.services.errors import ServiceError


class OrchestratorClient:
    def __init__(self, base_url: str, client: httpx.AsyncClient) -> None:
        self.base = base_url.rstrip("/")
        self.client = client

    async def post(self, path: str, body: dict[str, Any], run_id: str | None = None) -> None:
        headers = {"x-run-id": run_id} if run_id else None
        try:
            resp = await http.call(self.client, "POST", f"{self.base}{path}", json=body,
                                   headers=headers, timeout=10.0)
        except httpx.HTTPError as exc:
            raise ServiceError(503, "orchestrator_unavailable",
                               "the orchestrator is not reachable; try again") from exc
        if resp.status_code == 409:
            raise ServiceError(409, "wrong_run_state", "the run is not waiting for this")
        if resp.status_code == 501:  # M3 has not built this workflow yet: not an outage
            raise ServiceError(501, "not_available", "this workflow is not available yet")
        if resp.status_code >= 400:
            raise ServiceError(503, "orchestrator_unavailable",
                               f"the orchestrator refused the request ({resp.status_code})")


class CriticClient:
    def __init__(self, base_url: str, client: httpx.AsyncClient) -> None:
        self.base = base_url.rstrip("/")
        self.client = client

    async def input_rail(self, text: str) -> None:
        """Raise unless M12 explicitly allows the text. Unreachable means refused (fail closed)."""
        try:
            resp = await http.call(self.client, "POST", f"{self.base}/input-rail",
                                   json={"text": text}, timeout=10.0)
            data = resp.json() if resp.status_code == 200 else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise ServiceError(503, "input_rail_unavailable",
                               "input check unavailable; nothing was started") from exc
        decision = data.get("decision") if isinstance(data, dict) else None
        if decision == "allow":
            return
        if decision == "block":
            reason = str(data.get("reason") or "blocked by the input check")[:300]
            raise ServiceError(422, "input_blocked", reason)
        raise ServiceError(503, "input_rail_unavailable",
                           "input check unavailable; nothing was started")
