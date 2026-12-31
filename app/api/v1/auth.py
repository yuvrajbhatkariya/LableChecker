"""Email + password authentication endpoints (register, login, me)."""
from __future__ import annotations

import asyncio
import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_google_id_token,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db_session

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=160)
    role: str = Field(default="consumer")
    organization: str | None = Field(default=None, max_length=255)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        norm = v.strip().lower()
        if not _EMAIL_RE.match(norm):
            raise ValueError("Please provide a valid email address.")
        return norm

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        norm = v.strip()
        if not norm:
            raise ValueError("Name is required.")
        return norm

    @field_validator("role")
    @classmethod
    def _clean_role(cls, v: str) -> str:
        norm = v.strip().lower()
        return norm if norm in {"consumer", "inspector"} else "consumer"


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return v.strip().lower()


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(..., min_length=10, max_length=4096)
    role: str = Field(default="consumer")

    @field_validator("role")
    @classmethod
    def _clean_role(cls, v: str) -> str:
        norm = v.strip().lower()
        return norm if norm in {"consumer", "inspector"} else "consumer"


def _serialize_user(user: User) -> dict[str, Any]:
    return {
        "user_id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "organization": user.organization,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register", status_code=201)
async def register(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    existing = (
        await session.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists. Please sign in instead.",
        )

    user = User(
        id=str(uuid.uuid4()),
        email=payload.email,
        name=payload.name,
        role=payload.role,
        organization=(payload.organization or "").strip() or None,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.post("/login")
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    user = (
        await session.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    token = create_access_token(user_id=user.id, email=user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.post("/google")
async def google_sign_in(
    payload: GoogleAuthRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    client_id = settings.google_oauth_client_id
    if not client_id:
        raise HTTPException(
            status_code=503,
            detail=(
                "Google Sign-In is not configured on the server yet. "
                "Add GOOGLE_OAUTH_CLIENT_ID to your .env file."
            ),
        )

    try:
        profile = await asyncio.to_thread(
            verify_google_id_token,
            payload.id_token,
            client_id=client_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail="Could not verify your Google sign-in token. Please try again.",
        ) from exc

    user = (
        await session.execute(select(User).where(User.email == profile["email"]))
    ).scalar_one_or_none()

    if user is None:
        user = User(
            id=str(uuid.uuid4()),
            email=profile["email"],
            name=profile["name"],
            role=payload.role,
            organization=None,
            password_hash="oauth:google",
            is_active=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    elif not user.is_active:
        raise HTTPException(status_code=401, detail="Account is disabled.")

    token = create_access_token(user_id=user.id, email=user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


@router.get("/config")
async def get_auth_config() -> dict[str, Any]:
    """Expose public (non-secret) auth config so mobile clients need zero manual flags."""
    cid = settings.google_oauth_client_id
    return {
        "google_enabled": bool(cid),
        "google_client_id": cid,
    }


@router.get("/me")
async def get_me(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = authorization[7:].strip()
    claims = decode_access_token(token)
    if claims is None:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    user = (
        await session.execute(select(User).where(User.id == claims["sub"]))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account not found.")
    return _serialize_user(user)
