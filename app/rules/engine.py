"""Deterministic compliance rule engine for Indian packaged food labels."""
from __future__ import annotations

from collections.abc import Callable
from typing import Literal
from app.rules.schemas import (
    ClauseRef,
    ComplianceReport,
    ContainerType,
    LabelFacts,
    RuleEvaluationResult,
    VegStatus,
    VerdictStatus,
)

_FALLBACK_DOC_SHA = "c23820b2952ca06ec22dca1cf7c14897441ffb2d290bd1940dd48b09a2f39b7a"


def _ref(refs: dict[str, ClauseRef], cite: str) -> ClauseRef:
    """Return resolved ClauseRef or a deterministic fallback reference."""
    return refs.get(cite) or ClauseRef(
        clause_id=None,
        document_sha256=_FALLBACK_DOC_SHA,
        cite=cite,
        verification_status="unverified_lookup",
    )


def _min_veg_logo_mm(pdp_area_cm2: float | None, veg_status: VegStatus) -> float | None:
    """Return minimum symbol dimension (mm) per FSSAI Reg 5(4)(c) Table 1."""
    if pdp_area_cm2 is None or pdp_area_cm2 <= 0:
        return None
    if veg_status == VegStatus.VEG:
        if pdp_area_cm2 <= 100:
            return 3.0
        if pdp_area_cm2 <= 500:
            return 4.0
        if pdp_area_cm2 <= 2500:
            return 6.0
        return 8.0
    if veg_status == VegStatus.NON_VEG:
        if pdp_area_cm2 <= 100:
            return 2.5
        if pdp_area_cm2 <= 500:
            return 3.5
        if pdp_area_cm2 <= 2500:
            return 5.0
        return 7.0
    return None


def _min_pdp_text_mm(pdp_area_cm2: float | None, container_type: ContainerType) -> float | None:
    """Return minimum normal/moulded character height (mm) per FSSAI Reg 6(3) Table I."""
    if pdp_area_cm2 is None or pdp_area_cm2 <= 0:
        return None
    normal_table = (
        (100.0, 1.0),
        (500.0, 2.0),
        (2500.0, 4.0),
        (float("inf"), 6.0),
    )
    moulded_table = (
        (100.0, 2.0),
        (500.0, 4.0),
        (2500.0, 6.0),
        (float("inf"), 8.0),
    )
    table = moulded_table if container_type == ContainerType.BLOWN_MOULDED_PERFORATED else normal_table
    for upper, height in table:
        if pdp_area_cm2 <= upper:
            return height
    return None


def _eval_food_name(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check presence of true food name on front/label (Reg 5(1))."""
    c_ref = _ref(refs, "5(1)")
    if facts.product_name and facts.product_name.strip():
        return RuleEvaluationResult(
            rule_code="FSSAI_5_1_FOOD_NAME",
            title="Food name declaration",
            status=VerdictStatus.PASS,
            reason="Food name is declared.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_5_1_FOOD_NAME",
        title="Food name declaration",
        status=VerdictStatus.FAIL,
        reason="Missing true name of food on label.",
        citation=c_ref,
    )


def _eval_ingredients(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check ingredient list requirement (Reg 5(2) & Reg 8(1) small pack exemption)."""
    c_ref = _ref(refs, "5(2)")
    if facts.is_single_ingredient:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_2_INGREDIENTS",
            title="Ingredient list declaration",
            status=VerdictStatus.NOT_APPLICABLE,
            reason="Single-ingredient food is exempt from ingredient list under Reg 5(2).",
            citation=c_ref,
        )
    if facts.package_surface_area_cm2 is not None and facts.package_surface_area_cm2 <= 100.0:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_2_INGREDIENTS",
            title="Ingredient list declaration",
            status=VerdictStatus.NOT_APPLICABLE,
            reason="Package surface area <= 100 cm2 is exempt on retail unit under Reg 8(1).",
            citation=_ref(refs, "8(1)"),
        )
    if len(facts.ingredients) >= 1:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_2_INGREDIENTS",
            title="Ingredient list declaration",
            status=VerdictStatus.PASS,
            reason=f"{len(facts.ingredients)} ingredient(s) declared.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_5_2_INGREDIENTS",
        title="Ingredient list declaration",
        status=VerdictStatus.FAIL,
        reason="Multi-ingredient food is missing an ingredient list.",
        citation=c_ref,
    )


def _eval_nutrition(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check nutrition declaration or exemption status (Reg 5(3) & Reg 8(1))."""
    c_ref = _ref(refs, "5(3)(b)")
    if facts.exempt_nutrition_category:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_3_NUTRITION",
            title="Nutritional information panel",
            status=VerdictStatus.NOT_APPLICABLE,
            reason="Product category is listed as exempt under Reg 5(3)(c).",
            citation=_ref(refs, "5(3)(c)"),
        )
    if facts.package_surface_area_cm2 is not None and facts.package_surface_area_cm2 <= 100.0:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_3_NUTRITION",
            title="Nutritional information panel",
            status=VerdictStatus.NOT_APPLICABLE,
            reason="Package surface area <= 100 cm2 is exempt on retail unit under Reg 8(1).",
            citation=_ref(refs, "8(1)"),
        )
    if facts.has_nutrition_panel and facts.energy_kcal_per_100g_or_ml is not None:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_3_NUTRITION",
            title="Nutritional information panel",
            status=VerdictStatus.PASS,
            reason="Nutrition panel and energy value present.",
            citation=c_ref,
        )
    if facts.has_nutrition_panel:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_3_NUTRITION",
            title="Nutritional information panel",
            status=VerdictStatus.NEEDS_REVIEW,
            reason="Nutrition panel detected, but energy (kcal) value could not be read cleanly.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_5_3_NUTRITION",
        title="Nutritional information panel",
        status=VerdictStatus.FAIL,
        reason="Missing mandatory nutritional information panel.",
        citation=c_ref,
    )


def _eval_veg_mark(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check veg/non-veg symbol presence and size threshold (Reg 5(4))."""
    c_ref = _ref(refs, "5(4)(c)")
    if facts.veg_status == VegStatus.NONE:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_4_VEG_MARK",
            title="Veg / Non-Veg symbol & size",
            status=VerdictStatus.FAIL,
            reason="No Veg or Non-Veg symbol detected on label.",
            citation=c_ref,
        )

    req_mm = _min_veg_logo_mm(facts.pdp_area_cm2, facts.veg_status)
    if req_mm is None or facts.veg_symbol_size_mm is None:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_4_VEG_MARK",
            title="Veg / Non-Veg symbol & size",
            status=VerdictStatus.NEEDS_REVIEW,
            reason="Veg/Non-Veg mark present, but PDP area or symbol size is unavailable for size check.",
            citation=c_ref,
        )

    if facts.veg_symbol_size_mm >= req_mm:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_4_VEG_MARK",
            title="Veg / Non-Veg symbol & size",
            status=VerdictStatus.PASS,
            reason=f"Symbol size {facts.veg_symbol_size_mm} mm >= required {req_mm} mm.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_5_4_VEG_MARK",
        title="Veg / Non-Veg symbol & size",
        status=VerdictStatus.FAIL,
        reason=f"Symbol size {facts.veg_symbol_size_mm} mm < required {req_mm} mm for PDP area.",
        citation=c_ref,
    )


def _eval_address_and_license(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check FBO name/address (Reg 5(6)) and FSSAI license number (Reg 5(7))."""
    has_addr = bool(facts.manufacturer_or_brand_address and facts.manufacturer_or_brand_address.strip())
    has_lic = bool(facts.fssai_license_no and facts.fssai_license_no.strip())
    if has_addr and has_lic:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_6_7_FBO_LICENSE",
            title="FBO address and FSSAI license",
            status=VerdictStatus.PASS,
            reason="Manufacturer/brand address and FSSAI license number declared.",
            citation=_ref(refs, "5(7)(a)"),
        )
    missing: list[str] = []
    if not has_addr:
        missing.append("manufacturer/brand address (Reg 5(6))")
    if not has_lic:
        missing.append("FSSAI license number (Reg 5(7))")
    return RuleEvaluationResult(
        rule_code="FSSAI_5_6_7_FBO_LICENSE",
        title="FBO address and FSSAI license",
        status=VerdictStatus.FAIL,
        reason=f"Missing {', '.join(missing)}.",
        citation=_ref(refs, "5(7)(a)") if not has_lic else _ref(refs, "5(6)(a)"),
    )


def _eval_batch_and_dates(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check batch/lot (Reg 5(9)) and date marking (Reg 5(10), Reg 8(1), Reg 8(3))."""
    small_pack = facts.package_surface_area_cm2 is not None and facts.package_surface_area_cm2 <= 100.0
    has_batch = small_pack or bool(facts.batch_or_lot_no and facts.batch_or_lot_no.strip())
    has_expiry = bool(facts.expiry_or_best_before_date and facts.expiry_or_best_before_date.strip())
    short_shelf = facts.shelf_life_days is not None and facts.shelf_life_days <= 7
    has_mfg = short_shelf or bool(facts.mfg_or_pkg_date and facts.mfg_or_pkg_date.strip())

    if has_batch and has_expiry and has_mfg:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_9_10_BATCH_DATES",
            title="Batch/lot and date marking",
            status=VerdictStatus.PASS,
            reason="Batch/lot and required date markings are present.",
            citation=_ref(refs, "5(10)(a)"),
        )
    missing: list[str] = []
    if not has_batch:
        missing.append("batch/lot number (Reg 5(9))")
    if not has_mfg:
        missing.append("date of manufacture/packaging (Reg 5(10)(a))")
    if not has_expiry:
        missing.append("expiry/use-by/best-before date (Reg 5(10)(a))")
    return RuleEvaluationResult(
        rule_code="FSSAI_5_9_10_BATCH_DATES",
        title="Batch/lot and date marking",
        status=VerdictStatus.FAIL,
        reason=f"Missing {', '.join(missing)}.",
        citation=_ref(refs, "5(10)(a)"),
    )


def _eval_allergens(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check allergen declaration when allergens are suspected/present (Reg 5(14))."""
    c_ref = _ref(refs, "5(14)")
    declared_norm = {a.strip().lower() for a in facts.allergens_declared if a.strip()}
    suspected_norm = {a.strip().lower() for a in facts.suspected_allergens if a.strip()}

    if not suspected_norm:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_14_ALLERGENS",
            title="Allergen declaration",
            status=VerdictStatus.PASS if declared_norm else VerdictStatus.NOT_APPLICABLE,
            reason="No undeclared allergens flagged.",
            citation=c_ref,
        )
    missing = sorted(suspected_norm - declared_norm)
    if not missing:
        return RuleEvaluationResult(
            rule_code="FSSAI_5_14_ALLERGENS",
            title="Allergen declaration",
            status=VerdictStatus.PASS,
            reason="All flagged allergens are declared.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_5_14_ALLERGENS",
        title="Allergen declaration",
        status=VerdictStatus.FAIL,
        reason=f"Undeclared allergen(s): {', '.join(missing)}.",
        citation=c_ref,
    )


def _eval_pdp_font_height(facts: LabelFacts, refs: dict[str, ClauseRef]) -> RuleEvaluationResult:
    """Check PDP numeral/letter height against Reg 6(3) Table I."""
    c_ref = _ref(refs, "6(3)")
    req_mm = _min_pdp_text_mm(facts.pdp_area_cm2, facts.container_type)
    if req_mm is None or facts.min_text_height_mm is None:
        return RuleEvaluationResult(
            rule_code="FSSAI_6_3_FONT_HEIGHT",
            title="PDP minimum character height",
            status=VerdictStatus.NEEDS_REVIEW,
            reason="PDP area or measured text height not provided.",
            citation=c_ref,
        )
    if facts.min_text_height_mm >= req_mm:
        return RuleEvaluationResult(
            rule_code="FSSAI_6_3_FONT_HEIGHT",
            title="PDP minimum character height",
            status=VerdictStatus.PASS,
            reason=f"Text height {facts.min_text_height_mm} mm >= required {req_mm} mm.",
            citation=c_ref,
        )
    return RuleEvaluationResult(
        rule_code="FSSAI_6_3_FONT_HEIGHT",
        title="PDP minimum character height",
        status=VerdictStatus.FAIL,
        reason=f"Text height {facts.min_text_height_mm} mm < required {req_mm} mm.",
        citation=c_ref,
    )


_RULES: tuple[Callable[[LabelFacts, dict[str, ClauseRef]], RuleEvaluationResult], ...] = (
    _eval_food_name,
    _eval_ingredients,
    _eval_nutrition,
    _eval_veg_mark,
    _eval_address_and_license,
    _eval_batch_and_dates,
    _eval_allergens,
    _eval_pdp_font_height,
)


def evaluate_label_facts(
    facts: LabelFacts,
    clause_refs: dict[str, ClauseRef] | None = None,
) -> ComplianceReport:
    """Evaluate all deterministic rules against structured label facts."""
    refs = clause_refs or {}
    results: list[RuleEvaluationResult] = []

    for rule_fn in _RULES:
        item = rule_fn(facts, refs)
        unverified = item.citation.verification_status not in ("native_verified", "ocr_verified")
        results.append(item.model_copy(update={"unverified_clause_warning": unverified}))

    passed = sum(1 for r in results if r.status == VerdictStatus.PASS)
    failed = sum(1 for r in results if r.status == VerdictStatus.FAIL)
    needs_review = sum(1 for r in results if r.status == VerdictStatus.NEEDS_REVIEW)

    if failed > 0:
        overall: Literal["COMPLIANT", "NON_COMPLIANT", "NEEDS_REVIEW"] = "NON_COMPLIANT"
    elif needs_review > 0:
        overall = "NEEDS_REVIEW"
    else:
        overall = "COMPLIANT"

    return ComplianceReport(
        overall_status=overall,
        results=results,
        passed_count=passed,
        failed_count=failed,
        needs_review_count=needs_review,
    )