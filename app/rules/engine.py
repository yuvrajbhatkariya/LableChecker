"""Deterministic rule evaluation engine anchored to verified Clause records."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import date, datetime
import operator
import re
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Clause, Finding, Inspection, Obligation
from app.rules.citations import find_related_clauses
from app.rules.selector import select_candidate_obligations
from app.rules.schemas import LabelFacts, VegStatus, VerdictStatus

VERIFIED_CLAUSE_STATUSES = {"native_verified", "ocr_verified"}

_COMPARE_OPS = {
    ">=": operator.ge,
    ">": operator.gt,
    "<=": operator.le,
    "<": operator.lt,
    "==": operator.eq,
    "!=": operator.ne,
}

# Short rule-code aliases for LabelFacts compliance reports
_LABEL_FACT_CODE_ALIASES: dict[str, str] = {
    "FSSAI_2020_REG_5_1_FOOD_NAME": "FSSAI_5_1_FOOD_NAME",
    "FSSAI_2020_REG_5_2_INGREDIENTS_LIST": "FSSAI_5_2_INGREDIENTS",
    "FSSAI_2020_REG_5_3_NUTRITION_INFO": "FSSAI_5_3_NUTRITION",
    "FSSAI_2020_REG_5_4_VEG_NONVEG_SYMBOL": "FSSAI_5_4_VEG_SYMBOL",
    "FSSAI_2020_REG_5_8_LOT_BATCH_CODE": "FSSAI_5_8_BATCH_NO",
    "FSSAI_2020_REG_5_9_DATE_MARKING": "FSSAI_5_9_DATE_MARKING",
    "FSSAI_2020_REG_5_11_FSSAI_LICENSE": "FSSAI_5_11_FSSAI_LICENSE",
    "FSSAI_2020_REG_6_3_PDP_NUMERAL_HEIGHT": "FSSAI_6_3_TEXT_HEIGHT",
}


@dataclass(slots=True)
class EvaluationResult:
    """Deterministic outcome for a single Obligation."""

    rule_code: str
    clause_id: int | None
    clause_cite: str | None
    status: str  # COMPLIANT | NON_COMPLIANT | NEEDS_REVIEW | NOT_APPLICABLE
    observed_value: str | None
    expected_rule: str
    rationale: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RuleFinding:
    """Single rule check outcome in a ComplianceReport."""

    rule_code: str
    status: VerdictStatus
    cite: str | None
    message: str
    observed_value: str | None = None
    expected_rule: str | None = None


@dataclass(slots=True)
class ComplianceReport:
    """Summary compliance report returned by evaluate_label_facts."""

    status: str  # PASS | FAIL | REVIEW
    overall_status: str  # COMPLIANT | NON_COMPLIANT | NEEDS_REVIEW
    findings: list[RuleFinding] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def results(self) -> list[RuleFinding]:
        """Alias for findings expected by report consumers."""
        return self.findings

    @property
    def failed_count(self) -> int:
        """Number of failed rule findings."""
        return sum(1 for f in self.findings if f.status == VerdictStatus.FAIL)


def _parse_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    return None


def _is_obligation_in_force(
    obligation: Obligation | dict[str, Any],
    *,
    as_of: date | None = None,
) -> bool:
    """Return True when an obligation is active, not superseded, and within [valid_from, valid_to]."""
    if isinstance(obligation, dict):
        is_active = bool(obligation.get("is_active", True))
        params = obligation.get("params") or {}
        applicability = obligation.get("applicability") or {}
        superseded = (
            obligation.get("superseded_by_rule_code")
            or obligation.get("superseded_by")
            or (params.get("superseded_by") if isinstance(params, dict) else None)
            or (applicability.get("superseded_by") if isinstance(applicability, dict) else None)
        )
        valid_from_raw = obligation.get("valid_from") or (
            params.get("valid_from") if isinstance(params, dict) else None
        )
        valid_to_raw = obligation.get("valid_to") or (
            params.get("valid_to") if isinstance(params, dict) else None
        )
    else:
        is_active = bool(obligation.is_active)
        params = obligation.params or {}
        applicability = obligation.applicability or {}
        superseded = (
            getattr(obligation, "superseded_by_rule_code", None)
            or getattr(obligation, "superseded_by", None)
            or (params.get("superseded_by") if isinstance(params, dict) else None)
            or (applicability.get("superseded_by") if isinstance(applicability, dict) else None)
        )
        valid_from_raw = getattr(obligation, "valid_from", None) or (
            params.get("valid_from") if isinstance(params, dict) else None
        )
        valid_to_raw = getattr(obligation, "valid_to", None) or (
            params.get("valid_to") if isinstance(params, dict) else None
        )

    if not is_active or superseded:
        return False

    check_date = as_of or date.today()
    valid_from = _parse_date(valid_from_raw)
    valid_to = _parse_date(valid_to_raw)

    if valid_from is not None and check_date < valid_from:
        return False
    if valid_to is not None and check_date > valid_to:
        return False
    return True


def _resolve_field_path(params: dict[str, Any]) -> str | None:
    for key in ("field", "field_path", "path", "target_field"):
        val = params.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _label_facts_to_rule_dict(facts: LabelFacts) -> dict[str, Any]:
    """Convert an app.rules.schemas.LabelFacts instance to the dict schema for evaluate_facts."""
    veg_raw = getattr(facts, "veg_status", None)
    veg_val = veg_raw.value if isinstance(veg_raw, VegStatus) else veg_raw

    has_nutrition = bool(getattr(facts, "has_nutrition_panel", False))
    energy_kcal = getattr(facts, "energy_kcal_per_100g_or_ml", None)
    nutritional_info = (
        {"energy_kcal_per_100g_or_ml": energy_kcal}
        if has_nutrition or energy_kcal is not None
        else None
    )

    ingredients = list(getattr(facts, "ingredients", None) or [])
    is_single = bool(getattr(facts, "is_single_ingredient", False))
    if not ingredients and is_single:
        ingredients = ["single_ingredient"]

    numeral_height = getattr(facts, "numeral_height_mm", None)
    if numeral_height is None:
        numeral_height = getattr(facts, "min_text_height_mm", None)

    return {
        "product_category": getattr(facts, "product_category", "packaged_food") or "packaged_food",
        "food_name": getattr(facts, "product_name", None),
        "generic_name": getattr(facts, "generic_name", None) or getattr(facts, "product_name", None),
        "ingredients": ingredients,
        "is_single_ingredient": is_single,
        "allergens_declared": list(getattr(facts, "allergens_declared", None) or []),
        "suspected_allergens": list(getattr(facts, "suspected_allergens", None) or []),
        "veg_nonveg_status": veg_val,
        "veg_symbol_size_mm": getattr(facts, "veg_symbol_size_mm", None),
        "pdp_area_cm2": getattr(facts, "pdp_area_cm2", None),
        "min_text_height_mm": getattr(facts, "min_text_height_mm", None),
        "numeral_height_mm": numeral_height,
        "is_blown_or_molded": bool(getattr(facts, "is_blown_or_molded", False)),
        "net_quantity": getattr(facts, "net_quantity", None),
        "mrp": getattr(facts, "mrp", None),
        "fssai_license_number": getattr(facts, "fssai_license_no", None),
        "manufacturer_or_brand_address": getattr(facts, "manufacturer_or_brand_address", None),
        "consumer_care_contact": (
            getattr(facts, "consumer_care_contact", None)
            or getattr(facts, "manufacturer_or_brand_address", None)
        ),
        "batch_number": getattr(facts, "batch_or_lot_no", None),
        "mfg_or_pkg_date": getattr(facts, "mfg_or_pkg_date", None),
        "expiry_or_use_by_date": getattr(facts, "expiry_or_best_before_date", None),
        "nutritional_info": nutritional_info,
        "packaging_material": getattr(facts, "packaging_material", None),
    }


def _serialize_facts(facts: LabelFacts | dict[str, Any]) -> dict[str, Any]:
    if isinstance(facts, dict):
        return dict(facts)
    if hasattr(facts, "model_dump"):
        return facts.model_dump()
    if is_dataclass(facts):
        return asdict(facts)
    return dict(vars(facts))


def _to_verdict_status(status: str) -> VerdictStatus:
    if status == "COMPLIANT":
        return VerdictStatus.PASS
    if status == "NON_COMPLIANT":
        return VerdictStatus.FAIL
    if status == "NEEDS_REVIEW":
        return getattr(VerdictStatus, "NEEDS_REVIEW", getattr(VerdictStatus, "REVIEW", VerdictStatus.FAIL))
    return getattr(VerdictStatus, "NOT_APPLICABLE", VerdictStatus.PASS)


def _get_nested(data: dict[str, Any], dotted_key: str) -> Any:
    """Resolve dot-separated keys (e.g. 'net_quantity.value') safely."""
    cur: Any = data
    for part in dotted_key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _to_base_g_or_ml(
    value: float | int | str | None,
    unit: str | None,
) -> tuple[float | None, str | None]:
    """Convert weight/volume declarations to grams or milliliters."""
    if value is None or not unit:
        return None, None
    try:
        numeric_val = float(value)
    except (TypeError, ValueError):
        return None, None

    u = unit.strip().lower().rstrip(".")
    if u in {"g", "gm", "gms", "gram", "grams"}:
        return numeric_val, "g"
    if u in {"kg", "kgs", "kilogram", "kilograms"}:
        return numeric_val * 1000.0, "g"
    if u in {"ml", "millilitre", "milliliter", "millilitres", "milliliters"}:
        return numeric_val, "ml"
    if u in {"l", "lt", "ltr", "litre", "liter", "litres", "liters"}:
        return numeric_val * 1000.0, "ml"
    return numeric_val, u


def _eval_predicate(node: dict[str, Any], facts: dict[str, Any]) -> tuple[str, str]:
    """Evaluate a declarative applicability predicate.

    Returns (outcome, reason) where outcome is:
    - "APPLICABLE"
    - "NOT_APPLICABLE"
    - "UNKNOWN" (missing facet -> caller must emit NEEDS_REVIEW)
    """
    if "all" in node:
        unknown_reasons: list[str] = []
        for child in node["all"]:
            status, reason = _eval_predicate(child, facts)
            if status == "NOT_APPLICABLE":
                return "NOT_APPLICABLE", reason
            if status == "UNKNOWN":
                unknown_reasons.append(reason)
        if unknown_reasons:
            return "UNKNOWN", "; ".join(unknown_reasons)
        return "APPLICABLE", ""

    if "any" in node:
        unknown_reasons = []
        fail_reasons: list[str] = []
        for child in node["any"]:
            status, reason = _eval_predicate(child, facts)
            if status == "APPLICABLE":
                return "APPLICABLE", ""
            if status == "UNKNOWN":
                unknown_reasons.append(reason)
            else:
                fail_reasons.append(reason)
        if unknown_reasons:
            return "UNKNOWN", "; ".join(unknown_reasons)
        return "NOT_APPLICABLE", "; ".join(fail_reasons) or "No 'any' condition matched."

    if "not" in node:
        status, reason = _eval_predicate(node["not"], facts)
        if status == "UNKNOWN":
            return "UNKNOWN", reason
        if status == "APPLICABLE":
            return "NOT_APPLICABLE", f"Excluded by negated condition ({reason or 'matched'})."
        return "APPLICABLE", ""

    # Leaf predicate: {"field": "...", "<op>": <expected>}
    field_path = node.get("field")
    if not isinstance(field_path, str) or not field_path.strip():
        return "UNKNOWN", "Malformed applicability predicate: missing 'field'."

    val = _get_nested(facts, field_path)

    if "exists" in node:
        expected_exists = bool(node["exists"])
        actual_exists = val is not None and not (isinstance(val, (str, list, dict)) and len(val) == 0)
        if actual_exists == expected_exists:
            return "APPLICABLE", ""
        return "NOT_APPLICABLE", f"Field '{field_path}' exists={actual_exists} (expected {expected_exists})."

    # Safety rule: if a facet needed by a value predicate is unknown/None, never silently skip
    if val is None:
        return "UNKNOWN", f"Required applicability facet '{field_path}' is unknown."

    if "eq" in node:
        exp = node["eq"]
        matched = (
            val.strip().lower() == exp.strip().lower()
            if isinstance(val, str) and isinstance(exp, str)
            else val == exp
        )
        return ("APPLICABLE", "") if matched else ("NOT_APPLICABLE", f"'{field_path}' ({val!r}) != {exp!r}.")

    if "ne" in node:
        exp = node["ne"]
        matched = (
            val.strip().lower() != exp.strip().lower()
            if isinstance(val, str) and isinstance(exp, str)
            else val != exp
        )
        return ("APPLICABLE", "") if matched else ("NOT_APPLICABLE", f"'{field_path}' ({val!r}) == {exp!r}.")

    if "in" in node:
        allowed = node["in"]
        norm_val = val.strip().lower() if isinstance(val, str) else val
        norm_allowed = [x.strip().lower() if isinstance(x, str) else x for x in allowed]
        if norm_val in norm_allowed:
            return "APPLICABLE", ""
        return "NOT_APPLICABLE", f"'{field_path}' ({val!r}) not in {allowed}."

    if "not_in" in node:
        disallowed = node["not_in"]
        norm_val = val.strip().lower() if isinstance(val, str) else val
        norm_disallowed = [x.strip().lower() if isinstance(x, str) else x for x in disallowed]
        if norm_val not in norm_disallowed:
            return "APPLICABLE", ""
        return "NOT_APPLICABLE", f"'{field_path}' ({val!r}) is in excluded set {disallowed}."

    for op_key, op_fn in (
        ("gt", operator.gt),
        ("gte", operator.ge),
        ("lt", operator.lt),
        ("lte", operator.le),
    ):
        if op_key in node:
            try:
                num_val = float(val)
                num_exp = float(node[op_key])
            except (TypeError, ValueError):
                return "UNKNOWN", f"Field '{field_path}' ({val!r}) is not numeric for '{op_key}'."
            if op_fn(num_val, num_exp):
                return "APPLICABLE", ""
            return "NOT_APPLICABLE", f"'{field_path}' ({num_val:g}) failed {op_key} {num_exp:g}."

    return "UNKNOWN", f"Unsupported predicate operator in {node}."


def _check_applicability(
    applicability: dict[str, Any],
    facts: dict[str, Any],
) -> tuple[str, str]:
    """Determine if an Obligation applies to the inspected package.

    Returns ("APPLICABLE" | "NOT_APPLICABLE" | "UNKNOWN", reason).
    """
    if not applicability:
        return "APPLICABLE", ""

    # Declarative predicate AST
    if any(k in applicability for k in ("all", "any", "not", "field")):
        return _eval_predicate(applicability, facts)

    # Legacy flat-key applicability (kept for backward compatibility with older seed rows)
    req_category = applicability.get("product_category")
    if req_category:
        actual_cat = str(facts.get("product_category") or "packaged_food").lower()
        allowed = (
            [req_category.lower()]
            if isinstance(req_category, str)
            else [c.lower() for c in req_category]
        )
        if actual_cat not in allowed:
            return "NOT_APPLICABLE", f"Rule applies only to {allowed}, got {actual_cat!r}."

    qty_val = _get_nested(facts, "net_quantity.value")
    qty_unit = _get_nested(facts, "net_quantity.unit")
    base_qty, base_unit = _to_base_g_or_ml(qty_val, qty_unit)

    max_g_ml = applicability.get("max_net_qty_g_or_ml")
    if max_g_ml is not None and base_qty is not None and base_unit in {"g", "ml"}:
        if base_qty > float(max_g_ml):
            return (
                "NOT_APPLICABLE",
                f"Exempt under > {max_g_ml:g} {base_unit} threshold (observed {base_qty:g} {base_unit}).",
            )

    min_excl_g_ml = applicability.get("exempt_at_or_below_g_or_ml")
    if min_excl_g_ml is not None and base_qty is not None and base_unit in {"g", "ml"}:
        if base_qty <= float(min_excl_g_ml):
            return (
                "NOT_APPLICABLE",
                f"Exempt because net quantity ({base_qty:g} {base_unit}) <= {min_excl_g_ml:g} {base_unit}.",
            )

    min_pdp = applicability.get("min_pdp_area_cm2")
    pdp_area = _get_nested(facts, "pdp_area_cm2")
    if min_pdp is not None and pdp_area is not None:
        if float(pdp_area) < float(min_pdp):
            return "NOT_APPLICABLE", f"Exempt because PDP area ({pdp_area} cm²) < {min_pdp} cm²."

    if applicability.get("only_if_imported") and not bool(facts.get("is_imported")):
        return "NOT_APPLICABLE", "Rule applies only to imported packages."

    return "APPLICABLE", ""


# ---------------------------------------------------------------------------
# Generic Evaluator Primitives
# ---------------------------------------------------------------------------


def _eval_presence(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    field_path = _resolve_field_path(params)
    expected_desc = str(params.get("expected", f"Presence of {field_path or 'required field'}"))
    if not field_path:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Obligation '{rule_code}' has no target field configured in params.",
            evidence={"params": params},
        )

    val = _get_nested(facts, field_path)
    if val is None or (isinstance(val, (str, list, dict)) and len(val) == 0):
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NON_COMPLIANT",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Required declaration '{field_path}' is missing or empty.",
            evidence={"field": field_path},
        )

    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="COMPLIANT",
        observed_value=str(val),
        expected_rule=expected_desc,
        rationale=f"Required declaration '{field_path}' is present.",
        evidence={"field": field_path, "value": val},
    )


def _eval_enum_in(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    field_path = _resolve_field_path(params)
    allowed = [str(x).strip().lower() for x in params.get("allowed", [])]
    expected_desc = str(params.get("expected", f"{field_path or 'field'} in {allowed}"))
    if not field_path:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Obligation '{rule_code}' has no target field configured in params.",
            evidence={"params": params},
        )

    raw_val = _get_nested(facts, field_path)
    if raw_val is None or str(raw_val).strip() == "":
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NON_COMPLIANT",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Missing required value for '{field_path}'.",
            evidence={"field": field_path, "allowed": allowed},
        )

    norm = str(raw_val).strip().lower().rstrip(".")
    if norm in allowed:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="COMPLIANT",
            observed_value=str(raw_val),
            expected_rule=expected_desc,
            rationale=f"Observed '{raw_val}' is valid under {expected_desc}.",
            evidence={"field": field_path, "value": raw_val},
        )

    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="NON_COMPLIANT",
        observed_value=str(raw_val),
        expected_rule=expected_desc,
        rationale=f"Observed '{raw_val}' is not in permitted set {allowed}.",
        evidence={"field": field_path, "value": raw_val, "allowed": allowed},
    )


def _eval_regex(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    field_path = _resolve_field_path(params)
    pattern = str(params.get("pattern") or "")
    expected_desc = str(params.get("expected", f"{field_path or 'field'} matching {pattern}"))
    if not field_path or not pattern:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Obligation '{rule_code}' is missing field or pattern in params.",
            evidence={"params": params},
        )

    raw_val = _get_nested(facts, field_path)
    if raw_val is None or str(raw_val).strip() == "":
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NON_COMPLIANT",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Missing required field '{field_path}'.",
            evidence={"field": field_path},
        )

    text = str(raw_val).strip()
    if re.fullmatch(pattern, text):
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="COMPLIANT",
            observed_value=text,
            expected_rule=expected_desc,
            rationale=f"'{text}' matches required format.",
            evidence={"field": field_path, "value": text},
        )

    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="NON_COMPLIANT",
        observed_value=text,
        expected_rule=expected_desc,
        rationale=f"'{text}' does not match required format ({expected_desc}).",
        evidence={"field": field_path, "value": text, "pattern": pattern},
    )


def _eval_compare(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    field_path = _resolve_field_path(params) or str(params.get("measure") or "")
    op_str = str(params.get("operator", ">="))
    threshold = params.get("threshold")
    unit = str(params.get("unit") or "").strip()
    suffix = f" {unit}" if unit else ""
    expected_desc = str(params.get("expected", f"{field_path} {op_str} {threshold}{suffix}"))

    op_fn = _COMPARE_OPS.get(op_str)
    if not field_path or threshold is None or op_fn is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Obligation '{rule_code}' has invalid compare params.",
            evidence={"params": params},
        )

    raw_val = _get_nested(facts, field_path)
    if raw_val is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Measurement '{field_path}' not available to compare against {op_str} {threshold}{suffix}.",
            evidence={"field": field_path, "threshold": threshold},
        )

    obs = float(raw_val)
    thresh = float(threshold)
    passed = op_fn(obs, thresh)
    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="COMPLIANT" if passed else "NON_COMPLIANT",
        observed_value=f"{obs:g}{suffix}",
        expected_rule=f"{op_str} {thresh:g}{suffix}",
        rationale=(
            f"Observed {obs:g}{suffix} satisfies {op_str} {thresh:g}{suffix}."
            if passed
            else f"Observed {obs:g}{suffix} violates {op_str} {thresh:g}{suffix}."
        ),
        evidence={"observed": obs, "operator": op_str, "threshold": thresh},
    )


def _eval_table_lookup(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    """Generic banded threshold lookup driven entirely by params JSON.

    params:
    - key: dotted path to lookup input (e.g. 'net_quantity.base_g_or_ml' or 'pdp_area_cm2')
    - measure: dotted path to observed value (e.g. 'numeral_height_mm')
    - bands: list of [upper_bound_or_null, threshold] sorted ascending
    - operator: '>=' | '>' | '<=' | '<' | '==' | '!=' (default '>=')
    - unit: optional display unit (e.g. 'mm')
    """
    key_path = str(params.get("key") or "")
    measure_path = str(params.get("measure") or "")
    bands = params.get("bands") or []
    op_str = str(params.get("operator", ">="))
    unit = str(params.get("unit") or "").strip()
    suffix = f" {unit}" if unit else ""
    expected_desc = str(params.get("expected", f"{measure_path} {op_str} table({key_path})"))

    op_fn = _COMPARE_OPS.get(op_str)
    if not key_path or not measure_path or not bands or op_fn is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Obligation '{rule_code}' has incomplete table_lookup configuration.",
            evidence={"params": params},
        )

    key_val = _get_nested(facts, key_path)
    if key_val is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Lookup key '{key_path}' is not available to determine required threshold.",
            evidence={"key": key_path},
        )

    k = float(key_val)
    required: float | None = None
    for upper, thresh in bands:
        if upper is None or k <= float(upper):
            required = float(thresh)
            break

    if required is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"No table band matched {key_path}={k:g}.",
            evidence={"key": key_path, "key_value": k},
        )

    obs_raw = _get_nested(facts, measure_path)
    if obs_raw is None:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=f"{op_str} {required:g}{suffix}",
            rationale=f"Measurement '{measure_path}' not extracted; required {op_str} {required:g}{suffix}.",
            evidence={"key_value": k, "required": required},
        )

    obs = float(obs_raw)
    passed = op_fn(obs, required)
    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="COMPLIANT" if passed else "NON_COMPLIANT",
        observed_value=f"{obs:g}{suffix}",
        expected_rule=f"{op_str} {required:g}{suffix}",
        rationale=(
            f"Observed {obs:g}{suffix} meets required {op_str} {required:g}{suffix}."
            if passed
            else f"Observed {obs:g}{suffix} fails required {op_str} {required:g}{suffix}."
        ),
        evidence={"key_value": k, "observed": obs, "required": required},
    )


def _eval_forbidden_phrases(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    field_path = _resolve_field_path(params) or "net_quantity.raw_text"
    banned = [
        str(w).lower()
        for w in params.get(
            "banned_phrases",
            ["minimum", "not less than", "average", "about", "approximately", "when packed"],
        )
    ]
    expected_desc = str(
        params.get("expected", f"'{field_path}' must not contain {banned}")
    )
    raw_decl = str(_get_nested(facts, field_path) or "")
    if not raw_decl:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=expected_desc,
            rationale=f"Text for '{field_path}' not provided.",
            evidence={"field": field_path},
        )

    lowered = raw_decl.lower()
    hits = [phrase for phrase in banned if phrase in lowered]
    if hits:
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NON_COMPLIANT",
            observed_value=raw_decl,
            expected_rule=expected_desc,
            rationale=f"'{field_path}' contains prohibited qualifying words: {hits}.",
            evidence={"field": field_path, "raw_text": raw_decl, "matched_phrases": hits},
        )

    return EvaluationResult(
        rule_code=rule_code,
        clause_id=clause_id,
        clause_cite=clause_cite,
        status="COMPLIANT",
        observed_value=raw_decl,
        expected_rule=expected_desc,
        rationale=f"'{field_path}' contains no prohibited qualifying expressions.",
        evidence={"field": field_path, "raw_text": raw_decl},
    )


# ---------------------------------------------------------------------------
# Temporary Legacy Wrappers (delegating to _eval_table_lookup until Step 3)
# ---------------------------------------------------------------------------


def _eval_lm_numeral_height_legacy(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    qty_val = _get_nested(facts, "net_quantity.value")
    qty_unit = _get_nested(facts, "net_quantity.unit")
    base_qty, base_unit = _to_base_g_or_ml(qty_val, qty_unit)
    is_molded = bool(_get_nested(facts, "is_blown_or_molded"))
    bands = [[200.0, 2.0], [500.0, 4.0], [None, 6.0]] if is_molded else [[200.0, 1.0], [500.0, 2.0], [None, 4.0]]
    enriched = {
        **facts,
        "_lm_base_qty": base_qty if base_unit in {"g", "ml"} else None,
    }
    return _eval_table_lookup(
        rule_code,
        clause_id,
        clause_cite,
        {
            "key": "_lm_base_qty",
            "measure": "numeral_height_mm",
            "bands": bands,
            "operator": ">=",
            "unit": "mm",
            "expected": params.get("expected", "LM Rule 7(2) Table I minimum numeral height"),
        },
        enriched,
    )


def _eval_fssai_pdp_numeral_height_legacy(
    rule_code: str,
    clause_id: int | None,
    clause_cite: str | None,
    params: dict[str, Any],
    facts: dict[str, Any],
) -> EvaluationResult:
    is_molded = bool(_get_nested(facts, "is_blown_or_molded"))
    bands = (
        [[100.0, 2.0], [500.0, 4.0], [2500.0, 6.0], [None, 6.0]]
        if is_molded
        else [[100.0, 1.0], [500.0, 2.0], [2500.0, 4.0], [None, 6.0]]
    )
    return _eval_table_lookup(
        rule_code,
        clause_id,
        clause_cite,
        {
            "key": "pdp_area_cm2",
            "measure": "numeral_height_mm",
            "bands": bands,
            "operator": ">=",
            "unit": "mm",
            "expected": params.get("expected", "FSSAI Reg 6(3) Table minimum numeral/letter height"),
        },
        facts,
    )


_EVALUATORS = {
    # Canonical primitives
    "presence": _eval_presence,
    "enum_in": _eval_enum_in,
    "regex": _eval_regex,
    "table_lookup": _eval_table_lookup,
    "compare": _eval_compare,
    "forbidden_phrases": _eval_forbidden_phrases,
    # Backward-compatible aliases
    "presence_check": _eval_presence,
    "regex_format": _eval_regex,
    "no_exaggerated_quantity_words": _eval_forbidden_phrases,
    "lm_numeral_height": _eval_lm_numeral_height_legacy,
    "fssai_pdp_numeral_height": _eval_fssai_pdp_numeral_height_legacy,
}


def _enrich_derived_facets(facts: dict[str, Any]) -> dict[str, Any]:
    """Populate deterministic derived facets (base_g_or_ml, unit_kind) without inventing missing data."""
    nq = facts.get("net_quantity")
    if not isinstance(nq, dict):
        return facts
    if "base_g_or_ml" in nq and "unit_kind" in nq:
        return facts

    base_qty, base_unit = _to_base_g_or_ml(nq.get("value"), nq.get("unit"))
    if base_unit == "g":
        unit_kind = "weight"
    elif base_unit == "ml":
        unit_kind = "volume"
    elif base_unit in {"n", "u", "pcs", "nos", "count"}:
        unit_kind = "count"
    elif base_unit in {"m", "cm", "mm"}:
        unit_kind = "length"
    else:
        unit_kind = "unknown" if base_unit else None

    enriched_nq = {**nq}
    if "base_g_or_ml" not in enriched_nq and base_unit in {"g", "ml"}:
        enriched_nq["base_g_or_ml"] = base_qty
    if "unit_kind" not in enriched_nq and unit_kind is not None:
        enriched_nq["unit_kind"] = unit_kind
    return {**facts, "net_quantity": enriched_nq}


def evaluate_obligation(
    obligation: Obligation | dict[str, Any],
    facts: dict[str, Any],
    *,
    clause_cite: str | None = None,
) -> EvaluationResult:
    """Evaluate a single Obligation (ORM model or dict) against structured label facts."""
    facts = _enrich_derived_facets(facts)

    if isinstance(obligation, dict):
        rule_code = str(obligation["rule_code"])
        clause_id = obligation.get("clause_id")
        eval_type = str(obligation["evaluator_type"])
        params = dict(obligation.get("params") or {})
        applicability = dict(obligation.get("applicability") or {})
    else:
        rule_code = obligation.rule_code
        clause_id = obligation.clause_id
        eval_type = obligation.evaluator_type
        params = dict(obligation.params or {})
        applicability = dict(obligation.applicability or {})
        if clause_cite is None and obligation.clause is not None:
            clause_cite = obligation.clause.cite

    app_status, app_reason = _check_applicability(applicability, facts)
    if app_status == "NOT_APPLICABLE":
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NOT_APPLICABLE",
            observed_value=None,
            expected_rule=str(params.get("expected", rule_code)),
            rationale=app_reason,
            evidence={"applicability": applicability},
        )
    if app_status == "UNKNOWN":
        return EvaluationResult(
            rule_code=rule_code,
            clause_id=clause_id,
            clause_cite=clause_cite,
            status="NEEDS_REVIEW",
            observed_value=None,
            expected_rule=str(params.get("expected", rule_code)),
            rationale=f"Cannot determine applicability: {app_reason}",
            evidence={"applicability": applicability},
        )

    fn = _EVALUATORS.get(eval_type)
    if fn is None:
        raise ValueError(f"Unsupported evaluator_type: {eval_type!r}")

    return fn(rule_code, clause_id, clause_cite, params, facts)


def evaluate_facts(
    obligations: list[Obligation | dict[str, Any]],
    facts: dict[str, Any],
    *,
    as_of: date | None = None,
) -> tuple[str, list[EvaluationResult]]:
    """Evaluate all active, in-force obligations and compute overall inspection status."""
    superseded_ids = {
        (ob.get("supersedes_id") if isinstance(ob, dict) else getattr(ob, "supersedes_id", None))
        for ob in obligations
    }
    superseded_ids.discard(None)

    results: list[EvaluationResult] = []
    for ob in obligations:
        ob_id = ob.get("id") if isinstance(ob, dict) else getattr(ob, "id", None)
        if ob_id is not None and ob_id in superseded_ids:
            continue
        if not _is_obligation_in_force(ob, as_of=as_of):
            continue
        results.append(evaluate_obligation(ob, facts))

    active_statuses = {r.status for r in results if r.status != "NOT_APPLICABLE"}
    if "NON_COMPLIANT" in active_statuses:
        overall = "NON_COMPLIANT"
    elif "NEEDS_REVIEW" in active_statuses or not active_statuses:
        # Fail-safe: an empty applicable rule set must never produce COMPLIANT
        overall = "NEEDS_REVIEW"
    else:
        overall = "COMPLIANT"

    return overall, results


def evaluate_label_facts(
    facts: LabelFacts | dict[str, Any],
    obligations: list[Obligation | dict[str, Any]] | None = None,
) -> ComplianceReport:
    """Evaluate a LabelFacts instance (or dict) and return a ComplianceReport."""
    from app.rules.definitions import OBLIGATION_DEFINITIONS

    is_label_facts = isinstance(facts, LabelFacts)
    fact_dict = _label_facts_to_rule_dict(facts) if is_label_facts else dict(facts)

    if obligations is not None:
        active_obligations = obligations
    elif is_label_facts:
        active_obligations = [
            ob for ob in OBLIGATION_DEFINITIONS if ob["rule_code"].startswith("FSSAI_2020_")
        ]
    else:
        active_obligations = OBLIGATION_DEFINITIONS

    _, raw_results = evaluate_facts(active_obligations, fact_dict)

    findings: list[RuleFinding] = []
    for res in raw_results:
        mapped_code = (
            _LABEL_FACT_CODE_ALIASES.get(res.rule_code, res.rule_code)
            if is_label_facts
            else res.rule_code
        )
        findings.append(
            RuleFinding(
                rule_code=mapped_code,
                status=_to_verdict_status(res.status),
                cite=res.clause_cite,
                message=res.rationale,
                observed_value=res.observed_value,
                expected_rule=res.expected_rule,
            )
        )

    suspected = list(fact_dict.get("suspected_allergens") or [])
    if suspected:
        declared_lower = {
            str(a).strip().lower() for a in (fact_dict.get("allergens_declared") or [])
        }
        missing_allergens = [
            str(a) for a in suspected if str(a).strip().lower() not in declared_lower
        ]
        if missing_allergens:
            findings.append(
                RuleFinding(
                    rule_code="FSSAI_5_14_ALLERGENS",
                    status=VerdictStatus.FAIL,
                    cite="5(14)",
                    message=f"Undeclared allergens detected: {', '.join(missing_allergens)}.",
                    observed_value=", ".join(fact_dict.get("allergens_declared") or []) or None,
                    expected_rule="All allergens present or used in manufacture must be declared (FSSAI Reg 5(14)).",
                )
            )
        else:
            findings.append(
                RuleFinding(
                    rule_code="FSSAI_5_14_ALLERGENS",
                    status=VerdictStatus.PASS,
                    cite="5(14)",
                    message="All suspected allergens are declared.",
                    observed_value=", ".join(fact_dict.get("allergens_declared") or []),
                    expected_rule="All allergens present or used in manufacture must be declared (FSSAI Reg 5(14)).",
                )
            )

    if any(f.status == VerdictStatus.FAIL for f in findings):
        report_status = "FAIL"
        overall_status = "NON_COMPLIANT"
    else:
        report_status = "PASS"
        overall_status = "COMPLIANT"

    return ComplianceReport(
        status=report_status,
        overall_status=overall_status,
        findings=findings,
        facts=_serialize_facts(facts),
    )


async def run_db_inspection(
    session: AsyncSession,
    *,
    product_name: str | None,
    product_category: str = "packaged_food",
    facts: dict[str, Any],
    image_metadata: list[dict[str, Any]] | None = None,
    actor: str = "system",
    as_of: date | None = None,
    use_semantic_narrowing: bool = True,
) -> Inspection:
    """Evaluate verified, in-force DB obligations and persist Inspection + Findings."""
    check_date = as_of or date.today()
    enriched_facts = {"product_category": product_category, **facts}

    candidate_rows, selection_meta = await select_candidate_obligations(
        session,
        enriched_facts,
        as_of=check_date,
        use_semantic_narrowing=use_semantic_narrowing,
    )
    rows = [
        (ob, cite)
        for ob, cite in candidate_rows
        if _is_obligation_in_force(ob, as_of=check_date)
    ]

    results: list[EvaluationResult] = []
    for ob, cite in rows:
        results.append(evaluate_obligation(ob, enriched_facts, clause_cite=cite))


    active_statuses = {r.status for r in results if r.status != "NOT_APPLICABLE"}
    if "NON_COMPLIANT" in active_statuses:
        overall = "NON_COMPLIANT"
    elif "NEEDS_REVIEW" in active_statuses or not active_statuses:
        overall = "NEEDS_REVIEW"
    else:
        overall = "COMPLIANT"

    inspection = Inspection(
        product_name=product_name,
        product_category=product_category,
        overall_status=overall,
        extracted_facts=enriched_facts,
        image_metadata=image_metadata or [],
    )
    session.add(inspection)
    await session.flush()

    ob_by_code = {ob.rule_code: ob.id for ob, _ in rows}
    for res in results:
        extra_evidence: dict[str, Any] = {"clause_cite": res.clause_cite, **res.evidence}
        if res.status in {"NON_COMPLIANT", "NEEDS_REVIEW"}:
            extra_evidence["related_clauses"] = await find_related_clauses(
                session,
                anchor_clause_id=res.clause_id,
                limit=3,
            )

        session.add(
            Finding(
                inspection_id=inspection.id,
                obligation_id=ob_by_code.get(res.rule_code),
                clause_id=res.clause_id,
                status=res.status,
                observed_value=res.observed_value,
                expected_rule=res.expected_rule,
                rationale=res.rationale,
                evidence=extra_evidence,
            )
        )

    session.add(
        AuditLog(
            actor=actor,
            action="run_compliance_inspection",
            entity_type="inspection",
            entity_id=str(inspection.id),
            details={
                "product_name": product_name,
                "as_of": check_date.isoformat(),
                "selection": selection_meta,
                "overall_status": overall,
                "total_rules": len(results),
                "applicable_rules": sum(1 for r in results if r.status != "NOT_APPLICABLE"),
                "non_compliant": sum(1 for r in results if r.status == "NON_COMPLIANT"),
                "needs_review": sum(1 for r in results if r.status == "NEEDS_REVIEW"),
            },
        )
    )
    await session.commit()
    await session.refresh(inspection)
    return inspection