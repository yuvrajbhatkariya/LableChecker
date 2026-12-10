"""Tests for FastAPI inspection/coverage endpoints and rule effective-date/supersession guards."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.v1 import inspections as inspections_api
from app.main import app
from app.rules.engine import evaluate_facts


def test_effective_date_and_supersession_filtering() -> None:
    """Expired, future-dated, and superseded obligations must be skipped deterministically."""
    base_rule = {
        "rule_code": "ACTIVE_RULE",
        "evaluator_type": "presence",
        "params": {"field": "food_name"},
        "applicability": {},
        "is_active": True,
        "valid_from": date(2020, 1, 1),
        "valid_to": date(2030, 12, 31),
    }
    expired_rule = {
        **base_rule,
        "rule_code": "EXPIRED_RULE",
        "valid_to": date(2022, 12, 31),
    }
    future_rule = {
        **base_rule,
        "rule_code": "FUTURE_RULE",
        "valid_from": date(2028, 1, 1),
    }
    superseded_rule = {
        **base_rule,
        "rule_code": "SUPERSEDED_RULE",
        "superseded_by_rule_code": "ACTIVE_RULE_V2",
    }

    overall, results = evaluate_facts(
        [base_rule, expired_rule, future_rule, superseded_rule],
        {"food_name": "Amul Taaza"},
        as_of=date(2026, 12, 10),
    )

    assert overall == "COMPLIANT"
    assert [r.rule_code for r in results] == ["ACTIVE_RULE"]


def test_coverage_and_inspection_endpoints(monkeypatch) -> None:
    """Verify /api/v1/coverage and POST+GET /api/v1/inspections end-to-end with stubbed VLM."""
    def _fake_extract(view_paths, *, bypass_quality_gate: bool = False):
        return SimpleNamespace(
            merged_dict={
                "product_name": "Amul Taaza",
                "generic_name": "Homogenised Toned Milk",
                "is_single_ingredient": True,
                "veg_nonveg_status": "veg",
                "net_quantity": {"value": 200, "unit": "mL", "raw_text": "200 mL"},
                "mrp": "17.00",
                "fssai_license_number": "10012021000071",
                "batch_number": "SAF2511",
                "expiry_or_use_by_date": "07/MAR/27",
                "consumer_care_contact": "1800 258 3333, customercare@amul.coop",
                "nutritional_info": {"has_panel": True, "energy_kcal_per_100g_or_ml": 58.0},
                "packaging_material": "carton",
            },
            image_metadata=[{"view": k, "passed_quality_gate": True} for k in view_paths],
        )

    monkeypatch.setattr(inspections_api, "extract_multi_view_label", _fake_extract)

    with TestClient(app) as client:
        cov_resp = client.get("/api/v1/coverage")
        assert cov_resp.status_code == 200
        cov_data = cov_resp.json()
        assert cov_data["verified_clauses"] >= 0
        assert isinstance(cov_data["documents"], list)

        missing_resp = client.get("/api/v1/inspections/99999999")
        assert missing_resp.status_code == 404

        create_resp = client.post(
            "/api/v1/inspections",
            files=[("files", ("front.jpg", b"fake-jpeg-bytes", "image/jpeg"))],
            data={
                "views": "front",
                "product_category": "packaged_food",
                "is_single_ingredient": "true",
                "actor": "pytest",
            },
        )
        assert create_resp.status_code == 200
        created = create_resp.json()
        assert created["product_name"] == "Amul Taaza"
        assert created["overall_status"] in {"COMPLIANT", "NON_COMPLIANT", "NEEDS_REVIEW"}
        assert len(created["findings"]) > 0

        fetch_resp = client.get(f"/api/v1/inspections/{created['inspection_id']}")
        assert fetch_resp.status_code == 200
        assert fetch_resp.json()["inspection_id"] == created["inspection_id"]