"""One agent turn: prompt in, validated JSON out. Instructions come first and the data blocks
after them (M8 design §4); an unusable answer is retried once with the validator's error, then
the turn fails (the caller gets a 502 naming the model route)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

import httpx
from prometheus_client import Counter

from common.http import call
from contracts import LLMMessage, LLMRequest

TURNS = Counter("agent_turns_total", "Agent turns", ["agent", "outcome"])


class AgentFailed(RuntimeError):
    def __init__(self, dependency: str) -> None:
        super().__init__(dependency)
        self.dependency = dependency


def one_line(text: Any) -> str:
    return " ".join(str(text).split())


def evidence_block(e: dict[str, Any]) -> str:
    """Quotes are collapsed to one line and can't close the block early."""
    quote = re.sub(r"</?\s*evidence[^>]*>", "", one_line(e["quote"]))
    return f'<evidence id="{one_line(e["id"])}" source="{one_line(e["source"])}">{quote}</evidence>'


class Agent:
    def __init__(self, client: httpx.AsyncClient, tools_url: str, model: str,
                 prompt: dict[str, Any]) -> None:
        self.client, self.tools = client, tools_url.rstrip("/")
        self.model, self.prompt = model, prompt

    def system(self, **subst: Any) -> str:
        text: str = self.prompt["system"]
        for k, v in subst.items():
            text = text.replace("{" + k + "}", str(v))
        return text

    async def ask(self, system: str, user: str, run_id: str | None,
                  validate: Callable[[Any], Any], max_tokens: int = 1500) -> Any:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        name = self.prompt["id"].split("@")[0]
        for _attempt in range(2):
            raw = await self._llm(msgs, run_id, max_tokens)
            try:
                out = validate(json.loads(raw))
            except (ValueError, TypeError, KeyError) as exc:
                msgs = [*msgs, {"role": "assistant", "content": raw[:2000]},
                        {"role": "user", "content": self.prompt["retry_note"].replace(
                            "{error}", f"{type(exc).__name__}: {exc}")}]
                continue
            TURNS.labels(name, "ok").inc()
            return out
        TURNS.labels(name, "invalid").inc()
        raise AgentFailed("model")

    async def _llm(self, msgs: list[dict[str, str]], run_id: str | None, max_tokens: int) -> str:
        req = LLMRequest(role="agents", model=self.model, run_id=run_id,
                         temperature=float(self.prompt["temperature"]),
                         messages=[LLMMessage(**m) for m in msgs], max_tokens=max_tokens,
                         response_format={"type": "json_object"})
        try:
            resp = await call(self.client, "POST", f"{self.tools}/llm",
                              json=req.model_dump(mode="json"))
            resp.raise_for_status()
            return str(resp.json()["content"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            TURNS.labels(self.prompt["id"].split("@")[0], "unreachable").inc()
            raise AgentFailed("tools") from exc
