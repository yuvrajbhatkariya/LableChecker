"""Tests for downloadable PDF inspection report generation."""
from __future__ import annotations

import pymupdf
from fastapi.testclient import TestClient

from app.main import app


def test_download_inspection_report_pdf() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/inspections/13/report.pdf?use_llm_advisory=false")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF-")

        pdf = pymupdf.open(stream=resp.content, filetype="pdf")
        try:
            assert pdf.page_count >= 1
            full_text = "\n".join(page.get_text() for page in pdf)
            assert "Legal Sources" in full_text
            links = [link.get("uri") for page in pdf for link in page.get_links() if link.get("uri")]
            assert any("drive.google.com" in uri for uri in links)
            assert any("fssai.gov.in" in uri or "consumeraffairs.gov.in" in uri for uri in links)
        finally:
            pdf.close()