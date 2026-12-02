from __future__ import annotations

from fastapi import Request

from gateway.services.errors import ServiceError

COOKIE = "session"


def current_user(request: Request) -> str:
    uid: str | None = request.app.state.auth.user_id(request.cookies.get(COOKIE))
    if uid is None:
        raise ServiceError(401, "unauthenticated", "log in first")
    return uid
