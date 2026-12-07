"""Inspection evaluation endpoint wiring quality gating, extraction, rules, and audit logs."""
from __future__ import annotations

import base64
import binascii
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Finding, Obligation
from app.db.session import get_db_session
from app.rules.engine import evaluate_label_facts
from app.rules.repository import resolve_clause_refs
from app.rules.schemas import ComplianceReport, LabelFacts
from app.vision.extractor import InsufficientViewsError, extract_label_facts_from_views

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/inspections", tags=["inspections"])

_RULE_CITES: list[str] = [
    "5(1)",
    "5(2)",
    "5(3)(b)",
    "5(3)(c)",
    "5(4)(c)",
    "5(6)(a)",
    "5(7)(a)",
    "5(10)(a)",
    "5(14)",
    "6(3)",
    "8(1)",
]


class InspectionRequest(BaseModel):
    """Payload for evaluating a packaged food label from facts and/or multi-view images."""

    product_code: str | None = None
    doc_sha: str | None = None
    facts: LabelFacts | None = None
    views_base64: dict[str, str] = Field(default_factory=dict)
    min_views: int = Field(default=2, ge=1, le=6)
    skip_quality_gate: bool = False


class InspectionResponse(BaseModel):
    """Inspection verdict, persisted audit IDs, and image quality diagnostics."""

    product_code: str | None = None
    evaluated_at: str
    audit_log_id: int
    finding_ids: list[int]
    rejected_views: dict[str, list[str]] = Field(default_factory=dict)
    report: ComplianceReport


def _decode_views(raw_views: dict[str, str]) -> dict[str, bytes]:
    """Decode base64 image payloads into raw bytes."""
    decoded: dict[str, bytes] = {}
    for view_name, b64_str in raw_views.items():
        if not view_name.strip():
            raise HTTPException(status_code=400, detail="View name must not be empty.")
        try:
            decoded[view_name.strip()] = base64.b64decode(b64_str, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid base64 image for view '{view_name}'.",
            ) from exc
    return decoded


async def _ensure_obligations(session: AsyncSession, rule_codes: list[str]) -> dict[str, int]:
    """Return a mapping of rule_code -> Obligation.id, creating missing rows."""
    existing = (
        await session.execute(select(Obligation).where(Obligation.rule_code.in_(rule_codes)))
    ).scalars().all()
    by_code: dict[str, int] = {row.rule_code: row.id for row in existing}

    for code in rule_codes:
        if code not in by_code:
            row = Obligation(rule_code=code)
            session.add(row)
            await session.flush()
            by_code[code] = row.id
    return by_code


@router.post("", response_model=InspectionResponse)
async def create_inspection(
    payload: InspectionRequest,
    session: AsyncSession = Depends(get_db_session),
) -> InspectionResponse:
    """Evaluate label compliance deterministically and persist Finding + AuditLog records."""
    rejected_views: dict[str, list[str]] = {}

    if payload.views_base64:
        decoded_views = _decode_views(payload.views_base64)
        try:
            vision_out = extract_label_facts_from_views(
                decoded_views,
                min_views=payload.min_views,
                skip_quality_gate=payload.skip_quality_gate,
            )
        except InsufficientViewsError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Vision extraction failed during inspection.")
            raise HTTPException(status_code=502, detail=f"Vision extraction error: {exc}") from exc

        rejected_views = vision_out.rejected_views
        base_facts = vision_out.facts
        if payload.facts is not None:
            override_data = payload.facts.model_dump(exclude_unset=True)
            merged_data: dict[str, Any] = {**base_facts.model_dump(), **override_data}
            facts = LabelFacts.model_validate(merged_data)
        else:
            facts = base_facts
    elif payload.facts is not None:
        facts = payload.facts
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'facts' or at least one image in 'views_base64'.",
        )

    clause_refs = await resolve_clause_refs(session, _RULE_CITES, doc_sha=payload.doc_sha)
    report = evaluate_label_facts(facts, clause_refs=clause_refs)

    rule_codes = [r.rule_code for r in report.results]
    obligation_ids = await _ensure_obligations(session, rule_codes)

    finding_ids: list[int] = []
    for item in report.results:
        finding = Finding(
            obligation_id=obligation_ids.get(item.rule_code),
            status=item.status.value,
        )
        session.add(finding)
        await session.flush()
        finding_ids.append(finding.id)

    evaluated_at = datetime.now(timezone.utc).isoformat()
    audit = AuditLog(
        action="inspection_evaluated",
        details={
            "product_code": payload.product_code,
            "doc_sha": payload.doc_sha,
            "evaluated_at": evaluated_at,
            "overall_status": report.overall_status,
            "passed_count": report.passed_count,
            "failed_count": report.failed_count,
            "needs_review_count": report.needs_review_count,
            "rejected_views": rejected_views,
            "finding_ids": finding_ids,
        },
    )
    session.add(audit)
    await session.flush()
    audit_id = audit.id
    await session.commit()

    return InspectionResponse(
        product_code=payload.product_code,
        evaluated_at=evaluated_at,
        audit_log_id=audit_id,
        finding_ids=finding_ids,
        rejected_views=rejected_views,
        report=report,
    )