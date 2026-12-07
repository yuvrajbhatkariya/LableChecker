"""Tables and figure crops from a PDF page (native digital content only)."""
from __future__ import annotations

import hashlib
import logging
import re
import statistics
from collections.abc import Iterable
from pathlib import Path

import pymupdf

from app.ingestion.blocks import page_language_of
from app.ingestion.geometry import bbox_iou, rect_area, union_area

logger = logging.getLogger(__name__)


def _image_rects(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        image_info = page.get_image_info(xrefs=True)
    except TypeError:  # Older supported PyMuPDF versions.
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


def _deduplicate_rectangles(
    candidates: list[tuple[pymupdf.Rect, str]], threshold: float = 0.92
) -> list[tuple[pymupdf.Rect, str]]:
    """Drop near-identical crops; never union rectangles (which can grow across a page)."""
    result: list[tuple[pymupdf.Rect, str]] = []
    for rect, source in sorted(candidates, key=lambda item: rect_area(item[0]), reverse=True):
        if any(bbox_iou(rect, existing) >= threshold for existing, _ in result):
            continue
        result.append((rect, source))
    return result


def render_png(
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
    # Raster dimensions are rounded to integer pixels by MuPDF. Leave a small
    # margin below the mathematical area limit so rounding cannot exceed the
    # configured budget by a few pixels.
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


def extract_figures(
    page: pymupdf.Page,
    out_dir: Path,
    *,
    dpi: int = 200,
    max_pixels: int,
    min_size_pt: float = 8.0,
) -> list[dict]:
    """Save embedded images and vector drawing clusters as bounded PNG crops."""
    page_rect = page.rect
    page_area = rect_area(page_rect)
    candidates: list[tuple[pymupdf.Rect, str]] = []

    for rect in _image_rects(page):
        if rect.width >= min_size_pt and rect.height >= min_size_pt:
            if rect_area(rect) < 0.60 * page_area:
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
                    and rect_area(rect) < 0.70 * page_area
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
            image = render_png(page, dpi=dpi, max_pixels=max_pixels, clip=rect)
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
    normalized = [
        [None if cell is None else " ".join(str(cell).split()) or None for cell in row]
        for row in rows
    ]
    normalized = [row for row in normalized if any(cell is not None for cell in row)]
    if not normalized:
        return []

    width = max(len(row) for row in normalized)
    rectangular = [row + [None] * (width - len(row)) for row in normalized]
    keep = [index for index in range(width) if any(row[index] is not None for row in rectangular)]
    return [[row[index] for index in keep] for row in rectangular]


def _looks_like_enumerated_prose(rows: list[list[str | None]]) -> bool:
    """Reject text-strategy pseudo-tables made from numbered legal paragraphs.

    PyMuPDF's text strategy can mistake two-column-looking text blocks for tables,
    especially when each paragraph starts with 1., (1), (a), etc. Only apply this
    conservative filter to the text strategy; ruled tables are handled separately.
    """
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
    """Keep only coherent multi-row candidates from PyMuPDF's text strategy.

    Text-mode detection often fragments every line of a full Gazette page into
    many tiny pseudo-cells. Real tabular candidates have a bounded column count,
    several rows with multiple substantial cells, and enough repeated structure.
    Ruled tables do not use this heuristic.
    """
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
    """True for lettered lists such as "(C) Erythritol | 0kcal/g" mistaken for a table.

    Real tables in these Gazettes start with a header row ("Sl. No.") or numbered
    rows ("5."), never with "(C) text" first cells.
    """
    first = [row[0] for row in rows if row and row[0]]
    return len(first) >= 3 and all(_LIST_MARKER_RE.match(cell) for cell in first)


def extract_tables(page: pymupdf.Page, *, text_strategy: bool = False) -> list[dict]:
    """Extract ruled digital tables.

    The "text" strategy is off by default: it turns ordinary paragraphs into
    pseudo-tables (e.g. a 33x7 "table" covering all of Gazette page 44), and a
    false table makes the parser drop real clause text.
    """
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
                rows = _normalize_table_rows(table.extract() or [])
            except (AttributeError, RuntimeError, ValueError, TypeError):
                continue
            if rect.is_empty or len(rows) < 2 or max(map(len, rows), default=0) < 2:
                continue
            if _looks_like_marker_list(rows):
                continue
            if strategy == "text":
                # Text strategy can interpret wrapped paragraph lines and even an
                # entire Gazette page as a table. Retain only coherent, multi-row,
                # single-language candidates; ruled tables use the stronger path.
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
            if any(bbox_iou(rect, existing) >= 0.90 for existing in seen):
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


def image_share(page: pymupdf.Page) -> float:
    """Share of the page area covered by embedded images (scan detector)."""
    area = rect_area(page.rect)
    return union_area(_image_rects(page)) / area if area else 0.0



def stitch_tables(pages: list) -> list[dict]:
    """Merge tables that continue across a page break into one logical table.

    A table continues when it is the last table at the bottom of page N, the first
    at the top of page N+1, and both have the same column count. A repeated header
    row is dropped; a row whose leading cells are empty continues the previous row.
    """
    merged: list[dict] = []
    for page in pages:
        height = page.page_size[1] if page.page_size else 0
        for index, table in enumerate(page.tables):
            item = {**table, "pages": [page.page], "rows": [list(r) for r in table["rows"]]}
            prev = merged[-1] if merged else None
            if (
                prev and index == 0 and height
                and prev["pages"][-1] == page.page - 1
                and prev["bbox"][3] >= prev["page_height"] * 0.80
                and item["bbox"][1] <= height * 0.20
                and len(prev["rows"][0]) == len(item["rows"][0])
            ):
                rows = item["rows"]
                if rows[0] == prev["rows"][0]:
                    rows = rows[1:]  # repeated header
                if rows and all(c is None for c in rows[0][:-1]) and rows[0][-1]:
                    last = prev["rows"][-1]
                    last[-1] = f"{last[-1] or ''}\n{rows[0][-1]}".strip()
                    rows = rows[1:]  # continuation of previous row's last cell
                prev["rows"].extend(rows)
                prev["pages"].append(page.page)
                prev["page_height"] = height
                prev["bbox"] = item["bbox"]
            else:
                item["page_height"] = height
                merged.append(item)
    for item in merged:
        item.pop("page_height", None)
    return merged
