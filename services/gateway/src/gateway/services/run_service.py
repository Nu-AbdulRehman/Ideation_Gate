"""Start runs, relay answers/approvals, challenge and what-if, stream run events (U2–U8).

The gateway owns the `runs` row (ownership checks) and hands the work to M3. If M3 refuses
or is down, everything this request wrote is removed: nothing is half-written (M1 §11).
Free text from the user (idea, niche, answer) passes the M12 input rail first.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
from collections.abc import AsyncIterator
from typing import Any

from gateway.clients.upstream import CriticClient, OrchestratorClient
from gateway.repositories.db import Row
from gateway.repositories.ideas import IdeaRepository
from gateway.repositories.profiles import ProfileRepository
from gateway.repositories.redis_store import RedisStore
from gateway.repositories.runs import RunRepository
from gateway.services.cache import VerdictCache
from gateway.services.errors import ServiceError

EVENTS = {"step", "tool", "cost", "question", "approval", "done", "error"}
STREAM_ID = re.compile(r"^\d{1,20}-\d{1,20}$")
log = logging.getLogger("gateway")
BLOCK_MS = 5000


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


class RunService:
    def __init__(self, runs: RunRepository, ideas: IdeaRepository,
                 profiles: ProfileRepository, orchestrator: OrchestratorClient,
                 critic: CriticClient, cache: VerdictCache, store: RedisStore,
                 sse_max_seconds: int) -> None:
        self.runs = runs
        self.ideas = ideas
        self.profiles = profiles
        self.orch = orchestrator
        self.critic = critic
        self.cache = cache
        self.store = store
        self.sse_max_seconds = sse_max_seconds

    # ---------- helpers ----------

    async def _profile(self, user_id: str) -> Row:
        p = await self.profiles.get(user_id)
        if p is None:
            raise ServiceError(409, "profile_required", "save your profile first (U1)")
        return p

    async def own_idea(self, user_id: str, idea_id: str) -> None:
        owner = await self.ideas.owner(idea_id)
        if owner is None:
            raise ServiceError(404, "not_found", "no such idea")
        if owner != user_id:
            raise ServiceError(403, "forbidden", "not your idea")

    async def own_run(self, user_id: str, run_id: str) -> Row:
        run = await self.runs.get(run_id)
        if run is None:
            raise ServiceError(404, "not_found", "no such run")
        if run["user_id"] != user_id:
            raise ServiceError(403, "forbidden", "not your run")
        return run

    async def _hand_off(self, run_id: str, path: str, body: dict[str, Any]) -> None:
        try:
            await self.orch.post(path, body, run_id)
        except ServiceError:
            await self.runs.delete(run_id)
            raise

    # ---------- start ----------

    async def validate(self, user_id: str, idea_text: str | None,
                       idea_id: str | None) -> dict[str, Any]:
        if (idea_text is None) == (idea_id is None):
            raise ServiceError(422, "validation", "send exactly one of idea_text or idea_id")
        profile = await self._profile(user_id)
        created = False
        if idea_text is not None:
            await self.critic.input_rail(idea_text)
            idea_id = new_id("idea")
            title = idea_text.strip().splitlines()[0][:80]
            await self.ideas.create(idea_id, user_id, title, idea_text)
            version, text, created = 1, idea_text, True
        else:
            assert idea_id is not None
            await self.own_idea(user_id, idea_id)
            row = await self.ideas.version(idea_id)
            if row is None:
                raise ServiceError(404, "not_found", "idea has no versions")
            version, text = int(row["version"]), row["text"]
            cached = await self.cache.get(idea_id, version, profile["version"])
            if cached is not None:  # visible to the user and the run record (U9, §1.11)
                run_id = new_id("run")
                await self.runs.create(run_id, user_id, "validate", "DONE", idea_id=idea_id,
                                       version=version, profile_version=profile["version"],
                                       result=cached, cache_hit=True)
                return {"run_id": run_id, "idea_id": idea_id, "version": version,
                        "cache_hit": True}

        run_id = new_id("run")
        await self.runs.create(run_id, user_id, "validate", "PENDING", idea_id=idea_id,
                               version=version, profile_version=profile["version"])
        try:
            await self._hand_off(run_id, "/runs", {
                "run_id": run_id, "kind": "validate", "user_id": user_id, "idea_id": idea_id,
                "version": version, "idea_text": text, "profile": _jsonable(profile),
                "profile_version": profile["version"],
            })
        except ServiceError:
            if created:
                await self.ideas.delete(idea_id)
            raise
        return {"run_id": run_id, "idea_id": idea_id, "version": version, "cache_hit": False}

    async def discover(self, user_id: str, niche: str | None, count: int) -> dict[str, Any]:
        profile = await self._profile(user_id)
        if niche:
            await self.critic.input_rail(niche)
        run_id = new_id("run")
        await self.runs.create(run_id, user_id, "discover", "PENDING",
                               profile_version=profile["version"])
        await self._hand_off(run_id, "/runs", {
            "run_id": run_id, "kind": "discover", "user_id": user_id, "niche": niche,
            "count": count, "profile": _jsonable(profile),
            "profile_version": profile["version"],
        })
        return {"run_id": run_id}

    async def challenge(self, user_id: str, idea_id: str, version: int, dimension: str,
                        claim_index: int) -> dict[str, Any]:
        await self.own_idea(user_id, idea_id)
        if await self.ideas.version(idea_id, version) is None:
            raise ServiceError(404, "not_found", "no such version")
        run_id = new_id("run")
        await self.runs.create(run_id, user_id, "challenge", "PENDING", idea_id=idea_id,
                               version=version)
        await self._hand_off(run_id, f"/ideas/{idea_id}/challenge", {
            "run_id": run_id, "version": version, "dimension": dimension,
            "claim_index": claim_index,
        })
        await self.cache.mark_challenged(idea_id, version)  # CLAUDE.md §1.11
        return {"run_id": run_id}

    async def whatif(self, user_id: str, idea_id: str, version: int,
                     change_index: int) -> dict[str, Any]:
        await self.own_idea(user_id, idea_id)
        if await self.ideas.version(idea_id, version) is None:
            raise ServiceError(404, "not_found", "no such version")
        new_version = await self.ideas.add_version(idea_id, version,
                                                   {"change_index": change_index})
        if new_version is None:
            raise ServiceError(409, "version_conflict", "another change landed; retry")
        run_id = new_id("run")
        await self.runs.create(run_id, user_id, "whatif", "PENDING", idea_id=idea_id,
                               version=new_version)
        try:
            await self._hand_off(run_id, f"/ideas/{idea_id}/whatif", {
                "run_id": run_id, "version": version, "new_version": new_version,
                "change_index": change_index,
            })
        except ServiceError:
            await self.ideas.delete_version(idea_id, new_version)
            raise
        return {"run_id": run_id, "new_version": new_version}

    # ---------- during a run ----------

    async def get(self, user_id: str, run_id: str) -> dict[str, Any]:
        run = await self.own_run(user_id, run_id)
        result = run["result"]
        if (run["kind"] == "validate" and run["state"] == "DONE" and not run["cache_hit"]
                and isinstance(result, dict) and run["idea_id"]):
            await self.cache.put(run["idea_id"], run["version"], run["profile_version"] or 0,
                                 result)
        return {
            "run_id": run["id"], "kind": run["kind"], "state": run["state"],
            "idea_id": run["idea_id"], "version": run["version"], "result": result,
            "pending_question": run["pending_question"],
            "pending_approval": run["pending_approval"], "spent": run["spent"],
            "cache_hit": run["cache_hit"],
        }

    async def answer(self, user_id: str, run_id: str, question_id: str, answer: str) -> None:
        await self.own_run(user_id, run_id)
        await self.critic.input_rail(answer)
        await self.orch.post(f"/runs/{run_id}/answer",
                             {"question_id": question_id, "answer": answer}, run_id)

    async def approve(self, user_id: str, run_id: str, approval_id: str, decision: str) -> None:
        await self.own_run(user_id, run_id)
        await self.orch.post(f"/runs/{run_id}/approve",
                             {"approval_id": approval_id, "decision": decision}, run_id)

    async def events(self, user_id: str, run_id: str,
                     last_event_id: str | None) -> AsyncIterator[str]:
        """Check ownership now; return the SSE generator (bounded by sse_max_seconds)."""
        await self.own_run(user_id, run_id)
        if last_event_id is not None and not STREAM_ID.match(last_event_id):
            raise ServiceError(422, "validation", "bad Last-Event-ID")
        return self._stream(f"run:{run_id}:events", last_event_id or "0-0")

    async def _stream(self, key: str, last: str) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.sse_max_seconds
        while loop.time() < deadline:
            try:
                entries = await self.store.read_stream(key, last, BLOCK_MS)
            except Exception as exc:
                # The UI falls back to polling GET /runs/{id} (M1 design §11).
                log.warning("run event stream unavailable: %s", type(exc).__name__)
                yield 'event: error\ndata: {"error": "events_unavailable"}\n\n'
                return
            if not entries:
                yield ": keepalive\n\n"
                continue
            for eid, fields in entries:
                last = eid
                event = fields.get("event", "step")
                event = event if event in EVENTS else "step"
                data = "".join(f"data: {line}\n" for line in
                               fields.get("data", "{}").split("\n"))
                yield f"id: {eid}\nevent: {event}\n{data}\n"
                if event in ("done", "error"):
                    return


def _jsonable(row: Row) -> dict[str, Any]:
    return json.loads(json.dumps(row, default=str))
