"""Accounts and sessions (U1): argon2id hashes, HS256 JWT in an httpOnly cookie."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from gateway.repositories.users import UserRepository
from gateway.services.errors import ServiceError

_HASHER = PasswordHasher()
# Verified against when the email is unknown, so both paths cost one argon2 check.
_DUMMY_HASH = _HASHER.hash("not-a-real-password")


class AuthService:
    def __init__(self, users: UserRepository, secret: str, session_hours: int) -> None:
        self.users = users
        self.secret = secret
        self.session_hours = session_hours

    async def register(self, email: str, password: str) -> str:
        user_id = await self.users.create(email.lower(), _HASHER.hash(password))
        if user_id is None:
            raise ServiceError(409, "email_taken", "an account with this email exists")
        return user_id

    async def login(self, email: str, password: str) -> str:
        row = await self.users.by_email(email.lower())
        try:
            _HASHER.verify(row["pw_hash"] if row else _DUMMY_HASH, password)
        except VerificationError:
            row = None
        if row is None:
            raise ServiceError(401, "bad_credentials", "wrong email or password")
        return self.token(row["id"])

    def token(self, user_id: str) -> str:
        now = datetime.now(UTC)
        claims = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=self.session_hours)}
        return jwt.encode(claims, self.secret, algorithm="HS256")

    def user_id(self, token: str | None) -> str | None:
        """The user id in a valid, unexpired token; None otherwise."""
        if not token:
            return None
        try:
            claims = jwt.decode(token, self.secret, algorithms=["HS256"],
                                options={"require": ["sub", "exp"]})
        except jwt.PyJWTError:
            return None
        sub = claims.get("sub")
        return sub if isinstance(sub, str) else None
