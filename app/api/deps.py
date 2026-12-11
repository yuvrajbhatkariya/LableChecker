"""Shared FastAPI dependencies (pluggable user identity for app-team integration)."""
from __future__ import annotations

from fastapi import Header, HTTPException


def get_optional_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str | None:
    """Return authenticated user ID when provided; swap to JWT verification in production."""
    if x_user_id is None:
        return None
    cleaned = x_user_id.strip()
    return cleaned or None


def require_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str:
    """Require a non-empty user identifier for profile endpoints."""
    user_id = get_optional_user_id(x_user_id)
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Missing user identity. Provide the 'X-User-Id' header.",
        )
    return user_id