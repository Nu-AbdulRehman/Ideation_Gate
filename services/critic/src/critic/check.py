"""Claim check (M12 design §3): drop ids that don't exist, ask the model whether the quotes
support the claim, and accept `supported` only if the cited ids are ones it was given."""

from __future__ import annotations

import asyncio
import contextvars
import json
from typing import Any

import httpx
from prometheus_client import Counter

from common.http import call
from contracts import LLMMessage, LLMRequest

# What this request's model calls spent: {"tokens": n, "usd": x}. `/check` sets a fresh dict
# per request and returns it as `usage`, so M3 can charge it to the run (CLAUDE.md §1.10).
USAGE: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "critic_usage", default=None)
CHECKS = Counter("claim_checks_total", "Claim checks", ["verdict"])
VERDICTS = ("supported", "partial", "unsupported")


class RateLimited(RuntimeError):
    """The hosted model stayed rate-limited after one bounded wait: the caller gets a 429."""

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"rate limited, retry after {retry_after:.0f} s")
        self.retry_after = retry_after


class CheckerDown(RuntimeError):
    """kb or the model route is unreachable: the caller gets a 502 naming it."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def one_line(text: str) -> str:
    return " ".join(str(text).split())


def data(text: str) -> str:
    """One line, with < and > escaped, so text can't close or fake a delimiter (§1.6)."""
    return one_line(text).replace("<", "&lt;").replace(">", "&gt;")


def parse(raw: str) -> dict[str, Any]:
    """Raises ValueError (with a message safe to send back to the model) when unusable."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc.msg})") from exc
    if not isinstance(data, dict) or data.get("verdict") not in VERDICTS:
        raise ValueError(f"verdict must be one of {list(VERDICTS)}")
    used = data.get("quote_ids_used") or []
    if not isinstance(used, list) or not all(isinstance(i, str) for i in used):
        raise ValueError("quote_ids_used must be a list of ids")
    return {"verdict": data["verdict"], "used": list(dict.fromkeys(used)),
            "reason": one_line(data.get("reason") or "")[:300]}


class ClaimChecker:
    def __init__(self, client: httpx.AsyncClient, kb_url: str, tools_url: str,
                 prompt: dict[str, Any], model: str, rate_wait_max_s: float = 0.0) -> None:
        self.client = client
        self.rate_wait_max_s = rate_wait_max_s
        self.sleep = asyncio.sleep  # replaced in tests: no real waiting (G§7)
        self.kb, self.tools = kb_url.rstrip("/"), tools_url.rstrip("/")
        self.prompt, self.model = prompt, model

    async def valid_quotes(self, ids: list[str]) -> dict[str, str]:
        """Evidence ids that exist in the kb, with their quotes (invented ids vanish here)."""
        if not ids:
            return {}
        try:
            resp = await call(self.client, "POST", f"{self.kb}/evidence/batch", json={"ids": ids})
            resp.raise_for_status()
            items = resp.json()["items"]
            return {i["evidence_id"]: i["quote"] for i in items}
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise CheckerDown("kb") from exc

    async def check_all(
        self, claims: list[dict[str, Any]], run_id: str | None
    ) -> list[dict[str, Any]]:
        wanted = list(dict.fromkeys(i for c in claims for i in c["evidence_ids"]))
        quotes = await self.valid_quotes(wanted)
        return list(await asyncio.gather(*(self._one(c, quotes, run_id) for c in claims)))

    async def _one(self, claim: dict[str, Any], quotes: dict[str, str],
                   run_id: str | None) -> dict[str, Any]:
        valid = [i for i in dict.fromkeys(claim["evidence_ids"]) if i in quotes]
        if not valid:  # nothing real to check against: no model call (CLAUDE.md §1.4)
            return self._result(claim["id"], "unsupported", "no evidence", [])
        block = "\n".join(f"[{i}] {data(quotes[i])}" for i in valid)
        msgs = [{"role": "system", "content": self.prompt["system"]},
                {"role": "user",
                 "content": f"<claim>{data(claim['text'])}</claim>\n"
                            f"EVIDENCE:\n<evidence>\n{block}\n</evidence>"}]
        given = set(valid)
        for _attempt in range(2):
            raw = await self._llm(msgs, run_id)
            try:
                got = parse(raw)
                break
            except ValueError as exc:
                msgs = [*msgs, {"role": "assistant", "content": raw[:2000]},
                        {"role": "user", "content": self.prompt["retry_note"].format(error=exc)}]
        else:  # two unusable answers: a claim we can't check is not accepted
            return self._result(claim["id"], "unsupported", "check unavailable", [])
        cited = [i for i in got["used"] if i in given]
        if got["verdict"] != "unsupported" and (not cited or len(cited) != len(got["used"])):
            # The model said supported/partial but cited nothing real: never accept that.
            return self._result(claim["id"], "unsupported", "cited ids were not given", [])
        return self._result(claim["id"], got["verdict"], got["reason"], cited)

    async def _llm(self, msgs: list[dict[str, str]], run_id: str | None) -> str:
        req = LLMRequest(role="agents", model=self.model, run_id=run_id, temperature=0,
                         messages=[LLMMessage(**m) for m in msgs], max_tokens=400,
                         response_format={"type": "json_object"})
        try:
            for attempt in (0, 1):  # a 429 is waited out once, bounded; never a loop (§1.10)
                resp = await call(self.client, "POST", f"{self.tools}/llm",
                                  json=req.model_dump(mode="json"))
                if resp.status_code != 429:
                    break
                wait = float(resp.headers.get("Retry-After") or 1)
                if attempt or wait > self.rate_wait_max_s:
                    raise RateLimited(wait)
                await self.sleep(wait)
            resp.raise_for_status()
            data = resp.json()
            content = data["content"]
            spent = float(data.get("tokens_in") or 0) + float(data.get("tokens_out") or 0)
            cost = float(data.get("cost_usd") or 0)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise CheckerDown("tools") from exc
        usage = USAGE.get()
        if usage is not None:
            usage["tokens"] += spent
            usage["usd"] = round(usage["usd"] + cost, 6)
        return str(content)

    @staticmethod
    def _result(cid: str, verdict: str, reason: str, valid_ids: list[str]) -> dict[str, Any]:
        CHECKS.labels(verdict).inc()
        return {"id": cid, "supported": verdict == "supported", "verdict": verdict,
                "reason": reason, "valid_ids": valid_ids}
