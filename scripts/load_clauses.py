"""Idempotently load parsed legal clauses, assets, and 768-dim pgvector embeddings."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
from pathlib import Path
import time
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import Clause, ClauseAsset, Document, Source
from app.db.session import create_db_engine

logger = logging.getLogger(__name__)

VERIFIED_STATUSES = {"native_verified", "ocr_verified"}

_PAYLOAD_EXTRA_KEYS: tuple[str, ...] = (
    "provisos",
    "annotations",
    "tables",
    "headers",
    "rows",
    "pages",
    "caption",
    "footnotes",
    "row_bullets",
    "notification_date",
    "notification_number",
    "signatory",
    "advt_number",
    "source",
)


def _normalize_l2(vec: list[float]) -> list[float]:
    """L2-normalize an embedding vector for cosine distance queries."""
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 0.0:
        return vec
    return [x / norm for x in vec]


def _embedding_signature(text: str, model: str, dim: int) -> str:
    """Compute a deterministic hash for embedding cache invalidation."""
    payload = f"{model}:{dim}:{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _build_clause_payload(rec: dict[str, Any], embed_sig: str | None) -> dict[str, Any]:
    """Extract non-column JSON metadata into the JSONB payload."""
    payload: dict[str, Any] = {
        k: rec[k] for k in _PAYLOAD_EXTRA_KEYS if k in rec and rec[k] is not None
    }
    if embed_sig:
        payload["embedding_meta"] = {
            "model": settings.embedding_model,
            "dim": settings.embedding_dim,
            "sig": embed_sig,
        }
    return payload


def _embed_single_batch(
    batch_texts: list[str],
    *,
    client: genai.Client,
    model: str,
    dim: int,
) -> list[list[float]]:
    """Embed one batch with 429 rate-limit backoff and L2 normalization."""
    config = types.EmbedContentConfig(output_dimensionality=dim)
    for attempt in range(1, 6):
        try:
            resp = client.models.embed_content(
                model=model,
                contents=batch_texts,
                config=config,
            )
            return [_normalize_l2([float(x) for x in emb.values]) for emb in resp.embeddings]
        except Exception as exc:
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                wait_sec = 62
                logger.warning(
                    "Embedding rate limit hit (attempt %d/5). Sleeping %ds...",
                    attempt,
                    wait_sec,
                )
                time.sleep(wait_sec)
                continue
            raise
    raise RuntimeError("Exceeded max retries for embedding batch due to 429 rate limits.")


def _embed_texts(
    texts: list[str],
    *,
    api_key: str,
    model: str = "gemini-embedding-001",
    batch_size: int = 40,
    dim: int = 768,
) -> list[list[float]]:
    """Embed texts in batches with Free-Tier 100/min rate-limit pacing."""
    client = genai.Client(api_key=api_key)
    vectors: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        vectors.extend(_embed_single_batch(batch, client=client, model=model, dim=dim))
        if start + batch_size < len(texts):
            time.sleep(32)  # Stay safely under 100 embed items/minute

    return vectors


async def backfill_missing_embeddings(
    *,
    batch_size: int = 40,
    limit: int | None = None,
) -> dict[str, int]:
    """Compute and commit pgvector embeddings in incremental batches for unembedded clauses."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is required to backfill embeddings.")

    client = genai.Client(api_key=settings.gemini_api_key)
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    embedded_count = 0
    try:
        async with session_factory() as session:
            stmt = (
                select(Clause.id, Clause.cite, Clause.text, Clause.payload)
                .where(Clause.embedding.is_(None))
                .order_by(Clause.id.asc())
            )
            if limit is not None and limit > 0:
                stmt = stmt.limit(limit)

            rows = [
                (cid, cite, text, dict(pl or {}))
                for cid, cite, text, pl in (await session.execute(stmt)).all()
                if (text or "").strip()
            ]

            total = len(rows)
            logger.info("Found %d unembedded clauses to backfill.", total)

            for start in range(0, total, batch_size):
                chunk = rows[start : start + batch_size]
                batch_texts = [f"{cite or ''}: {text}".strip(": ") for _cid, cite, text, _pl in chunk]
                vecs = _embed_single_batch(
                    batch_texts,
                    client=client,
                    model=settings.embedding_model,
                    dim=settings.embedding_dim,
                )

                for (cid, _cite, text, prev_payload), vec in zip(chunk, vecs, strict=True):
                    sig = _embedding_signature(text, settings.embedding_model, settings.embedding_dim)
                    prev_payload["embedding_meta"] = {
                        "model": settings.embedding_model,
                        "dim": settings.embedding_dim,
                        "sig": sig,
                    }
                    await session.execute(
                        update(Clause)
                        .where(Clause.id == cid)
                        .values(embedding=vec, payload=prev_payload)
                    )
                    embedded_count += 1

                await session.commit()
                logger.info("Committed %d / %d clause embeddings.", embedded_count, total)

                if start + batch_size < total:
                    time.sleep(32)
    finally:
        await engine.dispose()

    return {"embedded": embedded_count}


async def load_clauses_json(
    clauses_path: Path,
    *,
    source_code: str = "gazette_india",
    source_name: str = "The Gazette of India",
    doc_title: str | None = None,
    skip_embeddings: bool = False,
) -> dict[str, int]:
    """Load a parsed_clauses.json file idempotently into PostgreSQL."""
    if not clauses_path.exists():
        raise FileNotFoundError(f"Clauses JSON not found: {clauses_path}")

    raw = json.loads(clauses_path.read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = (
        raw if isinstance(raw, list) else (raw.get("clauses") or raw.get("records") or [])
    )
    if not records:
        raise ValueError(f"No clause records found in {clauses_path}")

    doc_sha = str(records[0]["document_sha256"])
    preamble = next((r for r in records if r.get("kind") == "preamble"), records[0])
    resolved_title = doc_title or clauses_path.parent.name or doc_sha[:12]

    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    loaded_clauses = 0
    loaded_assets = 0

    try:
        async with session_factory() as session:
            stmt_src = (
                pg_insert(Source)
                .values(code=source_code, name=source_name)
                .on_conflict_do_update(
                    index_elements=[Source.code],
                    set_={"name": source_name},
                )
                .returning(Source.id)
            )
            source_id: int = (await session.execute(stmt_src)).scalar_one()

            stmt_doc = (
                pg_insert(Document)
                .values(
                    source_id=source_id,
                    document_sha256=doc_sha,
                    title=resolved_title,
                    notification_number=preamble.get("notification_number"),
                    notification_date=preamble.get("notification_date"),
                    signatory=preamble.get("signatory"),
                    advt_number=preamble.get("advt_number"),
                )
                .on_conflict_do_update(
                    index_elements=[Document.document_sha256],
                    set_={
                        "source_id": source_id,
                        "title": resolved_title,
                        "notification_number": preamble.get("notification_number"),
                        "notification_date": preamble.get("notification_date"),
                        "signatory": preamble.get("signatory"),
                        "advt_number": preamble.get("advt_number"),
                    },
                )
                .returning(Document.id)
            )
            document_id: int = (await session.execute(stmt_doc)).scalar_one()

            existing_rows = (
                await session.execute(
                    select(Clause.seq, Clause.embedding, Clause.payload).where(
                        Clause.document_sha256 == doc_sha
                    )
                )
            ).all()
            existing_by_seq: dict[int, tuple[Any, dict[str, Any]]] = {
                int(seq): (emb, dict(pl or {})) for seq, emb, pl in existing_rows
            }

            to_embed_indices: list[int] = []
            embed_texts_list: list[str] = []
            sigs: list[str] = []

            for idx, rec in enumerate(records):
                text = str(rec.get("text") or "")
                sig = _embedding_signature(text, settings.embedding_model, settings.embedding_dim)
                sigs.append(sig)
                seq = int(rec["seq"])
                prev = existing_by_seq.get(seq)
                prev_sig = ((prev[1].get("embedding_meta") or {}).get("sig")) if prev else None
                has_vec = prev is not None and prev[0] is not None and len(prev[0]) == settings.embedding_dim
                if not skip_embeddings and text.strip() and (not has_vec or prev_sig != sig):
                    to_embed_indices.append(idx)
                    embed_texts_list.append(f"{rec.get('cite', '')}: {text}".strip(": "))

            computed_vectors: dict[int, list[float]] = {}
            if embed_texts_list:
                if not settings.gemini_api_key:
                    raise RuntimeError("GEMINI_API_KEY is required unless --no-embed is passed.")
                vecs = _embed_texts(
                    embed_texts_list,
                    api_key=settings.gemini_api_key,
                    model=settings.embedding_model,
                    dim=settings.embedding_dim,
                )
                for idx, vec in zip(to_embed_indices, vecs, strict=True):
                    computed_vectors[idx] = vec

            for idx, rec in enumerate(records):
                seq = int(rec["seq"])
                if idx in computed_vectors:
                    embedding: list[float] | None = computed_vectors[idx]
                elif seq in existing_by_seq and existing_by_seq[seq][0] is not None:
                    embedding = list(existing_by_seq[seq][0])
                else:
                    embedding = None

                incoming_status = str(rec.get("verification_status") or "native_unreviewed")
                payload = _build_clause_payload(rec, sigs[idx] if embedding is not None else None)
                stmt_clause = (
                    pg_insert(Clause)
                    .values(
                        document_id=document_id,
                        document_sha256=doc_sha,
                        seq=seq,
                        kind=str(rec["kind"]),
                        level=str(rec["level"]),
                        depth=int(rec.get("depth", 0)),
                        number=str(rec["number"]) if rec.get("number") is not None else None,
                        cite=str(rec["cite"]),
                        parent_cite=str(rec["parent_cite"]) if rec.get("parent_cite") is not None else None,
                        path=str(rec["path"]),
                        text=str(rec.get("text") or ""),
                        page_start=int(rec["page_start"]),
                        page_end=int(rec["page_end"]),
                        language=str(rec.get("language") or "en"),
                        extraction_method=str(rec["extraction_method"]),
                        verification_status=incoming_status,
                        source_review=rec.get("source_review"),
                        payload=payload,
                        embedding=embedding,
                    )
                    .on_conflict_do_update(
                        constraint="uq_clauses_doc_sha256_seq",
                        set_={
                            "document_id": document_id,
                            "kind": str(rec["kind"]),
                            "level": str(rec["level"]),
                            "depth": int(rec.get("depth", 0)),
                            "number": str(rec["number"]) if rec.get("number") is not None else None,
                            "cite": str(rec["cite"]),
                            "parent_cite": str(rec["parent_cite"]) if rec.get("parent_cite") is not None else None,
                            "path": str(rec["path"]),
                            "text": str(rec.get("text") or ""),
                            "page_start": int(rec["page_start"]),
                            "page_end": int(rec["page_end"]),
                            "language": str(rec.get("language") or "en"),
                            "extraction_method": str(rec["extraction_method"]),
                            "verification_status": case(
                                (Clause.verification_status.in_(VERIFIED_STATUSES), Clause.verification_status),
                                else_=incoming_status,
                            ),
                            "source_review": rec.get("source_review"),
                            "payload": payload,
                            "embedding": embedding,
                        },
                    )
                    .returning(Clause.id)
                )
                clause_id: int = (await session.execute(stmt_clause)).scalar_one()
                loaded_clauses += 1

                for fig in rec.get("figures") or []:
                    if not fig.get("sha256") or not fig.get("path"):
                        continue
                    stmt_asset = (
                        pg_insert(ClauseAsset)
                        .values(
                            clause_id=clause_id,
                            page=int(fig["page"]),
                            bbox=fig.get("bbox"),
                            path=str(fig["path"]),
                            sha256=str(fig["sha256"]),
                        )
                        .on_conflict_do_update(
                            constraint="uq_clause_assets_clause_sha256",
                            set_={
                                "page": int(fig["page"]),
                                "bbox": fig.get("bbox"),
                                "path": str(fig["path"]),
                            },
                        )
                    )
                    await session.execute(stmt_asset)
                    loaded_assets += 1

            await session.commit()
    finally:
        await engine.dispose()

    return {"clauses": loaded_clauses, "assets": loaded_assets}


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for loading or backfilling clause embeddings."""
    parser = argparse.ArgumentParser(description="Load parsed clauses into PostgreSQL + pgvector.")
    parser.add_argument("clauses_json", type=Path, nargs="?", default=None, help="Path to parsed_clauses.json")
    parser.add_argument("--source-code", default="gazette_india")
    parser.add_argument("--source-name", default="The Gazette of India")
    parser.add_argument("--title", default=None, help="Document title override")
    parser.add_argument("--no-embed", action="store_true", help="Skip Gemini embeddings")
    parser.add_argument(
        "--backfill-embeddings",
        action="store_true",
        help="Backfill missing pgvector embeddings directly in PostgreSQL with per-batch commits",
    )
    parser.add_argument("--batch-size", type=int, default=40, help="Embedding batch size (default: 40)")
    parser.add_argument("--limit", type=int, default=None, help="Max unembedded clauses to embed in this run")
    return parser.parse_args()


async def _main() -> None:
    """Entrypoint coroutine."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args()
    if args.backfill_embeddings:
        res = await backfill_missing_embeddings(batch_size=args.batch_size, limit=args.limit)
        logger.info("Backfilled %d clause embeddings.", res["embedded"])
        return

    if args.clauses_json is None:
        raise SystemExit("Provide clauses_json or pass --backfill-embeddings.")

    counts = await load_clauses_json(
        args.clauses_json,
        source_code=args.source_code,
        source_name=args.source_name,
        doc_title=args.title,
        skip_embeddings=args.no_embed,
    )
    logger.info("Loaded %s clauses and %s assets from %s", counts["clauses"], counts["assets"], args.clauses_json)


if __name__ == "__main__":
    import asyncio

    asyncio.run(_main())