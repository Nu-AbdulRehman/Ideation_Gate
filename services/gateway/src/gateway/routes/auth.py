from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from contracts import StudentProfile
from gateway.routes.deps import COOKIE, current_user
from gateway.schemas import Credentials
from gateway.services.errors import ServiceError

router = APIRouter()


@router.post("/auth/register", status_code=201)
async def register(body: Credentials, request: Request) -> dict[str, str]:
    return {"user_id": await request.app.state.auth.register(body.email, body.password)}


@router.post("/auth/login")
async def login(body: Credentials, request: Request, response: Response) -> dict[str, str]:
    token = await request.app.state.auth.login(body.email, body.password)
    s = request.app.state.settings
    response.set_cookie(COOKIE, token, max_age=s.session_hours * 3600, httponly=True,
                        samesite="lax", secure=s.cookie_secure, path="/")
    return {"status": "ok"}


@router.post("/auth/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


@router.get("/profile")
async def get_profile(request: Request, uid: str = Depends(current_user)) -> StudentProfile:
    profile: StudentProfile | None = await request.app.state.profiles.get(uid)
    if profile is None:
        raise ServiceError(404, "not_found", "no profile yet")
    return profile


@router.put("/profile")
async def put_profile(body: dict[str, Any], request: Request,
                      uid: str = Depends(current_user)) -> StudentProfile:
    profile: StudentProfile = await request.app.state.profiles.put(uid, body)
    return profile
