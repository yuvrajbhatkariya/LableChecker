"""Rectangle helpers shared by text and visual extraction."""
from __future__ import annotations

from collections.abc import Iterable

import pymupdf


def rect_area(rect: pymupdf.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def bbox_iou(first: pymupdf.Rect, second: pymupdf.Rect) -> float:
    inter = rect_area(first & second)
    union = rect_area(first) + rect_area(second) - inter
    return inter / union if union > 0 else 0.0


def union_area(rects: Iterable[pymupdf.Rect]) -> float:
    """Exact union area of rectangles (no double counting of overlaps)."""
    valid = [r for r in rects if r.is_valid and not r.is_empty and rect_area(r) > 0]
    if not valid:
        return 0.0
    x_edges = sorted({x for r in valid for x in (r.x0, r.x1)})
    area = 0.0
    for left, right in zip(x_edges, x_edges[1:]):
        mid = (left + right) / 2
        spans = sorted((r.y0, r.y1) for r in valid if r.x0 < mid < r.x1)
        if not spans:
            continue
        covered, (start, end) = 0.0, spans[0]
        for y0, y1 in spans[1:]:
            if y0 <= end:
                end = max(end, y1)
            else:
                covered += end - start
                start, end = y0, y1
        area += (right - left) * (covered + end - start)
    return area
