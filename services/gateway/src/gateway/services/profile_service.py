"""Profile read/update with a version counter (U1, M2). Validated against the shared
StudentProfile contract (G§2.1)."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from contracts import StudentProfile
from gateway.repositories.profiles import ProfileRepository
from gateway.services.errors import ServiceError


class ProfileService:
    def __init__(self, profiles: ProfileRepository) -> None:
        self.profiles = profiles

    async def get(self, user_id: str) -> StudentProfile | None:
        row = await self.profiles.get(user_id)
        return StudentProfile.model_validate(row) if row else None

    async def put(self, user_id: str, body: dict[str, Any]) -> StudentProfile:
        # user_id and version are the server's, never the client's.
        data = {**body, "user_id": user_id, "version": 1}
        try:
            profile = StudentProfile.model_validate(data)
        except ValidationError as exc:
            fields = ", ".join(".".join(map(str, e["loc"])) for e in exc.errors())
            raise ServiceError(422, "validation", f"invalid profile fields: {fields}") from exc
        row = await self.profiles.upsert(profile.model_dump())
        return StudentProfile.model_validate(row)
