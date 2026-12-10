"""Tests for two-stage rule selection, product profile builder, and supersession."""
from __future__ import annotations

from datetime import date

from app.rules.engine import evaluate_facts
from app.rules.selector import build_product_profile_text


def test_build_product_profile_text_summarizes_key_facets() -> None:
    text = build_product_profile_text(
        {
            "product_category": "packaged_food",
            "product_name": "ChocoBites",
            "generic_name": "Filled Biscuits",
            "ingredients": ["Refined Wheat Flour", "Sugar", "Cocoa Solids"],
            "suspected_allergens": ["Wheat"],
            "claims_made": ["High Fiber"],
            "packaging_material": "plastic pouch",
            "is_imported": True,
        }
    )
    assert "Category: packaged_food" in text
    assert "Product: ChocoBites (Filled Biscuits)" in text
    assert "Ingredients: Refined Wheat Flour, Sugar, Cocoa Solids" in text
    assert "Allergens: Wheat" in text
    assert "Claims: High Fiber" in text
    assert "Imported packaged commodity" in text


def test_relational_supersedes_id_retires_old_rule() -> None:
    old_rule = {
        "id": 10,
        "rule_code": "OLD_RULE_2018",
        "evaluator_type": "presence",
        "params": {"field": "non_existent_field"},
        "applicability": {},
        "is_active": True,
    }
    new_rule = {
        "id": 11,
        "rule_code": "NEW_RULE_2026",
        "supersedes_id": 10,
        "evaluator_type": "presence",
        "params": {"field": "food_name"},
        "applicability": {},
        "is_active": True,
    }

    overall, results = evaluate_facts(
        [old_rule, new_rule],
        {"food_name": "Amul Taaza"},
        as_of=date(2026, 12, 10),
    )
    assert overall == "COMPLIANT"
    assert [r.rule_code for r in results] == ["NEW_RULE_2026"]