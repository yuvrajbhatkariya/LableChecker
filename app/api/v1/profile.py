"""Editable user health, diet, and allergen profile endpoints for client apps."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.personalizer import (
    ALLERGEN_OPTIONS,
    DIETARY_OPTIONS,
    HEALTH_CONDITION_OPTIONS,
)
from app.api.deps import require_user_id
from app.db.models import AuditLog, UserHealthProfile
from app.db.session import get_db_session

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


class HealthProfileUpsert(BaseModel):
    """Payload submitted during onboarding or when editing health status."""

    dietary_preference: str = Field(default="any")
    allergens: list[str] = Field(default_factory=list)
    health_conditions: list[str] = Field(default_factory=list)
    custom_avoid_list: list[str] = Field(default_factory=list)
    other_allergies: str | None = Field(default=None, max_length=500)
    other_health_notes: str | None = Field(default=None, max_length=1000)
    consent_accepted: bool = Field(
        default=True,
        description="Explicit user consent to store health preferences for label alerts.",
    )

    @field_validator("dietary_preference")
    @classmethod
    def _validate_diet(cls, v: str) -> str:
        norm = v.strip().lower()
        if norm not in DIETARY_OPTIONS:
            raise ValueError(
                f"Unsupported dietary_preference {v!r}. Allowed: {sorted(DIETARY_OPTIONS)}"
            )
        return norm

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in items:
            norm = item.strip().lower()
            if not norm:
                continue
            if norm not in ALLERGEN_OPTIONS:
                raise ValueError(
                    f"Unsupported allergen {item!r}. Allowed: {sorted(ALLERGEN_OPTIONS)}"
                )
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned

    @field_validator("health_conditions")
    @classmethod
    def _validate_conditions(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in items:
            norm = item.strip().lower()
            if not norm:
                continue
            if norm not in HEALTH_CONDITION_OPTIONS:
                raise ValueError(
                    f"Unsupported health_condition {item!r}. Allowed: {sorted(HEALTH_CONDITION_OPTIONS)}"
                )
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned

    @field_validator("custom_avoid_list")
    @classmethod
    def _validate_custom(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in items:
            trimmed = item.strip()
            if not trimmed or len(trimmed) > 80:
                continue
            key = trimmed.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(trimmed)
        return cleaned[:25]

    @field_validator("other_allergies", "other_health_notes")
    @classmethod
    def _clean_free_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


def serialize_profile(row: UserHealthProfile) -> dict[str, Any]:
    """Convert ORM row into a JSON-safe snapshot dict."""
    return {
        "user_id": row.user_id,
        "profile_completed": True,
        "dietary_preference": row.dietary_preference,
        "allergens": list(row.allergens or []),
        "health_conditions": list(row.health_conditions or []),
        "custom_avoid_list": list(row.custom_avoid_list or []),
        "other_allergies": row.other_allergies,
        "other_health_notes": row.other_health_notes,
        "consent_accepted_at": (
            row.consent_accepted_at.isoformat() if row.consent_accepted_at else None
        ),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/options")
async def get_profile_options() -> dict[str, Any]:
    """Return allowed onboarding & edit-profile choices for client UI rendering."""
    return {
        "dietary_preferences": [
            {"code": k, "label": v} for k, v in DIETARY_OPTIONS.items()
        ],
        "allergens": [
            {"code": k, "label": v} for k, v in ALLERGEN_OPTIONS.items()
        ],
        "health_conditions": [
            {"code": k, "label": v} for k, v in HEALTH_CONDITION_OPTIONS.items()
        ],
        "supports_other_allergies": True,
        "supports_other_health_notes": True,
    }


@router.get("")
async def get_profile(
    user_id: str = Depends(require_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return the user's current editable health profile (or empty state on first login)."""
    row = (
        await session.execute(
            select(UserHealthProfile).where(UserHealthProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        return {
            "user_id": user_id,
            "profile_completed": False,
            "dietary_preference": "any",
            "allergens": [],
            "health_conditions": [],
            "custom_avoid_list": [],
            "other_allergies": None,
            "other_health_notes": None,
            "consent_accepted_at": None,
            "updated_at": None,
        }
    return serialize_profile(row)


@router.put("")
async def upsert_profile(
    payload: HealthProfileUpsert,
    user_id: str = Depends(require_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Create or update a user's health profile (onboarding + anytime edits)."""
    now = datetime.now(timezone.utc)
    row = (
        await session.execute(
            select(UserHealthProfile).where(UserHealthProfile.user_id == user_id)
        )
    ).scalar_one_or_none()

    if row is None:
        row = UserHealthProfile(
            user_id=user_id,
            dietary_preference=payload.dietary_preference,
            allergens=payload.allergens,
            health_conditions=payload.health_conditions,
            custom_avoid_list=payload.custom_avoid_list,
            other_allergies=payload.other_allergies,
            other_health_notes=payload.other_health_notes,
            consent_accepted_at=now if payload.consent_accepted else None,
        )
        session.add(row)
        action = "create_health_profile"
    else:
        row.dietary_preference = payload.dietary_preference
        row.allergens = payload.allergens
        row.health_conditions = payload.health_conditions
        row.custom_avoid_list = payload.custom_avoid_list
        row.other_allergies = payload.other_allergies
        row.other_health_notes = payload.other_health_notes
        if payload.consent_accepted and row.consent_accepted_at is None:
            row.consent_accepted_at = now
        row.updated_at = now
        action = "update_health_profile"

    session.add(
        AuditLog(
            actor=user_id,
            action=action,
            entity_type="user_health_profile",
            entity_id=user_id,
            details={
                "dietary_preference": payload.dietary_preference,
                "allergens_count": len(payload.allergens),
                "health_conditions_count": len(payload.health_conditions),
                "has_other_allergies": bool(payload.other_allergies),
                "has_other_health_notes": bool(payload.other_health_notes),
            },
        )
    )
    await session.commit()
    await session.refresh(row)
    return serialize_profile(row)


@router.delete("")
async def delete_profile(
    user_id: str = Depends(require_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Erase the user's stored health preferences (DPDP withdrawal / data erasure)."""
    result = await session.execute(
        delete(UserHealthProfile).where(UserHealthProfile.user_id == user_id)
    )
    deleted = bool(result.rowcount)
    if deleted:
        session.add(
            AuditLog(
                actor=user_id,
                action="delete_health_profile",
                entity_type="user_health_profile",
                entity_id=user_id,
                details={},
            )
        )
    await session.commit()
    return {"user_id": user_id, "deleted": deleted}