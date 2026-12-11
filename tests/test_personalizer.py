"""Unit tests for deterministic personalized allergy, dietary, and health advisories."""
from __future__ import annotations

from app.advisory.personalizer import evaluate_personal_advisory


def test_milk_allergy_flags_amul_taaza_as_avoid() -> None:
    facts = {
        "product_name": "Amul Taaza",
        "generic_name": "HOMOGENISED TONED MILK",
        "veg_nonveg_status": "veg",
        "allergens_declared": ["Milk"],
    }
    profile = {
        "dietary_preference": "veg",
        "allergens": ["milk"],
        "health_conditions": ["lactose_intolerant"],
        "custom_avoid_list": [],
    }
    adv = evaluate_personal_advisory(facts, profile)
    assert adv["overall_fit"] == "AVOID"
    triggers = {a["trigger"] for a in adv["alerts"]}
    assert "milk" in triggers
    assert "lactose_intolerant" in triggers


def test_caffeine_sensitive_flags_soluble_coffee_as_caution() -> None:
    facts = {
        "product_name": "LE CAFÉ",
        "generic_name": "SOLUBLE COFFEE POWDER",
        "veg_nonveg_status": "veg",
    }
    profile = {
        "dietary_preference": "vegan",
        "allergens": ["milk"],
        "health_conditions": ["caffeine_sensitive"],
        "custom_avoid_list": [],
    }
    adv = evaluate_personal_advisory(facts, profile)
    assert adv["overall_fit"] == "CAUTION"
    assert [a["trigger"] for a in adv["alerts"]] == ["caffeine_sensitive"]


def test_jain_and_custom_avoid_flag_potato_chips() -> None:
    facts = {
        "product_name": "BINGO!",
        "generic_name": "POTATO CHIPS",
        "veg_nonveg_status": "veg",
        "ingredients": ["POTATO (89.6%)", "PALM OIL", "IODIZED SALT"],
        "allergens_declared": ["WHEAT", "SOY"],
    }
    profile = {
        "dietary_preference": "jain",
        "allergens": [],
        "health_conditions": ["hypertension_low_sodium"],
        "custom_avoid_list": ["palm oil"],
    }
    adv = evaluate_personal_advisory(facts, profile)
    assert adv["overall_fit"] == "AVOID"
    triggers = {a["trigger"] for a in adv["alerts"]}
    assert {"jain", "hypertension_low_sodium", "palm oil"}.issubset(triggers)


def test_missing_label_text_never_falsely_marks_suitable() -> None:
    adv = evaluate_personal_advisory(
        {"product_name": "Blurry Pack"},
        {"dietary_preference": "any", "allergens": ["peanuts"], "health_conditions": []},
    )
    assert adv["overall_fit"] == "VERIFY_MANUALLY"
    assert adv["alerts"][0]["type"] == "DATA_INCOMPLETE"


def test_clean_match_returns_suitable() -> None:
    facts = {
        "product_name": "Plain Oats",
        "generic_name": "Rolled Oats",
        "veg_nonveg_status": "veg",
        "ingredients": ["100% Wholegrain Oats"],
    }
    profile = {
        "dietary_preference": "vegan",
        "allergens": ["milk", "peanuts"],
        "health_conditions": ["diabetes_low_sugar"],
        "custom_avoid_list": ["palm oil"],
    }
    adv = evaluate_personal_advisory(facts, profile)
    assert adv["overall_fit"] == "SUITABLE"
    assert adv["alerts"] == []