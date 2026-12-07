"""Route PDF pages to native text, OCR, or visual-asset extraction."""
from __future__ import annotations

import hashlib
import logging
import re
import statistics
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pymupdf

from app.config import Settings, settings
from app.ingestion.blocks import (
    TextBlock,
    content_blocks,
    extract_native_blocks,
    language_of,
    page_language_of,
)
from app.integrations.gemini_ocr import (
    GeminiOCR,
    OCRProviderError,
    native_text_garble,
    tesseract_ocr,
    validate_ocr_text,
)

logger = logging.getLogger(__name__)

Language = Literal["en", "hi", "mixed", "unknown"]
PageKind = Literal[
    "text", "scan", "garbled", "ocr", "ocr_review", "ocr_failed",
    "mixed_review", "blank", "skipped",
]
HindiMode = Literal["ocr", "skip", "native"]
OCRBackend = Literal["gemini", "tesseract"]


@dataclass(slots=True)
class PageInfo:
    page: int
    lang: Language
    kind: PageKind
    text: str = ""
    figures: list[dict] = field(default_factory=list)
    text_blocks: list[TextBlock] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    document_sha256: str = ""
    page_size: list[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "page": self.page,
            "language": self.lang,
            "kind": self.kind,
            "text": self.text,
            "text_blocks": [block.as_dict(self.page) for block in self.text_blocks],
            "figures": self.figures,
            "tables": self.tables,
            "warnings": self.warnings,
            "document_sha256": self.document_sha256,
            "page_size": self.page_size,
        }


def _rect_area(rect: pymupdf.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def _union_area(rects: Iterable[pymupdf.Rect]) -> float:
    """Calculate the exact union area of image rectangles, avoiding double counting."""
    valid = [rect for rect in rects if rect.is_valid and not rect.is_empty and _rect_area(rect) > 0]
    if not valid:
        return 0.0
    x_edges = sorted({value for rect in valid for value in (rect.x0, rect.x1)})
    area = 0.0
    for left, right in zip(x_edges, x_edges[1:]):
        if right <= left:
            continue
        midpoint = (left + right) / 2
        intervals = sorted(
            (rect.y0, rect.y1) for rect in valid if rect.x0 < midpoint < rect.x1
        )
        if not intervals:
            continue
        covered = 0.0
        y_start, y_end = intervals[0]
        for y0, y1 in intervals[1:]:
            if y0 <= y_end:
                y_end = max(y_end, y1)
            else:
                covered += y_end - y_start
                y_start, y_end = y0, y1
        area += (right - left) * (covered + y_end - y_start)
    return area


def _image_rects(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        image_info = page.get_image_info(xrefs=True)
    except TypeError:
        image_info = page.get_image_info()

    rects: list[pymupdf.Rect] = []
    for info in image_info:
        bbox = info.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        rect = pymupdf.Rect(bbox) & page.rect
        if not rect.is_empty and rect.is_valid:
            rects.append(rect)
    return rects


def _legacy_font_names(
    page: pymupdf.Page,
    body_blocks: list[TextBlock] | None = None,
) -> tuple[str, ...]:
    """Return legacy font names used by substantive body text only."""
    try:
        payload = page.get_text("dict")
    except (AttributeError, RuntimeError, TypeError):
        return ()

    body_rects = [
        pymupdf.Rect(block.bbox)
        for block in (body_blocks or [])
        if len(block.bbox) == 4
    ]
    if not body_rects:
        return ()

    names: set[str] = set()
    for block in payload.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if not str(span.get("text", "")).strip():
                    continue
                bbox = span.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                span_rect = pymupdf.Rect(bbox)
                span_area = _rect_area(span_rect)
                if span_area <= 0:
                    continue
                if not any(
                    _rect_area(span_rect & body_rect) / span_area >= 0.50
                    for body_rect in body_rects
                ):
                    continue
                name = str(span.get("font", "")).strip()
                if name:
                    names.add(name)
    return tuple(sorted(names))


def _classify_with_blocks(
    page: pymupdf.Page, blocks: list[TextBlock]
) -> tuple[Language, PageKind, str]:
    text = "\n".join(block.text for block in blocks).strip()
    body_blocks = content_blocks(page.number + 1, blocks)
    body_text = "\n".join(block.text for block in body_blocks).strip()
    page_area = _rect_area(page.rect)
    image_share = _union_area(_image_rects(page)) / page_area if page_area else 0.0

    if len(body_text) < 40 and image_share >= 0.50:
        return "unknown", "scan", text
    if not body_text:
        return "unknown", "blank", ""

    language: Language = page_language_of(body_text)
    body_fonts = _legacy_font_names(page, body_blocks)
    garbled, likely_hindi = native_text_garble(body_text, body_fonts)
    if garbled:
        resolved_language: Language = (
            language
            if language in {"en", "hi", "mixed"}
            else ("hi" if likely_hindi else "unknown")
        )
        return resolved_language, "garbled", text
    return language, "text", text


def classify(page: pymupdf.Page) -> tuple[Language, PageKind, str]:
    """Return (language, kind, native_text) for one PDF page."""
    return _classify_with_blocks(page, extract_native_blocks(page))


def _safe_stem(stem: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return safe or "document"


def _bbox_iou(first: pymupdf.Rect, second: pymupdf.Rect) -> float:
    intersection = first & second
    overlap = _rect_area(intersection)
    union = _rect_area(first) + _rect_area(second) - overlap
    return overlap / union if union > 0 else 0.0


def _deduplicate_rectangles(
    candidates: list[tuple[pymupdf.Rect, str]], threshold: float = 0.92
) -> list[tuple[pymupdf.Rect, str]]:
    """Drop near-identical crops; never union rectangles (which can grow across a page)."""
    result: list[tuple[pymupdf.Rect, str]] = []
    for rect, source in sorted(candidates, key=lambda item: _rect_area(item[0]), reverse=True):
        if any(_bbox_iou(rect, existing) >= threshold for existing, _ in result):
            continue
        result.append((rect, source))
    return result


def _render_png(
    page: pymupdf.Page,
    *,
    dpi: int,
    max_pixels: int,
    clip: pymupdf.Rect | None = None,
) -> bytes:
    """Render within a strict pixel budget, scaling below 72 DPI if necessary."""
    if dpi < 1 or max_pixels < 1:
        raise ValueError("dpi and max_pixels must be positive")

    rect = (clip or page.rect) & page.rect
    if rect.is_empty or not rect.is_valid:
        raise ValueError("Cannot render an empty or invalid page region")

    width_points = max(rect.width, 0.01)
    height_points = max(rect.height, 0.01)
    desired_scale = dpi / 72.0
    max_scale = (max_pixels / (width_points * height_points)) ** 0.5
    safe_max_scale = max_scale * 0.99
    scale = min(desired_scale, safe_max_scale)
    if scale < desired_scale:
        logger.warning(
            "PDF page %d rendered below requested DPI to respect the %d-pixel limit",
            page.number + 1,
            max_pixels,
        )
    if scale <= 0:
        raise ValueError("Page region is too large to render safely")

    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(scale, scale),
        clip=rect,
        alpha=False,
    )
    if pixmap.width * pixmap.height > max_pixels:
        raise RuntimeError("Rendered page exceeded the configured pixel budget")
    return pixmap.tobytes("png")


def render_png(
    page: pymupdf.Page,
    dpi: int = 300,
    max_pixels: int | None = None,
    *,
    clip: pymupdf.Rect | None = None,
) -> bytes:
    return _render_png(
        page,
        dpi=dpi,
        max_pixels=max_pixels or settings.max_render_pixels,
        clip=clip,
    )


def extract_figures(
    page: pymupdf.Page,
    out_dir: Path,
    *,
    dpi: int = 200,
    max_pixels: int | None = None,
    min_size_pt: float = 8.0,
) -> list[dict]:
    """Save embedded images and vector drawing clusters as bounded PNG crops."""
    max_pixels = max_pixels or settings.max_render_pixels
    page_rect = page.rect
    page_area = _rect_area(page_rect)
    candidates: list[tuple[pymupdf.Rect, str]] = []

    for rect in _image_rects(page):
        if rect.width >= min_size_pt and rect.height >= min_size_pt:
            if _rect_area(rect) < 0.60 * page_area:
                candidates.append((rect, "image"))

    cluster_drawings = getattr(page, "cluster_drawings", None)
    if callable(cluster_drawings):
        try:
            for raw_rect in cluster_drawings():
                rect = pymupdf.Rect(raw_rect) & page_rect
                if (
                    rect.is_valid
                    and not rect.is_empty
                    and rect.width >= min_size_pt
                    and rect.height >= min_size_pt
                    and _rect_area(rect) < 0.70 * page_area
                ):
                    candidates.append((rect, "drawing"))
        except (RuntimeError, ValueError) as exc:
            logger.warning("Vector figure detection failed on PDF page %d: %s", page.number + 1, exc)

    if not candidates:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: list[dict] = []
    for rect, source in _deduplicate_rectangles(candidates):
        bbox = [round(value, 2) for value in rect]
        identity = hashlib.sha256(f"{page.number + 1}:{bbox}:{source}".encode()).hexdigest()[:12]
        target = out_dir / f"page_{page.number + 1:04d}_{identity}.png"
        try:
            image = _render_png(page, dpi=dpi, max_pixels=max_pixels, clip=rect)
            target.write_bytes(image)
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Could not render figure on PDF page %d: %s", page.number + 1, exc)
            continue
        figures.append(
            {
                "page": page.number + 1,
                "bbox": bbox,
                "path": str(target),
                "source": source,
                "sha256": hashlib.sha256(image).hexdigest(),
            }
        )
    return figures


def _normalize_table_rows(rows: Iterable[Iterable[object]]) -> list[list[str | None]]:
    """Normalize cell whitespace without deleting meaningful blank cells."""
    def clean_cell(cell: object) -> str | None:
        if cell is None:
            return None
        lines = [" ".join(line.split()) for line in str(cell).splitlines()]
        value = "\n".join(line for line in lines if line).strip()
        return value or None

    normalized = [[clean_cell(cell) for cell in row] for row in rows]
    normalized = [row for row in normalized if any(cell is not None for cell in row)]
    if not normalized:
        return []

    width = max(len(row) for row in normalized)
    rectangular = [row + [None] * (width - len(row)) for row in normalized]
    keep = [index for index in range(width) if any(row[index] is not None for row in rectangular)]
    return [[row[index] for index in keep] for row in rectangular]


def _extract_cell_text_from_words(
    page: pymupdf.Page,
    cell_bbox: object,
    *,
    inset: float = 0.35,
) -> str | None:
    """Rebuild one table cell from positioned words rather than clipped text spans."""
    if cell_bbox is None:
        return None
    try:
        rect = pymupdf.Rect(cell_bbox)
    except (TypeError, ValueError):
        return None
    if rect.is_empty or not rect.is_valid:
        return None

    margin_x = min(inset, max(rect.width * 0.01, 0.0))
    margin_y = min(inset, max(rect.height * 0.01, 0.0))
    clip = pymupdf.Rect(
        rect.x0 + margin_x,
        rect.y0 + margin_y,
        rect.x1 - margin_x,
        rect.y1 - margin_y,
    )
    if clip.is_empty:
        clip = rect

    try:
        words = page.get_text("words", clip=clip, sort=True)
    except (RuntimeError, ValueError, TypeError):
        return None

    positioned: list[tuple[float, float, float, float, str]] = []
    for word in words:
        if len(word) < 5:
            continue
        try:
            x0, y0, x1, y1 = map(float, word[:4])
        except (TypeError, ValueError):
            continue
        value = str(word[4]).strip()
        if value:
            positioned.append(((y0 + y1) / 2, x0, x1, max(y1 - y0, 0.0), value))

    if not positioned:
        return None

    line_groups: list[dict[str, object]] = []
    for center_y, x0, x1, word_height, value in sorted(
        positioned, key=lambda item: (item[0], item[1])
    ):
        target = None
        for group in line_groups:
            centers = group["centers"]
            heights = group["heights"]
            assert isinstance(centers, list) and isinstance(heights, list)
            group_center = sum(centers) / len(centers)
            typical_height = sum(heights) / len(heights) if heights else word_height
            tolerance = max(2.0, typical_height * 0.30)
            if abs(center_y - group_center) <= tolerance:
                target = group
                break
        if target is None:
            target = {"centers": [], "heights": [], "words": []}
            line_groups.append(target)

        centers = target["centers"]
        heights = target["heights"]
        group_words = target["words"]
        assert isinstance(centers, list) and isinstance(heights, list) and isinstance(group_words, list)
        centers.append(center_y)
        heights.append(word_height)
        group_words.append((x0, x1, value))

    output_lines: list[tuple[float, str]] = []
    for group in line_groups:
        centers = group["centers"]
        group_words = group["words"]
        assert isinstance(centers, list) and isinstance(group_words, list)
        line = " ".join(
            item[2] for item in sorted(group_words, key=lambda item: item[0])
        )
        if line.strip():
            output_lines.append((sum(centers) / len(centers), line))

    text = "\n".join(line for _, line in sorted(output_lines)).strip()
    return text or None


def _extract_table_rows_from_cells(
    page: pymupdf.Page,
    table: object,
    fallback_rows: Iterable[Iterable[object]],
) -> list[list[str | None]]:
    """Prefer geometry-reconstructed cells, falling back cell-by-cell to PyMuPDF."""
    fallback = [list(row) for row in (fallback_rows or [])]
    table_rows = getattr(table, "rows", None)
    if not table_rows:
        return _normalize_table_rows(fallback)

    rebuilt: list[list[object | None]] = []
    try:
        for row_index, row in enumerate(table_rows):
            cells = getattr(row, "cells", None)
            if cells is None:
                return _normalize_table_rows(fallback)
            fallback_row = fallback[row_index] if row_index < len(fallback) else []
            values: list[object | None] = []
            for column_index, cell in enumerate(cells):
                cell_text = _extract_cell_text_from_words(page, cell)
                if cell_text is None and column_index < len(fallback_row):
                    cell_text = fallback_row[column_index]
                values.append(cell_text)
            rebuilt.append(values)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return _normalize_table_rows(fallback)

    if not rebuilt:
        return _normalize_table_rows(fallback)
    return _normalize_table_rows(rebuilt)


def _looks_like_enumerated_prose(rows: list[list[str | None]]) -> bool:
    """Reject text-strategy pseudo-tables made from numbered legal paragraphs."""
    first_cells = [row[0].strip() for row in rows if row and row[0]]
    if len(first_cells) < 3:
        return False

    marker_types = set()
    marker_count = 0
    for cell in first_cells:
        if re.fullmatch(r"\d{1,3}[A-Z]?\.", cell, re.IGNORECASE):
            marker_types.add("rule")
            marker_count += 1
        elif re.fullmatch(r"\(\d{1,3}[A-Z]?\)", cell, re.IGNORECASE):
            marker_types.add("subrule")
            marker_count += 1
        elif re.fullmatch(r"\((?:[a-z]{1,2}|[\u0915-\u0939])\)", cell, re.IGNORECASE):
            marker_types.add("clause")
            marker_count += 1

    return marker_count / len(first_cells) >= 0.75 and len(marker_types) >= 2


def _looks_like_structured_text_table(rows: list[list[str | None]]) -> bool:
    """Keep only coherent multi-row candidates from PyMuPDF's text strategy."""
    if len(rows) < 12:
        return False

    nonempty_counts: list[int] = []
    substantial_cell_counts: list[int] = []
    row_char_counts: list[int] = []
    for row in rows:
        cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
        nonempty_counts.append(len(cells))
        substantial_cell_counts.append(sum(len(cell) >= 5 for cell in cells))
        row_char_counts.append(sum(len(cell) for cell in cells))

    row_count = len(rows)
    multiple_cells = sum(count >= 2 for count in nonempty_counts) / row_count
    substantial_rows = sum(count >= 2 for count in substantial_cell_counts) / row_count
    median_cells = statistics.median(nonempty_counts)
    median_row_chars = statistics.median(row_char_counts)
    max_columns = max(map(len, rows), default=0)

    return (
        max_columns <= 7
        and 2 <= median_cells <= 5
        and multiple_cells >= 0.75
        and substantial_rows >= 0.70
        and median_row_chars >= 25
    )


_LIST_MARKER_RE = re.compile(r"^\(\s*[A-Za-z0-9]{1,4}\s*\)\s*\S")


def _looks_like_marker_list(rows: list[list[str | None]]) -> bool:
    """Reject lettered lists such as '(C) Erythritol | 0kcal/g' mistaken for a table."""
    first = [row[0] for row in rows if row and row[0]]
    return len(first) >= 3 and all(_LIST_MARKER_RE.match(cell) for cell in first)


def extract_tables(page: pymupdf.Page, *, text_strategy: bool = False) -> list[dict]:
    """Extract ruled digital tables; image-only tables are handled by OCR separately."""
    find_tables = getattr(page, "find_tables", None)
    if not callable(find_tables):
        return []

    tables: list[dict] = []
    seen: list[pymupdf.Rect] = []
    for strategy in (("lines", "text") if text_strategy else ("lines",)):
        try:
            found = find_tables(strategy=strategy)
        except (RuntimeError, ValueError, TypeError):
            continue
        for table in getattr(found, "tables", []):
            try:
                rect = pymupdf.Rect(table.bbox) & page.rect
                raw_rows = table.extract() or []
                rows = _extract_table_rows_from_cells(page, table, raw_rows)
            except (AttributeError, RuntimeError, ValueError, TypeError):
                continue
            if rect.is_empty or len(rows) < 2 or max(map(len, rows), default=0) < 2:
                continue
            if _looks_like_marker_list(rows):
                continue
            if strategy == "text":
                candidate_text = " ".join(
                    str(cell) for row in rows for cell in row if cell is not None
                )
                if (
                    rect.width < page.rect.width * 0.35
                    or _looks_like_enumerated_prose(rows)
                    or not _looks_like_structured_text_table(rows)
                    or page_language_of(candidate_text) == "mixed"
                ):
                    continue
            if any(_bbox_iou(rect, existing) >= 0.90 for existing in seen):
                continue
            seen.append(rect)
            tables.append(
                {
                    "page": page.number + 1,
                    "bbox": [round(value, 2) for value in rect],
                    "rows": rows,
                    "source": f"pymupdf:{strategy}",
                }
            )
    return tables


_OCR_FURNITURE_RE = re.compile(
    r"^(?:"
    r"(?:\d+\s+)?THE\s+GAZETTE\s+OF\s+INDIA\s*:?\s*EXTRAORDINARY.*"
    r"|\[?\s*PART\s+[IVX]+[\s—–-]+SEC\.?.*"
    r"|\[?\s*भाग\s+[IVX0-9]+[\s—–-]+खण्ड.*"
    r"|भारत\s+का\s+राजपत्र\s*:?\s*असाधारण.*"
    r"|\d{3,4}\s+G[I1l]/\d{2,4}(?:[\s—–-]+\d+)?"
    r")$",
    re.IGNORECASE,
)

_MD_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?(\s*\|\s*:?-{3,}:?)+\s*\|?\s*$")


def _delatex(text: str) -> str:
    """Convert simple Gemini OCR LaTeX expressions (e.g. $100\\text{ cm}^2$) to plain text."""
    text = re.sub(r"\$(.+?)\$", r"\1", text)
    text = re.sub(r"\\text\{([^}]*)\}", r"\1", text)
    text = re.sub(r"\^\{?2\}?", "²", text)
    text = re.sub(r"\^\{?3\}?", "³", text)
    return text.replace("\\", "")


def _clean_ocr_prose(text: str) -> str:
    """Strip Markdown bold (including multi-line), LaTeX, and Gazette running headers/footers."""
    text = _delatex(text.replace("**", ""))
    lines = text.splitlines()
    cleaned: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if _OCR_FURNITURE_RE.match(stripped):
            continue
        if re.fullmatch(r"\(?\d{1,3}\)?", stripped) and (i < 4 or i >= len(lines) - 3):
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def _join_wrapped_md_rows(text: str) -> str:
    """Rejoin multi-line OCR Markdown table rows and normalize unpiped header/data rows."""
    lines = text.splitlines()
    out: list[str] = []
    buf: str | None = None

    for i, line in enumerate(lines):
        s = line.strip()
        if buf is not None:
            buf = f"{buf} {s}".strip()
            if s.endswith("|"):
                out.append(buf)
                buf = None
            continue

        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        in_table = bool(out) and out[-1].startswith("|") and out[-1].endswith("|")

        if (
            s.count("|") >= 2
            and not s.startswith("|")
            and (_MD_SEP_RE.match(nxt) or nxt.startswith("|") or nxt.count("|") >= 2)
        ):
            s = f"| {s} |"
        elif _MD_SEP_RE.match(s) and not s.startswith("|"):
            s = f"| {s} |"
        elif in_table and s.count("|") >= 2 and not s.startswith("|"):
            s = f"| {s} |"

        if s.startswith("|") and not s.endswith("|"):
            buf = s
            continue

        out.append(s if s.startswith("|") else line)

    if buf is not None:
        out.append(buf if buf.endswith("|") else f"{buf} |")
    return "\n".join(out)


def _split_markdown_tables(text: str, page_number: int) -> tuple[str, list[dict]]:
    text = _join_wrapped_md_rows(text)
    prose: list[str] = []
    tables: list[dict] = []
    current: list[list[str]] = []

    def clean_md_cell(cell: str) -> str:
        return _delatex(re.sub(r"\s*<br\s*/?>\s*", " ", cell)).strip()

    def flush() -> None:
        nonlocal current
        rows = [
            row for row in current
            if not all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in row)
        ]
        if len(rows) >= 2 and max(map(len, rows), default=0) >= 2:
            table_idx = len(tables)
            tables.append(
                {"page": page_number, "bbox": None, "rows": rows, "source": "ocr:markdown"}
            )
            prose.append(f"[[TABLE:{page_number}:{table_idx}]]")
        else:
            prose.extend(" | ".join(row) for row in current)
        current = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 3:
            current.append([clean_md_cell(cell) for cell in stripped.strip("|").split("|")])
        else:
            if current:
                flush()
            prose.append(line)
    if current:
        flush()
    return _clean_ocr_prose("\n".join(prose)), tables


def _table_overlap(block: TextBlock, tables: list[dict]) -> bool:
    """Return true only for blocks covered by a ruled, high-confidence table."""
    block_rect = pymupdf.Rect(block.bbox)
    block_area = _rect_area(block_rect)
    if not block_area:
        return False
    for table in tables:
        if table.get("source") != "pymupdf:lines":
            continue
        bbox = table.get("bbox")
        if bbox and _rect_area(block_rect & pymupdf.Rect(bbox)) / block_area >= 0.60:
            return True
    return False


def _save_ocr_diagnostic(asset_root: Path, page_number: int, raw_text: str) -> Path:
    folder = asset_root / "ocr_review"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"page_{page_number:04d}_raw.txt"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(raw_text, encoding="utf-8")
    temporary.replace(target)
    return target


def _load_reviewed_override(asset_root: Path, page_number: int) -> Path | None:
    """Return path to a human-verified OCR override file if present."""
    candidate = asset_root / "ocr_review" / f"page_{page_number:04d}_reviewed.txt"
    return candidate if candidate.is_file() else None


def _ocr_callable(backend: OCRBackend, config: Settings) -> Callable[[bytes], str]:
    if backend == "gemini":
        return GeminiOCR(config)
    if backend == "tesseract":
        return tesseract_ocr
    raise ValueError(f"Unsupported OCR backend: {backend!r}")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _hindi_ocr_clip(
    page: pymupdf.Page,
    blocks: list[TextBlock],
    *,
    require_separate_english: bool = False,
) -> pymupdf.Rect | None:
    """Build a vertical crop containing the Hindi body, excluding English editions."""
    body_blocks = content_blocks(page.number + 1, blocks)
    hindi_blocks = [block for block in body_blocks if block.language == "hi"]
    english_blocks = [block for block in body_blocks if block.language == "en"]
    if not hindi_blocks:
        return None

    hindi_top = min(block.bbox[1] for block in hindi_blocks)
    hindi_bottom = max(block.bbox[3] for block in hindi_blocks)
    top = hindi_top
    bottom = hindi_bottom

    if english_blocks:
        english_top = min(block.bbox[1] for block in english_blocks)
        english_bottom = max(block.bbox[3] for block in english_blocks)
        if hindi_bottom < english_top:
            bottom = min(hindi_bottom, english_top - 4.0)
        elif english_bottom < hindi_top:
            top = max(hindi_top, english_bottom + 4.0)
        elif require_separate_english:
            return None

    if require_separate_english and not english_blocks:
        return None

    margin = 6.0
    clip = pymupdf.Rect(
        page.rect.x0,
        max(page.rect.y0, top - margin),
        page.rect.x1,
        min(page.rect.y1, bottom + margin),
    )
    if clip.is_empty or not clip.is_valid or clip.height < 24.0:
        return None
    return clip


def read_pdf(
    path: str | Path,
    asset_dir: str | Path | None = None,
    *,
    hindi_mode: HindiMode = "ocr",
    ocr_backend: OCRBackend = "gemini",
    ocr: Callable[[bytes], str] | None = None,
    page_range: tuple[int, int] | None = None,
    skip_pages: set[int] | None = None,
    accept_review_pages: set[int] | None = None,
    config: Settings = settings,
) -> list[PageInfo]:
    """Read a PDF and return page records. OCR output needing review is retained, not parsed."""
    if hindi_mode not in {"ocr", "skip", "native"}:
        raise ValueError(f"Invalid hindi_mode: {hindi_mode!r}")
    if ocr_backend not in {"gemini", "tesseract"}:
        raise ValueError(f"Invalid OCR backend: {ocr_backend!r}")

    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    try:
        document_hash = _file_sha256(pdf_path)
        document = pymupdf.open(pdf_path)
    except Exception as exc:
        logger.exception("Unable to open or hash input PDF")
        raise RuntimeError("Unable to open the input PDF. Check that it is a valid, readable PDF.") from exc

    asset_base = Path(asset_dir) if asset_dir is not None else config.asset_dir
    asset_root = asset_base / f"{_safe_stem(pdf_path.stem)}_{document_hash[:12]}"
    ocr_call = ocr
    pages: list[PageInfo] = []
    ocr_pages_used = 0
    explicit_skip = skip_pages or set()
    accepted_review = accept_review_pages or set()

    with document:
        if document.is_encrypted and not document.authenticate(""):
            raise RuntimeError("PDF is password-protected and cannot be opened without a password.")
        if len(document) > config.max_pdf_pages:
            raise RuntimeError(
                f"PDF exceeds configured page limit ({len(document)} > {config.max_pdf_pages})."
            )

        def finish_page(page_info: PageInfo, pdf_page: pymupdf.Page) -> None:
            if page_info.kind not in {"skipped", "blank"}:
                try:
                    page_info.tables.extend(extract_tables(pdf_page))
                    page_info.figures = extract_figures(
                        pdf_page,
                        asset_root,
                        dpi=config.figure_dpi,
                        max_pixels=config.max_render_pixels,
                    )
                except (OSError, RuntimeError, ValueError) as exc:
                    logger.warning("Visual extraction failed on PDF page %d: %s", page_info.page, exc)
                for asset in page_info.figures:
                    asset["document_sha256"] = document_hash
                for table in page_info.tables:
                    table["document_sha256"] = document_hash
            pages.append(page_info)

        for pdf_page in document:
            page_number = pdf_page.number + 1
            if page_range is not None and not (page_range[0] <= page_number <= page_range[1]):
                continue
            page_size = [round(pdf_page.rect.width, 2), round(pdf_page.rect.height, 2)]

            if page_number in explicit_skip:
                page_info = PageInfo(
                    page=page_number,
                    lang="unknown",
                    kind="skipped",
                    text="",
                    warnings=["Page skipped by explicit configuration."],
                    document_sha256=document_hash,
                    page_size=page_size,
                )
                finish_page(page_info, pdf_page)
                continue

            text_blocks = extract_native_blocks(pdf_page)
            native_text = "\n".join(block.text for block in text_blocks).strip()
            language, kind, _ = _classify_with_blocks(pdf_page, text_blocks)
            page_info = PageInfo(
                page=page_number,
                lang=language,
                kind=kind,
                text=native_text,
                text_blocks=text_blocks,
                document_sha256=document_hash,
                page_size=page_size,
            )

            if kind == "blank":
                finish_page(page_info, pdf_page)
                continue

            if language == "hi" and hindi_mode == "skip":
                page_info.text = ""
                page_info.text_blocks.clear()
                page_info.kind = "skipped"
                page_info.warnings.append("Hindi page skipped by explicit configuration.")
                finish_page(page_info, pdf_page)
                continue

            if language == "mixed" and hindi_mode == "skip":
                english_blocks = [
                    block for block in content_blocks(page_number, text_blocks)
                    if block.language == "en"
                ]
                if english_blocks:
                    page_info.text_blocks = english_blocks
                    page_info.text = "\n".join(block.text for block in english_blocks)
                    page_info.lang = "en"
                    page_info.kind = "text"
                    page_info.warnings.append("Hindi blocks omitted by explicit skip configuration.")
                else:
                    page_info.kind = "mixed_review"
                    page_info.text = native_text
                    page_info.warnings.append(
                        "Mixed-language page could not be safely separated; excluded from parsing."
                    )
                finish_page(page_info, pdf_page)
                continue

            force_hindi_ocr = hindi_mode == "ocr" and language == "hi"
            force_mixed_hindi_ocr = hindi_mode == "ocr" and language == "mixed"
            needs_ocr = kind in {"scan", "garbled"} or force_hindi_ocr or force_mixed_hindi_ocr
            ocr_clip: pymupdf.Rect | None = None

            if force_hindi_ocr or force_mixed_hindi_ocr:
                ocr_clip = _hindi_ocr_clip(
                    pdf_page,
                    text_blocks,
                    require_separate_english=force_mixed_hindi_ocr,
                )
                if force_mixed_hindi_ocr and ocr_clip is None:
                    page_info.kind = "mixed_review"
                    page_info.warnings.append(
                        "Hindi and English regions could not be separated safely for OCR; page excluded from hierarchy parsing."
                    )
                    finish_page(page_info, pdf_page)
                    continue

            reviewed_override = _load_reviewed_override(asset_root, page_number) if needs_ocr else None

            if needs_ocr and hindi_mode != "native" and reviewed_override is None:
                if ocr_pages_used >= config.max_ocr_pages_per_run:
                    page_info.kind = "ocr_failed"
                    page_info.text = ""
                    page_info.text_blocks.clear()
                    page_info.warnings.append(
                        "Per-run OCR page budget reached; increase MAX_OCR_PAGES_PER_RUN after review."
                    )
                    finish_page(page_info, pdf_page)
                    continue
                ocr_pages_used += 1

            if kind == "garbled" and hindi_mode == "native":
                page_info.kind = "ocr_failed"
                page_info.text = ""
                page_info.text_blocks.clear()
                page_info.warnings.append(
                    "Native text layer is garbled and OCR is disabled; page excluded from parsing."
                )
            if needs_ocr and hindi_mode != "native":
                if reviewed_override is not None:
                    raw_text = reviewed_override.read_text(encoding="utf-8").strip()
                else:
                    try:
                        if ocr_call is None:
                            ocr_call = _ocr_callable(ocr_backend, config)
                        image = render_png(
                            pdf_page,
                            dpi=config.ocr_dpi,
                            max_pixels=config.max_render_pixels,
                            clip=ocr_clip,
                        )
                        raw_text = ocr_call(image).strip()
                    except OCRProviderError as exc:
                        page_info.kind = "ocr_failed"
                        page_info.text = ""
                        page_info.text_blocks.clear()
                        page_info.warnings.append(str(exc))
                        finish_page(page_info, pdf_page)
                        continue
                    except Exception:
                        logger.exception("OCR failed for PDF page %d", page_number)
                        page_info.kind = "ocr_failed"
                        page_info.text = ""
                        page_info.text_blocks.clear()
                        page_info.warnings.append("OCR failed. Check application logs for details.")
                        finish_page(page_info, pdf_page)
                        continue

                validation = validate_ocr_text(raw_text)
                if validation.status == "reject":
                    raw_path = _save_ocr_diagnostic(asset_root, page_number, raw_text)
                    page_info.kind = "ocr_failed"
                    page_info.text = ""
                    page_info.text_blocks.clear()
                    page_info.warnings.extend(validation.issues)
                    page_info.warnings.append(f"Rejected transcription saved for review: {raw_path}")
                    finish_page(page_info, pdf_page)
                    continue

                detected_language = page_language_of(validation.text)
                if hindi_mode == "skip" and detected_language == "hi":
                    page_info.text = ""
                    page_info.text_blocks.clear()
                    page_info.lang = "hi"
                    page_info.kind = "skipped"
                    page_info.warnings.append(
                        "Scanned Hindi page skipped by explicit configuration."
                    )
                    finish_page(page_info, pdf_page)
                    continue

                expected_hindi = force_hindi_ocr or force_mixed_hindi_ocr
                if expected_hindi and detected_language != "hi":
                    raw_path = _save_ocr_diagnostic(asset_root, page_number, raw_text)
                    page_info.kind = "ocr_review"
                    page_info.text = validation.text
                    page_info.text_blocks.clear()
                    page_info.warnings.append(
                        "Hindi source region did not produce a confidently Hindi transcription."
                    )
                    page_info.warnings.extend(validation.issues)
                    page_info.warnings.append(f"Transcription saved for review: {raw_path}")
                    finish_page(page_info, pdf_page)
                    continue
                if detected_language == "mixed":
                    raw_path = _save_ocr_diagnostic(asset_root, page_number, raw_text)
                    page_info.kind = "mixed_review"
                    page_info.lang = "mixed"
                    page_info.text = validation.text
                    page_info.text_blocks.clear()
                    page_info.warnings.append(
                        "OCR returned mixed-language text without reliable block boundaries; excluded from hierarchy parsing."
                    )
                    page_info.warnings.append(f"Transcription saved for review: {raw_path}")
                    finish_page(page_info, pdf_page)
                    continue
                if (
                    (validation.status == "warn" or "[ILLEGIBLE]" in validation.text)
                    and page_number not in accepted_review
                    and reviewed_override is None
                ):
                    raw_path = _save_ocr_diagnostic(asset_root, page_number, raw_text)
                    page_info.kind = "ocr_review"
                    page_info.lang = detected_language
                    page_info.text = validation.text
                    page_info.text_blocks.clear()
                    page_info.warnings.extend(validation.issues)
                    page_info.warnings.append(f"Transcription requires human review: {raw_path}")
                    finish_page(page_info, pdf_page)
                    continue
                if detected_language == "unknown":
                    raw_path = _save_ocr_diagnostic(asset_root, page_number, raw_text)
                    page_info.kind = "ocr_review"
                    page_info.text = validation.text
                    page_info.text_blocks.clear()
                    page_info.warnings.append(
                        "OCR language could not be identified confidently; excluded from hierarchy parsing."
                    )
                    page_info.warnings.append(f"Transcription saved for review: {raw_path}")
                    finish_page(page_info, pdf_page)
                    continue

                prose, ocr_tables = _split_markdown_tables(validation.text, page_number)
                ocr_block = TextBlock(
                    text=prose,
                    bbox=list(ocr_clip) if ocr_clip is not None else [0.0, 0.0, *page_size],
                    page_size=page_size,
                    source=(
                        "ocr:reviewed_override"
                        if reviewed_override is not None
                        else f"ocr:{ocr_backend if ocr is None else 'custom'}"
                    ),
                    language=detected_language,
                )

                if force_mixed_hindi_ocr:
                    english_blocks = [
                        block for block in content_blocks(page_number, text_blocks)
                        if block.language == "en"
                    ]
                    page_info.text_blocks = [ocr_block, *english_blocks]
                    page_info.lang = "mixed"
                elif force_hindi_ocr:
                    other_blocks = [
                        block for block in content_blocks(page_number, text_blocks)
                        if block.language != "hi"
                        and not _table_overlap(block, page_info.tables)
                        and not _rect_area(pymupdf.Rect(block.bbox) & ocr_clip)
                    ] if ocr_clip is not None else []
                    page_info.text_blocks = [ocr_block, *other_blocks]
                    page_info.lang = "hi"
                else:
                    page_info.text_blocks = [ocr_block] if prose else []
                    page_info.lang = detected_language

                page_info.text_blocks.sort(key=lambda block: block.bbox[1])
                page_info.text = "\n".join(block.text for block in page_info.text_blocks if block.text.strip())
                page_info.kind = "ocr"
                page_info.tables.extend(ocr_tables)
                if reviewed_override is not None:
                    page_info.warnings.append(
                        f"Loaded from human-reviewed transcription override: {reviewed_override}"
                    )
                else:
                    page_info.warnings.append(
                        "OCR text is a transcription candidate; verify against the source page before legal approval."
                    )
                if expected_hindi:
                    page_info.warnings.append(
                        "Hindi pages use OCR because the embedded text layer may not preserve the printed Hindi wording."
                    )

            finish_page(page_info, pdf_page)

    return pages


def sections(pages: Iterable[PageInfo]) -> list[tuple[Language, list[PageInfo]]]:
    """Group adjacent pages by language; split only clearly separated native blocks."""
    runs: list[tuple[Language, list[PageInfo]]] = []

    def append(language: Language, page: PageInfo) -> None:
        if runs and runs[-1][0] == language:
            runs[-1][1].append(page)
        else:
            runs.append((language, [page]))

    for page in pages:
        if not page.text.strip() or page.kind in {"blank", "skipped", "ocr_failed"}:
            continue

        page_blocks = content_blocks(page.page, page.text_blocks)
        if page.lang == "mixed":
            english = [block for block in page_blocks if block.language == "en"]
            hindi = [block for block in page_blocks if block.language == "hi"]
            other = [
                block for block in page_blocks
                if block.language not in {"en", "hi"}
                and any(char.isalpha() for char in block.text)
            ]
            if english and hindi and not other:
                segments = [("en", english), ("hi", hindi)]
                segments.sort(
                    key=lambda item: min(block.bbox[1] for block in item[1])
                )
                for language, blocks in segments:
                    split_page = PageInfo(
                        page=page.page,
                        lang=language,
                        kind=page.kind,
                        text="\n".join(block.text for block in blocks),
                        text_blocks=blocks,
                        figures=page.figures,
                        tables=page.tables,
                        warnings=list(page.warnings),
                        document_sha256=page.document_sha256,
                        page_size=page.page_size,
                    )
                    append(language, split_page)  # type: ignore[arg-type]
                continue
            append("mixed", page)
            continue

        append(page.lang, page)
    return runs


def to_blocks(
    run_pages: Iterable[PageInfo],
    *,
    include_review: bool = False,
    accept_review_pages: set[int] | None = None,
    emit_gaps: bool = False,
) -> list[dict]:
    """Adapt pages to hierarchy.parse(); mixed/review pages are excluded by default."""
    result: list[dict] = []
    excluded = {"blank", "skipped", "garbled", "ocr_failed", "mixed_review"}
    if not include_review:
        excluded.add("ocr_review")
    accepted = accept_review_pages or set()

    for page in run_pages:
        is_excluded = page.kind in excluded and not (
            page.kind == "ocr_review" and page.page in accepted
        )
        if is_excluded or page.lang not in {"en", "hi"}:
            if emit_gaps and page.kind in {"ocr_review", "ocr_failed", "mixed_review", "garbled"}:
                result.append(
                    {
                        "text": f"[[PAGE_GAP:{page.page}]]",
                        "page": page.page,
                        "page_size": page.page_size,
                        "gap": True,
                    }
                )
            continue
        page_blocks = content_blocks(page.page, page.text_blocks)
        if page_blocks:
            result.extend(
                block.as_dict(page.page)
                for block in page_blocks
                if block.text.strip()
                and block.language in {page.lang, "unknown", "mixed"}
                and any(char.isalpha() for char in block.text)
                and not _table_overlap(block, page.tables)
            )
        elif page.text.strip():
            result.append({"text": page.text, "page": page.page, "page_size": page.page_size})
    return result