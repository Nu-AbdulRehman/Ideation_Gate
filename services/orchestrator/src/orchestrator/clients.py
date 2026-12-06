"""Calls from M3 to the other modules, each with its own timeout and one bounded retry
(M3 design §8, CLAUDE.md §1.10). A dependency that stays down raises UpstreamError(name)."""

from __future__ import annotations

from typing import Any

import httpx

from common.http import call
from contracts import LLMMessage, LLMRequest


class UpstreamError(RuntimeError):
    def __init__(self, name: str, detail: str = "", rate_limited: bool = False) -> None:
        super().__init__(f"{name}: {detail}" if detail else name)
        self.name = name
        self.rate_limited = rate_limited  # a 429: the hosted model's limit, not an outage (#75)


class Upstreams:
    def __init__(self, client: httpx.AsyncClient, urls: dict[str, str],
                 timeouts: dict[str, float], agent_model: str) -> None:
        self.client = client
        self.urls = {k: v.rstrip("/") for k, v in urls.items()}
        self.timeouts = timeouts
        self.agent_model = agent_model

    async def _post(self, service: str, path: str, body: dict[str, Any], *,
                    timeout: str = "default", run_id: str | None = None) -> Any:
        headers = {"x-run-id": run_id} if run_id else None
        try:
            resp = await call(self.client, "POST", f"{self.urls[service]}{path}", json=body,
                              headers=headers, timeout=self.timeouts[timeout])
            if resp.status_code >= 400:
                raise UpstreamError(service, f"HTTP {resp.status_code}",
                                    rate_limited=resp.status_code == 429)
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(service, type(exc).__name__) from exc

    async def _get(self, service: str, path: str, params: dict[str, Any]) -> Any:
        try:
            resp = await call(self.client, "GET", f"{self.urls[service]}{path}", params=params,
                              timeout=self.timeouts["search"])
            if resp.status_code >= 400:
                raise UpstreamError(service, f"HTTP {resp.status_code}")
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(service, type(exc).__name__) from exc

    # M7
    async def niches(self, interests: str, skills: str, limit: int) -> list[dict[str, Any]]:
        data = await self._get("analyst", "/niches", {
            "interests": interests[:500], "skills": skills[:500], "limit": limit})
        items: list[dict[str, Any]] = data["items"]
        return items

    async def gaps(self, niche_id: int, limit: int) -> list[dict[str, Any]]:
        data = await self._get("analyst", "/gaps", {"niche": niche_id, "limit": limit})
        items: list[dict[str, Any]] = data["items"]
        return items

    # M9
    async def score(self, scorer: str, body: dict[str, Any], run_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._post("validators", f"/score/{scorer}", body,
                                               timeout="scorer", run_id=run_id)
        return out

    # M11
    async def verdict(self, verdict_input: dict[str, Any], run_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._post("verdict", "/verdict", verdict_input,
                                               timeout="verdict", run_id=run_id)
        return out

    async def challenge_apply(self, body: dict[str, Any], run_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._post("verdict", "/challenge-apply", body,
                                               timeout="verdict", run_id=run_id)
        return out

    # M12
    async def check(self, claims: list[dict[str, Any]],
                    run_id: str) -> tuple[list[dict[str, Any]], Any]:
        """(results, usage): usage is what the claim checks spent, to be charged to the run."""
        data = await self._post("critic", "/check", {"claims": claims, "run_id": run_id},
                                timeout="llm", run_id=run_id)
        results: list[dict[str, Any]] = data["results"]
        return results, data.get("usage")

    async def budget_gate(self, run_id: str, action: str, estimate: dict[str, float],
                          spent: dict[str, float]) -> dict[str, Any]:
        out: dict[str, Any] = await self._post(
            "critic", "/budget-gate",
            {"run_id": run_id, "action": action, "estimate": estimate, "spent": spent})
        return out

    # M6
    async def search(self, query: str, k: int, run_id: str) -> list[dict[str, Any]]:
        data = await self._post("kb", "/search", {"query": query[:1000], "k": k},
                                timeout="search", run_id=run_id)
        items: list[dict[str, Any]] = data["items"]
        return items

    async def evidence(self, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        data = await self._post("kb", "/evidence/batch", {"ids": ids[:200]}, timeout="search")
        items: list[dict[str, Any]] = data["items"]
        return items

    # M4
    async def scout(self, query: str, max_pages: int, run_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._post(
            "scouts", "/scout", {"query": query[:200], "max_pages": max_pages, "run_id": run_id},
            timeout="scout", run_id=run_id)
        return out

    # M5 (agent model)
    async def llm(self, messages: list[dict[str, str]], run_id: str, step_id: int | None = None,
                  max_tokens: int = 400) -> dict[str, Any]:
        req = LLMRequest(role="agents", model=self.agent_model, run_id=run_id, step_id=step_id,
                         messages=[LLMMessage(**m) for m in messages], temperature=0,
                         max_tokens=max_tokens, response_format={"type": "json_object"})
        out: dict[str, Any] = await self._post("tools", "/llm", req.model_dump(mode="json"),
                                               timeout="llm", run_id=run_id)
        return out

    # M8
    async def agents(self, path: str, body: dict[str, Any], run_id: str) -> dict[str, Any]:
        out: dict[str, Any] = await self._post("agents", path, body, timeout="llm", run_id=run_id)
        return out
