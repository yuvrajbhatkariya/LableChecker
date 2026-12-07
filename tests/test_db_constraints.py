"""Database constraint tests for Clause unique keying."""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import Clause, Document
from app.db.session import create_db_engine


async def _run_unique_seq_check() -> None:
    """Verify duplicate (document_sha256, seq) rows are rejected."""
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    doc_sha = "f" * 64

    try:
        async with session_factory() as session:
            await session.execute(delete(Document).where(Document.document_sha256 == doc_sha))
            await session.commit()

            doc = Document(document_sha256=doc_sha, title="Test Gazette")
            session.add(doc)
            await session.flush()

            c1 = Clause(
                document_id=doc.id,
                document_sha256=doc_sha,
                seq=0,
                kind="provision",
                level="rule",
                depth=0,
                cite="1",
                path="Reg 1",
                text="First",
                page_start=1,
                page_end=1,
                extraction_method="pymupdf_native",
                verification_status="native_unreviewed",
            )
            c2 = Clause(
                document_id=doc.id,
                document_sha256=doc_sha,
                seq=0,
                kind="provision",
                level="rule",
                depth=0,
                cite="1-dup",
                path="Reg 1",
                text="Duplicate seq",
                page_start=1,
                page_end=1,
                extraction_method="pymupdf_native",
                verification_status="native_unreviewed",
            )
            session.add_all([c1, c2])
            with pytest.raises(IntegrityError):
                await session.commit()
            await session.rollback()

            await session.execute(delete(Document).where(Document.document_sha256 == doc_sha))
            await session.commit()
    finally:
        await engine.dispose()


def test_clause_unique_constraint_document_sha256_seq() -> None:
    """Run async unique-constraint check in an event loop."""
    asyncio.run(_run_unique_seq_check())