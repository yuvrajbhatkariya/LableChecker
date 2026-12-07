"""One-click check script: paste your package photo paths below and click Run."""
from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.vision.quality import check_image_quality
import sys

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
# =====================================================================
# PASTE YOUR IMAGE PATHS HERE (leave "" for any view you don't have yet)
# =====================================================================
VIEW_PATHS: dict[str, str] = {
    "front": "test_images/t2/front.jpeg",
    "back": "test_images/t2/back.jpeg",
    "nutrition": "test_images/t2/side1.jpeg",
    "side": "test_images/t2/side2.jpeg",
}

PRODUCT_CODE: str = "QUICK-CHECK-001"
MIN_VIEWS: int = 2
SKIP_QUALITY_GATE: bool = False
# =====================================================================


def _collect_existing_views(raw_views: dict[str, str]) -> dict[str, bytes]:
    """Read bytes for non-empty paths that exist on disk."""
    loaded: dict[str, bytes] = {}
    for view_name, raw_path in raw_views.items():
        cleaned = raw_path.strip()
        if not cleaned:
            continue
        path = Path(cleaned)
        if not path.exists():
            print(f"[Skip] '{view_name}' path not found: {path}")
            continue
        loaded[view_name] = path.read_bytes()
    return loaded


def main() -> None:
    """Run quality checks and /api/v1/inspections for pasted photo paths."""
    views = _collect_existing_views(VIEW_PATHS)
    if not views:
        print("No valid image paths found. Paste at least 2 paths into VIEW_PATHS and run again.")
        return

    encoded_views: dict[str, str] = {}
    for view_name, img_bytes in views.items():
        q = check_image_quality(img_bytes)
        print(
            f"[Quality] {view_name}: passed={q.passed} | res={q.width}x{q.height} | "
            f"blur={q.blur_score:.1f} | glare={q.glare_fraction:.1%} | issues={q.issues}"
        )
        encoded_views[view_name] = base64.b64encode(img_bytes).decode("ascii")

    client = TestClient(app)
    resp = client.post(
        "/api/v1/inspections",
        json={
            "product_code": PRODUCT_CODE,
            "views_base64": encoded_views,
            "min_views": MIN_VIEWS,
            "skip_quality_gate": SKIP_QUALITY_GATE,
        },
    )

    print(f"\n[HTTP {resp.status_code}]")
    data = resp.json()
    if resp.status_code != 200:
        print("Response:", data)
        return

    report = data["report"]
    print(
        f"Overall: {report['overall_status']} | "
        f"PASS={report['passed_count']} FAIL={report['failed_count']} REVIEW={report['needs_review_count']} | "
        f"Audit ID={data['audit_log_id']}"
    )
    if data.get("rejected_views"):
        print("Rejected views:", data["rejected_views"])

    print("\nRule Verdicts:")
    for item in report["results"]:
        cite = item["citation"]["cite"]
        v_status = item["citation"]["verification_status"]
        print(f"  - {item['rule_code']} [{item['status']}] ({cite}, {v_status}): {item['reason']}")


if __name__ == "__main__":
    main()