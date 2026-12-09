"""Idempotently seed verified deterministic obligations linked to verified clauses."""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import AuditLog, Clause, Document, Obligation
from app.db.session import create_db_engine
from app.rules.definitions import OBLIGATION_DEFINITIONS

logger = logging.getLogger(__name__)

VERIFIED_STATUSES = {"native_verified", "ocr_verified"}


async def seed_obligations(actor: str = "system") -> int:
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    seeded = 0
    try:
        async with session_factory() as session:
            active_codes = [item["rule_code"] for item in OBLIGATION_DEFINITIONS]
            await session.execute(
                update(Obligation)
                .where(Obligation.rule_code.not_in(active_codes))
                .values(is_active=False, status="retired")
            )

            for item in OBLIGATION_DEFINITIONS:
                stmt_clause = (
                    select(Clause, Document)
                    .join(Document, Document.id == Clause.document_id)
                    .where(
                        Document.title == item["doc_title"],
                        Clause.cite == item["cite"],
                        Clause.verification_status.in_(VERIFIED_STATUSES),
                    )
                    .order_by(Clause.seq.asc())
                    .limit(1)
                )
                row = (await session.execute(stmt_clause)).first()
                if row is None:
                    raise RuntimeError(
                        f"Verified clause not found for {item['doc_title']!r} cite={item['cite']!r}. "
                        "Run scripts.verify_clauses first."
                    )
                clause, doc = row
                doc_sha = getattr(doc, "sha256", None) or getattr(doc, "file_sha256", None)

                stmt_upsert = (
                    pg_insert(Obligation)
                    .values(
                        rule_code=item["rule_code"],
                        clause_id=clause.id,
                        title=item["title"],
                        description=item["description"],
                        category=item["category"],
                        severity=item["severity"],
                        evaluator_type=item["evaluator_type"],
                        params=item["params"],
                        applicability=item["applicability"],
                        valid_from=item.get("valid_from"),
                        valid_to=item.get("valid_to"),
                        status="verified",
                        source_doc_sha256=doc_sha,
                        is_active=True,
                    )
                    .on_conflict_do_update(
                        index_elements=[Obligation.rule_code],
                        set_={
                            "clause_id": clause.id,
                            "title": item["title"],
                            "description": item["description"],
                            "category": item["category"],
                            "severity": item["severity"],
                            "evaluator_type": item["evaluator_type"],
                            "params": item["params"],
                            "applicability": item["applicability"],
                            "valid_from": item.get("valid_from"),
                            "valid_to": item.get("valid_to"),
                            "status": "verified",
                            "source_doc_sha256": doc_sha,
                            "is_active": True,
                        },
                    )
                )
                await session.execute(stmt_upsert)
                seeded += 1

            session.add(
                AuditLog(
                    actor=actor,
                    action="seed_obligations",
                    entity_type="obligations",
                    entity_id="batch",
                    details={"seeded_count": seeded, "status": "verified"},
                )
            )
            await session.commit()
    finally:
        await engine.dispose()

    return seeded


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    count = asyncio.run(seed_obligations(actor="yuvraj"))
    logger.info("Seeded %d verified deterministic obligations.", count)


if __name__ == "__main__":
    main()