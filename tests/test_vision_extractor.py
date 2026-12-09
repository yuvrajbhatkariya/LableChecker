"""Unit tests for deterministic multi-view label fact merging."""
from __future__ import annotations

from app.rules.schemas import VegStatus
from app.vision.extractor import ViewExtraction, dict_to_label_facts, merge_view_extractions


def test_merge_combines_front_back_and_nutrition_views() -> None:
    views = [
        ViewExtraction(
            view_name="front",
            passed_quality=True,
            facts={
                "product_name": "Masala Oats",
                "veg_status": "veg",
                "net_quantity": {"value": 500, "unit": "g", "raw_text": "Net Wt. 500 g"},
                "fssai_license_no": "1001202",  # partial OCR on front
            },
        ),
        ViewExtraction(
            view_name="back",
            passed_quality=True,
            facts={
                "ingredients": ["Oats (70%)", "Salt", "Spices"],
                "allergens_declared": ["Oats"],
                "fssai_license_no": "10012022000123",  # full 14-digit license
                "mrp": "MRP Rs. 199.00 (incl. of all taxes)",
                "batch_or_lot_no": "B2612",
                "expiry_or_best_before_date": "2027-08-31",
            },
        ),
        ViewExtraction(
            view_name="nutrition",
            passed_quality=True,
            facts={
                "has_nutrition_panel": True,
                "energy_kcal_per_100g_or_ml": 372.0,
            },
        ),
        ViewExtraction(
            view_name="side",
            passed_quality=False,
            quality_issues=["blurry"],
            facts={"product_name": "SHOULD BE IGNORED"},
        ),
    ]

    merged = merge_view_extractions(views)
    facts = dict_to_label_facts(merged)

    assert merged["product_name"] == "Masala Oats"
    assert merged["fssai_license_no"] == "10012022000123"
    assert merged["net_quantity"]["value"] == 500
    assert merged["mrp"] == "MRP Rs. 199.00 (incl. of all taxes)"
    assert merged["has_nutrition_panel"] is True
    assert merged["energy_kcal_per_100g_or_ml"] == 372.0
    assert facts.veg_status == VegStatus.VEG
    assert facts.ingredients == ["Oats (70%)", "Salt", "Spices"]