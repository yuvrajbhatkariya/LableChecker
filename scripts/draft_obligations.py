"""Offline LLM-assisted candidate Obligation drafter for uncovered verified clauses."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
from typing import Any

from google.genai import types
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import AuditLog, Clause, Document, Obligation
from app.db.session import create_db_engine
from app.llm_client import generate_content_resilient
from app.prompts.authoring import RULE_DRAFTING_PROMPT

logger = logging.getLogger(__name__)

VERIFIED_STATUSES = {"native_verified", "ocr_verified"}

ALLOWED_EVALUATORS = {
    "presence",
    "enum_in",
    "regex",
    "compare",
    "table_lookup",
    "forbidden_phrases",
}

_SKIP_CITES = {"preamble", "1", "1(1)", "1(2)", "1(3)"}


def _is_obvious_boilerplate(cite: str | None, text: str) -> bool:
    """Identify preamble, short-title, and commencement clauses."""
    norm_cite = (cite or "").strip().lower()
    if norm_cite in _SKIP_CITES:
        return True

    lowered = (text or "").strip().lower()
    return lowered.startswith((
        "short title and commencement",
        "short title, and commencement",
        "these regulations may be called",
        "these rules may be called",
        "they shall come into force",
    ))


def _is_definition_clause(cite: str | None, text: str) -> bool:
    """Identify Section/Regulation 2 definition clauses so we skip LLM calls on them."""
    norm_cite = (cite or "").strip().lower()
    if norm_cite == "2" or norm_cite.startswith("2("):
        return True

    lowered = (text or "").strip().lower()
    return lowered.startswith((
        "definitions",
        "in these regulations, unless the context otherwise requires",
        "in these regulations unless the context otherwise requires",
        "in these rules, unless the context otherwise requires",
        "in these rules unless the context otherwise requires",
    ))


def _parse_json_obj(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response was not a JSON object.")
    return parsed


async def _draft_from_clause(
    *,
    model: str | None,
    doc_title: str,
    cite: str | None,
    text: str,
) -> dict[str, Any]:
    prompt = (
        f"Document: {doc_title}\n"
        f"Cite: {cite or 'N/A'}\n"
        f"Clause Text:\n{text}\n\n"
        f"{RULE_DRAFTING_PROMPT}"
    )

    response = await generate_content_resilient(
        prompt,
        task="draft",
        model=model,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )
    return _parse_json_obj(response.text or "{}")


async def draft_obligations(
    *,
    limit: int = 5,
    dry_run: bool = False,
    actor: str = "yuvraj",
    doc_filter: str | None = None,
    cite_prefix: str | None = None,
    model_override: str | None = None,
) -> None:
    """Draft obligations from uncovered verified clauses."""
    if limit < 1:
        raise ValueError("limit must be at least 1")

    doc_filter = doc_filter.strip() if doc_filter else None
    cite_prefix = cite_prefix.strip() if cite_prefix else None

    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    drafted = 0
    marked_non_actionable = 0

    try:
        async with session_factory() as session:
            existing_clause_ids = select(Obligation.clause_id).where(
                Obligation.clause_id.is_not(None)
            )

            stmt = (
                select(Clause, Document)
                .join(Document, Document.id == Clause.document_id)
                .where(
                    Clause.verification_status.in_(VERIFIED_STATUSES),
                    Clause.actionable.is_(None),
                    Clause.id.not_in(existing_clause_ids),
                )
                .order_by(Clause.document_id.asc(), Clause.seq.asc())
            )

            if doc_filter:
                stmt = stmt.where(Document.title.ilike(f"%{doc_filter}%"))
            if cite_prefix:
                stmt = stmt.where(Clause.cite.ilike(f"{cite_prefix}%"))

            rows = (await session.execute(stmt)).all()
            if not rows:
                logger.info("No untriaged uncovered clauses found.")
                return

            candidates: list[tuple[Clause, Document]] = []
            for clause, doc in rows:
                text = clause.text or ""
                if _is_obvious_boilerplate(clause.cite, text):
                    logger.info("[BOILERPLATE] %s | cite=%s", doc.title, clause.cite)
                    if not dry_run:
                        clause.actionable = False
                    marked_non_actionable += 1
                    continue

                if _is_definition_clause(clause.cite, text):
                    logger.info("[DEFINITION] %s | cite=%s", doc.title, clause.cite)
                    if not dry_run:
                        clause.actionable = False
                    marked_non_actionable += 1
                    continue

                candidates.append((clause, doc))

            if not dry_run and marked_non_actionable > 0:
                await session.commit()
                logger.info(
                    "Committed static non-actionable triage: %d clauses.",
                    marked_non_actionable,
                )

            for clause, doc in candidates[:limit]:
                result = await _draft_from_clause(
                    model=model_override,
                    doc_title=doc.title,
                    cite=clause.cite,
                    text=clause.text or "",
                )

                actionable = bool(result.get("actionable"))
                ob = result.get("obligation")

                if not actionable or not isinstance(ob, dict):
                    logger.info(
                        "[NON-ACTIONABLE] %s | cite=%s | reason=%s",
                        doc.title,
                        clause.cite,
                        result.get("reason"),
                    )
                    if not dry_run:
                        clause.actionable = False
                        await session.commit()
                    marked_non_actionable += 1
                    continue

                eval_type = str(ob.get("evaluator_type") or "")
                if eval_type not in ALLOWED_EVALUATORS:
                    logger.warning(
                        "[SKIP] Unsupported evaluator_type=%r for cite=%s",
                        eval_type,
                        clause.cite,
                    )
                    continue

                rule_code = str(ob["rule_code"]).strip().upper()
                logger.info(
                    "[DRAFT] %s | cite=%s | evaluator=%s | title=%s",
                    rule_code,
                    clause.cite,
                    eval_type,
                    ob.get("title"),
                )

                if not dry_run:
                    clause.actionable = True
                    doc_sha = getattr(doc, "sha256", None) or getattr(doc, "file_sha256", None)
                    stmt_insert = (
                        pg_insert(Obligation)
                        .values(
                            rule_code=rule_code,
                            clause_id=clause.id,
                            title=str(ob.get("title") or rule_code),
                            description=str(ob.get("description") or ""),
                            category=str(ob.get("category") or "mandatory_declaration"),
                            severity=str(ob.get("severity") or "error"),
                            evaluator_type=eval_type,
                            params=dict(ob.get("params") or {}),
                            applicability=dict(ob.get("applicability") or {}),
                            status="draft",
                            source_doc_sha256=doc_sha,
                            is_active=False,
                        )
                        .on_conflict_do_nothing(index_elements=[Obligation.rule_code])
                    )
                    await session.execute(stmt_insert)
                    await session.commit()

                drafted += 1

            if not dry_run and (drafted > 0 or marked_non_actionable > 0):
                session.add(
                    AuditLog(
                        actor=actor,
                        action="draft_obligations",
                        entity_type="obligations",
                        entity_id="batch",
                        details={
                            "drafted": drafted,
                            "marked_non_actionable": marked_non_actionable,
                        },
                    )
                )
                await session.commit()

            logger.info(
                "Done (dry_run=%s, doc=%s, cite_prefix=%s): drafted=%d, non_actionable=%d",
                dry_run,
                doc_filter or "all documents",
                cite_prefix or "any",
                drafted,
                marked_non_actionable,
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Draft candidate Obligations from uncovered clauses."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum substantive clauses to send to Gemini.",
    )
    parser.add_argument(
        "--doc",
        type=str,
        default=None,
        help="Filter clauses by document title (case-insensitive).",
    )
    parser.add_argument(
        "--cite-prefix",
        type=str,
        default=None,
        help="Filter clauses whose cite starts with this prefix (e.g. '5(' or '6(').",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Optional single model override.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print proposals without writing to DB.",
    )
    parser.add_argument("--actor", type=str, default="yuvraj")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    asyncio.run(
        draft_obligations(
            limit=args.limit,
            dry_run=args.dry_run,
            actor=args.actor,
            doc_filter=args.doc,
            cite_prefix=args.cite_prefix,
            model_override=args.model,
        )
    )


if __name__ == "__main__":
    main()