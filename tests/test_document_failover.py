"""Tests for official gov PDF -> Google Drive mirror automatic failover."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.v1 import documents as documents_api
from app.main import app


def test_open_document_redirects_to_official_with_page_when_reachable(monkeypatch) -> None:
    async def _always_up(_url: str) -> bool:
        return True

    monkeypatch.setattr(documents_api, "is_url_reachable", _always_up)

    with TestClient(app) as client:
        resp = client.get("/api/v1/documents/7/open?page=18", follow_redirects=False)
        assert resp.status_code == 302
        location = resp.headers["location"]
        assert location.startswith("https://fssai.gov.in/")
        assert location.endswith("#page=18")


def test_open_document_falls_back_to_drive_when_official_fails(monkeypatch) -> None:
    async def _always_down(_url: str) -> bool:
        return False

    monkeypatch.setattr(documents_api, "is_url_reachable", _always_down)

    with TestClient(app) as client:
        resp = client.get("/api/v1/documents/7/open?page=18", follow_redirects=False)
        assert resp.status_code == 302
        assert resp.headers["location"].startswith("https://drive.google.com/file/d/")