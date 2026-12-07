"""CLI demo script to evaluate 2-3 real food-package photos end-to-end."""
from __future__ import annotations

import argparse
import base64
import logging
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.vision.quality import check_image_quality

logger = logging.getLogger(__name__)


def _parse_view_args(raw_views: list[str]) -> dict[str, Path]:
    """Parse 'view_name=path/to/image.jpg' CLI entries."""
    mapping: dict[str, Path] = {}
    for entry in raw_views:
        if "=" not in entry:
            raise ValueError(f"Invalid view spec '{entry}'. Use format view=path, e.g. front=a.jpg")
        name, raw_path = entry.split("=", maxsplit=1)
        view_name = name.strip()
        path = Path(raw_path.strip())
        if not view_name or not path.exists():
            raise FileNotFoundError(f"Missing view name or image file for '{entry}'.")
        mapping[view_name] = path
    return mapping


def run_demo(
    views: dict[str, Path],
    *,
    product_code: str,
    min_views: int = 2,
    skip_quality_gate: bool = False,
) -> None:
    """Run image quality checks and POST multi-view package photos to /api/v1/inspections."""
    encoded_views: dict[str, str] = {}

    for view_name, img_path in views.items():
        img_bytes = img_path.read_bytes()
        q = check_image_quality(img_bytes)
        print(
            f"[Quality] {view_name} ({img_path}): passed={q.passed}, "
            f"res={q.width}x{q.height}, blur={q.blur_score:.1f}, "
            f"glare={q.glare_fraction:.1%}, issues={q.issues}"
        )
        encoded_views[view_name] = base64.b64encode(img_bytes).decode("ascii")

    client = TestClient(app)
    resp = client.post(
        "/api/v1/inspections",
        json={
            "product_code": product_code,
            "views_base64": encoded_views,
            "min_views": min_views,
            "skip_quality_gate": skip_quality_gate,
        },
    )
    print(f"[API] status={resp.status_code}")
    payload = resp.json()
    if resp.status_code != 200:
        print("Error detail:", payload)
        return

    report = payload["report"]
    print(
        f"[Result] product={payload['product_code']} | overall={report['overall_status']} | "
        f"pass={report['passed_count']} fail={report['failed_count']} "
        f"review={report['needs_review_count']} | audit_id={payload['audit_log_id']} | "
        f"findings={len(payload['finding_ids'])}"
    )
    if payload.get("rejected_views"):
        print("[Rejected Views]", payload["rejected_views"])

    for item in report["results"]:
        cite = item["citation"]["cite"]
        status = item["citation"]["verification_status"]
        warn = " [UNVERIFIED CLAUSE]" if item.get("unverified_clause_warning") else ""
        print(f"  - {item['rule_code']} -> {item['status']} ({cite}, {status}){warn}: {item['reason']}")


def _parse_args() -> argparse.Namespace:
    """Parse CLI options for multi-view package photo inspection."""
    parser = argparse.ArgumentParser(description="Run 2-3 real food package photos through /api/v1/inspections.")
    parser.add_argument(
        "--view",
        action="append",
        required=True,
        help="Repeat for each view as name=path, e.g. --view front=test_images/front.jpg --view back=test_images/back.jpg",
    )
    parser.add_argument("--product-code", default="DEMO-PACK-001", help="Product identifier for audit log")
    parser.add_argument("--min-views", type=int, default=2, help="Minimum views required (default: 2)")
    parser.add_argument(
        "--skip-quality-gate",
        action="store_true",
        help="Bypass OpenCV quality rejection during testing",
    )
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args()
    parsed_views = _parse_view_args(args.view)
    run_demo(
        parsed_views,
        product_code=args.product_code,
        min_views=args.min_views,
        skip_quality_gate=args.skip_quality_gate,
    )