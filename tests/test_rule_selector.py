from datetime import date
from app.rules.engine import evaluate_facts
from app.rules.selector import build_product_profile_text

def test_profile():
    t = build_product_profile_text({"product_category": "packaged_food", "product_name": "ChocoBites", "generic_name": "Filled Biscuits", "ingredients": ["Wheat"], "suspected_allergens": ["Wheat"], "claims_made": ["High Fiber"], "packaging_material": "pouch", "is_imported": True})
    assert "Category: packaged_food" in t and "Allergens: Wheat" in t and "Imported" in t

def test_supersedes():
    r1 = {"id": 10, "rule_code": "OLD", "evaluator_type": "presence", "params": {"field": "missing"}, "applicability": {}, "is_active": True}
    r2 = {"id": 11, "rule_code": "NEW", "supersedes_id": 10, "evaluator_type": "presence", "params": {"field": "food_name"}, "applicability": {}, "is_active": True}
    st, res = evaluate_facts([r1, r2], {"food_name": "Milk"}, as_of=date(2026, 12, 10))
    assert st == "COMPLIANT" and [r.rule_code for r in res] == ["NEW"]
