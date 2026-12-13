"""Multi-view OpenCV quality gate + Gemini Vision label fact extractor."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import mimetypes
from pathlib import Path
import random
import time
from typing import Any

from google import genai
from google.genai import types

from app.config import settings
from app.prompts.vision import VISION_EXTRACTION_PROMPT
from app.rules.schemas import LabelFacts, VegStatus
from app.vision.quality import check_image_quality
import re

logger = logging.getLogger(__name__)

_MAX_IMAGE_BYTES = 15 * 1024 * 1024  # 15 MB per view
_MAX_RETRIES_CAP = 5
_FALLBACK_MODEL = "gemini-2.5-flash"
_ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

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

_NET_QTY_RE = re.compile(
    r"^\s*(?:net\s*(?:wt\.?|weight|qty\.?|quantity|vol\.?|volume)\s*[:\-]?\s*)?"
    r"([0-9]+(?:\.[0-9]+)?)\s*"
    r"(kg|kgs|g|gm|gms|gram|grams|mg|ml|millilitre|millilitres|milliliter|milliliters|l|litre|litres|liter|liters|n|u|units?|nos?\.?)\b(.*)$",
    re.IGNORECASE,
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


def _normalize_mime_type(mime_type: str) -> str:
    normalized = (mime_type or "").strip().lower()
    if normalized == "image/jpg":
        normalized = "image/jpeg"
    if normalized not in _ALLOWED_MIME_TYPES:
        raise ValueError(
            f"Unsupported image mime_type '{mime_type}'. Allowed: {sorted(_ALLOWED_MIME_TYPES)}"
        )
    return normalized


def _validate_inputs(
    image_bytes: bytes,
    *,
    mime_type: str,
    view_name: str,
    max_retries: int,
    timeout_s: float,
) -> str:
    if not isinstance(image_bytes, (bytes, bytearray)) or len(image_bytes) == 0:
        raise ValueError("image_bytes must be non-empty bytes.")
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise ValueError(
            f"image_bytes size ({len(image_bytes)} bytes) exceeds maximum ({_MAX_IMAGE_BYTES} bytes)."
        )
    if not isinstance(view_name, str) or not view_name.strip():
        raise ValueError("view_name must be a non-empty string.")
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 1:
        raise ValueError("max_retries must be an integer >= 1.")
    if max_retries > _MAX_RETRIES_CAP:
        raise ValueError(f"max_retries ({max_retries}) exceeds cap ({_MAX_RETRIES_CAP}).")
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or float(timeout_s) <= 0.0
    ):
        raise ValueError("timeout_s must be a positive number.")
    return _normalize_mime_type(mime_type)


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Vision model returned an empty response.")
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    if not text:
        raise ValueError("Vision model returned empty content inside code fence.")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Vision model did not return a JSON object.")
    return data


def _is_transient_capacity_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(token in msg for token in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"))


def _is_input_or_model_bad_request(exc: Exception) -> bool:
    msg = str(exc)
    return any(token in msg for token in ("400", "INVALID_ARGUMENT"))


def _build_models_sequence(primary_model: str) -> list[str]:
    ordered: list[str] = []
    for candidate in (primary_model, _FALLBACK_MODEL):
        cleaned = (candidate or "").strip()
        if cleaned and cleaned not in ordered:
            ordered.append(cleaned)
    return ordered


def extract_single_view_with_gemini(
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    view_name: str = "front",
    model: str | None = None,
    max_retries: int = 3,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Call Gemini Vision on one image view and return parsed JSON facts."""
    normalized_mime = _validate_inputs(
        image_bytes,
        mime_type=mime_type,
        view_name=view_name,
        max_retries=max_retries,
        timeout_s=timeout_s,
    )

    api_key = getattr(settings, "gemini_api_key", None)
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    primary_model = model or getattr(settings, "gemini_model", _FALLBACK_MODEL)
    models_to_try = _build_models_sequence(primary_model)
    timeout_ms = int(float(timeout_s) * 1000)

    client = genai.Client(api_key=api_key)
    prompt = f"Package view: {view_name.strip()}\n\n{VISION_EXTRACTION_PROMPT}{_SINGLE_INGREDIENT_GUIDANCE}"
    image_part = types.Part.from_bytes(data=bytes(image_bytes), mime_type=normalized_mime)

    last_err: Exception | None = None
    for model_idx, current_model in enumerate(models_to_try):
        for attempt in range(1, max_retries + 1):
            try:
                config = types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    http_options=types.HttpOptions(timeout=timeout_ms),
                )
                response = client.models.generate_content(
                    model=current_model,
                    contents=[image_part, prompt],
                    config=config,
                )
                return _parse_json_response(response.text or "")
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if _is_transient_capacity_error(exc):
                    if attempt < max_retries:
                        jitter = random.uniform(0.8, 1.2)
                        sleep_s = 1.5 * attempt * jitter
                        logger.warning(
                            "Transient Gemini error on view '%s' with model '%s' (attempt %d/%d): %s. Retrying in %.2fs",
                            view_name,
                            current_model,
                            attempt,
                            max_retries,
                            exc,
                            sleep_s,
                        )
                        time.sleep(sleep_s)
                        continue
                    logger.warning(
                        "Exhausted retries on model '%s' for view '%s': %s",
                        current_model,
                        view_name,
                        exc,
                    )
                    break

                if _is_input_or_model_bad_request(exc):
                    logger.warning(
                        "Model '%s' rejected request for view '%s' (%s); trying next model if available.",
                        current_model,
                        view_name,
                        exc,
                    )
                    break

                if isinstance(exc, (json.JSONDecodeError, ValueError)):
                    logger.warning(
                        "Malformed/empty JSON from model '%s' on view '%s' (attempt %d/%d): %s",
                        current_model,
                        view_name,
                        attempt,
                        max_retries,
                        exc,
                    )
                    if attempt < max_retries:
                        sleep_s = 1.5 * attempt
                        time.sleep(sleep_s)
                        continue
                    break

                raise

        if model_idx + 1 < len(models_to_try):
            logger.info(
                "Falling back from '%s' to '%s' for view '%s'.",
                current_model,
                models_to_try[model_idx + 1],
                view_name,
            )

    raise RuntimeError(
        f"Gemini vision extraction failed for view '{view_name}' across models {models_to_try}: {last_err}"
    )


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None
def normalize_net_quantity(raw: Any) -> dict[str, Any] | None:
    """Normalize dict/str/num net_quantity into {value, unit, unit_kind, base_g_or_ml, raw_text}."""
    if raw is None:
        return None

    value_num: float | None = None
    unit_raw: str | None = None
    raw_text: str | None = None

    if isinstance(raw, dict):
        raw_text = _clean_str(raw.get("raw_text"))
        unit_raw = _clean_str(raw.get("unit"))
        val_candidate = raw.get("value")
        if val_candidate is not None and not isinstance(val_candidate, bool):
            try:
                value_num = float(str(val_candidate).strip().replace(",", ""))
            except ValueError:
                value_num = None
        if value_num is None and raw_text:
            return normalize_net_quantity(raw_text)
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        value_num = float(raw)
        raw_text = str(raw)
    elif isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned:
            return None
        raw_text = cleaned
        match = _NET_QTY_RE.match(cleaned)
        if match:
            value_num = float(match.group(1))
            unit_raw = match.group(2).strip()
    else:
        return None

    if value_num is None or value_num <= 0 or not unit_raw:
        return None

    u_low = unit_raw.lower().rstrip(".")
    if u_low in {"g", "gm", "gms", "gram", "grams"}:
        unit_norm = "g"
        unit_kind = "weight"
        base_val: float | None = value_num
    elif u_low in {"kg", "kgs", "kilogram", "kilograms"}:
        unit_norm = "kg"
        unit_kind = "weight"
        base_val = value_num * 1000.0
    elif u_low in {"mg", "milligram", "milligrams"}:
        unit_norm = "mg"
        unit_kind = "weight"
        base_val = value_num / 1000.0
    elif u_low in {"ml", "millilitre", "millilitres", "milliliter", "milliliters"}:
        unit_norm = "ml"
        unit_kind = "volume"
        base_val = value_num
    elif u_low in {"l", "litre", "litres", "liter", "liters"}:
        unit_norm = "l"
        unit_kind = "volume"
        base_val = value_num * 1000.0
    elif u_low in {"n", "no", "nos"}:
        unit_norm = "N"
        unit_kind = "count"
        base_val = None
    elif u_low in {"u", "unit", "units"}:
        unit_norm = "U"
        unit_kind = "count"
        base_val = None
    else:
        return None

    val_out: int | float = int(value_num) if value_num.is_integer() else value_num
    return {
        "value": val_out,
        "unit": unit_norm,
        "unit_kind": unit_kind,
        "base_g_or_ml": base_val,
        "raw_text": raw_text or f"{val_out} {unit_norm}",
    }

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

        if merged["net_quantity"] is None and f.get("net_quantity") is not None:
            parsed_nq = normalize_net_quantity(f.get("net_quantity"))
            if parsed_nq is not None:
                merged["net_quantity"] = parsed_nq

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
    veg_enum: VegStatus = VegStatus.NONE
    if veg_str == "veg":
        veg_enum = VegStatus.VEG
    elif veg_str in {"non-veg", "non_veg"}:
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