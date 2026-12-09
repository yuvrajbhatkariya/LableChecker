"""Verification gate CLI to promote reviewed clauses and patch Gazette metadata."""
from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import AuditLog, Clause, Document
from app.db.session import create_db_engine

logger = logging.getLogger(__name__)

# Known Gazette metadata where signature blocks sit on skipped pages (e.g., LM 2011 page 83)
DOCUMENT_METADATA_OVERRIDES: dict[str, dict[str, object]] = {
    "Legal Metrology (Packaged Commodities) Rules 2011": {
        "notification_number": "G.S.R. 202(E)",
        "notification_date": "7th March, 2011",
        "signatory": "Rakesh Kacker, Spl. Secy.",
        "advt_number": "[F. No. WM-9(6)/2010-Pt.]",
        "effective_from": date(2011, 4, 1),
    },
    "FSSAI Labelling and Display Regulations 2020": {
        "effective_from": date(2020, 11, 17),
    },
    "FSSAI Packaging Regulations 2018": {
        "effective_from": date(2018, 12, 24),
    },
}


async def verify_document_clauses(
    *,
    title_filter: str | None,
    reviewer: str,
    promote_ocr: bool,
) -> None:
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            stmt = select(Document)
            if title_filter:
                stmt = stmt.where(Document.title.ilike(f"%{title_filter}%"))
            docs = (await session.execute(stmt)).scalars().all()

            if not docs:
                raise ValueError(f"No documents matched filter: {title_filter!r}")

            for doc in docs:
                overrides = DOCUMENT_METADATA_OVERRIDES.get(doc.title, {})
                for field, value in overrides.items():
                    if getattr(doc, field) is None:
                        setattr(doc, field, value)

                # Promote native_unreviewed -> native_verified
                res_native = await session.execute(
                    update(Clause)
                    .where(
                        Clause.document_id == doc.id,
                        Clause.verification_status == "native_unreviewed",
                    )
                    .values(
                        verification_status="native_verified",
                        source_review=f"verified_by:{reviewer}",
                    )
                )
                native_count = res_native.rowcount or 0

                ocr_count = 0
                if promote_ocr:
                    res_ocr = await session.execute(
                        update(Clause)
                        .where(
                            Clause.document_id == doc.id,
                            Clause.verification_status == "ocr_pending_review",
                        )
                        .values(
                            verification_status="ocr_verified",
                            source_review=f"ocr_verified_by:{reviewer}",
                        )
                    )
                    ocr_count = res_ocr.rowcount or 0

                session.add(
                    AuditLog(
                        actor=reviewer,
                        action="verify_document_clauses",
                        entity_type="document",
                        entity_id=doc.document_sha256,
                        details={
                            "title": doc.title,
                            "native_promoted": native_count,
                            "ocr_promoted": ocr_count,
                            "metadata_applied": list(overrides.keys()),
                        },
                    )
                )
                logger.info(
                    "Document %r: promoted %d native, %d OCR clauses (reviewer=%s)",
                    doc.title,
                    native_count,
                    ocr_count,
                    reviewer,
                )

            await session.commit()
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Promote validated clauses to verified status.")
    parser.add_argument("--title", default=None, help="Substring match on Document.title (default: all)")
    parser.add_argument("--reviewer", default="yuvraj", help="Reviewer name recorded in audit log")
    parser.add_argument(
        "--promote-ocr",
        action="store_true",
        help="Also promote ocr_pending_review clauses to ocr_verified",
    )
    args = parser.parse_args()
    asyncio.run(
        verify_document_clauses(
            title_filter=args.title,
            reviewer=args.reviewer,
            promote_ocr=args.promote_ocr,
        )
    )


if __name__ == "__main__":
    main()