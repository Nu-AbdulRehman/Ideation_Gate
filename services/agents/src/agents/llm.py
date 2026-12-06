"""One agent turn: prompt in, validated JSON out. Instructions come first and the data blocks
after them (M8 design §4); an unusable answer is retried once with the validator's error, then
the turn fails (the caller gets a 502 naming the model route)."""

from __future__ import annotations

import contextvars
import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
from prometheus_client import Counter

from common.http import call
from contracts import LLMMessage, LLMRequest

log = logging.getLogger("agents")
# What this request's model calls spent: {"tokens": n, "usd": x}. Each route sets a fresh dict
# and returns it as `usage`, so M3 can charge it to the run (CLAUDE.md §1.10).
USAGE: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "agents_usage", default=None)
TURNS = Counter("agent_turns_total", "Agent turns", ["agent", "outcome"])


class AgentFailed(RuntimeError):
    def __init__(self, dependency: str) -> None:
        super().__init__(dependency)
        self.dependency = dependency


def one_line(text: Any) -> str:
    return " ".join(str(text).split())


def data(text: Any) -> str:
    """Anything that goes into a data block: one line, with <, > and " escaped, so it can't
    close its own block or open a fake one (CLAUDE.md §1.6). One helper for every block."""
    return (one_line(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def evidence_block(e: dict[str, Any]) -> str:
    return (f'<evidence id="{data(e["id"])}" source="{data(e["source"])}">'
            f'{data(e["quote"])}</evidence>')


class Agent:
    def __init__(self, client: httpx.AsyncClient, tools_url: str, model: str,
                 prompt: dict[str, Any], fallback_model: str | None = None) -> None:
        self.client, self.tools = client, tools_url.rstrip("/")
        self.model, self.prompt = model, prompt
        self.fallback_model = fallback_model

    def system(self, **subst: Any) -> str:
        text: str = self.prompt["system"]
        for k, v in subst.items():
            text = text.replace("{" + k + "}", str(v))
        return text

    async def ask(self, system: str, user: str, run_id: str | None,
                  validate: Callable[[Any], Any], max_tokens: int = 1500) -> Any:
        """Primary model with one retry carrying the error; then the fallback model once
        (logged, `fallback=True` in M5's trace); then the turn fails."""
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        name = self.prompt["id"].split("@")[0]
        try:
            out = await self._try(msgs, run_id, max_tokens, validate, self.model, False, 2)
        except AgentFailed as first:
            if not self.fallback_model:
                TURNS.labels(name, "invalid").inc()
                raise
            log.warning("agent %s: falling back to %s (%s)", name, self.fallback_model,
                        first.dependency)
            try:
                out = await self._try(msgs, run_id, max_tokens, validate,
                                      self.fallback_model, True, 1)
            except AgentFailed:
                TURNS.labels(name, "invalid").inc()
                raise
        TURNS.labels(name, "ok").inc()
        return out

    async def _try(self, msgs: list[dict[str, str]], run_id: str | None, max_tokens: int,
                   validate: Callable[[Any], Any], model: str, fallback: bool,
                   attempts: int) -> Any:
        for _attempt in range(attempts):
            raw = await self._llm(msgs, run_id, max_tokens, model, fallback)
            try:
                return validate(json.loads(raw))
            except (ValueError, TypeError, KeyError) as exc:
                msgs = [*msgs, {"role": "assistant", "content": raw[:2000]},
                        {"role": "user", "content": self.prompt["retry_note"].replace(
                            "{error}", f"{type(exc).__name__}: {exc}")}]
        raise AgentFailed("model")

    async def _llm(self, msgs: list[dict[str, str]], run_id: str | None, max_tokens: int,
                   model: str, fallback: bool) -> str:
        req = LLMRequest(role="agents", model=model, run_id=run_id, fallback=fallback,
                         temperature=float(self.prompt["temperature"]),
                         messages=[LLMMessage(**m) for m in msgs], max_tokens=max_tokens,
                         response_format={"type": "json_object"})
        try:
            resp = await call(self.client, "POST", f"{self.tools}/llm",
                              json=req.model_dump(mode="json"))
            resp.raise_for_status()
            body = resp.json()
            content = str(body["content"])
            spent = float(body.get("tokens_in") or 0) + float(body.get("tokens_out") or 0)
            cost = float(body.get("cost_usd") or 0)
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            TURNS.labels(self.prompt["id"].split("@")[0], "unreachable").inc()
            raise AgentFailed("tools") from exc
        usage = USAGE.get()
        if usage is not None:
            usage["tokens"] += spent
            usage["usd"] = round(usage["usd"] + cost, 6)
        return content
