"""CLI verification gate for promoting parsed clauses with audit trail logging."""
from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import AuditLog, Clause
from app.db.session import create_db_engine

logger = logging.getLogger(__name__)

_ALLOWED_PROMOTIONS: dict[str, str] = {
    "native_unreviewed": "native_verified",
    "ocr_pending_review": "ocr_verified",
}


def _parse_seq_range(raw: str | None) -> tuple[int, int] | None:
    """Parse an inclusive start-end sequence range like '0-50'."""
    if not raw:
        return None
    parts = raw.split("-", maxsplit=1)
    if len(parts) != 2:
        raise ValueError("Range must be formatted as START-END, e.g., 0-50.")
    start, end = int(parts[0].strip()), int(parts[1].strip())
    if start < 0 or end < start:
        raise ValueError("Invalid sequence range bounds.")
    return start, end


async def verify_clauses(
    *,
    reviewer: str,
    doc_sha: str | None = None,
    from_status: str | None = None,
    cite_prefix: str | None = None,
    seq_range: tuple[int, int] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Promote matching unverified clauses and record an AuditLog entry."""
    if not reviewer.strip():
        raise ValueError("Reviewer identifier is required.")

    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    promoted_ids: list[int] = []
    status_counts: dict[str, int] = {}

    try:
        async with session_factory() as session:
            stmt = select(Clause)
            if doc_sha:
                stmt = stmt.where(Clause.document_sha256 == doc_sha)
            if from_status:
                if from_status not in _ALLOWED_PROMOTIONS:
                    raise ValueError(f"Unsupported source status: {from_status}")
                stmt = stmt.where(Clause.verification_status == from_status)
            else:
                stmt = stmt.where(Clause.verification_status.in_(tuple(_ALLOWED_PROMOTIONS)))
            if cite_prefix:
                stmt = stmt.where(Clause.cite.startswith(cite_prefix))
            if seq_range is not None:
                stmt = stmt.where(Clause.seq >= seq_range[0], Clause.seq <= seq_range[1])

            candidates = (await session.execute(stmt.order_by(Clause.id))).scalars().all()

            grouped: dict[tuple[str, str], list[Clause]] = {}
            for clause in candidates:
                target = _ALLOWED_PROMOTIONS.get(clause.verification_status)
                if not target:
                    continue
                grouped.setdefault((clause.document_sha256, target), []).append(clause)
                status_counts[target] = status_counts.get(target, 0) + 1
                promoted_ids.append(clause.id)

            if not dry_run and promoted_ids:
                for (d_sha, target_status), group in grouped.items():
                    ids = [c.id for c in group]
                    upd = (
                        update(Clause)
                        .where(Clause.document_sha256 == d_sha, Clause.id.in_(ids))
                        .values(verification_status=target_status)
                    )
                    await session.execute(upd)

                audit = AuditLog(
                    action="clause_verification_promoted",
                    details={
                        "reviewer": reviewer.strip(),
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                        "doc_sha": doc_sha,
                        "from_status": from_status,
                        "cite_prefix": cite_prefix,
                        "seq_range": list(seq_range) if seq_range else None,
                        "promoted_count": len(promoted_ids),
                        "by_target_status": status_counts,
                        "clause_ids": promoted_ids,
                    },
                )
                session.add(audit)
                await session.commit()
    finally:
        await engine.dispose()

    return {
        "dry_run": dry_run,
        "promoted_count": len(promoted_ids),
        "by_target_status": status_counts,
    }


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for clause verification."""
    parser = argparse.ArgumentParser(description="Verify parsed legal clauses and log audit trail.")
    parser.add_argument("--reviewer", required=True, help="Reviewer name or ID")
    parser.add_argument("--doc-sha", default=None, help="Filter by document_sha256")
    parser.add_argument(
        "--from-status",
        choices=tuple(_ALLOWED_PROMOTIONS),
        default=None,
        help="Filter by current verification_status",
    )
    parser.add_argument("--cite-prefix", default=None, help="Filter by citation prefix, e.g. '5('")
    parser.add_argument("--seq-range", default=None, help="Inclusive seq range, e.g. '0-100'")
    parser.add_argument("--dry-run", action="store_true", help="Preview matches without updating DB")
    return parser.parse_args()


async def _main() -> None:
    """Entrypoint coroutine."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args()
    result = await verify_clauses(
        reviewer=args.reviewer,
        doc_sha=args.doc_sha,
        from_status=args.from_status,
        cite_prefix=args.cite_prefix,
        seq_range=_parse_seq_range(args.seq_range),
        dry_run=args.dry_run,
    )
    logger.info("Verification result: %s", result)


if __name__ == "__main__":
    asyncio.run(_main())