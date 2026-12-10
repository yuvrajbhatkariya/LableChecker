"""Two-stage applicable rule selector: pgvector semantic narrowing + statutory filtering."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import logging
import math
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Clause, Document, Obligation

logger = logging.getLogger(__name__)

VERIFIED_CLAUSE_STATUSES = {"native_verified", "ocr_verified"}
BASELINE_CATEGORIES = {"mandatory_declaration", "formatting", "packaging"}


def _normalize_l2(vec: list[float]) -> tuple[float, ...]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 0.0:
        return tuple(vec)
    return tuple(x / norm for x in vec)


def build_product_profile_text(facts: dict[str, Any]) -> str:
    """Build a concise semantic query describing the inspected product from extracted facts."""
    parts: list[str] = []

    category = str(facts.get("product_category") or "").strip()
    if category:
        parts.append(f"Category: {category}")

    generic = str(facts.get("generic_name") or "").strip()
    name = str(facts.get("product_name") or facts.get("food_name") or "").strip()
    if generic and name and generic.lower() != name.lower():
        parts.append(f"Product: {name} ({generic})")
    elif generic or name:
        parts.append(f"Product: {generic or name}")

    if facts.get("is_single_ingredient") is True:
        parts.append("Single-ingredient food")

    ingredients = [str(i).strip() for i in (facts.get("ingredients") or []) if str(i).strip()]
    if ingredients:
        parts.append(f"Ingredients: {', '.join(ingredients[:15])}")

    allergens = [
        str(a).strip()
        for a in (facts.get("allergens_declared") or facts.get("suspected_allergens") or [])
        if str(a).strip()
    ]
    if allergens:
        parts.append(f"Allergens: {', '.join(allergens)}")

    claims = [str(c).strip() for c in (facts.get("claims_made") or []) if str(c).strip()]
    if claims:
        parts.append(f"Claims: {', '.join(claims)}")

    pkg = str(facts.get("packaging_material") or "").strip()
    if pkg:
        parts.append(f"Packaging: {pkg}")

    if facts.get("is_imported") is True:
        parts.append("Imported packaged commodity")

    return " | ".join(parts)


@lru_cache(maxsize=128)
def _embed_text_cached(
    text: str,
    api_key: str,
    model: str,
    dim: int,
) -> tuple[float, ...] | None:
    """Embed and L2-normalize a product query with in-memory caching and safe fallback."""
    try:
        client = genai.Client(api_key=api_key)
        resp = client.models.embed_content(
            model=model,
            contents=[text],
            config=types.EmbedContentConfig(output_dimensionality=dim),
        )
        if not resp.embeddings:
            return None
        return _normalize_l2([float(x) for x in resp.embeddings[0].values])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Product query embedding unavailable; falling back to full rule set: %s", exc)
        return None


def embed_product_profile(facts: dict[str, Any]) -> list[float] | None:
    """Return a 768-dim embedding for the product profile, or None if unavailable."""
    if not settings.gemini_api_key:
        return None
    profile_text = build_product_profile_text(facts)
    if not profile_text:
        return None
    vec = _embed_text_cached(
        profile_text,
        settings.gemini_api_key,
        settings.embedding_model,
        settings.embedding_dim,
    )
    return list(vec) if vec is not None else None


async def select_candidate_obligations(
    session: AsyncSession,
    facts: dict[str, Any],
    *,
    as_of: date | None = None,
    semantic_top_k: int = 25,
    max_cosine_distance: float = 0.60,
    use_semantic_narrowing: bool = True,
) -> tuple[list[tuple[Obligation, str | None]], dict[str, Any]]:
    """Select verified, in-force obligations using baseline inclusion + pgvector narrowing."""
    check_date = as_of or date.today()

    stmt = (
        select(Obligation, Clause.cite, Clause.embedding)
        .join(Clause, Clause.id == Obligation.clause_id)
        .join(Document, Document.id == Clause.document_id)
        .where(
            Obligation.is_active.is_(True),
            Obligation.status == "verified",
            Clause.verification_status.in_(VERIFIED_CLAUSE_STATUSES),
            or_(Obligation.valid_from.is_(None), Obligation.valid_from <= check_date),
            or_(Obligation.valid_to.is_(None), Obligation.valid_to >= check_date),
            or_(Document.effective_from.is_(None), Document.effective_from <= check_date),
            or_(Document.effective_to.is_(None), Document.effective_to >= check_date),
        )
        .order_by(Obligation.id.asc())
    )
    raw_rows = (await session.execute(stmt)).all()

    # Exclude any obligation superseded by another active verified obligation
    superseded_ids = {
        ob.supersedes_id for ob, _cite, _emb in raw_rows if ob.supersedes_id is not None
    }
    in_force = [
        (ob, cite, emb)
        for ob, cite, emb in raw_rows
        if ob.id not in superseded_ids
        and (ob.valid_from is None or ob.valid_from <= check_date)
        and (ob.valid_to is None or ob.valid_to >= check_date)
    ]

    baseline: list[tuple[Obligation, str | None]] = []
    domain_candidates: list[tuple[Obligation, str | None, Any]] = []

    for ob, cite, emb in in_force:
        if (ob.category or "mandatory_declaration") in BASELINE_CATEGORIES or emb is None:
            baseline.append((ob, cite))
        else:
            domain_candidates.append((ob, cite, emb))

    # Fast path when no domain-specific obligations exist yet
    if not domain_candidates:
        return baseline, {
            "selection_mode": "baseline_only",
            "total_in_force": len(in_force),
            "baseline_count": len(baseline),
            "domain_selected_count": 0,
        }

    query_vec = embed_product_profile(facts) if use_semantic_narrowing else None
    if query_vec is None:
        all_selected = [(ob, cite) for ob, cite, _emb in in_force]
        return all_selected, {
            "selection_mode": "all_in_force_fallback",
            "total_in_force": len(in_force),
            "baseline_count": len(baseline),
            "domain_selected_count": len(domain_candidates),
        }

    domain_ids = [ob.id for ob, _cite, _emb in domain_candidates]
    dist_expr = Clause.embedding.cosine_distance(query_vec).label("distance")
    sem_stmt = (
        select(Obligation, Clause.cite, dist_expr)
        .join(Clause, Clause.id == Obligation.clause_id)
        .where(
            Obligation.id.in_(domain_ids),
            Clause.embedding.is_not(None),
            dist_expr <= max_cosine_distance,
        )
        .order_by(dist_expr.asc(), Obligation.id.asc())
        .limit(semantic_top_k)
    )
    sem_rows = [(ob, cite) for ob, cite, _dist in (await session.execute(sem_stmt)).all()]

    seen_ids = {ob.id for ob, _cite in baseline}
    merged: list[tuple[Obligation, str | None]] = list(baseline)
    for ob, cite in sem_rows:
        if ob.id not in seen_ids:
            seen_ids.add(ob.id)
            merged.append((ob, cite))

    merged.sort(key=lambda pair: pair[0].id)
    return merged, {
        "selection_mode": "hybrid_pgvector_and_rules",
        "total_in_force": len(in_force),
        "baseline_count": len(baseline),
        "domain_selected_count": len(merged) - len(baseline),
    }