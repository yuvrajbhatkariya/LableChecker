"""Multi-view OpenCV quality gate + Gemini Vision label fact extractor."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import mimetypes
from pathlib import Path
import time
from typing import Any

from google import genai
from google.genai import types

from app.config import settings
from app.prompts.vision import VISION_EXTRACTION_PROMPT
from app.rules.schemas import LabelFacts, VegStatus
from app.vision.quality import check_image_quality

logger = logging.getLogger(__name__)

_VIEW_PRIORITY: dict[str, int] = {
    "front": 1,
    "back": 2,
    "nutrition": 3,
    "side": 4,
    "side1": 2,
    "side2": 3,
    "side3": 4,
}

_SINGLE_INGREDIENT_GUIDANCE = (
    "\n\nAdditional Extraction Rules:\n"
    "- Set `is_single_ingredient` to `true` ONLY when the product is a single-ingredient food "
    "whose true nature is clear from its generic/product name (e.g., plain/toned/homogenised milk, "
    "water, honey, sugar, salt, single-seed edible oil, whole grains/spices) AND no multi-item "
    "ingredients list is printed on the label. Otherwise set `is_single_ingredient` to `false`.\n"
    "- Extract `generic_name` (e.g., 'Homogenised Toned Milk') separately from brand `product_name` when both appear."
)

@dataclass(slots=True)
class ViewExtraction:
    """Extraction result and quality gate metadata for a single package photo."""

    view_name: str
    passed_quality: bool
    quality_issues: list[str] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)
    source_path: str | None = None


@dataclass(slots=True)
class MultiViewExtractionResult:
    """Combined deterministic output across all uploaded package views."""

    merged_dict: dict[str, Any]
    label_facts: LabelFacts
    views: list[ViewExtraction]
    image_metadata: list[dict[str, Any]]


def _guess_mime(path: str | Path | None, default: str = "image/jpeg") -> str:
    if not path:
        return default
    mime, _ = mimetypes.guess_type(str(path))
    return mime or default


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Vision model did not return a JSON object.")
    return data


def extract_single_view_with_gemini(
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    view_name: str = "front",
    model: str | None = None,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Call Gemini Vision on one image view and return parsed JSON facts."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    client = genai.Client(api_key=settings.gemini_api_key)
    target_model = model or getattr(settings, "gemini_model", "gemini-2.5-flash")

    last_err: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=target_model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    f"Package view: {view_name}\n\n{VISION_EXTRACTION_PROMPT}{_SINGLE_INGREDIENT_GUIDANCE}",
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )
            return _parse_json_response(response.text or "{}")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if "503" in str(exc) or "UNAVAILABLE" in str(exc) or "429" in str(exc):
                sleep_s = 1.5 * attempt
                logger.warning(
                    "Transient Gemini error on view '%s' (attempt %d/%d): %s. Retrying in %.1fs",
                    view_name,
                    attempt,
                    max_retries,
                    exc,
                    sleep_s,
                )
                time.sleep(sleep_s)
                continue
            raise

    raise RuntimeError(f"Gemini vision extraction failed for view '{view_name}': {last_err}")


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def merge_view_extractions(views: list[ViewExtraction]) -> dict[str, Any]:
    """Deterministically merge extracted facts across multiple package views."""
    ordered = sorted(
        [v for v in views if v.passed_quality and v.facts],
        key=lambda v: (_VIEW_PRIORITY.get(v.view_name.lower(), 99), v.view_name.lower()),
    )

    merged: dict[str, Any] = {
        "product_name": None,
        "food_name": None,
        "generic_name": None,
        "ingredients": [],
        "is_single_ingredient": False,
        "allergens_declared": [],
        "suspected_allergens": [],
        "veg_status": None,
        "veg_nonveg_status": None,
        "veg_symbol_size_mm": None,
        "pdp_area_cm2": None,
        "min_text_height_mm": None,
        "numeral_height_mm": None,
        "is_blown_or_molded": False,
        "net_quantity": None,
        "mrp": None,
        "fssai_license_no": None,
        "fssai_license_number": None,
        "manufacturer_or_brand_address": None,
        "consumer_care_contact": None,
        "batch_or_lot_no": None,
        "batch_number": None,
        "mfg_or_pkg_date": None,
        "expiry_or_best_before_date": None,
        "expiry_or_use_by_date": None,
        "has_nutrition_panel": False,
        "energy_kcal_per_100g_or_ml": None,
        "nutritional_info": None,
        "packaging_material": None,
        "country_of_origin": None,
        "pack_type": "retail",
        "is_imported": False,
        "claims_made": [],
    }

    scalar_str_keys = (
        "product_name",
        "generic_name",
        "mrp",
        "manufacturer_or_brand_address",
        "consumer_care_contact",
        "batch_or_lot_no",
        "mfg_or_pkg_date",
        "expiry_or_best_before_date",
        "packaging_material",
        "country_of_origin",
    )
    scalar_num_keys = (
        "veg_symbol_size_mm",
        "pdp_area_cm2",
        "min_text_height_mm",
        "numeral_height_mm",
        "energy_kcal_per_100g_or_ml",
    )

    seen_ingredients: set[str] = set()
    seen_allergens: set[str] = set()
    seen_suspected: set[str] = set()
    seen_claims: set[str] = set()

    for view in ordered:
        f = view.facts

        for key in scalar_str_keys:
            if merged[key] is None:
                val = _clean_str(f.get(key))
                if val is not None:
                    merged[key] = val

        lic = _clean_str(f.get("fssai_license_no") or f.get("fssai_license_number"))
        if lic:
            digits = "".join(ch for ch in lic if ch.isdigit())
            if len(digits) == 14:
                merged["fssai_license_no"] = digits
            elif merged["fssai_license_no"] is None:
                merged["fssai_license_no"] = digits or lic

        for key in scalar_num_keys:
            if merged[key] is None and f.get(key) is not None:
                try:
                    merged[key] = float(f[key])
                except (TypeError, ValueError):
                    pass

        veg = _clean_str(f.get("veg_status") or f.get("veg_nonveg_status"))
        if veg:
            veg_low = veg.lower()
            if veg_low in {"veg", "vegetarian"}:
                merged["veg_status"] = "veg"
            elif veg_low in {"non-veg", "non_veg", "non-vegetarian"}:
                merged["veg_status"] = "non-veg"
            elif merged["veg_status"] is None:
                merged["veg_status"] = "unknown"

        if merged["net_quantity"] is None and isinstance(f.get("net_quantity"), dict):
            nq = f["net_quantity"]
            if nq.get("value") is not None and _clean_str(nq.get("unit")):
                merged["net_quantity"] = {
                    "value": nq["value"],
                    "unit": _clean_str(nq["unit"]),
                    "raw_text": _clean_str(nq.get("raw_text")) or f"{nq['value']} {nq['unit']}",
                }

        if f.get("pack_type") in {"retail", "multi_pack", "wholesale"}:
            merged["pack_type"] = f["pack_type"]

        for bool_key in (
            "is_single_ingredient",
            "is_blown_or_molded",
            "has_nutrition_panel",
            "is_imported",
        ):
            if f.get(bool_key) is True:
                merged[bool_key] = True

        for item in f.get("ingredients") or []:
            s = _clean_str(item)
            if s and s.lower() not in seen_ingredients:
                seen_ingredients.add(s.lower())
                merged["ingredients"].append(s)

        for item in f.get("allergens_declared") or []:
            s = _clean_str(item)
            if s and s.lower() not in seen_allergens:
                seen_allergens.add(s.lower())
                merged["allergens_declared"].append(s)

        for item in f.get("suspected_allergens") or []:
            s = _clean_str(item)
            if s and s.lower() not in seen_suspected:
                seen_suspected.add(s.lower())
                merged["suspected_allergens"].append(s)

        for item in f.get("claims_made") or []:
            s = _clean_str(item)
            if s and s.lower() not in seen_claims:
                seen_claims.add(s.lower())
                merged["claims_made"].append(s)
    if len(merged["ingredients"]) >= 2:
            merged["is_single_ingredient"] = False

    # Mirror normalized rule-engine keys so all obligations read consistent fields
    merged["food_name"] = merged["product_name"] or merged["generic_name"]
    merged["veg_nonveg_status"] = merged["veg_status"]
    merged["batch_number"] = merged["batch_or_lot_no"]
    merged["expiry_or_use_by_date"] = merged["expiry_or_best_before_date"]
    merged["fssai_license_number"] = merged["fssai_license_no"]
    if merged["has_nutrition_panel"] or merged["energy_kcal_per_100g_or_ml"] is not None:
        merged["nutritional_info"] = {
            "has_panel": merged["has_nutrition_panel"],
            "energy_kcal_per_100g_or_ml": merged["energy_kcal_per_100g_or_ml"],
        }

    return merged


def dict_to_label_facts(merged: dict[str, Any]) -> LabelFacts:
    """Convert merged extraction dict into a typed LabelFacts object."""
    veg_str = merged.get("veg_status")
    veg_enum: VegStatus | None = getattr(VegStatus, "UNKNOWN", None)
    if veg_str == "veg":
        veg_enum = VegStatus.VEG
    elif veg_str == "non-veg":
        veg_enum = VegStatus.NON_VEG

    return LabelFacts(
        product_name=merged.get("product_name"),
        ingredients=list(merged.get("ingredients") or []),
        is_single_ingredient=bool(merged.get("is_single_ingredient")),
        allergens_declared=list(merged.get("allergens_declared") or []),
        suspected_allergens=list(merged.get("suspected_allergens") or []),
        veg_status=veg_enum,
        veg_symbol_size_mm=merged.get("veg_symbol_size_mm"),
        pdp_area_cm2=merged.get("pdp_area_cm2"),
        min_text_height_mm=merged.get("min_text_height_mm"),
        fssai_license_no=merged.get("fssai_license_no"),
        manufacturer_or_brand_address=merged.get("manufacturer_or_brand_address"),
        batch_or_lot_no=merged.get("batch_or_lot_no"),
        mfg_or_pkg_date=merged.get("mfg_or_pkg_date"),
        expiry_or_best_before_date=merged.get("expiry_or_best_before_date"),
        has_nutrition_panel=bool(merged.get("has_nutrition_panel")),
        energy_kcal_per_100g_or_ml=merged.get("energy_kcal_per_100g_or_ml"),
    )


def extract_multi_view_label(
    view_images: dict[str, bytes | str | Path],
    *,
    model: str | None = None,
    bypass_quality_gate: bool = False,
) -> MultiViewExtractionResult:
    """Run OpenCV quality gate + Gemini Vision across multiple package views and merge."""
    for view_name, source in view_images.items():
        if isinstance(source, (str, Path)):
            p = Path(source)
            if not p.exists():
                raise FileNotFoundError(f"Missing image for view '{view_name}': {p}")

    views: list[ViewExtraction] = []
    image_metadata: list[dict[str, Any]] = []

    for view_name, source in view_images.items():
        source_path: str | None = None
        if isinstance(source, (str, Path)):
            p = Path(source)
            source_path = str(p)
            raw_bytes = p.read_bytes()
            mime_type = _guess_mime(p)
        else:
            raw_bytes = source
            mime_type = "image/jpeg"

        quality = check_image_quality(raw_bytes)
        passed = True if bypass_quality_gate else bool(quality.passed)
        issues = list(getattr(quality, "issues", []) or [])

        extracted: dict[str, Any] = {}
        if passed:
            extracted = extract_single_view_with_gemini(
                raw_bytes,
                mime_type=mime_type,
                view_name=view_name,
                model=model,
            )

        views.append(
            ViewExtraction(
                view_name=view_name,
                passed_quality=passed,
                quality_issues=issues,
                facts=extracted,
                source_path=source_path,
            )
        )
        image_metadata.append(
            {
                "view": view_name,
                "source_path": source_path,
                "passed_quality": passed,
                "quality_issues": issues,
            }
        )

    merged = merge_view_extractions(views)
    label_facts = dict_to_label_facts(merged)
    return MultiViewExtractionResult(
        merged_dict=merged,
        label_facts=label_facts,
        views=views,
        image_metadata=image_metadata,
    )