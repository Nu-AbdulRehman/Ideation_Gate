"""One score: prompt in training format, local model, validate, retry once, Groq, abstain
(M10 design §4). Never raises for a bad model answer: the worst case is an abstention."""

from __future__ import annotations

import asyncio
import contextvars
import logging
import time
from pathlib import Path
from typing import Any

import httpx
import yaml
from prometheus_client import Counter, Histogram

from contracts import DimensionScore, LLMMessage, LLMRequest
from scorer.backends import Backend, BackendError
from scorer.prompt import build_messages, rubric_text
from scorer.validate import BadAnswer, check, schema

REQUESTS = Counter("score_requests_total", "Score requests", ["dimension", "backend"])
LATENCY = Histogram("score_latency_seconds", "Score latency", ["backend"])
INVALID = Counter("score_invalid_json_total", "Unusable model answers", ["backend"])
FALLBACKS = Counter("fallbacks_total", "Fallbacks to the hosted model", ["reason"])
ABSTAINED = Counter("score_abstained_total", "Abstentions", ["reason"])

log = logging.getLogger("scorer")
# What the hosted fallback spent on this request: {"tokens": n, "usd": x}. The route sets a
# fresh dict per request and returns it as `usage`, so M3 can charge it to the run (§1.10).
USAGE: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "scorer_usage", default=None)
RETRY_NOTE = "Your answer was not usable: {error}. Reply again with the JSON object only."


def load_rubrics(folder: Path) -> dict[str, str]:
    """Anchors text by rubric id (`<dimension>@v<N>`), the text training saw."""
    out: dict[str, str] = {}
    for f in sorted(folder.glob("*@v*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        out[doc["id"]] = rubric_text(doc)
    return out


class Scorer:
    def __init__(
        self,
        backend: Backend,
        rubrics: dict[str, str],
        tools_url: str,
        fallback_model: str,
        client: httpx.AsyncClient,
        deadline_s: float = 25.0,
    ) -> None:
        self.backend = backend
        self.rubrics = rubrics
        self.tools_url = tools_url.rstrip("/")
        self.fallback_model = fallback_model
        self.client = client
        self.deadline_s = deadline_s

    def known(self, rubric_version: str) -> bool:
        return rubric_version in self.rubrics

    async def score(self, req: dict[str, Any]) -> DimensionScore:
        """`req`: dimension, rubric_version, idea{title,summary}, features, evidence[{id,source,
        quote}], run_id, step_id. Evidence is the only set of ids a score may cite."""
        dim, rv = req["dimension"], req["rubric_version"]
        start = time.perf_counter()
        ids = [e["id"] for e in req["evidence"]]
        if not ids:  # nothing to cite: abstain without spending a model call (CLAUDE.md §1.4)
            return self._abstain(dim, rv, "no evidence", "none")
        msgs = build_messages(req, anchors=self.rubrics[rv])
        backend = self.backend.name
        REQUESTS.labels(dim, backend).inc()
        label: dict[str, Any] | None
        try:
            async with asyncio.timeout(self.deadline_s):  # the whole request, not each call
                try:
                    label = await self._local(msgs, ids)
                    model = backend
                except (BackendError, BadAnswer) as exc:
                    reason = "backend_error" if isinstance(exc, BackendError) else "invalid_answer"
                    FALLBACKS.labels(reason).inc()
                    log.warning("fallback to hosted model: dimension=%s reason=%s detail=%s",
                                dim, reason, str(exc)[:200])
                    label, model = await self._hosted(msgs, ids, req)
        except TimeoutError:
            log.warning("score deadline of %.0fs passed: dimension=%s", self.deadline_s, dim)
            return self._abstain(dim, rv, "timed out", backend)
        LATENCY.labels(backend).observe(time.perf_counter() - start)
        if label is None:
            return self._abstain(dim, rv, "model answer unusable", model)
        return DimensionScore(
            dimension=dim, score=label["score"], confidence=label["confidence"],
            evidence_ids=label["evidence_ids"], features=req.get("features") or {},
            reason=label["reason"] if label["score"] is not None else "abstained: "
            + label["reason"],
            rubric_version=rv, model=model,
        )

    async def _local(self, msgs: list[dict[str, str]], ids: list[str]) -> dict[str, Any]:
        fmt = schema(ids)
        raw = await self.backend.generate(msgs, fmt)
        try:
            return check(raw, ids)[0]
        except BadAnswer as first:
            INVALID.labels(self.backend.name).inc()
            retry = [*msgs, {"role": "assistant", "content": raw[:2000]},
                     {"role": "user", "content": RETRY_NOTE.format(error=first)}]
            raw = await self.backend.generate(retry, fmt)
            try:
                return check(raw, ids)[0]
            except BadAnswer:
                INVALID.labels(self.backend.name).inc()
                raise

    async def _hosted(
        self, msgs: list[dict[str, str]], ids: list[str], req: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """Groq through M5 (the key never leaves the tools pod). One try: failure abstains."""
        body = LLMRequest(
            role="scorer", model=self.fallback_model,
            messages=[LLMMessage(**m) for m in msgs],
            response_format={"type": "json_object"}, temperature=0, max_tokens=800,
            run_id=req.get("run_id"), step_id=req.get("step_id"), fallback=True,
        )
        try:
            resp = await self.client.post(
                f"{self.tools_url}/llm", json=body.model_dump(mode="json"))
            resp.raise_for_status()
            body_json = resp.json()
            usage = USAGE.get()
            if usage is not None:
                usage["tokens"] += int(body_json.get("tokens_in", 0)) + int(
                    body_json.get("tokens_out", 0))
                usage["usd"] = round(usage["usd"] + float(body_json.get("cost_usd", 0)), 6)
            return check(body_json["content"], ids)[0], self.fallback_model
        except (httpx.HTTPError, KeyError, TypeError, ValueError, RecursionError):
            INVALID.labels("hosted").inc()
            return None, self.fallback_model

    @staticmethod
    def _abstain(dim: str, rv: str, reason: str, model: str) -> DimensionScore:
        ABSTAINED.labels(reason).inc()
        return DimensionScore(dimension=dim, score=None, confidence=0.0, evidence_ids=[],
                              reason=reason, rubric_version=rv, model=model)
