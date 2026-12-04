import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.rate_limit import rate_limit
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import AuthSession, User

DbSession = Annotated[Session, Depends(get_db)]


@dataclass
class AuthContext:
    user: User
    session_id: uuid.UUID


def _extract_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(get_settings().session_cookie_name)


def get_auth_context(request: Request, db: DbSession) -> AuthContext:
    token = _extract_token(request)
    if not token:
        raise UnauthorizedError()
    payload = decode_access_token(token)
    if payload is None:
        raise UnauthorizedError("Invalid or expired session")
    session = db.get(AuthSession, payload.session_id)
    now = datetime.now(UTC)
    if (
        session is None
        or session.user_id != payload.user_id
        or session.revoked_at is not None
        or session.expires_at <= now
    ):
        raise UnauthorizedError("Invalid or expired session")
    user = db.scalar(
        select(User).where(
            User.id == payload.user_id, User.deleted_at.is_(None), User.is_active.is_(True)
        )
    )
    if user is None:
        raise UnauthorizedError("Account is not active")
    return AuthContext(user=user, session_id=session.id)


def get_current_user(ctx: Annotated[AuthContext, Depends(get_auth_context)]) -> User:
    return ctx.user


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]

auth_rate_limit = rate_limit("auth", lambda: get_settings().rate_limit_auth_per_minute)
default_rate_limit = rate_limit("api", lambda: get_settings().rate_limit_default_per_minute)
