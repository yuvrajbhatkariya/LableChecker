"""Unit tests for generic predicate applicability, table_lookup, compare, and fail-safe rules."""
from __future__ import annotations

from app.rules.engine import evaluate_facts, evaluate_obligation


def test_predicate_unknown_facet_returns_needs_review() -> None:
    ob = {
        "rule_code": "IMPORT_ONLY_RULE",
        "evaluator_type": "presence",
        "params": {"field": "importer_address"},
        "applicability": {"field": "is_imported", "eq": True},
    }
    res = evaluate_obligation(ob, {"product_category": "packaged_food"})
    assert res.status == "NEEDS_REVIEW"
    assert "is_imported" in res.rationale


def test_predicate_all_not_excludes_single_ingredient() -> None:
    ob = {
        "rule_code": "FSSAI_INGREDIENTS",
        "evaluator_type": "presence",
        "params": {"field": "ingredients"},
        "applicability": {
            "all": [
                {"field": "product_category", "in": ["packaged_food", "dairy"]},
                {"not": {"field": "is_single_ingredient", "eq": True}},
            ]
        },
    }
    res = evaluate_obligation(
        ob,
        {"product_category": "dairy", "is_single_ingredient": True, "ingredients": []},
    )
    assert res.status == "NOT_APPLICABLE"


def test_generic_table_lookup_passes_and_fails() -> None:
    ob = {
        "rule_code": "LM_7_2_TABLE",
        "evaluator_type": "table_lookup",
        "params": {
            "key": "net_quantity.base_g_or_ml",
            "measure": "numeral_height_mm",
            "bands": [[200.0, 1.0], [500.0, 2.0], [None, 4.0]],
            "operator": ">=",
            "unit": "mm",
        },
        "applicability": {},
    }
    ok = evaluate_obligation(ob, {"net_quantity": {"base_g_or_ml": 250.0}, "numeral_height_mm": 2.0})
    bad = evaluate_obligation(ob, {"net_quantity": {"base_g_or_ml": 250.0}, "numeral_height_mm": 1.5})
    assert ok.status == "COMPLIANT"
    assert bad.status == "NON_COMPLIANT"


def test_compare_evaluator() -> None:
    ob = {
        "rule_code": "MIN_VEG_SYMBOL",
        "evaluator_type": "compare",
        "params": {"field": "veg_symbol_size_mm", "operator": ">=", "threshold": 3.0, "unit": "mm"},
        "applicability": {},
    }
    assert evaluate_obligation(ob, {"veg_symbol_size_mm": 4.0}).status == "COMPLIANT"
    assert evaluate_obligation(ob, {"veg_symbol_size_mm": 2.0}).status == "NON_COMPLIANT"


def test_empty_applicable_rule_set_returns_needs_review() -> None:
    ob = {
        "rule_code": "ONLY_INFANT",
        "evaluator_type": "presence",
        "params": {"field": "infant_warning"},
        "applicability": {"field": "product_category", "eq": "infant_food"},
    }
    overall, results = evaluate_facts([ob], {"product_category": "packaged_food"})
    assert results[0].status == "NOT_APPLICABLE"
    assert overall == "NEEDS_REVIEW"