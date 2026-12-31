"""Shared FastAPI dependencies (pluggable user identity for app-team integration)."""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.models import User
from app.db.session import get_db_session


def get_optional_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str | None:
    """Resolve authenticated user ID from Bearer token first, else X-User-Id."""
    if authorization and authorization.lower().startswith("bearer "):
        claims = decode_access_token(authorization[7:].strip())
        if claims is not None:
            return str(claims["sub"])
    if x_user_id is None:
        return None
    cleaned = x_user_id.strip()
    return cleaned or None


def require_user_id(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str:
    """Require a valid Bearer token or non-empty X-User-Id header."""
    user_id = get_optional_user_id(authorization=authorization, x_user_id=x_user_id)
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Missing user identity. Sign in or provide 'X-User-Id'.",
        )
    return user_id


async def require_admin(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Require an active authenticated user with role == 'admin'."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Admin sign-in required. Provide a valid Bearer token.",
        )
    claims = decode_access_token(authorization[7:].strip())
    if claims is None:
        raise HTTPException(
            status_code=401,
            detail="Session expired or invalid. Please sign in again.",
        )

    user = (
        await session.execute(select(User).where(User.id == str(claims["sub"])))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Admin account not found or disabled.")
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Administrator access required for this endpoint.",
        )
    return user