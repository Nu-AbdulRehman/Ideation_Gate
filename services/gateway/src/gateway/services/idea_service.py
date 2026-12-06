"""History, versions and compare (U9)."""

from __future__ import annotations

import re
from typing import Any

from gateway.repositories.ideas import IdeaRepository
from gateway.services.errors import ServiceError
from gateway.services.run_service import RunService

PAGE_SIZE = 20
_REF = re.compile(r"^(idea_[0-9a-f]{1,32}):(\d{1,6})$")


class IdeaService:
    def __init__(self, ideas: IdeaRepository, runs: RunService) -> None:
        self.ideas = ideas
        self.runs = runs  # ownership checks live in one place

    async def history(self, user_id: str, page: int) -> list[dict[str, Any]]:
        return await self.ideas.list_for_user(user_id, PAGE_SIZE, (page - 1) * PAGE_SIZE)

    async def versions(self, user_id: str, idea_id: str) -> list[dict[str, Any]]:
        await self.runs.own_idea(user_id, idea_id)
        return await self.ideas.versions(idea_id)

    async def card(self, user_id: str, idea_id: str, version: int) -> dict[str, Any]:
        await self.runs.own_idea(user_id, idea_id)
        doc = await self.ideas.card(idea_id, version)
        if doc is None:
            raise ServiceError(404, "not_found", "that version has no verdict yet")
        return doc

    async def compare(self, user_id: str, a: str, b: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, ref in (("a", a), ("b", b)):
            m = _REF.match(ref)
            if not m:
                raise ServiceError(422, "validation", f"{name} must look like idea_x:2")
            idea_id, version = m.group(1), int(m.group(2))
            await self.runs.own_idea(user_id, idea_id)
            rows = await self.ideas.scores(idea_id, version)
            out[name] = {"idea_id": idea_id, "version": version,
                         "scores": {r["dimension"]: {"score": r["score"],
                                                     "confidence": r["confidence"]}
                                    for r in rows}}
        return out
