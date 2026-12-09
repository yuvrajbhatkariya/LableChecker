"""pgvector semantic clause retrieval for augmenting deterministic rule verdicts."""
from __future__ import annotations

from google import genai
from google.genai import types
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Clause


class SemanticClauseMatch(BaseModel):
    """Clause retrieved via 768-dim cosine similarity in pgvector."""

    clause_id: int
    document_sha256: str
    cite: str
    verification_status: str
    distance: float
    excerpt: str


def _embed_query_text(text: str) -> list[float]:
    """Generate a 768-dimensional embedding via gemini-embedding-001."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured for embedding queries.")
    client = genai.Client(api_key=settings.gemini_api_key)
    resp = client.models.embed_content(
        model="gemini-embedding-001",
        contents=text,
        config=types.EmbedContentConfig(output_dimensionality=768),
    )
    values = resp.embeddings[0].values
    return [float(x) for x in values]


async def search_similar_clauses(
    session: AsyncSession,
    query_text: str,
    *,
    limit: int = 5,
    doc_sha: str | None = None,
) -> list[SemanticClauseMatch]:
    """Retrieve top-K similar clauses from PostgreSQL pgvector using cosine distance."""
    cleaned = query_text.strip()
    if not cleaned:
        return []

    query_vec = _embed_query_text(cleaned)
    distance_expr = Clause.embedding.cosine_distance(query_vec)

    stmt = (
        select(Clause, distance_expr.label("distance"))
        .where(Clause.embedding.is_not(None))
    )
    if doc_sha:
        stmt = stmt.where(Clause.document_sha256 == doc_sha)

    stmt = stmt.order_by(distance_expr.asc()).limit(limit)
    rows = (await session.execute(stmt)).all()

    matches: list[SemanticClauseMatch] = []
    for clause, dist in rows:
        raw_text = ""
        if isinstance(clause.payload, dict):
            raw_text = str(
                clause.payload.get("text")
                or clause.payload.get("body")
                or clause.payload.get("title")
                or clause.cite
            )
        matches.append(
            SemanticClauseMatch(
                clause_id=clause.id,
                document_sha256=clause.document_sha256,
                cite=clause.cite,
                verification_status=clause.verification_status,
                distance=float(dist),
                excerpt=raw_text[:350],
            )
        )
    return matches

def summarize_with_retrieved_clauses(
    *,
    product_summary: str,
    deterministic_verdicts: list[dict[str, str]],
    semantic_matches: list[SemanticClauseMatch],
) -> str:
    """Generate a concise LLM explanation grounded strictly in deterministic verdicts and retrieved clauses."""
    if not settings.gemini_api_key:
        return "LLM summary skipped (GEMINI_API_KEY not configured)."

    client = genai.Client(api_key=settings.gemini_api_key)
    context_payload = {
        "product": product_summary,
        "deterministic_verdicts": deterministic_verdicts,
        "retrieved_clauses": [m.model_dump() for m in semantic_matches],
    }
    prompt = (
        "You are a compliance assistant explaining packaged food inspection results.\n"
        "Use ONLY the provided deterministic_verdicts and retrieved_clauses.\n"
        "Do NOT invent rule statuses or legal citations not present in the input.\n"
        "Summarize key findings, explain any NEEDS_REVIEW items, and note relevant clause citations.\n\n"
        f"INPUT JSON:\n{context_payload}"
    )
    resp = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (getattr(resp, "text", None) or "").strip()