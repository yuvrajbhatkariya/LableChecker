"""Two-tier hybrid personal advisor: deterministic Tier-1 safety floor + Tier-2 Gemini nuance."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from app.advisory.personalizer import ADVISORY_DISCLAIMER, evaluate_personal_advisory
from app.config import settings

logger = logging.getLogger(__name__)

_FIT_RANK: dict[str, int] = {
    "NO_PROFILE": 0,
    "SUITABLE": 1,
    "VERIFY_MANUALLY": 2,
    "CAUTION": 3,
    "AVOID": 4,
}
_VALID_FITS = {"SUITABLE", "VERIFY_MANUALLY", "CAUTION", "AVOID"}
_VALID_SEVERITIES = {"high", "medium", "info"}
_VALID_TYPES = {"ALLERGEN", "DIET", "HEALTH_CONDITION", "CUSTOM_AVOID", "DATA_INCOMPLETE"}


def _build_deterministic_summary(advisory: dict[str, Any]) -> str:
    fit = advisory.get("overall_fit", "NO_PROFILE")
    alerts = advisory.get("alerts") or []
    if fit == "NO_PROFILE":
        return "No personal health profile configured. Set up your profile for tailored allergy and dietary alerts."
    if fit == "SUITABLE":
        return "No conflicts detected between the extracted label declarations and your current health profile."
    if fit == "VERIFY_MANUALLY":
        return "Some label details could not be read clearly; verify the physical package against your profile."
    top_msgs = "; ".join(a["message"] for a in alerts[:2] if a.get("message"))
    return top_msgs or f"Personal advisory status: {fit}."


def _resolve_gemini_config() -> tuple[str | None, str]:
    api_key = (
        getattr(settings, "gemini_api_key", None)
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )
    model = (
        getattr(settings, "gemini_model", None)
        or os.getenv("GEMINI_MODEL")
        or "gemini-3.5-flash-lite"
    )
    return api_key, model


def _call_gemini_advisory(
    facts: dict[str, Any],
    profile: dict[str, Any],
    tier1_advisory: dict[str, Any],
) -> dict[str, Any] | None:
    """Ask Gemini to inspect ingredients/INS codes/nutrition against structured + 'Other' profile notes."""
    api_key, model = _resolve_gemini_config()
    if not api_key:
        return None

    from google import genai
    from google.genai import types

    compact_facts = {
        "product_name": facts.get("product_name") or facts.get("food_name"),
        "generic_name": facts.get("generic_name"),
        "veg_nonveg_status": facts.get("veg_nonveg_status"),
        "ingredients": facts.get("ingredients"),
        "allergens_declared": facts.get("allergens_declared"),
        "suspected_allergens": facts.get("suspected_allergens"),
        "nutritional_info": facts.get("nutritional_info"),
        "claims_made": facts.get("claims_made"),
    }
    compact_profile = {
        "dietary_preference": profile.get("dietary_preference"),
        "allergens": profile.get("allergens") or [],
        "health_conditions": profile.get("health_conditions") or [],
        "custom_avoid_list": profile.get("custom_avoid_list") or [],
        "other_allergies": profile.get("other_allergies"),
        "other_health_notes": profile.get("other_health_notes"),
    }

    prompt = (
        "You are a consumer food-label personalization assistant in India. "
        "Compare the extracted food label facts against the user's self-reported dietary, allergy, "
        "and health profile (including free-text 'other_allergies' and 'other_health_notes').\n"
        "Look specifically for:\n"
        "1. Hidden allergen derivatives, regional names, or INS additive codes (e.g., INS 322 soy lecithin, "
        "sodium caseinate, whey, INS 220 sulphites, mustard/rai, sesame/til).\n"
        "2. Ingredients or nutritional values relevant to the user's structured health conditions or "
        "free-text 'other_health_notes'.\n"
        "3. Do NOT comment on FSSAI/Legal Metrology legal compliance — focus strictly on personal suitability.\n"
        "4. Never downgrade any alert already found by deterministic checks.\n\n"
        f"LABEL_FACTS:\n{json.dumps(compact_facts, ensure_ascii=False)}\n\n"
        f"USER_PROFILE:\n{json.dumps(compact_profile, ensure_ascii=False)}\n\n"
        f"DETERMINISTIC_TIER1_ALERTS:\n{json.dumps(tier1_advisory.get('alerts') or [], ensure_ascii=False)}\n\n"
        "Return ONLY valid JSON with this exact shape:\n"
        "{\n"
        '  "overall_fit": "SUITABLE" | "CAUTION" | "AVOID" | "VERIFY_MANUALLY",\n'
        '  "summary": "1-2 concise plain-language sentences tailored to this user.",\n'
        '  "alerts": [\n'
        "    {\n"
        '      "type": "ALLERGEN" | "DIET" | "HEALTH_CONDITION" | "CUSTOM_AVOID",\n'
        '      "severity": "high" | "medium" | "info",\n'
        '      "trigger": "short trigger name",\n'
        '      "matched_terms": ["exact ingredient or INS code from label"],\n'
        '      "message": "Clear 1-sentence explanation for the user."\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
        ),
    )
    raw = (getattr(response, "text", None) or "").strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def _merge_tier1_and_llm(
    tier1: dict[str, Any],
    llm_result: dict[str, Any],
) -> dict[str, Any]:
    """Merge LLM insights onto Tier-1 output while strictly enforcing escalation-only safety."""
    merged_alerts: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for alert in tier1.get("alerts") or []:
        item = dict(alert)
        item.setdefault("source", "deterministic")
        merged_alerts.append(item)
        seen_keys.add(
            (str(item.get("type", "")).upper(), str(item.get("trigger", "")).strip().lower())
        )

    for raw_alert in llm_result.get("alerts") or []:
        if not isinstance(raw_alert, dict):
            continue
        msg = str(raw_alert.get("message") or "").strip()
        if not msg:
            continue
        a_type = str(raw_alert.get("type") or "HEALTH_CONDITION").strip().upper()
        if a_type not in _VALID_TYPES:
            a_type = "HEALTH_CONDITION"
        sev = str(raw_alert.get("severity") or "medium").strip().lower()
        if sev not in _VALID_SEVERITIES:
            sev = "medium"
        trigger = str(raw_alert.get("trigger") or "profile_note").strip()
        key = (a_type, trigger.lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        terms = raw_alert.get("matched_terms")
        matched_terms = [str(t).strip() for t in terms if str(t).strip()] if isinstance(terms, list) else []
        merged_alerts.append(
            {
                "type": a_type,
                "severity": sev,
                "trigger": trigger,
                "matched_terms": matched_terms[:5],
                "message": msg,
                "source": "llm",
            }
        )

    base_fit = str(tier1.get("overall_fit") or "SUITABLE")
    llm_fit = str(llm_result.get("overall_fit") or base_fit).strip().upper()
    if llm_fit not in _VALID_FITS:
        llm_fit = base_fit

    # Escalation-only: LLM can elevate risk (e.g. SUITABLE -> CAUTION/AVOID), never downgrade Tier-1
    final_fit = base_fit if _FIT_RANK.get(base_fit, 0) >= _FIT_RANK.get(llm_fit, 0) else llm_fit

    # Also escalate if any newly added LLM alert is high/medium severity
    alert_sevs = {a.get("severity") for a in merged_alerts}
    if "high" in alert_sevs and _FIT_RANK.get(final_fit, 0) < _FIT_RANK["AVOID"]:
        final_fit = "AVOID"
    elif "medium" in alert_sevs and _FIT_RANK.get(final_fit, 0) < _FIT_RANK["CAUTION"]:
        final_fit = "CAUTION"

    summary = str(llm_result.get("summary") or "").strip() or _build_deterministic_summary(
        {"overall_fit": final_fit, "alerts": merged_alerts}
    )

    return {
        "profile_configured": True,
        "profile_updated_at": tier1.get("profile_updated_at"),
        "overall_fit": final_fit,
        "advisor_mode": "hybrid_deterministic_plus_llm",
        "summary": summary,
        "alerts": merged_alerts,
        "disclaimer": ADVISORY_DISCLAIMER,
    }


async def evaluate_hybrid_advisory(
    facts: dict[str, Any],
    profile: dict[str, Any] | None,
    *,
    enable_llm: bool = True,
) -> dict[str, Any]:
    """Run Tier-1 deterministic check, optionally enriched by Tier-2 Gemini reasoning."""
    tier1 = evaluate_personal_advisory(facts, profile)
    for alert in tier1.get("alerts") or []:
        alert.setdefault("source", "deterministic")

    if not tier1["profile_configured"] or not profile:
        return {
            **tier1,
            "advisor_mode": "none",
            "summary": _build_deterministic_summary(tier1),
        }

    has_restrictions = bool(
        str(profile.get("dietary_preference") or "any").strip().lower() != "any"
        or profile.get("allergens")
        or profile.get("health_conditions")
        or profile.get("custom_avoid_list")
        or str(profile.get("other_allergies") or "").strip()
        or str(profile.get("other_health_notes") or "").strip()
    )

    if not enable_llm or not has_restrictions:
        return {
            **tier1,
            "advisor_mode": "deterministic",
            "summary": _build_deterministic_summary(tier1),
        }

    try:
        llm_result = await asyncio.to_thread(_call_gemini_advisory, facts, profile, tier1)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Tier-2 LLM personal advisor failed; using deterministic Tier-1 fallback: %s", exc)
        return {
            **tier1,
            "advisor_mode": "deterministic_fallback",
            "summary": _build_deterministic_summary(tier1),
        }

    if not llm_result:
        return {
            **tier1,
            "advisor_mode": "deterministic",
            "summary": _build_deterministic_summary(tier1),
        }

    return _merge_tier1_and_llm(tier1, llm_result)