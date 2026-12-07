"""Multi-view vision extractor requiring multiple package views and OpenCV quality checks."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import settings
from app.rules.schemas import ContainerType, LabelFacts, VegStatus
from app.vision.quality import ImageQualityReport, check_image_quality

logger = logging.getLogger(__name__)

MIN_REQUIRED_VIEWS: int = 2

_EXTRACTION_PROMPT = """Extract Indian packaged food label facts across all provided package views
(such as front, back, nutrition, or side). Combine evidence across views carefully.
Return strictly valid JSON matching this schema:
{
  "product_name": string | null,
  "is_single_ingredient": boolean,
  "ingredients": string[],
  "allergens_declared": string[],
  "suspected_allergens": string[],
  "veg_status": "veg" | "non_veg" | "none",
  "veg_symbol_size_mm": number | null,
  "fssai_license_no": string | null,
  "manufacturer_or_brand_address": string | null,
  "batch_or_lot_no": string | null,
  "mfg_or_pkg_date": string | null,
  "expiry_or_best_before_date": string | null,
  "shelf_life_days": integer | null,
  "package_surface_area_cm2": number | null,
  "pdp_area_cm2": number | null,
  "min_text_height_mm": number | null,
  "container_type": "normal" | "blown_moulded_perforated",
  "has_nutrition_panel": boolean,
  "energy_kcal_per_100g_or_ml": number | null,
  "protein_g": number | null,
  "carbohydrate_g": number | null,
  "fat_g": number | null,
  "exempt_nutrition_category": boolean
}
Use null when a field is not visible or unreadable. Do not guess legal compliance verdicts."""


class InsufficientViewsError(ValueError):
    """Raised when fewer than the required number of package views are provided or pass quality."""


class _ExtractedDraft(BaseModel):
    """Intermediate validated JSON structure returned by vision model."""

    product_name: str | None = None
    is_single_ingredient: bool = False
    ingredients: list[str] = Field(default_factory=list)
    allergens_declared: list[str] = Field(default_factory=list)
    suspected_allergens: list[str] = Field(default_factory=list)
    veg_status: VegStatus = VegStatus.NONE
    veg_symbol_size_mm: float | None = None
    fssai_license_no: str | None = None
    manufacturer_or_brand_address: str | None = None
    batch_or_lot_no: str | None = None
    mfg_or_pkg_date: str | None = None
    expiry_or_best_before_date: str | None = None
    shelf_life_days: int | None = None
    package_surface_area_cm2: float | None = None
    pdp_area_cm2: float | None = None
    min_text_height_mm: float | None = None
    container_type: ContainerType = ContainerType.NORMAL
    has_nutrition_panel: bool = False
    energy_kcal_per_100g_or_ml: float | None = None
    protein_g: float | None = None
    carbohydrate_g: float | None = None
    fat_g: float | None = None
    exempt_nutrition_category: bool = False


class VisionExtractionOutput(BaseModel):
    """Result of multi-view quality gating and structured label extraction."""

    required_views: int
    accepted_view_names: list[str]
    quality_reports: dict[str, ImageQualityReport]
    rejected_views: dict[str, list[str]]
    facts: LabelFacts


def _merge_view_drafts(drafts: list[_ExtractedDraft]) -> LabelFacts:
    """Merge per-view extracted drafts deterministically into one LabelFacts object."""
    merged: dict[str, Any] = LabelFacts().model_dump()
    seen_ingredients: set[str] = set()
    seen_declared: set[str] = set()
    seen_suspected: set[str] = set()

    for draft in drafts:
        data = draft.model_dump()
        for key in (
            "product_name",
            "veg_symbol_size_mm",
            "fssai_license_no",
            "manufacturer_or_brand_address",
            "batch_or_lot_no",
            "mfg_or_pkg_date",
            "expiry_or_best_before_date",
            "shelf_life_days",
            "package_surface_area_cm2",
            "pdp_area_cm2",
            "min_text_height_mm",
            "energy_kcal_per_100g_or_ml",
            "protein_g",
            "carbohydrate_g",
            "fat_g",
        ):
            val = data.get(key)
            if merged.get(key) is None and val is not None:
                if not isinstance(val, str) or val.strip():
                    merged[key] = val

        if data.get("veg_status") != VegStatus.NONE and merged["veg_status"] == VegStatus.NONE:
            merged["veg_status"] = data["veg_status"]

        if data.get("container_type") != ContainerType.NORMAL and merged["container_type"] == ContainerType.NORMAL:
            merged["container_type"] = data["container_type"]

        for flag in ("is_single_ingredient", "has_nutrition_panel", "exempt_nutrition_category"):
            if bool(data.get(flag)):
                merged[flag] = True

        for item in data.get("ingredients") or []:
            cleaned = str(item).strip()
            if cleaned and cleaned.lower() not in seen_ingredients:
                seen_ingredients.add(cleaned.lower())
                merged["ingredients"].append(cleaned)

        for item in data.get("allergens_declared") or []:
            cleaned = str(item).strip()
            if cleaned and cleaned.lower() not in seen_declared:
                seen_declared.add(cleaned.lower())
                merged["allergens_declared"].append(cleaned)

        for item in data.get("suspected_allergens") or []:
            cleaned = str(item).strip()
            if cleaned and cleaned.lower() not in seen_suspected:
                seen_suspected.add(cleaned.lower())
                merged["suspected_allergens"].append(cleaned)

    return LabelFacts.model_validate(merged)


def _default_gemini_extract(views: dict[str, bytes]) -> dict[str, Any]:
    """Call Gemini Vision across accepted views with fallback on 503 high demand."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured for vision extraction.")

    client = genai.Client(api_key=settings.gemini_api_key)
    contents: list[Any] = [_EXTRACTION_PROMPT]
    for view_name, img_bytes in views.items():
        contents.append(f"Package view: {view_name}")
        contents.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

    candidate_models: list[str] = []
    for m in (settings.gemini_model, "gemini-3.5-flash-lite", "gemini-2.5-flash"):
        if m and m not in candidate_models:
            candidate_models.append(m)

    last_exc: Exception | None = None
    for model_name in candidate_models:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            raw_text = (getattr(resp, "text", None) or "").strip()
            if not raw_text:
                raise ValueError(f"Model '{model_name}' returned empty response.")
            return json.loads(raw_text)
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if "503" in msg or "UNAVAILABLE" in msg or "high demand" in msg.lower():
                logger.warning("Model %s unavailable (503), trying fallback model.", model_name)
                continue
            raise

    assert last_exc is not None
    raise last_exc


def extract_label_facts_from_views(
    views: dict[str, bytes],
    *,
    min_views: int = MIN_REQUIRED_VIEWS,
    require_min_accepted_after_quality: bool = True,
    extract_fn: Callable[[dict[str, bytes]], dict[str, Any]] = _default_gemini_extract,
    skip_quality_gate: bool = False,
) -> VisionExtractionOutput:
    """Gate multiple package views with OpenCV and merge extracted LabelFacts."""
    non_empty_views = {k.strip(): v for k, v in views.items() if k.strip() and v}
    if len(non_empty_views) < min_views:
        raise InsufficientViewsError(
            f"At least {min_views} package views are required (e.g., front, back, nutrition); "
            f"received {len(non_empty_views)}."
        )

    quality_reports: dict[str, ImageQualityReport] = {}
    rejected_views: dict[str, list[str]] = {}
    accepted_views: dict[str, bytes] = {}

    for view_name, img_bytes in non_empty_views.items():
        report = check_image_quality(img_bytes)
        quality_reports[view_name] = report
        if skip_quality_gate or report.passed:
            accepted_views[view_name] = img_bytes
        else:
            rejected_views[view_name] = report.issues

    if require_min_accepted_after_quality and len(accepted_views) < min_views:
        raise InsufficientViewsError(
            f"Only {len(accepted_views)} of {min_views} required views passed image quality checks. "
            f"Rejected views: {rejected_views}"
        )

    if not accepted_views:
        return VisionExtractionOutput(
            required_views=min_views,
            accepted_view_names=[],
            quality_reports=quality_reports,
            rejected_views=rejected_views,
            facts=LabelFacts(),
        )

    raw_extracted = extract_fn(accepted_views)
    if isinstance(raw_extracted, list):
        drafts = [_ExtractedDraft.model_validate(item) for item in raw_extracted]
    else:
        drafts = [_ExtractedDraft.model_validate(raw_extracted)]

    facts = _merge_view_drafts(drafts)
    return VisionExtractionOutput(
        required_views=min_views,
        accepted_view_names=list(accepted_views.keys()),
        quality_reports=quality_reports,
        rejected_views=rejected_views,
        facts=facts,
    )