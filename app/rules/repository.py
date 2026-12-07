"""Database lookup helpers for resolving citations to verified Clause records."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Clause
from app.rules.schemas import ClauseRef

_VERIFIED_STATUSES: tuple[str, ...] = ("native_verified", "ocr_verified")


async def resolve_clause_refs(
    session: AsyncSession,
    cites: list[str],
    *,
    doc_sha: str | None = None,
) -> dict[str, ClauseRef]:
    """Resolve citations to Clause rows, preferring verified records."""
    stmt = select(Clause).where(Clause.cite.in_(cites))
    if doc_sha:
        stmt = stmt.where(Clause.document_sha256 == doc_sha)
    rows = (await session.execute(stmt.order_by(Clause.seq.asc()))).scalars().all()

    resolved: dict[str, ClauseRef] = {}
    for row in rows:
        candidate = ClauseRef(
            clause_id=row.id,
            document_sha256=row.document_sha256,
            cite=row.cite,
            verification_status=row.verification_status,
        )
        current = resolved.get(row.cite)
        if current is None or (
            current.verification_status not in _VERIFIED_STATUSES
            and candidate.verification_status in _VERIFIED_STATUSES
        ):
            resolved[row.cite] = candidate
    return resolved