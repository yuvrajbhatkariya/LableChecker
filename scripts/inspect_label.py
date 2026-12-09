"""Run multi-view label extraction and deterministic DB compliance inspection."""
from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import Finding, Obligation
from app.db.session import create_db_engine
from app.rules.engine import run_db_inspection
from app.vision.extractor import extract_multi_view_label

logger = logging.getLogger(__name__)


async def inspect_photos(
    view_paths: dict[str, Path],
    *,
    product_name: str | None = None,
    product_category: str = "packaged_food",
    actor: str = "yuvraj",
    bypass_quality_gate: bool = False,
) -> None:
    extraction = extract_multi_view_label(
        view_paths,
        bypass_quality_gate=bypass_quality_gate,
    )

    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            resolved_name = product_name or extraction.merged_dict.get("product_name")
            inspection = await run_db_inspection(
                session,
                product_name=resolved_name,
                product_category=product_category,
                facts=extraction.merged_dict,
                image_metadata=extraction.image_metadata,
                actor=actor,
            )

            stmt_findings = (
                select(Finding, Obligation.rule_code)
                .outerjoin(Obligation, Obligation.id == Finding.obligation_id)
                .where(Finding.inspection_id == inspection.id)
                .order_by(Finding.id.asc())
            )
            finding_rows = (await session.execute(stmt_findings)).all()

            print(f"\nInspection #{inspection.id} | Product: {inspection.product_name or 'N/A'}")
            print(f"Overall Status: {inspection.overall_status}\n")
            for finding, rule_code in finding_rows:
                print(
                    f"  [{finding.status}] {rule_code or 'RULE'} "
                    f"| observed={finding.observed_value!r} | expected={finding.expected_rule!r}"
                )
                print(f"      -> {finding.rationale}")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect food label photos end-to-end.")
    parser.add_argument("--front", type=Path, required=True)
    parser.add_argument("--back", type=Path, default=None)
    parser.add_argument("--nutrition", type=Path, default=None)
    parser.add_argument("--side", type=Path, default=None)
    parser.add_argument("--product-name", type=str, default=None)
    parser.add_argument("--category", type=str, default="packaged_food")
    parser.add_argument("--actor", type=str, default="yuvraj")
    parser.add_argument("--bypass-quality-gate", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    views: dict[str, Path] = {"front": args.front}
    if args.back:
        views["back"] = args.back
    if args.nutrition:
        views["nutrition"] = args.nutrition
    if args.side:
        views["side"] = args.side

    asyncio.run(
        inspect_photos(
            views,
            product_name=args.product_name,
            product_category=args.category,
            actor=args.actor,
            bypass_quality_gate=args.bypass_quality_gate,
        )
    )


if __name__ == "__main__":
    main()