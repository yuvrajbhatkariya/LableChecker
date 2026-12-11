"""FastAPI endpoints for multi-view label inspections, findings lookup, citations, and advisory."""
from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.hybrid import evaluate_hybrid_advisory
from app.api.deps import get_optional_user_id
from app.api.v1.profile import serialize_profile
from app.db.models import Clause, Document, Finding, Inspection, Obligation, UserHealthProfile
from app.db.session import get_db_session
from app.rules.engine import run_db_inspection
from app.vision.extractor import extract_multi_view_label

router = APIRouter(prefix="/api/v1", tags=["inspections"])

VERIFIED_CLAUSE_STATUSES = {"native_verified", "ocr_verified"}


def _extract_clause_page(clause: Clause | None) -> int | None:
    """Safely extract starting page number from Clause columns or JSONB payload."""
    if clause is None:
        return None
    for attr in ("page_start", "page", "page_number"):
        val = getattr(clause, attr, None)
        if isinstance(val, int) and val >= 1:
            return val
    payload = getattr(clause, "payload", None)
    if isinstance(payload, dict):
        for key in ("page_start", "page", "page_number"):
            val = payload.get(key)
            if isinstance(val, int) and val >= 1:
                return val
    return None


async def _load_user_profile_dict(
    session: AsyncSession,
    user_id: str | None,
) -> dict[str, Any] | None:
    if not user_id:
        return None
    row = (
        await session.execute(
            select(UserHealthProfile).where(UserHealthProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    return serialize_profile(row) if row is not None else None


@router.get("/coverage")
async def get_coverage(session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    """Return live overall and per-document clause coverage counts from PostgreSQL."""
    docs = (
        await session.execute(select(Document.id, Document.title).order_by(Document.id.asc()))
    ).all()
    doc_titles = {did: title for did, title in docs}

    verified_clauses = (
        await session.execute(
            select(Clause.id, Clause.document_id, Clause.actionable).where(
                Clause.verification_status.in_(VERIFIED_CLAUSE_STATUSES)
            )
        )
    ).all()

    covered_clause_ids = set(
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

    per_doc: dict[int, dict[str, int]] = {
        did: {"verified": 0, "covered": 0, "non_actionable": 0, "uncovered": 0}
        for did, _ in docs
    }

    for cid, did, actionable in verified_clauses:
        bucket = per_doc.setdefault(
            did, {"verified": 0, "covered": 0, "non_actionable": 0, "uncovered": 0}
        )
        bucket["verified"] += 1
        if cid in covered_clause_ids:
            bucket["covered"] += 1
        elif actionable is False:
            bucket["non_actionable"] += 1
        else:
            bucket["uncovered"] += 1

    total_verified = sum(b["verified"] for b in per_doc.values())
    total_covered = sum(b["covered"] for b in per_doc.values())
    total_non_act = sum(b["non_actionable"] for b in per_doc.values())
    total_uncovered = sum(b["uncovered"] for b in per_doc.values())

    return {
        "verified_clauses": total_verified,
        "covered": total_covered,
        "non_actionable": total_non_act,
        "uncovered": total_uncovered,
        "documents": [
            {
                "document_id": did,
                "title": doc_titles.get(did, f"Document #{did}"),
                **counts,
            }
            for did, counts in per_doc.items()
        ],
    }


@router.get("/inspections/{inspection_id}")
async def get_inspection(
    inspection_id: int,
    recompute_advisory: bool = Query(
        default=False,
        description="If true, re-evaluate personal advisory using the user's latest edited DB profile.",
    ),
    use_llm_advisory: bool = Query(
        default=True,
        description="Enable Tier-2 Gemini enrichment on top of Tier-1 deterministic safety checks.",
    ),
    user_id: str | None = Depends(get_optional_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Fetch a persisted inspection with deterministic findings, dual PDF citations, and personal advisory."""
    inspection = (
        await session.execute(select(Inspection).where(Inspection.id == inspection_id))
    ).scalar_one_or_none()
    if inspection is None:
        raise HTTPException(status_code=404, detail=f"Inspection {inspection_id} not found.")

    stmt_findings = (
        select(Finding, Obligation.rule_code, Clause, Document)
        .outerjoin(Obligation, Obligation.id == Finding.obligation_id)
        .outerjoin(Clause, Clause.id == Finding.clause_id)
        .outerjoin(Document, Document.id == Clause.document_id)
        .where(Finding.inspection_id == inspection_id)
        .order_by(Finding.id.asc())
    )
    finding_rows = (await session.execute(stmt_findings)).all()

    findings_payload: list[dict[str, Any]] = []
    sources_by_doc: dict[int, dict[str, Any]] = {}
    seen_cites_by_doc: dict[int, set[tuple[str | None, int | None]]] = {}

    for finding, rule_code, clause, doc in finding_rows:
        citation: dict[str, Any] | None = None
        if clause is not None and doc is not None:
            page_start = _extract_clause_page(clause)
            smart_open = (
                f"/api/v1/documents/{doc.id}/open?page={page_start}"
                if page_start is not None
                else f"/api/v1/documents/{doc.id}/open"
            )
            citation = {
                "document_id": doc.id,
                "document_title": doc.title,
                "cite": clause.cite,
                "page_start": page_start,
                "smart_open_url": smart_open,
                "official_url": doc.official_url,
                "mirror_url": doc.mirror_url,
            }

            if doc.id not in sources_by_doc:
                sources_by_doc[doc.id] = {
                    "document_id": doc.id,
                    "title": doc.title,
                    "notification_number": doc.notification_number,
                    "document_sha256": doc.document_sha256,
                    "official_url": doc.official_url,
                    "mirror_url": doc.mirror_url,
                    "smart_open_url": f"/api/v1/documents/{doc.id}/open",
                    "cited_clauses": [],
                }
                seen_cites_by_doc[doc.id] = set()

            cite_key = (clause.cite, page_start)
            if cite_key not in seen_cites_by_doc[doc.id]:
                seen_cites_by_doc[doc.id].add(cite_key)
                sources_by_doc[doc.id]["cited_clauses"].append(
                    {"cite": clause.cite, "page_start": page_start, "smart_open_url": smart_open}
                )

        findings_payload.append(
            {
                "id": finding.id,
                "rule_code": rule_code,
                "clause_id": finding.clause_id,
                "status": finding.status,
                "observed_value": finding.observed_value,
                "expected_rule": finding.expected_rule,
                "rationale": finding.rationale,
                "evidence": finding.evidence or {},
                "citation": citation,
            }
        )

    extracted_facts = getattr(inspection, "extracted_facts", None) or {}
    effective_user_id = user_id or getattr(inspection, "user_id", None)

    profile_for_advisory: dict[str, Any] | None
    if recompute_advisory and effective_user_id:
        profile_for_advisory = await _load_user_profile_dict(session, effective_user_id)
    elif getattr(inspection, "profile_snapshot", None):
        profile_for_advisory = inspection.profile_snapshot
    elif effective_user_id:
        profile_for_advisory = await _load_user_profile_dict(session, effective_user_id)
    else:
        profile_for_advisory = None

    personal_advisory = await evaluate_hybrid_advisory(
        extracted_facts,
        profile_for_advisory,
        enable_llm=use_llm_advisory,
    )

    legal_sources = [sources_by_doc[did] for did in sorted(sources_by_doc)]

    return {
        "inspection_id": inspection.id,
        "product_name": inspection.product_name,
        "product_category": getattr(inspection, "product_category", None),
        "overall_status": inspection.overall_status,
        "extracted_facts": extracted_facts,
        "findings": findings_payload,
        "legal_sources": legal_sources,
        "personal_advisory": personal_advisory,
        "report_pdf_url": f"/api/v1/inspections/{inspection.id}/report.pdf",
    }

@router.get("/inspections/{inspection_id}/report.pdf")
async def get_inspection_report_pdf(
    inspection_id: int,
    recompute_advisory: bool = Query(default=False),
    use_llm_advisory: bool = Query(default=False),
    user_id: str | None = Depends(get_optional_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    """Generate and stream a downloadable PDF compliance + advisory report."""
    from app.reports.pdf_builder import build_inspection_pdf

    payload = await get_inspection(
        inspection_id=inspection_id,
        recompute_advisory=recompute_advisory,
        use_llm_advisory=use_llm_advisory,
        user_id=user_id,
        session=session,
    )
    pdf_bytes = build_inspection_pdf(payload)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="inspection_{inspection_id}_report.pdf"'
        },
    )

@router.post("/inspections")
async def create_inspection(
    files: list[UploadFile] = File(...),
    views: str = Form("front,side1,side2,side3"),
    product_name: str | None = Form(None),
    product_category: str = Form("packaged_food"),
    is_single_ingredient: bool | None = Form(None),
    pdp_area_cm2: float | None = Form(None),
    as_of: date | None = Form(None),
    actor: str = Form("api_user"),
    bypass_quality_gate: bool = Form(False),
    use_llm_advisory: bool = Form(True),
    user_id: str | None = Depends(get_optional_user_id),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Run multi-view fact extraction, deterministic statutory checks, and personalized advisory."""
    if not files:
        raise HTTPException(status_code=400, detail="At least one package image is required.")

    view_list = [v.strip() for v in views.split(",") if v.strip()]
    if len(view_list) != len(files):
        view_list = [f"view_{i + 1}" for i in range(len(files))]

    with tempfile.TemporaryDirectory(prefix="label_insp_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        view_paths: dict[str, Path] = {}

        for view_name, upload in zip(view_list, files):
            suffix = Path(upload.filename or "image.jpg").suffix or ".jpg"
            dest = tmp_path / f"{view_name}{suffix}"
            content = await upload.read()
            dest.write_bytes(content)
            view_paths[view_name] = dest

        try:
            extraction = extract_multi_view_label(
                view_paths,
                bypass_quality_gate=bypass_quality_gate,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    merged_facts: dict[str, Any] = dict(extraction.merged_dict)
    if is_single_ingredient is not None:
        merged_facts["is_single_ingredient"] = is_single_ingredient
    if pdp_area_cm2 is not None:
        merged_facts["pdp_area_cm2"] = pdp_area_cm2

    resolved_name = product_name or merged_facts.get("product_name")
    inspection = await run_db_inspection(
        session,
        product_name=resolved_name,
        product_category=product_category,
        facts=merged_facts,
        image_metadata=extraction.image_metadata,
        actor=user_id or actor,
        as_of=as_of,
    )

    if user_id:
        profile_snapshot = await _load_user_profile_dict(session, user_id)
        inspection.user_id = user_id
        inspection.profile_snapshot = profile_snapshot
        await session.commit()

    return await get_inspection(
        inspection.id,
        recompute_advisory=False,
        use_llm_advisory=use_llm_advisory,
        user_id=user_id,
        session=session,
    )