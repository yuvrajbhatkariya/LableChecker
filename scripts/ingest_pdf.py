"""Run PDF routing and hierarchy parsing from the project root.

Example:
    python -m scripts.ingest_pdf FoodLaws/example.pdf
    python -m scripts.ingest_pdf FoodLaws/TheLegalMetrologicalAct2011.pdf \
        --hindi-mode skip --pages 37-83 --skip-pages 83 \
        --validate --rule-range 1-34 --expected-schedules 7
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from app.ingestion.hierarchy import (
    attach_tables_to_records,
    flatten,
    parse,
)
from app.ingestion.page_router import PageInfo, read_pdf, sections, to_blocks
from scripts.validate_clauses import validate

logger = logging.getLogger(__name__)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _page_summary(pages: list[PageInfo]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for page in pages:
        counts[page.kind] = counts.get(page.kind, 0) + 1
    return counts


def _record_summary(records: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        kind = str(record.get("kind", "provision"))
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def _parse_page_range(spec: str | None) -> tuple[int, int] | None:
    """Parse an inclusive 1-based range such as '37-83' or '42'."""
    if not spec:
        return None
    cleaned = spec.strip()
    if "-" in cleaned:
        start_s, end_s = cleaned.split("-", 1)
        start, end = int(start_s.strip()), int(end_s.strip())
    else:
        start = end = int(cleaned)
    if start < 1 or end < start:
        raise ValueError(f"Invalid range: {spec!r} (expected START-END with 1 <= START <= END)")
    return (start, end)


def _parse_page_set(spec: str | None) -> set[int]:
    """Parse comma-separated page numbers/ranges such as '67,83' or '1-5,83'."""
    if not spec:
        return set()
    result: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        bounds = _parse_page_range(part)
        if bounds is not None:
            result.update(range(bounds[0], bounds[1] + 1))
    return result


def _source_review_for_language(language: str, source_pages: list[PageInfo]) -> str:
    """Mark OCR review only when this language's source blocks or pages used OCR."""
    has_ocr_source = any(
        (
            page.kind in {"ocr", "ocr_review"}
            and page.lang == language
        )
        or any(
            block.source.startswith("ocr:") and block.language == language
            for block in page.text_blocks
        )
        for page in source_pages
    )
    return (
        "ocr_transcription_pending_human_verification"
        if has_ocr_source
        else "native_text"
    )


def _collect_image_figures(
    page_start: int,
    page_end: int,
    figures_by_page: dict[int, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Collect deduplicated embedded image crops (logos/symbols) across a record's pages."""
    if page_start <= 0 or page_end < page_start:
        return []

    seen_paths: set[str] = set()
    linked: list[dict[str, Any]] = []
    for page_num in range(page_start, page_end + 1):
        for fig in figures_by_page.get(page_num, ()):
            if fig.get("source") != "image":
                continue
            path = str(fig.get("path", ""))
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)
            linked.append(
                {
                    "page": fig.get("page", page_num),
                    "bbox": fig.get("bbox"),
                    "path": path,
                    "sha256": fig.get("sha256"),
                }
            )
    return linked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract and parse an Indian regulatory PDF.")
    parser.add_argument("pdf", type=Path, help="Input PDF")
    parser.add_argument("--asset-dir", type=Path, default=Path("clause_assets"))
    parser.add_argument("--hindi-mode", choices=("ocr", "skip", "native"), default="ocr")
    parser.add_argument("--ocr-backend", choices=("gemini", "tesseract"), default="gemini")
    parser.add_argument("--pages", default=None, help="Inclusive 1-based page range, e.g. 37-83")
    parser.add_argument("--skip-pages", default=None, help="Comma-separated pages to skip, e.g. 83")
    parser.add_argument(
        "--accept-review",
        default=None,
        help="Comma-separated ocr_review pages verified safe to include, e.g. 67",
    )
    parser.add_argument("--json", dest="page_json", type=Path, default=Path("build/page_routing.json"))
    parser.add_argument("--clauses-json", type=Path, default=Path("build/parsed_clauses.json"))
    parser.add_argument("--min-share", type=float, default=0.4)
    parser.add_argument("--validate", action="store_true", help="Run coverage validator after parsing")
    parser.add_argument("--rule-range", default=None, help="Expected rule range for --validate, e.g. 1-34")
    parser.add_argument("--expected-schedules", type=int, default=None, help="Expected schedule count")
    args = parser.parse_args(argv)

    if not args.pdf.is_file():
        parser.error(f"Input PDF does not exist: {args.pdf}")

    try:
        page_range = _parse_page_range(args.pages)
        skip_pages = _parse_page_set(args.skip_pages)
        accept_review = _parse_page_set(args.accept_review)
        expected_rule_range = _parse_page_range(args.rule_range)
    except ValueError as exc:
        parser.error(str(exc))

    try:
        pages = read_pdf(
            args.pdf,
            args.asset_dir,
            hindi_mode=args.hindi_mode,
            ocr_backend=args.ocr_backend,
            page_range=page_range,
            skip_pages=skip_pages,
            accept_review_pages=accept_review,
        )
        page_dicts = [page.to_dict() for page in pages]
        _write_json(args.page_json, page_dicts)

        doc_sha = next((page.document_sha256 for page in pages if page.document_sha256), "")
        records: list[dict[str, Any]] = []

        for language, run in sections(pages):
            if language == "mixed":
                logger.warning(
                    "Skipping unresolved mixed-language pages: %s",
                    [page.page for page in run],
                )
                continue

            blocks = to_blocks(run, accept_review_pages=accept_review)
            if not blocks:
                continue

            run_records = flatten(
                parse(blocks, min_share=args.min_share, pages=run),
                include_preamble=True,
            )
            attach_tables_to_records(
                run_records,
                run,
                emit_standalone_table_records=True,
            )

            figures_by_page = {
                page.page: page.figures
                for page in run
                if page.figures
            }

            for record in run_records:
                p_start = int(record.get("page_start", 0))
                p_end = int(record.get("page_end", p_start))
                source_pages = [
                    page for page in run
                    if p_start <= page.page <= p_end
                ]
                review_status = _source_review_for_language(language, source_pages)
                is_ocr = review_status != "native_text"

                record["language"] = language
                record["document_sha256"] = doc_sha
                record["extraction_method"] = "ocr" if is_ocr else "pymupdf_native"
                record["verification_status"] = (
                    "ocr_pending_review" if is_ocr else "native_unreviewed"
                )
                record["source_review"] = review_status

                text_lower = str(record.get("text", "")).casefold()
                if record.get("level") in {"schedule", "schedule_section", "subrule", "clause"} and any(
                    kw in text_lower for kw in ("logo", "symbol", "radura")
                ):
                    linked_figs = _collect_image_figures(p_start, p_end, figures_by_page)
                    if linked_figs:
                        record["figures"] = linked_figs

            records.extend(run_records)

        # Assign deterministic document-order sequence IDs for DB keying: (document_sha256, seq)
        for seq, record in enumerate(records):
            record["seq"] = seq

        _write_json(args.clauses_json, records)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.error("Ingestion failed: %s", exc)
        return 2

    counts = _page_summary(pages)
    rec_counts = _record_summary(records)
    print(f"Pages: {len(pages)} | Page status: {counts}")
    print(f"Page report: {args.page_json}")
    print(f"Parsed records: {len(records)} ({rec_counts}) | Clauses: {args.clauses_json}")

    blocking = [
        page.page for page in pages
        if page.kind in {"ocr_review", "ocr_failed", "mixed_review", "garbled"}
    ]
    if blocking:
        print(f"Blocking pages requiring review/resolution: {blocking}")

    if args.validate:
        val_errs = validate(
            records,
            page_dicts,
            rule_range=expected_rule_range,
            n_schedules=args.expected_schedules,
        )
        if val_errs:
            for err in val_errs:
                print(f"VALIDATION ERROR: {err}")
            return 1
        print("Validation passed cleanly.")

    return 1 if blocking else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())