"""Protected Admin API endpoints for analytics, users, profiles, inspections, and audit logs."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.api.v1.inspections import VERIFIED_CLAUSE_STATUSES, get_coverage
from app.api.v1.profile import serialize_profile
from app.db.models import (
    AuditLog,
    Clause,
    Document,
    Finding,
    Inspection,
    Obligation,
    User,
    UserHealthProfile,
)
from app.db.session import get_db_session

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

ALLOWED_ADMIN_ROLES = {"consumer", "inspector", "admin"}


class AdminUserUpdateRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None

    @field_validator("role")
    @classmethod
    def _validate_role(cls, v: str | None) -> str | None:
        if v is None:
            return None
        norm = v.strip().lower()
        if norm not in ALLOWED_ADMIN_ROLES:
            raise ValueError(f"role must be one of {sorted(ALLOWED_ADMIN_ROLES)}")
        return norm


@router.get("/overview")
async def admin_overview(
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return executive analytics KPIs, trends, rule hotspots, and user profile insights."""
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    two_weeks_ago = now - timedelta(days=13)

    users = (await session.execute(select(User))).scalars().all()
    profiles = (await session.execute(select(UserHealthProfile))).scalars().all()
    inspections = (await session.execute(select(Inspection))).scalars().all()
    total_findings = (
        await session.execute(select(func.count(Finding.id)))
    ).scalar_one()

    verdict_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    daily_counts: Counter[str] = Counter()
    inspections_last_7d = 0

    for insp in inspections:
        status = (insp.overall_status or "PENDING").upper()
        verdict_counts[status] += 1
        category_counts[insp.product_category or "packaged_food"] += 1
        if insp.created_at is not None:
            created = insp.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if created >= week_ago:
                inspections_last_7d += 1
            if created.date() >= two_weeks_ago.date():
                daily_counts[created.date().isoformat()] += 1

    daily_series = []
    for offset in range(13, -1, -1):
        day = (now - timedelta(days=offset)).date().isoformat()
        daily_series.append({"date": day, "count": daily_counts.get(day, 0)})

    # Top flagged rule codes (NON_COMPLIANT or NEEDS_REVIEW)
    flagged_rows = (
        await session.execute(
            select(Obligation.rule_code, Finding.status)
            .join(Obligation, Finding.obligation_id == Obligation.id)
            .where(Finding.status.in_(["NON_COMPLIANT", "NEEDS_REVIEW"]))
        )
    ).all()
    rule_fail_counts: Counter[str] = Counter()
    rule_review_counts: Counter[str] = Counter()
    for code, st in flagged_rows:
        if st == "NON_COMPLIANT":
            rule_fail_counts[code] += 1
        else:
            rule_review_counts[code] += 1

    all_flagged_codes = set(rule_fail_counts) | set(rule_review_counts)
    top_failed_rules = sorted(
        [
            {
                "rule_code": code,
                "non_compliant": rule_fail_counts[code],
                "needs_review": rule_review_counts[code],
                "total": rule_fail_counts[code] + rule_review_counts[code],
            }
            for code in all_flagged_codes
        ],
        key=lambda r: (r["total"], r["non_compliant"]),
        reverse=True,
    )[:8]

    # Health profile distributions
    diet_counts: Counter[str] = Counter()
    allergen_counts: Counter[str] = Counter()
    condition_counts: Counter[str] = Counter()
    for p in profiles:
        diet_counts[p.dietary_preference or "any"] += 1
        for a in p.allergens or []:
            allergen_counts[str(a)] += 1
        for c in p.health_conditions or []:
            condition_counts[str(c)] += 1

    coverage = await get_coverage(session=session)

    role_counts = Counter(u.role for u in users)

    return {
        "admin": {"user_id": admin.id, "email": admin.email, "name": admin.name},
        "generated_at": now.isoformat(),
        "kpis": {
            "total_users": len(users),
            "active_users": sum(1 for u in users if u.is_active),
            "total_health_profiles": len(profiles),
            "total_inspections": len(inspections),
            "inspections_last_7d": inspections_last_7d,
            "total_findings": int(total_findings),
            "non_compliant_scans": verdict_counts.get("NON_COMPLIANT", 0),
            "needs_review_scans": verdict_counts.get("NEEDS_REVIEW", 0),
            "compliant_scans": verdict_counts.get("COMPLIANT", 0),
        },
        "roles": dict(role_counts),
        "verdict_breakdown": {
            "COMPLIANT": verdict_counts.get("COMPLIANT", 0),
            "NEEDS_REVIEW": verdict_counts.get("NEEDS_REVIEW", 0),
            "NON_COMPLIANT": verdict_counts.get("NON_COMPLIANT", 0),
            "NOT_APPLICABLE": verdict_counts.get("NOT_APPLICABLE", 0),
            "PENDING": verdict_counts.get("PENDING", 0),
        },
        "category_breakdown": [
            {"category": k, "count": v} for k, v in category_counts.most_common()
        ],
        "daily_scans": daily_series,
        "top_failed_rules": top_failed_rules,
        "diet_breakdown": [
            {"diet": k, "count": v} for k, v in diet_counts.most_common()
        ],
        "top_allergens": [
            {"allergen": k, "count": v} for k, v in allergen_counts.most_common(10)
        ],
        "top_conditions": [
            {"condition": k, "count": v} for k, v in condition_counts.most_common(10)
        ],
        "corpus": coverage,
    }


@router.get("/users")
async def admin_list_users(
    q: str | None = Query(default=None),
    role: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """List registered accounts plus guest device profiles with scan counts."""
    users = (
        await session.execute(select(User).order_by(desc(User.created_at)))
    ).scalars().all()
    profiles = (await session.execute(select(UserHealthProfile))).scalars().all()
    profile_map = {p.user_id: p for p in profiles}

    scan_rows = (
        await session.execute(
            select(
                Inspection.user_id,
                func.count(Inspection.id),
                func.max(Inspection.created_at),
            )
            .where(Inspection.user_id.is_not(None))
            .group_by(Inspection.user_id)
        )
    ).all()
    scan_stats = {
        str(uid): (int(cnt), last_dt.isoformat() if last_dt else None)
        for uid, cnt, last_dt in scan_rows
    }

    combined: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for u in users:
        seen_ids.add(u.id)
        prof = profile_map.get(u.id)
        cnt, last_dt = scan_stats.get(u.id, (0, None))
        combined.append(
            {
                "user_id": u.id,
                "email": u.email,
                "name": u.name,
                "role": u.role,
                "organization": u.organization,
                "is_active": u.is_active,
                "is_registered": True,
                "auth_provider": "google" if u.password_hash == "oauth:google" else "email",
                "has_health_profile": prof is not None,
                "dietary_preference": prof.dietary_preference if prof else None,
                "allergens": list(prof.allergens or []) if prof else [],
                "health_conditions": list(prof.health_conditions or []) if prof else [],
                "scan_count": cnt,
                "last_scan_at": last_dt,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
        )

    # Also surface guest users who created a health profile without registering
    for uid, prof in profile_map.items():
        if uid in seen_ids:
            continue
        cnt, last_dt = scan_stats.get(uid, (0, None))
        combined.append(
            {
                "user_id": uid,
                "email": "",
                "name": "Guest Device",
                "role": "guest",
                "organization": None,
                "is_active": True,
                "is_registered": False,
                "auth_provider": "guest",
                "has_health_profile": True,
                "dietary_preference": prof.dietary_preference,
                "allergens": list(prof.allergens or []),
                "health_conditions": list(prof.health_conditions or []),
                "scan_count": cnt,
                "last_scan_at": last_dt,
                "created_at": prof.created_at.isoformat() if prof.created_at else None,
            }
        )

    norm_role = role.strip().lower()
    if norm_role and norm_role != "all":
        combined = [item for item in combined if item["role"] == norm_role]

    if q and q.strip():
        needle = q.strip().lower()
        combined = [
            item
            for item in combined
            if needle in (item["name"] or "").lower()
            or needle in (item["email"] or "").lower()
            or needle in (item["user_id"] or "").lower()
            or needle in (item["organization"] or "").lower()
        ]

    total = len(combined)
    return {"total": total, "items": combined[offset : offset + limit]}


@router.get("/users/{user_id}")
async def admin_user_detail(
    user_id: str,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return full account info, health/allergy profile, and recent inspections for one user."""
    user = (
        await session.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    prof = (
        await session.execute(
            select(UserHealthProfile).where(UserHealthProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    if user is None and prof is None:
        raise HTTPException(status_code=404, detail="User or profile not found.")

    scans = (
        await session.execute(
            select(Inspection)
            .where(Inspection.user_id == user_id)
            .order_by(desc(Inspection.created_at))
            .limit(20)
        )
    ).scalars().all()

    return {
        "user": {
            "user_id": user.id if user else user_id,
            "email": user.email if user else "",
            "name": user.name if user else "Guest Device",
            "role": user.role if user else "guest",
            "organization": user.organization if user else None,
            "is_active": user.is_active if user else True,
            "is_registered": user is not None,
            "auth_provider": (
                "guest"
                if user is None
                else ("google" if user.password_hash == "oauth:google" else "email")
            ),
            "created_at": (
                user.created_at.isoformat()
                if user and user.created_at
                else (prof.created_at.isoformat() if prof and prof.created_at else None)
            ),
        },
        "health_profile": serialize_profile(prof) if prof else None,
        "recent_inspections": [
            {
                "inspection_id": s.id,
                "product_name": s.product_name,
                "product_category": s.product_category,
                "overall_status": s.overall_status,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in scans
        ],
    }


@router.patch("/users/{user_id}")
async def admin_update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Update a registered user's role or active status (audit-logged)."""
    user = (
        await session.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Registered user not found.")

    if user.id == admin.id:
        if payload.is_active is False:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own admin account.")
        if payload.role is not None and payload.role != "admin":
            raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")

    changes: dict[str, Any] = {}
    if payload.role is not None and payload.role != user.role:
        changes["role"] = {"from": user.role, "to": payload.role}
        user.role = payload.role
    if payload.is_active is not None and payload.is_active != user.is_active:
        changes["is_active"] = {"from": user.is_active, "to": payload.is_active}
        user.is_active = payload.is_active

    if changes:
        session.add(
            AuditLog(
                actor=admin.email,
                action="admin_update_user",
                entity_type="user",
                entity_id=user.id,
                details=changes,
            )
        )
        await session.commit()
        await session.refresh(user)

    return {
        "user_id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "is_active": user.is_active,
        "changes": changes,
    }


@router.get("/inspections")
async def admin_list_inspections(
    q: str | None = Query(default=None),
    status: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """List label inspections with finding status summaries and owner metadata."""
    inspections = (
        await session.execute(select(Inspection).order_by(desc(Inspection.created_at)))
    ).scalars().all()

    users = (await session.execute(select(User.id, User.email, User.name))).all()
    user_lookup = {str(uid): {"email": email, "name": name} for uid, email, name in users}

    finding_rows = (
        await session.execute(
            select(Finding.inspection_id, Finding.status, func.count(Finding.id))
            .where(Finding.inspection_id.is_not(None))
            .group_by(Finding.inspection_id, Finding.status)
        )
    ).all()
    kpi_by_insp: dict[int, dict[str, int]] = {}
    for iid, st, cnt in finding_rows:
        bucket = kpi_by_insp.setdefault(
            int(iid), {"COMPLIANT": 0, "NON_COMPLIANT": 0, "NEEDS_REVIEW": 0, "NOT_APPLICABLE": 0}
        )
        bucket[str(st).upper()] = int(cnt)

    items: list[dict[str, Any]] = []
    for insp in inspections:
        owner = user_lookup.get(insp.user_id or "")
        counts = kpi_by_insp.get(
            insp.id, {"COMPLIANT": 0, "NON_COMPLIANT": 0, "NEEDS_REVIEW": 0, "NOT_APPLICABLE": 0}
        )
        items.append(
            {
                "inspection_id": insp.id,
                "product_name": insp.product_name or f"Inspection #{insp.id}",
                "product_category": insp.product_category,
                "overall_status": insp.overall_status,
                "user_id": insp.user_id,
                "owner_name": owner["name"] if owner else ("Guest" if insp.user_id else "Anonymous"),
                "owner_email": owner["email"] if owner else "",
                "finding_counts": counts,
                "report_pdf_url": f"/api/v1/inspections/{insp.id}/report.pdf",
                "created_at": insp.created_at.isoformat() if insp.created_at else None,
            }
        )

    norm_status = status.strip().upper()
    if norm_status and norm_status != "ALL":
        items = [x for x in items if (x["overall_status"] or "").upper() == norm_status]

    if q and q.strip():
        needle = q.strip().lower()
        items = [
            x
            for x in items
            if needle in str(x["inspection_id"])
            or needle in (x["product_name"] or "").lower()
            or needle in (x["owner_email"] or "").lower()
            or needle in (x["owner_name"] or "").lower()
            or needle in (x["user_id"] or "").lower()
        ]

    return {"total": len(items), "items": items[offset : offset + limit]}


@router.delete("/inspections/{inspection_id}")
async def admin_delete_inspection(
    inspection_id: int,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Delete an inspection record (cascade removes its findings) and write audit entry."""
    insp = (
        await session.execute(select(Inspection).where(Inspection.id == inspection_id))
    ).scalar_one_or_none()
    if insp is None:
        raise HTTPException(status_code=404, detail=f"Inspection #{inspection_id} not found.")

    product_name = insp.product_name
    await session.delete(insp)
    session.add(
        AuditLog(
            actor=admin.email,
            action="admin_delete_inspection",
            entity_type="inspection",
            entity_id=str(inspection_id),
            details={"product_name": product_name},
        )
    )
    await session.commit()
    return {"deleted": True, "inspection_id": inspection_id}


@router.get("/documents")
async def admin_list_documents(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List regulatory documents with detailed clause and obligation coverage."""
    docs = (await session.execute(select(Document).order_by(Document.id.asc()))).scalars().all()
    clauses = (
        await session.execute(
            select(Clause.id, Clause.document_id, Clause.verification_status, Clause.actionable)
        )
    ).all()
    covered_ids = set(
        (
            await session.execute(
                select(Obligation.clause_id).where(
                    Obligation.clause_id.is_not(None),
                    Obligation.status == "verified",
                    Obligation.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )

    stats: dict[int, dict[str, int]] = {}
    for cid, did, vstatus, actionable in clauses:
        b = stats.setdefault(
            int(did),
            {"total": 0, "verified": 0, "covered": 0, "non_actionable": 0, "uncovered": 0},
        )
        b["total"] += 1
        if vstatus in VERIFIED_CLAUSE_STATUSES:
            b["verified"] += 1
            if cid in covered_ids:
                b["covered"] += 1
            elif actionable is False:
                b["non_actionable"] += 1
            else:
                b["uncovered"] += 1

    return [
        {
            "document_id": d.id,
            "title": d.title,
            "notification_number": d.notification_number,
            "document_sha256": d.document_sha256,
            "official_url": d.official_url,
            "mirror_url": d.mirror_url,
            "smart_open_url": f"/api/v1/documents/{d.id}/open",
            "counts": stats.get(
                d.id, {"total": 0, "verified": 0, "covered": 0, "non_actionable": 0, "uncovered": 0}
            ),
        }
        for d in docs
    ]


@router.get("/audit-logs")
async def admin_audit_logs(
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return latest immutable audit log events."""
    rows = (
        await session.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit))
    ).scalars().all()

    items = [
        {
            "id": r.id,
            "actor": r.actor,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details or {},
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    if q and q.strip():
        needle = q.strip().lower()
        items = [
            x
            for x in items
            if needle in (x["actor"] or "").lower()
            or needle in (x["action"] or "").lower()
            or needle in (x["entity_type"] or "").lower()
            or needle in (x["entity_id"] or "").lower()
        ]
    return {"total": len(items), "items": items}
