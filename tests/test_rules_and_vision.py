"""Unit tests for deterministic rules and OpenCV image quality gate."""
from __future__ import annotations

import cv2
import numpy as np

from app.rules.engine import evaluate_label_facts
from app.rules.schemas import LabelFacts, VegStatus, VerdictStatus
from app.vision.quality import check_image_quality


def test_compliant_label_passes_core_rules() -> None:
    """Verify a complete label passes core FSSAI obligations."""
    facts = LabelFacts(
        product_name="Basmati Rice",
        is_single_ingredient=True,
        veg_status=VegStatus.VEG,
        veg_symbol_size_mm=4.5,
        pdp_area_cm2=200.0,
        min_text_height_mm=2.5,
        fssai_license_no="10020011001234",
        manufacturer_or_brand_address="Plot 12, Dewas, MP",
        batch_or_lot_no="LOT2026A",
        mfg_or_pkg_date="01/12/2026",
        expiry_or_best_before_date="30/11/2027",
        has_nutrition_panel=True,
        energy_kcal_per_100g_or_ml=350.0,
    )
    report = evaluate_label_facts(facts)
    assert report.overall_status == "COMPLIANT"
    assert report.failed_count == 0


def test_missing_food_name_and_allergen_fails() -> None:
    """Verify missing product name and undeclared allergen trigger FAIL."""
    facts = LabelFacts(
        product_name=None,
        ingredients=["Wheat flour", "Milk solids"],
        allergens_declared=[],
        suspected_allergens=["wheat", "milk"],
        veg_status=VegStatus.VEG,
        veg_symbol_size_mm=4.0,
        pdp_area_cm2=150.0,
        min_text_height_mm=2.0,
        fssai_license_no="10020011009999",
        manufacturer_or_brand_address="Indore, MP",
        batch_or_lot_no="B01",
        mfg_or_pkg_date="01/12/2026",
        expiry_or_best_before_date="01/06/2027",
        has_nutrition_panel=True,
        energy_kcal_per_100g_or_ml=410.0,
    )
    report = evaluate_label_facts(facts)
    assert report.overall_status == "NON_COMPLIANT"
    by_code = {r.rule_code: r.status for r in report.results}
    assert by_code["FSSAI_5_1_FOOD_NAME"] == VerdictStatus.FAIL
    assert by_code["FSSAI_5_14_ALLERGENS"] == VerdictStatus.FAIL


def test_opencv_quality_gate_rejects_low_res_and_blur() -> None:
    """Verify tiny/blurry images fail OpenCV quality checks."""
    blurry_small = np.full((120, 160, 3), 128, dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", blurry_small)
    q = check_image_quality(buf.tobytes())
    assert q.passed is False
    assert len(q.issues) >= 2