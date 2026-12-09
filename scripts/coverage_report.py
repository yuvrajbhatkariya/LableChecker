"""Report deterministic obligation coverage across all verified regulatory clauses."""
from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import Clause, Document, Obligation
from app.db.session import create_db_engine

VERIFIED_STATUSES = {"native_verified", "ocr_verified"}


async def run_coverage_report(*, show_uncovered: int = 0) -> None:
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            docs = (
                await session.execute(select(Document).order_by(Document.id.asc()))
            ).scalars().all()

            covered_clause_ids = set(
                (
                    await session.execute(
                        select(Obligation.clause_id).where(
                            Obligation.status == "verified",
                            Obligation.is_active.is_(True),
                            Obligation.clause_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )

            print(
                f"\n{'Document':<52} {'Verified':>8} {'Covered':>8} {'Non-Act':>8} {'Uncovered':>10}"
            )
            print("-" * 92)

            total_verified = total_covered = total_non_act = total_uncovered = 0

            for doc in docs:
                clauses = (
                    await session.execute(
                        select(Clause)
                        .where(
                            Clause.document_id == doc.id,
                            Clause.verification_status.in_(VERIFIED_STATUSES),
                        )
                        .order_by(Clause.seq.asc())
                    )
                ).scalars().all()

                covered = [c for c in clauses if c.id in covered_clause_ids]
                non_actionable = [
                    c for c in clauses if c.id not in covered_clause_ids and c.actionable is False
                ]
                uncovered = [
                    c for c in clauses if c.id not in covered_clause_ids and c.actionable is not False
                ]

                total_verified += len(clauses)
                total_covered += len(covered)
                total_non_act += len(non_actionable)
                total_uncovered += len(uncovered)

                title = (doc.title[:49] + "...") if len(doc.title) > 52 else doc.title
                print(
                    f"{title:<52} {len(clauses):>8} {len(covered):>8} "
                    f"{len(non_actionable):>8} {len(uncovered):>10}"
                )

                if show_uncovered > 0 and uncovered:
                    for c in uncovered[:show_uncovered]:
                        snippet = (c.text or "").replace("\n", " ").strip()[:85]
                        print(f"    - [id={c.id}] cite={c.cite!r}: {snippet}")

            print("-" * 92)
            print(
                f"{'TOTAL':<52} {total_verified:>8} {total_covered:>8} "
                f"{total_non_act:>8} {total_uncovered:>10}\n"
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Show obligation coverage per regulatory document.")
    parser.add_argument(
        "--show-uncovered",
        type=int,
        default=0,
        help="Print up to N uncovered clauses per document.",
    )
    args = parser.parse_args()
    asyncio.run(run_coverage_report(show_uncovered=args.show_uncovered))


if __name__ == "__main__":
    main()