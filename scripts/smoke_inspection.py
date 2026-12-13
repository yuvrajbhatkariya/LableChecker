"""Smoke test script for /health and multipart /api/v1/inspections."""
from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.main import app  # noqa: E402


def _build_multipart_from_dir(img_dir: Path) -> tuple[list[str], list[tuple[str, tuple[str, bytes, str]]]]:
    """Collect image files inside a directory for multipart /api/v1/inspections."""
    files: list[tuple[str, tuple[str, bytes, str]]] = []
    views: list[str] = []
    for p in sorted(img_dir.iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        suffix = p.suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        mime = "image/webp" if suffix == ".webp" else ("image/png" if suffix == ".png" else "image/jpeg")
        view_name = p.stem
        views.append(view_name)
        files.append(("files", (p.name, p.read_bytes(), mime)))
    return views, files


def main() -> None:
    """Run health and multipart inspection smoke requests."""
    client = TestClient(app)

    r_health = client.get("/health")
    print("Health:", r_health.status_code, r_health.json())
    assert r_health.status_code == 200

    for folder in ("t1", "t2"):
        img_dir = _ROOT / "test_images" / folder
        if not img_dir.exists():
            print(f"[Skip] Missing directory: {img_dir}")
            continue

        views, files = _build_multipart_from_dir(img_dir)
        assert files, f"No images found in {img_dir}"

        resp = client.post(
            "/api/v1/inspections",
            files=files,
            data={
                "views": ",".join(views),
                "product_category": "packaged_food",
                "bypass_quality_gate": "true",
                "use_llm_advisory": "false",
            },
        )
        print(f"\n[{folder}] Status: {resp.status_code}")
        assert resp.status_code == 200, resp.text

        body = resp.json()
        inspection_id = body["inspection_id"]
        findings = body.get("findings") or []
        non_compliant = [f for f in findings if f.get("status") in {"NON_COMPLIANT", "FAIL"}]
        needs_review = [f for f in findings if f.get("status") == "NEEDS_REVIEW"]

        print(
            f"  inspection_id={inspection_id} | product={body.get('product_name')} | "
            f"overall={body.get('overall_status')} | findings={len(findings)} "
            f"(non_compliant={len(non_compliant)}, needs_review={len(needs_review)})"
        )

        r_pdf = client.get(f"/api/v1/inspections/{inspection_id}/report.pdf")
        print(f"  report.pdf: {r_pdf.status_code} ({len(r_pdf.content)} bytes)")
        assert r_pdf.status_code == 200


if __name__ == "__main__":
    main()