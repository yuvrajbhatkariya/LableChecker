"""Unit tests for the deterministic rule evaluation engine."""
from __future__ import annotations

from app.rules.engine import evaluate_facts
from scripts.seed_obligations import OBLIGATION_DEFINITIONS


def _sample_compliant_facts() -> dict:
    return {
        "product_category": "packaged_food",
        "food_name": "Whole Wheat Biscuits",
        "generic_name": "Biscuits",
        "ingredients": ["Whole Wheat Flour (62%)", "Sugar", "Edible Vegetable Oil"],
        "nutritional_info": {"energy_kcal": 465, "protein_g": 7.5, "fat_g": 16.0},
        "veg_nonveg_status": "veg",
        "batch_number": "BN2612A",
        "expiry_or_use_by_date": "2027-06-30",
        "fssai_license_number": "10012022000123",
        "net_quantity": {"value": 250, "unit": "g", "raw_text": "Net Wt. 250 g"},
        "mrp": "MRP Rs. 40.00 (incl. of all taxes)",
        "consumer_care_contact": "Consumer Cell, Plot 12, Mumbai; 1800-111-222",
        "pdp_area_cm2": 180.0,
        "numeral_height_mm": 2.5,
        "is_blown_or_molded": False,
        "packaging_material": "Food-grade BOPP laminate",
    }


def test_compliant_package_passes_all_obligations() -> None:
    overall, results = evaluate_facts(OBLIGATION_DEFINITIONS, _sample_compliant_facts())
    assert overall == "COMPLIANT"
    assert all(r.status == "COMPLIANT" for r in results)


def test_missing_mrp_and_short_numeral_flags_non_compliant() -> None:
    facts = _sample_compliant_facts()
    facts["mrp"] = None
    facts["numeral_height_mm"] = 1.2  # Needs >= 2.0 mm for 250 g & 180 cm^2 PDP
    facts["net_quantity"]["raw_text"] = "Minimum 250 g"

    overall, results = evaluate_facts(OBLIGATION_DEFINITIONS, facts)
    by_code = {r.rule_code: r for r in results}

    assert overall == "NON_COMPLIANT"
    assert by_code["LM_2011_RULE_6_1_E_RETAIL_SALE_PRICE"].status == "NON_COMPLIANT"
    assert by_code["LM_2011_RULE_7_2_NUMERAL_HEIGHT"].status == "NON_COMPLIANT"
    assert by_code["FSSAI_2020_REG_6_3_PDP_NUMERAL_HEIGHT"].status == "NON_COMPLIANT"
    assert by_code["LM_2011_RULE_12_6_NO_QUALIFIED_QUANTITY"].status == "NON_COMPLIANT"


def test_small_pack_exemption_under_lm_rule_26_a() -> None:
    facts = _sample_compliant_facts()
    facts["net_quantity"] = {"value": 8, "unit": "g", "raw_text": "8 g"}
    facts["mrp"] = None

    _, results = evaluate_facts(OBLIGATION_DEFINITIONS, facts)
    by_code = {r.rule_code: r for r in results}
    assert by_code["LM_2011_RULE_6_1_E_RETAIL_SALE_PRICE"].status == "NOT_APPLICABLE"