"""Unit tests for admin auth guard, role validation, and /admin console HTML."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.deps import require_admin
from app.api.v1.admin import AdminUserUpdateRequest
from app.core.security import create_access_token
from app.db.models import User
from app.main import app


def _mock_session_returning(user: User | None) -> AsyncMock:
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    session.execute.return_value = result
    return session


@pytest.mark.asyncio
async def test_require_admin_rejects_missing_or_non_admin() -> None:
    session = _mock_session_returning(None)
    with pytest.raises(HTTPException) as exc_missing:
        await require_admin(authorization=None, session=session)
    assert exc_missing.value.status_code == 401

    regular_user = User(
        id="u-1",
        email="user@example.com",
        name="Normal User",
        role="consumer",
        password_hash="scrypt$x$y",
        is_active=True,
    )
    tok = create_access_token(user_id="u-1", email="user@example.com")
    with pytest.raises(HTTPException) as exc_forbidden:
        await require_admin(authorization=f"Bearer {tok}", session=_mock_session_returning(regular_user))
    assert exc_forbidden.value.status_code == 403

    disabled_admin = User(
        id="a-1",
        email="admin@example.com",
        name="Disabled Admin",
        role="admin",
        password_hash="scrypt$x$y",
        is_active=False,
    )
    atok = create_access_token(user_id="a-1", email="admin@example.com")
    with pytest.raises(HTTPException) as exc_disabled:
        await require_admin(authorization=f"Bearer {atok}", session=_mock_session_returning(disabled_admin))
    assert exc_disabled.value.status_code == 401


@pytest.mark.asyncio
async def test_require_admin_allows_active_admin() -> None:
    admin_user = User(
        id="admin-1",
        email="admin@labelcompliance.in",
        name="Admin",
        role="admin",
        password_hash="scrypt$x$y",
        is_active=True,
    )
    tok = create_access_token(user_id="admin-1", email="admin@labelcompliance.in")
    resolved = await require_admin(
        authorization=f"Bearer {tok}",
        session=_mock_session_returning(admin_user),
    )
    assert resolved.id == "admin-1"
    assert resolved.role == "admin"


def test_admin_user_update_request_validates_role() -> None:
    req = AdminUserUpdateRequest(role="Inspector", is_active=True)
    assert req.role == "inspector"
    with pytest.raises(ValueError, match="role must be one of"):
        AdminUserUpdateRequest(role="superhacker")


def test_admin_console_html_serves_login_gate() -> None:
    client = TestClient(app)
    res = client.get("/admin")
    assert res.status_code == 200
    assert "Admin Console" in res.text
    assert "/api/v1/admin/overview" in res.text
