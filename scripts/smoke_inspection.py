"""Smoke test script for /health and /api/v1/inspections."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def main() -> None:
    """Run health and inspection smoke requests."""
    client = TestClient(app)

    r_health = client.get("/health")
    print("Health:", r_health.status_code, r_health.json())

    r_ok = client.post(
        "/api/v1/inspections",
        json={
            "product_code": "RICE-1KG-001",
            "facts": {
                "product_name": "Basmati Rice",
                "is_single_ingredient": True,
                "veg_status": "veg",
                "veg_symbol_size_mm": 4.5,
                "pdp_area_cm2": 200.0,
                "min_text_height_mm": 2.5,
                "fssai_license_no": "10020011001234",
                "manufacturer_or_brand_address": "Plot 12, Dewas, MP",
                "batch_or_lot_no": "LOT2026A",
                "mfg_or_pkg_date": "01/12/2026",
                "expiry_or_best_before_date": "30/11/2027",
                "has_nutrition_panel": True,
                "energy_kcal_per_100g_or_ml": 350.0,
            },
        },
    )
    print(
        "Compliant:",
        r_ok.status_code,
        r_ok.json()["report"]["overall_status"],
        "audit_id:",
        r_ok.json()["audit_log_id"],
    )

    r_fail = client.post(
        "/api/v1/inspections",
        json={
            "product_code": "SNACK-50G-002",
            "facts": {
                "product_name": None,
                "ingredients": ["Wheat flour", "Milk solids"],
                "suspected_allergens": ["wheat", "milk"],
                "veg_status": "veg",
                "veg_symbol_size_mm": 4.0,
                "pdp_area_cm2": 150.0,
                "min_text_height_mm": 2.0,
                "fssai_license_no": "10020011009999",
                "manufacturer_or_brand_address": "Indore, MP",
                "batch_or_lot_no": "B01",
                "mfg_or_pkg_date": "01/12/2026",
                "expiry_or_best_before_date": "01/06/2027",
                "has_nutrition_panel": True,
                "energy_kcal_per_100g_or_ml": 410.0,
            },
        },
    )
    print(
        "Non-compliant:",
        r_fail.status_code,
        r_fail.json()["report"]["overall_status"],
        "failed:",
        r_fail.json()["report"]["failed_count"],
    )


if __name__ == "__main__":
    main()