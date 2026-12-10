"""FastAPI endpoints for multi-view label inspections, findings lookup, and coverage."""
from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Clause, Document, Finding, Inspection, Obligation
from app.db.session import get_db_session
from app.rules.engine import run_db_inspection
from app.vision.extractor import extract_multi_view_label

router = APIRouter(prefix="/api/v1", tags=["inspections"])

VERIFIED_CLAUSE_STATUSES = {"native_verified", "ocr_verified"}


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
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Fetch a persisted inspection and all deterministic findings + pgvector citations."""
    inspection = (
        await session.execute(select(Inspection).where(Inspection.id == inspection_id))
    ).scalar_one_or_none()
    if inspection is None:
        raise HTTPException(status_code=404, detail=f"Inspection {inspection_id} not found.")

    stmt_findings = (
        select(Finding, Obligation.rule_code)
        .outerjoin(Obligation, Obligation.id == Finding.obligation_id)
        .where(Finding.inspection_id == inspection_id)
        .order_by(Finding.id.asc())
    )
    finding_rows = (await session.execute(stmt_findings)).all()

    return {
        "inspection_id": inspection.id,
        "product_name": inspection.product_name,
        "product_category": getattr(inspection, "product_category", None),
        "overall_status": inspection.overall_status,
        "extracted_facts": getattr(inspection, "extracted_facts", None) or {},
        "findings": [
            {
                "id": finding.id,
                "rule_code": rule_code,
                "clause_id": finding.clause_id,
                "status": finding.status,
                "observed_value": finding.observed_value,
                "expected_rule": finding.expected_rule,
                "rationale": finding.rationale,
                "evidence": finding.evidence or {},
            }
            for finding, rule_code in finding_rows
        ],
    }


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
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Run multi-view fact extraction and deterministic obligation evaluation."""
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
        actor=actor,
        as_of=as_of,
    )

    return await get_inspection(inspection.id, session=session)