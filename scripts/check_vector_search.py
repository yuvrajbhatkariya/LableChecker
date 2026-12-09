"""Test pgvector similarity retrieval using gemini-embedding-001."""
from __future__ import annotations

import argparse
import asyncio
import math

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import Clause, Document
from app.db.session import create_db_engine


def _normalize_l2(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0.0 else vec


def _embed_query(query: str) -> list[float]:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")
    client = genai.Client(api_key=settings.gemini_api_key)
    resp = client.models.embed_content(
        model=settings.embedding_model,
        contents=query,
        config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dim),
    )
    return _normalize_l2([float(x) for x in resp.embeddings[0].values])


async def run_vector_check(query: str, top_k: int = 5) -> None:
    query_vec = _embed_query(query)
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            distance_expr = Clause.embedding.cosine_distance(query_vec).label("distance")
            stmt = (
                select(
                    Document.title,
                    Clause.cite,
                    Clause.page_start,
                    Clause.verification_status,
                    distance_expr,
                    Clause.text,
                )
                .join(Document, Document.id == Clause.document_id)
                .where(Clause.embedding.is_not(None))
                .order_by(distance_expr.asc())
                .limit(top_k)
            )
            rows = (await session.execute(stmt)).all()

            print(f"\nQuery: {query!r} | Top {top_k} pgvector matches:\n")
            for rank, (title, cite, page, status, dist, text) in enumerate(rows, start=1):
                similarity = 1.0 - float(dist)
                snippet = " ".join((text or "").split())[:180]
                print(
                    f"{rank}. [{title}] {cite} (p.{page}, {status}) "
                    f"| cosine_sim={similarity:.4f} (dist={float(dist):.4f})"
                )
                print(f"   {snippet}\n")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Test pgvector similarity search over clauses.")
    parser.add_argument(
        "query",
        nargs="?",
        default="minimum height of numerals for net quantity declaration and principal display panel",
    )
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    asyncio.run(run_vector_check(args.query, top_k=args.top_k))


if __name__ == "__main__":
    main()