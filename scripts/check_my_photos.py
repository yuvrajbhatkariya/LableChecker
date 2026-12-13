"""One-click check script: paste your package photo paths below and click Run."""
from __future__ import annotations

import io
import mimetypes
from pathlib import Path
import sys

from fastapi.testclient import TestClient

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.main import app  # noqa: E402
from app.vision.quality import check_image_quality  # noqa: E402

# =====================================================================
# PASTE YOUR IMAGE PATHS HERE (leave "" for any view you don't have yet)
# =====================================================================
VIEW_PATHS: dict[str, str] = {
    "front": "test_images/t2/front.jpeg",
    "back": "test_images/t2/back.jpeg",
    "nutrition": "test_images/t2/side1.jpeg",
    "side": "test_images/t2/side2.jpeg",
}

PRODUCT_NAME: str = "QUICK-CHECK-001"
PRODUCT_CATEGORY: str = "packaged_food"
MIN_VIEWS: int = 2
BYPASS_QUALITY_GATE: bool = False
USE_LLM_ADVISORY: bool = False
# =====================================================================


def _guess_mime(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if not mime or mime == "image/jpg":
        return "image/jpeg"
    return mime


def _collect_existing_views(raw_views: dict[str, str]) -> dict[str, tuple[bytes, str, str]]:
    """Read bytes, filenames, and MIME types for non-empty paths that exist on disk."""
    loaded: dict[str, tuple[bytes, str, str]] = {}
    for view_name, raw_path in raw_views.items():
        cleaned = raw_path.strip()
        if not cleaned:
            continue
        path = Path(cleaned)
        if not path.exists():
            print(f"[Skip] '{view_name}' path not found: {path}")
            continue
        loaded[view_name] = (path.read_bytes(), path.name, _guess_mime(path))
    return loaded


def main() -> None:
    """Run quality checks and /api/v1/inspections for pasted photo paths."""
    views = _collect_existing_views(VIEW_PATHS)
    if not views:
        print("No valid image paths found. Paste at least 1 path into VIEW_PATHS and run again.")
        return
    if len(views) < MIN_VIEWS:
        print(f"[Warn] Only {len(views)} view(s) found (MIN_VIEWS={MIN_VIEWS}). Proceeding anyway...")

    multipart_files: list[tuple[str, tuple[str, io.BytesIO, str]]] = []
    view_names: list[str] = []

    for view_name, (img_bytes, filename, mime_type) in views.items():
        q = check_image_quality(img_bytes)
        print(
            f"[Quality] {view_name}: passed={q.passed} | res={q.width}x{q.height} | "
            f"blur={q.blur_score:.1f} | glare={q.glare_fraction:.1%} | issues={q.issues}"
        )
        view_names.append(view_name)
        multipart_files.append(("files", (filename, io.BytesIO(img_bytes), mime_type)))

    form_data = {
        "views": ",".join(view_names),
        "product_name": PRODUCT_NAME,
        "product_category": PRODUCT_CATEGORY,
        "bypass_quality_gate": str(BYPASS_QUALITY_GATE).lower(),
        "use_llm_advisory": str(USE_LLM_ADVISORY).lower(),
    }

    client = TestClient(app)
    resp = client.post(
        "/api/v1/inspections",
        files=multipart_files,
        data=form_data,
    )

    print(f"\n[HTTP {resp.status_code}]")
    data = resp.json()
    if resp.status_code != 200:
        print("Response:", data)
        return

    findings = data.get("findings") or []
    pass_cnt = sum(1 for f in findings if f.get("status") in {"COMPLIANT", "PASS"})
    fail_cnt = sum(1 for f in findings if f.get("status") in {"NON_COMPLIANT", "FAIL"})
    review_cnt = sum(1 for f in findings if f.get("status") == "NEEDS_REVIEW")
    na_cnt = sum(1 for f in findings if f.get("status") == "NOT_APPLICABLE")

    print(
        f"Overall: {data.get('overall_status')} | "
        f"COMPLIANT={pass_cnt} NON_COMPLIANT={fail_cnt} REVIEW={review_cnt} N/A={na_cnt} | "
        f"Inspection ID={data.get('inspection_id')}"
    )
    print(f"Product: {data.get('product_name')} | PDF: {data.get('report_pdf_url')}")

    print("\nRule Verdicts:")
    for item in findings:
        cite_info = item.get("citation") or {}
        cite = cite_info.get("cite", "?")
        doc_title = cite_info.get("document_title", "")
        print(
            f"  - {item.get('rule_code')} [{item.get('status')}] "
            f"({doc_title} {cite}): {item.get('rationale') or item.get('expected_rule')}"
        )


if __name__ == "__main__":
    main()