"""Zero-API-call pgvector similarity lookup for related regulatory clauses."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Clause, Document

VERIFIED_CLAUSE_STATUSES = {"native_verified", "ocr_verified"}


async def find_related_clauses(
    session: AsyncSession,
    *,
    anchor_clause_id: int | None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Return top-N nearest verified clauses by cosine distance using stored embeddings."""
    if anchor_clause_id is None or limit < 1:
        return []

    anchor = (
        await session.execute(select(Clause).where(Clause.id == anchor_clause_id))
    ).scalar_one_or_none()

    embedding = getattr(anchor, "embedding", None) if anchor is not None else None
    if embedding is None:
        return []

    distance_expr = Clause.embedding.cosine_distance(embedding).label("distance")
    stmt = (
        select(Clause.id, Clause.cite, Clause.text, Document.title, distance_expr)
        .join(Document, Document.id == Clause.document_id)
        .where(
            Clause.id != anchor.id,
            Clause.embedding.is_not(None),
            Clause.verification_status.in_(VERIFIED_CLAUSE_STATUSES),
        )
        .order_by(distance_expr.asc())
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()

    related: list[dict[str, Any]] = []
    for cid, cite, text, doc_title, dist in rows:
        snippet = " ".join((text or "").split())[:200]
        related.append(
            {
                "clause_id": cid,
                "cite": cite,
                "doc_title": doc_title,
                "cosine_distance": round(float(dist), 4) if dist is not None else None,
                "excerpt": snippet,
            }
        )
    return related