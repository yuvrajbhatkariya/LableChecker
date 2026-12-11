"""Tests for two-tier hybrid personal advisory, escalation guardrails, and dual citations."""
from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.advisory import hybrid as hybrid_mod
from app.main import app


def test_hybrid_never_downgrades_tier1_avoid(monkeypatch) -> None:
    """Escalation-only safety guardrail: LLM cannot downgrade a Tier-1 AVOID alert."""
    def _fake_llm(_facts, _profile, _tier1):
        return {
            "overall_fit": "SUITABLE",
            "summary": "Looks safe.",
            "alerts": [],
        }

    monkeypatch.setattr(hybrid_mod, "_call_gemini_advisory", _fake_llm)

    result = asyncio.run(
        hybrid_mod.evaluate_hybrid_advisory(
            {"product_name": "Amul Taaza", "allergens_declared": ["Milk"]},
            {"dietary_preference": "veg", "allergens": ["milk"], "health_conditions": []},
            enable_llm=True,
        )
    )
    assert result["overall_fit"] == "AVOID"
    assert result["advisor_mode"] == "hybrid_deterministic_plus_llm"
    assert any(a["trigger"] == "milk" and a["source"] == "deterministic" for a in result["alerts"])


def test_hybrid_escalates_on_llm_hidden_ins_code_and_other_notes(monkeypatch) -> None:
    """Tier-2 LLM catches hidden INS codes and free-text 'other_health_notes'."""
    def _fake_llm(_facts, _profile, _tier1):
        return {
            "overall_fit": "AVOID",
            "summary": "Contains INS 322 (soy lecithin) and refined starch flagged for your notes.",
            "alerts": [
                {
                    "type": "ALLERGEN",
                    "severity": "high",
                    "trigger": "soy_ins_322",
                    "matched_terms": ["INS 322"],
                    "message": "Contains INS 322 (commonly soy lecithin), relevant to your soy sensitivity.",
                }
            ],
        }

    monkeypatch.setattr(hybrid_mod, "_call_gemini_advisory", _fake_llm)

    result = asyncio.run(
        hybrid_mod.evaluate_hybrid_advisory(
            {
                "product_name": "Choco Bar",
                "generic_name": "Chocolate",
                "ingredients": ["Cocoa", "Emulsifier (INS 322)"],
            },
            {
                "dietary_preference": "veg",
                "allergens": ["soy"],
                "health_conditions": [],
                "other_allergies": "mustard",
                "other_health_notes": "PCOS, avoid soy lecithin",
            },
            enable_llm=True,
        )
    )
    assert result["overall_fit"] == "AVOID"
    assert any(a["trigger"] == "soy_ins_322" and a["source"] == "llm" for a in result["alerts"])


def test_hybrid_falls_back_gracefully_on_gemini_error(monkeypatch) -> None:
    """Transient Gemini 503 never breaks inspection; Tier-1 deterministic floor still runs."""
    def _broken_llm(_facts, _profile, _tier1):
        raise RuntimeError("503 UNAVAILABLE")

    monkeypatch.setattr(hybrid_mod, "_call_gemini_advisory", _broken_llm)

    result = asyncio.run(
        hybrid_mod.evaluate_hybrid_advisory(
            {"product_name": "Mustard Sauce", "ingredients": ["Water", "Mustard Seeds"]},
            {
                "dietary_preference": "any",
                "allergens": [],
                "health_conditions": [],
                "other_allergies": "mustard, kiwi",
            },
            enable_llm=True,
        )
    )
    assert result["overall_fit"] == "AVOID"
    assert result["advisor_mode"] == "deterministic_fallback"
    assert any(a["trigger"] == "mustard" for a in result["alerts"])


def test_inspection_returns_dual_citations_and_recomputes_edited_profile() -> None:
    """Verify dual Gov/Drive legal_sources and zero-rescan recompute_advisory on an existing scan."""
    headers = {"X-User-Id": "pytest_recompute_user"}
    with TestClient(app) as client:
        try:
            # 1. Save profile with Milk allergy + free-text 'other' fields
            put_r = client.put(
                "/api/v1/profile",
                headers=headers,
                json={
                    "dietary_preference": "veg",
                    "allergens": ["milk"],
                    "health_conditions": [],
                    "other_allergies": "sesame",
                    "other_health_notes": "lactose sensitive",
                },
            )
            assert put_r.status_code == 200
            assert put_r.json()["other_allergies"] == "sesame"

            # 2. Fetch existing Amul Taaza inspection (#13) with recompute_advisory=true (no LLM call)
            resp = client.get(
                "/api/v1/inspections/13?recompute_advisory=true&use_llm_advisory=false",
                headers=headers,
            )
            assert resp.status_code == 200
            body = resp.json()

            # Dual links + legal sources present
            assert body["report_pdf_url"] == "/api/v1/inspections/13/report.pdf"
            assert len(body["legal_sources"]) >= 1
            assert any(src["official_url"] and src["mirror_url"] for src in body["legal_sources"])
            assert any(
                f["citation"] and f["citation"]["smart_open_url"].startswith("/api/v1/documents/")
                for f in body["findings"]
            )

            # Personal advisory reflects milk allergy while statutory status stays separate
            assert body["personal_advisory"]["overall_fit"] == "AVOID"

            # 3. User edits profile to remove Milk allergy -> recompute immediately flips to SUITABLE
            client.put(
                "/api/v1/profile",
                headers=headers,
                json={"dietary_preference": "veg", "allergens": [], "health_conditions": []},
            )
            resp2 = client.get(
                "/api/v1/inspections/13?recompute_advisory=true&use_llm_advisory=false",
                headers=headers,
            )
            assert resp2.status_code == 200
            assert resp2.json()["personal_advisory"]["overall_fit"] == "SUITABLE"
        finally:
            client.delete("/api/v1/profile", headers=headers)