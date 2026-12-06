"""Calls to M6 (kb), M7 (analyst), M10 (scorer) and M5 (tools). One bounded retry each
(CLAUDE.md §1.10). An upstream that stays down raises UpstreamError naming it, never a stack
trace; callers turn that into an abstention or a 502."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from common.http import call
from contracts import DimensionScore, LLMMessage, LLMRequest


class _Hit(BaseModel):
    evidence_id: str
    source: str
    quote: str


class _Nearest(BaseModel):
    name: str
    card_id: str
    cosine: float
    customer: str | None = None


class UpstreamError(RuntimeError):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


class Upstreams:
    def __init__(self, client: httpx.AsyncClient, kb: str, analyst: str, scorer: str,
                 tools: str) -> None:
        self.client = client
        self.kb, self.analyst = kb.rstrip("/"), analyst.rstrip("/")
        self.scorer, self.tools = scorer.rstrip("/"), tools.rstrip("/")

    async def _post(self, name: str, url: str, body: dict[str, Any],
                    headers: dict[str, str] | None = None) -> Any:
        try:
            resp = await call(self.client, "POST", url, json=body, headers=headers)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(name) from exc

    async def search(self, query: str, k: int, kind: list[str] | None = None,
                     run_id: str | None = None) -> list[dict[str, Any]]:
        """Evidence blocks {id, source, quote} from M6 /search."""
        body: dict[str, Any] = {"query": query[:1000], "k": k}
        if kind:
            body["filters"] = {"kind": kind}
        data = await self._post("kb", f"{self.kb}/search", body,
                                {"x-run-id": run_id} if run_id else None)
        try:
            hits = [_Hit.model_validate(i) for i in data.get("items", [])]
        except (ValidationError, AttributeError, TypeError) as exc:
            raise UpstreamError("kb") from exc
        return [{"id": h.evidence_id, "source": h.source, "quote": h.quote} for h in hits]

    async def features(self, idea_text: str, evidence_ids: list[str]) -> dict[str, Any]:
        out = await self._post(
            "analyst", f"{self.analyst}/features",
            {"idea_text": idea_text[:4000], "evidence_ids": evidence_ids[:200]})
        if not isinstance(out, dict):
            raise UpstreamError("analyst")
        near = out.get("nearest_product")
        if near is not None:  # a malformed neighbour is an analyst fault, not a 500 here
            try:
                out["nearest_product"] = _Nearest.model_validate(near).model_dump()
            except ValidationError as exc:
                raise UpstreamError("analyst") from exc
        return out

    async def score(self, payload: dict[str, Any]) -> DimensionScore:
        data = await self._post("scorer", f"{self.scorer}/score", payload)
        try:
            return DimensionScore.model_validate(data)
        except ValueError as exc:
            raise UpstreamError("scorer") from exc

    async def llm(self, messages: list[dict[str, str]], model: str, run_id: str | None,
                  step_id: int | None, fmt: dict[str, Any] | None = None) -> str:
        req = LLMRequest(role="agents", model=model, messages=[LLMMessage(**m) for m in messages],
                         response_format=fmt, temperature=0, max_tokens=800,
                         run_id=run_id, step_id=step_id)
        data = await self._post("tools", f"{self.tools}/llm", req.model_dump(mode="json"))
        content = data.get("content") if isinstance(data, dict) else None
        if not isinstance(content, str):
            raise UpstreamError("tools")
        return content
