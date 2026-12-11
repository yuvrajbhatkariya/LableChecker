"""Integration tests for editable user health profile CRUD endpoints."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_profile_options_is_public() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/profile/options")
        assert resp.status_code == 200
        body = resp.json()
        assert any(o["code"] == "jain" for o in body["dietary_preferences"])
        assert any(o["code"] == "milk" for o in body["allergens"])
        assert any(o["code"] == "diabetes_low_sugar" for o in body["health_conditions"])


def test_profile_requires_user_header() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/profile")
        assert resp.status_code == 401


def test_profile_create_edit_and_delete_lifecycle() -> None:
    headers = {"X-User-Id": "pytest_health_user_1"}
    with TestClient(app) as client:
        try:
            # Clean slate
            client.delete("/api/v1/profile", headers=headers)

            # 1. First login -> profile_completed is False
            r0 = client.get("/api/v1/profile", headers=headers)
            assert r0.status_code == 200
            assert r0.json()["profile_completed"] is False

            # 2. Onboarding submit
            r1 = client.put(
                "/api/v1/profile",
                headers=headers,
                json={
                    "dietary_preference": "veg",
                    "allergens": ["milk", "peanuts"],
                    "health_conditions": ["diabetes_low_sugar"],
                    "custom_avoid_list": ["palm oil"],
                    "consent_accepted": True,
                },
            )
            assert r1.status_code == 200
            b1 = r1.json()
            assert b1["profile_completed"] is True
            assert b1["allergens"] == ["milk", "peanuts"]
            assert b1["consent_accepted_at"] is not None

            # 3. User later edits health status
            r2 = client.put(
                "/api/v1/profile",
                headers=headers,
                json={
                    "dietary_preference": "vegan",
                    "allergens": ["milk"],
                    "health_conditions": ["hypertension_low_sodium"],
                    "custom_avoid_list": [],
                },
            )
            assert r2.status_code == 200
            b2 = r2.json()
            assert b2["dietary_preference"] == "vegan"
            assert b2["health_conditions"] == ["hypertension_low_sodium"]

            # 4. Delete / erase profile
            r3 = client.delete("/api/v1/profile", headers=headers)
            assert r3.status_code == 200
            assert r3.json()["deleted"] is True

            r4 = client.get("/api/v1/profile", headers=headers)
            assert r4.json()["profile_completed"] is False
        finally:
            client.delete("/api/v1/profile", headers=headers)