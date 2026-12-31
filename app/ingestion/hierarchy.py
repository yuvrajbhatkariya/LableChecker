"""Build a citation-aware hierarchy from ordered legal-PDF text blocks.

Public API:
    tree = parse(blocks, min_share=0.4, pages=None)
    records = flatten(tree, include_preamble=False)
    records = attach_tables_to_records(records, pages)
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from app.ingestion.blocks import collapse_overprint_repeats

SCHEDULE = -2
CHAPTER, RULE, SCHED_SECTION, SUBRULE, CLAUSE, SUBCLAUSE, SUBSUBCLAUSE = range(7)
PROVISO = 99
LEVEL_NAME = {
    SCHEDULE: "schedule",
    CHAPTER: "chapter",
    RULE: "rule",
    SCHED_SECTION: "schedule_section",
    SUBRULE: "subrule",
    CLAUSE: "clause",
    SUBCLAUSE: "subclause",
    SUBSUBCLAUSE: "subsubclause",
    PROVISO: "proviso",
}

ORDINALS = {
    "FIRST": "I",
    "SECOND": "II",
    "THIRD": "III",
    "FOURTH": "IV",
    "FIFTH": "V",
    "SIXTH": "VI",
    "SEVENTH": "VII",
    "EIGHTH": "VIII",
    "NINTH": "IX",
    "TENTH": "X",
}

RE_CHAPTER = re.compile(
    r"^(?:CHAPTER|अध्याय)\s*[-–—]?\s*([IVXLCDM]+|\d+)\b"
    r"(?:\s*[-–—:.)]\s*(.*)|\s+(.*))?$",
    re.IGNORECASE,
)
# Case-sensitive so wrapped body lines like "...Fifth Schedule..." do not trigger a new schedule.
RE_SCHEDULE_ORD = re.compile(
    r"^(?:THE\s+)?(" + "|".join(ORDINALS) + r")\s+SCHEDULE\b[\s.\-–—:]*(.*)$"
)
# Case-sensitive so wrapped body lines like "Schedule III." do not trigger a new schedule.
RE_SCHEDULE = re.compile(
    r"^(?:SCHEDULE|अनुसूची)\s*[-–—]?\s*([IVXLCDM]+(?:[-]?[A-Z])?|\d+[A-Z]?)\b"
    r"(?:\s*[-–—:.)]\s*(.*)|\s+(.*))?$"
)
RE_TABLE_MARKER = re.compile(r"^\[\[TABLE:(\d+):(\d+)\]\]$")
RE_RULE = re.compile(
    r"^(\d{1,3}[A-Z]?)\.(?:(?:\s+|(?=(?-i:[A-Z][a-z])))(.*))?$",
    re.IGNORECASE,
)
# FSSAI Compendiums prefix amended headings/clauses with superscript markers like "3[SCHEDULE – I" or "3[(3)".
RE_AMEND_STRUCT = re.compile(
    r"^\d{1,2}\[\s*(?=(?:SCHEDULE|अनुसूची|CHAPTER|अध्याय|\(\d{1,3}[A-Z]?\)|\([a-z]{1,2}\)|\([ivxlcdm]{1,6}\)|\d{1,3}[A-Z]?\.(?:\s|[A-Z][a-z])))"
)
RE_SCHED_PART = re.compile(r"^(\d{1,2})\.(?:\s+([A-Z].*))?$")
RE_SCHED_SECTION = re.compile(r"^(\d{1,2}\.\d{1,2})\s+([A-Z].*)$")
RE_SUBRULE = re.compile(r"^\((\d{1,3}[A-Z]?)\)\s*(.*)$", re.IGNORECASE)
RE_CROSSREF_TAIL = re.compile(
    r"\b(?:sub-?rule|sub-?regulation|sub-?section|clause|rule|regulation)\s*$",
    re.IGNORECASE,
)
RE_MARKER = re.compile(
    r"^\(([ivxlcdm]{1,8}|[a-z]{1,2}|[\u0915-\u0939])\)\s*(.*)$",
    re.IGNORECASE,
)
RE_BARE_MARKER = re.compile(r"^([ivxlcdm]{1,6}|[a-z])\)\s+(.*)$", re.IGNORECASE)
RE_PROVISO = re.compile(
    r"^(?:Provided\b|Explanation(?:s)?\b|Note\b|परन्तु\b|बशर्ते\b|स्पष्टीकरण\b)",
    re.IGNORECASE,
)
RE_TABLE_FOOTNOTE = re.compile(r"^\*\s*Strike\s+out\b", re.IGNORECASE)
RE_PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d+(?:\s*of\s*\d+)?$", re.IGNORECASE)
RE_LEGAL_MARKER = re.compile(
    r"^(?:\d{1,3}[A-Z]?\.|\(\d+[A-Z]?\)|\([a-z]{1,8}\)|[a-z]\)|\([\u0915-\u0939]\))",
    re.IGNORECASE,
)
RE_PROTECTED_TEXT = re.compile(
    r"^(?:provided\b|explanation\b|explanations\b|note\b|"
    r"in\s+the\s+principal\b|for\s+clause\b|after\s+sub-?regulation\b)|"
    r"\b(?:shall|must|means|subject\s+to|no\s+person|nothing\s+in)\b",
    re.IGNORECASE,
)
RE_TABLE_HEADING = re.compile(r"^TABLE\s*[-–—]?\s*(?:[IVXLCDM]+|\d+)\b", re.IGNORECASE)
RE_GAZETTE_CLOSING = re.compile(
    r"(?:^\[ADVT\.?[-–—]?III/|"
    r",\s*(?:Chief\s+Executive\s+Officer|Chairperson|Secretary|Director|Spl\.?\s*Secy\.?)\s*$|"
    r"^(?:Uploaded\s+by\s+Dte\.|(?:and\s+)?Published\s+by\s+the\s+Controller|"
    r"Digitally\s+signed\s+by))",
    re.IGNORECASE,
)
RE_SIGNATORY = re.compile(
    r"^([A-Z][A-Z .]+,\s*(?:Chief\s+Executive\s+Officer|Chairperson|Secretary|Director|Spl\.?\s*Secy\.?))$",
    re.IGNORECASE,
)
RE_ADVT_NO = re.compile(r"^(\[ADVT\.?[-–—]?III/[^\]]+\])$", re.IGNORECASE)
RE_SIGNER_STAMP = re.compile(r"^[A-Z][A-Z .]{3,40}$")
RE_NOTIFICATION_DATE = re.compile(
    r"\b(?:New\s+Delhi,\s+the\s+)?(\d{1,2}(?:st|nd|rd|th)?\s+"
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s*,?\s*\d{4})\b",
    re.IGNORECASE,
)
RE_NOTIFICATION_NO = re.compile(
    r"\b(F\.\s*No\.\s*[^\s,;—–]+|G\.S\.R\.\s*\d+\s*\(E\))",
    re.IGNORECASE,
)

_MARKER_TOKEN = r"(?:\d{1,3}[A-Z]?|[ivxlcdm]{1,8}|[a-z]{1,2}|[\u0915-\u0939])"
RE_INLINE_AFTER = re.compile(
    rf"(?<=[;:])\s*(?:(?:and|or)\s+)?(?=\({_MARKER_TOKEN}\)\s*)",
    re.IGNORECASE,
)
RE_INLINE_AFTER_PERIOD = re.compile(
    rf"(?<=\.)\s+(?=\({_MARKER_TOKEN}\)\s*)",
    re.IGNORECASE,
)
RE_INLINE_AFTER_DASH = re.compile(
    rf"(?<=[A-Za-z0-9])\s*[-–—]\s+(?=\({_MARKER_TOKEN}\)\s*)",
    re.IGNORECASE,
)
RE_INLINE_RULE_SUBRULE = re.compile(
    r"(?:(?<=\.)\s*[-–—]?|\s+[-–—])\s*(?=\(\d{1,3}[A-Z]?\)\s*)",
    re.IGNORECASE,
)
RE_LIST_INTRODUCER = re.compile(
    r"(?:[:—–-]\s*$|\b(?:as follows|the following|following conditions|"
    r"following cases|namely|are listed below|consist of|comprise)\s*[:—–-]?\s*$)",
    re.IGNORECASE,
)

RE_GLYPH_BULLET = re.compile(r"^[\u2022\u25cf\u25cb\u25aa\u25a0\uf0b7\uf0a7\uf0d8\uf0fc•◦▪]\s*")
RE_ENUM_BULLET = re.compile(r"^(?:\([ivxlcdm]{1,6}\)|\([a-z0-9]{1,3}\))\s*", re.IGNORECASE)
RE_STANDALONE_MARKER = re.compile(r"^(?:\d{1,2}\.\d{1,2}|[ivxlcdm]{1,6}\)|[a-z]\))$", re.IGNORECASE)
RE_DATA_ROW_START = re.compile(r"^(?:\([A-Za-z0-9]{1,4}\)|\d{1,3}\.?)\s")
RE_LETTERED_LIST_CELL = re.compile(r"^\([A-Z]\)\s*")
RE_MEASUREMENT_UNIT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:kcal|mg|g|ml|mm|cm|%)\b", re.IGNORECASE)

ROMAN_ORDER = [
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
    "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
]
ROMAN_SET = set(ROMAN_ORDER)


@dataclass(slots=True)
class Node:
    level: int
    number: str
    text: str
    page_start: int
    page_end: int
    y_start: float | None = field(default=None, repr=False)
    x_start: float | None = field(default=None, repr=False)
    parent: Node | None = field(default=None, repr=False)
    children: list[Node] = field(default_factory=list, repr=False)
    provisos: list[dict[str, Any]] = field(default_factory=list, repr=False)
    marker_style: str | None = field(default=None, repr=False)
    preamble_lines: list[tuple[str, int]] = field(default_factory=list, repr=False)
    signature_meta: dict[str, str] = field(default_factory=dict, repr=False)
    table_markers: list[tuple[int, int]] = field(default_factory=list, repr=False)

    def cite(self) -> str:
        parts: list[str] = []
        node: Node | None = self
        while node is not None:
            if node.level == RULE:
                parts.append(node.number)
            elif node.level == SCHEDULE:
                parts.append(f"Schedule {node.number}")
            elif node.level == SCHED_SECTION:
                parts.append(f".{node.number}")
            elif node.level == PROVISO:
                parts.append(f" proviso {node.number}")
            elif node.level >= SUBRULE:
                parts.append(f"({node.number})")
            node = node.parent
        return "".join(reversed(parts))

    def path(self) -> str:
        parts: list[str] = []
        node: Node | None = self
        while node is not None:
            if node.level == CHAPTER:
                parts.append(f"Chapter {node.number}")
            elif node.level == RULE:
                parts.append(f"Reg {node.number}")
            elif node.level == SCHEDULE:
                parts.append(f"Schedule {node.number}")
            elif node.level == SCHED_SECTION:
                parts.append(f"Section {node.number}")
            elif node.level == PROVISO:
                parts.append(f"Proviso {node.number}")
            elif node.level >= SUBRULE:
                parts.append(f"({node.number})")
            node = node.parent
        return " > ".join(reversed(parts))

    def depth(self) -> int:
        d = 0
        node = self.parent
        while node is not None and node.level != -1:
            if node.level != CHAPTER:
                d += 1
            node = node.parent
        return d


def _text(block: Any) -> str:
    value = block.get("text", "") if isinstance(block, Mapping) else block
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError(f"Block text must be a string, got {type(value).__name__}")
    return value


def _page(block: Any) -> int:
    value = block.get("page", 0) if isinstance(block, Mapping) else 0
    if isinstance(value, bool):
        raise TypeError("Block page must be an integer, not bool")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid block page: {value!r}") from exc
    if result < 0:
        raise ValueError("Block page cannot be negative")
    return result


def _bbox(block: Any) -> tuple[list[float] | None, list[float] | None]:
    if not isinstance(block, Mapping):
        return None, None
    raw_bbox, raw_size = block.get("bbox"), block.get("page_size")
    try:
        bbox = [float(value) for value in raw_bbox] if raw_bbox and len(raw_bbox) == 4 else None
        size = [float(value) for value in raw_size] if raw_size and len(raw_size) == 2 else None
    except (TypeError, ValueError):
        return None, None
    return bbox, size


def _page_attr(page: Any, name: str, default: Any = None) -> Any:
    return page.get(name, default) if isinstance(page, Mapping) else getattr(page, name, default)


def _is_lettered_list_table(table: Mapping[str, Any]) -> bool:
    """Reject 2-column headerless lettered lists like '(C) Erythritol | 0kcal/g'."""
    rows = table.get("rows") or []
    if len(rows) == 2 and rows[1] and (rows[1][0] or "").strip() == "=":
        return True
    if len(rows) < 2:
        return False
    col_counts = {len(r) for r in rows}
    if col_counts != {2}:
        return False
    return all(bool(RE_LETTERED_LIST_CELL.match((r[0] or "").strip())) for r in rows)


def _table_caption_meta(
    page: Any, table_bbox: list[float] | None
) -> tuple[str | None, str | None, list[list[float]]]:
    if not table_bbox or len(table_bbox) != 4:
        return None, None, []
    table_top = float(table_bbox[1])
    table_center = (float(table_bbox[0]) + float(table_bbox[2])) / 2
    blocks: list[tuple[str, list[float]]] = []
    for block in _page_attr(page, "text_blocks", []) or []:
        text = block.get("text", "") if isinstance(block, Mapping) else getattr(block, "text", "")
        raw_bbox = block.get("bbox") if isinstance(block, Mapping) else getattr(block, "bbox", None)
        if not raw_bbox or len(raw_bbox) != 4:
            continue
        try:
            bbox = [float(value) for value in raw_bbox]
        except (TypeError, ValueError):
            continue
        blocks.append((str(text), bbox))

    headings: list[tuple[float, str, list[float]]] = []
    for text, bbox in blocks:
        gap = table_top - bbox[3]
        if not 0 <= gap <= 120:
            continue
        for line in text.splitlines():
            match = RE_TABLE_HEADING.match(line.strip())
            if match:
                number_match = re.search(r"([IVXLCDM]+|\d+)$", match.group(0), re.IGNORECASE)
                if number_match:
                    headings.append((gap, number_match.group(1).upper(), bbox))
    if not headings:
        return None, None, []

    _, table_number, heading_bbox = min(headings, key=lambda item: item[0])
    caption_parts: list[tuple[float, str, list[float]]] = []
    for text, bbox in blocks:
        if bbox == heading_bbox or bbox[1] < heading_bbox[3] - 1.5 or bbox[3] > table_top + 1.5:
            continue
        gap = table_top - bbox[3]
        center = (bbox[0] + bbox[2]) / 2
        if gap < 0 or gap > 45 or abs(center - table_center) > 0.12 * max(1.0, float(table_bbox[2]) - float(table_bbox[0])):
            continue
        clean_lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not clean_lines or any(
            RE_LEGAL_MARKER.match(line) or RE_PROVISO.match(line) or RE_TABLE_HEADING.match(line)
            for line in clean_lines
        ):
            continue
        caption_parts.append((bbox[1], " ".join(clean_lines), bbox))

    caption_parts.sort(key=lambda item: item[0])
    caption = " ".join(item[1] for item in caption_parts).strip() or None
    return table_number, caption, [item[2] for item in caption_parts]


def _table_map(pages: Iterable[Any] | None) -> dict[int, list[dict[str, Any]]]:
    if pages is None:
        return {}
    result: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for page in pages:
        try:
            page_number = int(_page_attr(page, "page", 0))
        except (TypeError, ValueError):
            continue
        for raw_table in _page_attr(page, "tables", []) or []:
            if isinstance(raw_table, Mapping) and not _is_lettered_list_table(raw_table):
                table = dict(raw_table)
                number, caption, caption_bboxes = _table_caption_meta(page, table.get("bbox"))
                table["table_number"] = number
                table["caption"] = caption
                table["_caption_bboxes"] = caption_bboxes
                result[page_number].append(table)
    return result


def _starts_inside_ruled_table(block: Any, tables: Iterable[Mapping[str, Any]]) -> bool:
    bbox, _ = _bbox(block)
    if not bbox:
        return False
    for table in tables:
        for caption_bbox in table.get("_caption_bboxes", []):
            if len(caption_bbox) == 4 and all(abs(float(a) - float(b)) <= 1.0 for a, b in zip(bbox, caption_bbox)):
                return True
    block_width = bbox[2] - bbox[0]
    if block_width <= 0:
        return False

    for table in tables:
        if table.get("source") != "pymupdf:lines":
            continue
        table_bbox = table.get("bbox")
        if not table_bbox or len(table_bbox) != 4:
            continue
        try:
            tx0, ty0, tx1, ty1 = (float(value) for value in table_bbox)
        except (TypeError, ValueError):
            continue
        if not (ty0 - 1.5 <= bbox[1] < ty1 - 1.0):
            continue
        overlap_width = max(0.0, min(bbox[2], tx1) - max(bbox[0], tx0))
        if overlap_width / block_width >= 0.60:
            return True
    return False


def _normalize_line(line: str) -> str:
    return " ".join(line.casefold().split())


def _is_top_or_bottom(block: Any) -> bool:
    bbox, page_size = _bbox(block)
    if not bbox or not page_size or page_size[1] <= 0:
        return False
    y_center = (bbox[1] + bbox[3]) / 2
    return y_center <= page_size[1] * 0.12 or y_center >= page_size[1] * 0.88


def _is_gazette_footer_block(block: Any, line: str) -> bool:
    if RE_GAZETTE_CLOSING.search(line):
        return True
    bbox, page_size = _bbox(block)
    if bbox and page_size and page_size[1] > 0:
        if bbox[1] >= page_size[1] * 0.83 and RE_SIGNER_STAMP.fullmatch(line) and len(line.split()) <= 4:
            return True
    return False


def _expand_inline_markers(line: str) -> list[str]:
    line = line.replace("\u00a0", " ").replace("\u00ad", "")
    if RE_TABLE_MARKER.fullmatch(line.strip()):
        return [line.strip()]
    line = RE_INLINE_RULE_SUBRULE.sub("\n", line)
    parts: list[str] = []
    for physical_line in line.splitlines():
        physical_line = physical_line.strip()
        if not physical_line:
            continue
        stage1: list[str] = []
        start = 0
        for match in RE_INLINE_AFTER.finditer(physical_line):
            stage1.append(physical_line[start:match.start()].strip())
            start = match.end()
        stage1.append(physical_line[start:].strip())

        stage2: list[str] = []
        for seg in stage1:
            if not seg:
                continue
            start = 0
            for match in RE_INLINE_AFTER_PERIOD.finditer(seg):
                stage2.append(seg[start:match.start()].strip())
                start = match.end()
            stage2.append(seg[start:].strip())

        for seg in stage2:
            if not seg:
                continue
            start = 0
            for match in RE_INLINE_AFTER_DASH.finditer(seg):
                dash = re.search(r"[-–—]", seg[match.start():match.end()])
                if dash is not None:
                    prefix = seg[start:match.start()].rstrip() + dash.group(0)
                    if prefix.strip():
                        parts.append(prefix.strip())
                start = match.end()
            tail = seg[start:].strip()
            if tail:
                parts.append(tail)
    return parts


def _sort_blocks_reading_order(blocks: Iterable[Any]) -> list[Any]:
    indexed = list(enumerate(blocks))

    def sort_key(item: tuple[int, Any]) -> tuple[int, float, float, int]:
        idx, blk = item
        page = _page(blk)
        bbox, _ = _bbox(blk)
        if bbox:
            return (page, round(bbox[1], 1), round(bbox[0], 1), idx)
        return (page, float(idx), 0.0, idx)

    return [blk for _, blk in sorted(indexed, key=sort_key)]


def strip_noise(blocks: Iterable[Any], min_share: float = 0.4) -> list[tuple[str, int]]:
    lines, _ = _extract_clean_lines(blocks, min_share=min_share)
    return [(line, page) for line, page, _, _ in lines]


def _extract_clean_lines(
    blocks: Iterable[Any],
    min_share: float = 0.4,
    pages: Iterable[Any] | None = None,
) -> tuple[list[tuple[str, int, float | None, float | None]], dict[str, str]]:
    if not 0 < min_share <= 1:
        raise ValueError("min_share must be in the range (0, 1]")

    ordered_blocks = _sort_blocks_reading_order(blocks)
    table_map = _table_map(pages)
    materialized = [
        (block, _text(block), _page(block))
        for block in ordered_blocks
        if not _starts_inside_ruled_table(block, table_map.get(_page(block), ()))
    ]
    page_numbers = {page for _, _, page in materialized if page > 0}
    occurrences: dict[str, set[int]] = defaultdict(set)

    for block, text, page in materialized:
        for raw_line in text.splitlines():
            line = collapse_overprint_repeats(raw_line).strip()
            if (
                not line
                or len(line) > 160
                or RE_PAGE_NUMBER.fullmatch(line)
                or RE_LEGAL_MARKER.match(line)
                or RE_PROTECTED_TEXT.match(line)
                or RE_TABLE_MARKER.fullmatch(line)
                or not _is_top_or_bottom(block)
            ):
                continue
            occurrences[_normalize_line(line)].add(page)

    threshold = max(2, math.ceil(len(page_numbers) * min_share))
    noise = (
        {key for key, seen_pages in occurrences.items() if len(seen_pages) >= threshold}
        if len(page_numbers) >= 2
        else set()
    )

    cleaned: list[tuple[str, int, float | None, float | None]] = []
    signature_meta: dict[str, str] = {}

    for block, text, page in materialized:
        bbox, _ = _bbox(block)
        y0 = bbox[1] if bbox else None
        x0 = bbox[0] if bbox else None
        raw_lines = [collapse_overprint_repeats(ln).strip() for ln in text.splitlines() if ln.strip()]
        merged_lines: list[str] = []
        idx = 0
        while idx < len(raw_lines):
            if RE_STANDALONE_MARKER.fullmatch(raw_lines[idx]) and idx + 1 < len(raw_lines):
                merged_lines.append(f"{raw_lines[idx]} {raw_lines[idx + 1]}")
                idx += 2
            else:
                merged_lines.append(raw_lines[idx])
                idx += 1

        for line in merged_lines:
            if not line or RE_PAGE_NUMBER.fullmatch(line):
                continue
            if (
                _normalize_line(line) in noise and _is_top_or_bottom(block) and not RE_LEGAL_MARKER.match(line) and not RE_PROTECTED_TEXT.match(line)):
                continue
            if sig := RE_SIGNATORY.match(line):
                signature_meta["signatory"] = sig.group(1).strip()
            if advt := RE_ADVT_NO.match(line):
                signature_meta["advt_number"] = advt.group(1).strip()
            if _is_gazette_footer_block(block, line):
                continue
            if RE_TABLE_FOOTNOTE.match(line):
                continue
            line = RE_AMEND_STRUCT.sub("", line)
            for segment in _expand_inline_markers(line):
                segment = RE_AMEND_STRUCT.sub("", segment)
                cleaned.append((segment, page, y0, x0))
    return cleaned, signature_meta


def _rule_order(number: str) -> tuple[int, str]:
    match = re.fullmatch(r"(\d{1,3})([A-Z]?)", number, re.IGNORECASE)
    if match is None:
        raise ValueError(f"Invalid regulation number: {number!r}")
    return int(match.group(1)), match.group(2).upper()


def _candidate_rule_indices(lines: list[tuple[str, int, float | None, float | None]]) -> set[int]:
    accepted: set[int] = set()
    sections: list[list[tuple[int, tuple[int, str]]]] = []
    current: list[tuple[int, tuple[int, str]]] = []
    in_schedule = False

    for index, (line, _, _, _) in enumerate(lines):
        if RE_CHAPTER.match(line):
            in_schedule = False
            if current:
                sections.append(current)
                current = []
            continue
        if RE_SCHEDULE_ORD.match(line) or RE_SCHEDULE.match(line):
            in_schedule = True
            if current:
                sections.append(current)
                current = []
            continue
        if in_schedule:
            continue
        match = RE_RULE.match(line)
        if match:
            current.append((index, _rule_order(match.group(1))))
    if current:
        sections.append(current)

    for section in sections:
        previous: tuple[int, str] | None = None
        for position, (line_index, current_number) in enumerate(section):
            number, suffix = current_number
            if previous is None:
                prior_chapter = any(RE_CHAPTER.match(lines[i][0]) for i in range(line_index))
                if number > 5 and not prior_chapter:
                    continue
                accepted.add(line_index)
                previous = current_number
                continue

            if current_number <= previous:
                continue
            prev_number, _ = previous
            if number == prev_number and suffix:
                accepted.add(line_index)
                previous = current_number
                continue

            gap = number - prev_number
            if gap == 1:
                accepted.add(line_index)
                previous = current_number
            elif 1 < gap <= 5:
                expected = prev_number + 1
                upcoming = [item[1][0] for item in section[position + 1 : position + 3]]
                if expected in upcoming:
                    continue
                accepted.add(line_index)
                previous = current_number
    return accepted


def _introduces_list(text: str) -> bool:
    return bool(RE_LIST_INTRODUCER.search(text.strip()))


def _is_next_sibling(prev_num: str, curr_num: str, style: str) -> bool:
    p = prev_num.strip()
    c = curr_num.strip()
    if style in {"lower_alpha", "upper_alpha", "bare_alpha"}:
        return len(p) == len(c) == 1 and ord(c.lower()) == ord(p.lower()) + 1
    if style in {"lower_roman", "bare_roman"}:
        pl, cl = p.lower(), c.lower()
        if pl in ROMAN_SET and cl in ROMAN_SET:
            return ROMAN_ORDER.index(cl) == ROMAN_ORDER.index(pl) + 1
    return False


def _record_level_name(level: int) -> str:
    return LEVEL_NAME.get(level, "subsubclause")


def parse(
    blocks: Iterable[Any],
    min_share: float = 0.4,
    *,
    pages: Iterable[Any] | None = None,
) -> Node:
    """Parse legal hierarchy; optional page context filters ruled-table text."""
    lines, signature_meta = _extract_clean_lines(blocks, min_share=min_share, pages=pages)
    accepted_rules = _candidate_rule_indices(lines)
    root = Node(-1, "", "", 0, 0)
    root.signature_meta = signature_meta
    stack: list[Node] = [root]
    schedule_mode = False
    active_proviso: dict[str, Any] | None = None

    def touch_open_nodes(page: int) -> None:
        if page:
            for node in stack[1:]:
                node.page_end = max(node.page_end, page)

    def parent_for(level: int) -> Node:
        while len(stack) > 1 and (stack[-1].level == PROVISO or stack[-1].level >= level):
            stack.pop()
        return stack[-1]

    def open_node(
        level: int,
        number: str,
        text: str,
        page: int,
        y0: float | None = None,
        x0: float | None = None,
    ) -> Node:
        nonlocal active_proviso
        active_proviso = None
        parent = parent_for(level)
        node = Node(level, number, text.strip(), page, page, y0, x0, parent)
        parent.children.append(node)
        stack.append(node)
        touch_open_nodes(page)
        return node

    def append_text(text: str, page: int, target: Node | None = None) -> None:
        destination = target or stack[-1]
        if not text:
            return
        if destination is root:
            root.preamble_lines.append((text, page))
            return
        destination.text = f"{destination.text} {text}".strip()
        node: Node | None = destination
        while node is not None and node is not root:
            if page:
                node.page_end = max(node.page_end, page)
            node = node.parent

    def _marker_style(token: str, current: Node, *, bare: bool = False) -> str:
        raw = token.strip()
        low = raw.lower()
        if re.search(r"[\u0915-\u0939]", raw):
            return "devanagari"
        if raw.isupper() and len(raw) == 1:
            return "upper_alpha"
        if low in ROMAN_SET:
            if (
                current.level >= CLAUSE
                and current.level != PROVISO
                and len(low) == 1
                and not _introduces_list(current.text)
            ):
                if (
                    current.marker_style in {"lower_alpha", "bare_alpha"}
                    and len(current.number) == 1
                    and ord(low) == ord(current.number) + 1
                ):
                    return "bare_alpha" if bare else "lower_alpha"
                # Handle (i) immediately following (h)(ii): next alpha sibling of ancestor (h)
                if (
                    current.marker_style in {"lower_roman", "bare_roman"}
                    and current.number != "i"
                ):
                    anc = next(
                        (
                            n for n in reversed(stack)
                            if CLAUSE <= n.level < PROVISO
                            and n.marker_style in {"lower_alpha", "bare_alpha"}
                            and len(n.number) == 1
                            and ord(n.number) + 1 == ord(low)
                        ),
                        None,
                    )
                    if anc is not None:
                        return "bare_alpha" if bare else "lower_alpha"
            return "bare_roman" if bare else "lower_roman"
        return "bare_alpha" if bare else "lower_alpha"

    def _style_rank(style: str | None) -> int:
        return {
            "lower_alpha": 1,
            "bare_alpha": 1,
            "devanagari": 1,
            "lower_roman": 2,
            "bare_roman": 2,
            "upper_alpha": 3,
        }.get(style or "", 1)

    def open_marker(
        token: str,
        content: str,
        page: int,
        y0: float | None = None,
        x0: float | None = None,
        *,
        bare: bool = False,
    ) -> None:
        nonlocal active_proviso
        active_proviso = None
        current = stack[-1]
        style = _marker_style(token, current, bare=bare)

        if current.level == PROVISO:
            parent = current
            level = CLAUSE
        elif current.level in {RULE, SUBRULE, SCHED_SECTION}:
            parent = current
            level = CLAUSE
        elif current.level >= CLAUSE:
            current_rank = _style_rank(current.marker_style)
            new_rank = _style_rank(style)
            number_norm = token.upper() if style == "upper_alpha" else token.lower()
            same_style = next(
                (
                    node
                    for node in reversed(stack)
                    if CLAUSE <= node.level < PROVISO and node.marker_style == style
                ),
                None,
            )

            if style == current.marker_style and _is_next_sibling(current.number, number_norm, style):
                parent = current.parent or root
                level = current.level
            elif same_style is not None and _is_next_sibling(same_style.number, number_norm, style):
                parent = same_style.parent or root
                level = same_style.level
            elif same_style is not None and new_rank < current_rank:
                parent = same_style.parent or root
                level = same_style.level
            elif (
                _introduces_list(current.text)
                or new_rank > current_rank
                or (same_style is None and number_norm == "i")
            ):
                parent = current
                level = current.level + 1
            elif same_style is not None:
                parent = same_style.parent or root
                level = same_style.level
            else:
                same_tier = next((node for node in reversed(stack) if node.level == CLAUSE), None)
                parent = same_tier.parent if same_tier is not None else current.parent or root
                level = CLAUSE if same_tier is not None else max(CLAUSE, current.level)
        else:
            parent = current
            level = CLAUSE

        while len(stack) > 1 and stack[-1] is not parent:
            stack.pop()
        number = token.upper() if style == "upper_alpha" else token.lower()
        node = Node(level, number, content.strip(), page, page, y0, x0, parent)
        node.marker_style = style
        parent.children.append(node)
        stack.append(node)
        touch_open_nodes(page)

    def _select_proviso_owner(line: str, x0: float | None) -> Node:
        kind = line.casefold()
        if kind.startswith(("provided", "परन्तु", "बशर्ते")) and x0 is not None:
            for node in reversed(stack):
                if node.level in {RULE, SCHEDULE, SCHED_SECTION, SUBRULE} or (CLAUSE <= node.level < PROVISO):
                    if node.x_start is not None and node.x_start <= x0 + 2.0:
                        return node

        leaf = next((node for node in reversed(stack) if CLAUSE <= node.level < PROVISO), None)
        if leaf is None:
            return next(
                (node for node in reversed(stack) if node.level in {SUBRULE, RULE, SCHEDULE, SCHED_SECTION}),
                stack[-1],
            )

        parent = leaf.parent
        if (
            kind.startswith(("provided", "परन्तु", "बशर्ते"))
            and not leaf.text.rstrip().endswith(":")
            and not _introduces_list(line)
        ):
            if parent is not None and parent.level == SUBRULE:
                return parent
            if parent is not None and parent.level == CLAUSE and len(parent.children) >= 3:
                return parent

        return leaf

    def _handle_proviso(line: str, page: int, y0: float | None, x0: float | None) -> None:
        nonlocal active_proviso
        owner = _select_proviso_owner(line, x0)
        while len(stack) > 1 and stack[-1] is not owner:
            stack.pop()

        if line.casefold().startswith(("provided", "परन्तु", "बशर्ते")) and _introduces_list(line):
            active_proviso = None
            proviso_idx = sum(1 for ch in owner.children if ch.level == PROVISO) + 1
            p_node = Node(PROVISO, str(proviso_idx), line.strip(), page, page, y0, x0, owner)
            owner.children.append(p_node)
            stack.append(p_node)
            touch_open_nodes(page)
            return

        active_proviso = {"text": line, "page": page}
        owner.provisos.append(active_proviso)
        touch_open_nodes(page)

    for index, (line, page, y0, x0) in enumerate(lines):
        if tbl_m := RE_TABLE_MARKER.match(line):
            stack[-1].table_markers.append((int(tbl_m.group(1)), int(tbl_m.group(2))))
            touch_open_nodes(page)
            continue

        chapter = RE_CHAPTER.match(line)
        if chapter:
            schedule_mode = False
            stack[:] = [root]
            title = chapter.group(2) or chapter.group(3) or ""
            open_node(CHAPTER, chapter.group(1).upper(), title, page, y0, x0)
            continue

        schedule_ord = RE_SCHEDULE_ORD.match(line)
        if schedule_ord:
            schedule_mode = True
            stack[:] = [root]
            roman = ORDINALS[schedule_ord.group(1)]
            open_node(SCHEDULE, roman, schedule_ord.group(2) or "", page, y0, x0)
            continue

        schedule = RE_SCHEDULE.match(line)
        if schedule:
            schedule_mode = True
            stack[:] = [root]
            title = schedule.group(2) or schedule.group(3) or ""
            open_node(SCHEDULE, schedule.group(1).upper(), title, page, y0, x0)
            continue

        if schedule_mode:
            if RE_TABLE_HEADING.match(line):
                touch_open_nodes(page)
                continue

            sched_sec = RE_SCHED_SECTION.match(line)
            if sched_sec:
                open_node(SCHED_SECTION, sched_sec.group(1), sched_sec.group(2), page, y0, x0)
                continue

            sched_part = RE_SCHED_PART.match(line)
            if sched_part:
                next_line = lines[index + 1][0] if index + 1 < len(lines) else ""
                has_section_dash = bool(re.search(r"\.\s*[-–—](?:\s|$)", line))
                if (
                    has_section_dash
                    or line.rstrip().endswith(":")
                    or RE_SUBRULE.match(next_line)
                    or RE_SCHED_SECTION.match(next_line)
                ):
                    open_node(
                        SCHED_SECTION,
                        sched_part.group(1),
                        sched_part.group(2) or "",
                        page,
                        y0,
                        x0,
                    )
                    continue

            subrule = RE_SUBRULE.match(line)
            if subrule and any(node.level in {SCHEDULE, SCHED_SECTION} for node in stack):
                open_node(SUBRULE, subrule.group(1).lower(), subrule.group(2), page, y0, x0)
                continue

            if RE_PROVISO.match(line):
                _handle_proviso(line, page, y0, x0)
                continue

            if active_proviso is not None:
                active_proviso["text"] = f"{active_proviso['text']} {line}".strip()
                touch_open_nodes(page)
                continue

            append_text(line, page)
            continue

        rule = RE_RULE.match(line)
        if rule and index in accepted_rules:
            stack[:] = [node for node in stack if node.level == CHAPTER]
            if not stack:
                stack = [root]
            open_node(RULE, rule.group(1).upper(), rule.group(2) or "", page, y0, x0)
            continue

        subrule = RE_SUBRULE.match(line)
        if subrule and any(node.level == RULE for node in stack):
            sr_content = subrule.group(2).strip()
            if re.match(r"^[,;.)]", sr_content) or (
                RE_CROSSREF_TAIL.search(stack[-1].text)
                and re.match(r"^(?:of|to|and|or)\b", sr_content, re.IGNORECASE)
            ):
                append_text(line, page)
                continue
            open_node(SUBRULE, subrule.group(1).lower(), sr_content, page, y0, x0)
            continue

        marker = RE_MARKER.match(line)
        if marker and any(node.level == RULE for node in stack):
            open_marker(marker.group(1), marker.group(2), page, y0, x0)
            continue

        bare_marker = RE_BARE_MARKER.match(line)
        if bare_marker and any(node.level in {RULE, SUBRULE} for node in stack):
            curr = stack[-1]
            has_bare_sibling = CLAUSE <= curr.level < PROVISO and (curr.marker_style or "").startswith("bare_")
            if _introduces_list(curr.text) or has_bare_sibling:
                open_marker(bare_marker.group(1), bare_marker.group(2), page, y0, x0, bare=True)
                continue

        if RE_PROVISO.match(line):
            _handle_proviso(line, page, y0, x0)
            continue

        if RE_TABLE_HEADING.match(line):
            active_proviso = None
            touch_open_nodes(page)
            continue

        if active_proviso is not None:
            active_proviso["text"] = f"{active_proviso['text']} {line}".strip()
            touch_open_nodes(page)
            continue

        append_text(line, page)

    return root


def flatten(root: Node, *, include_preamble: bool = False) -> list[dict[str, Any]]:
    """Return depth-first provision records with full annotations, depth, and metadata."""
    result: list[dict[str, Any]] = []

    if include_preamble and (root.preamble_lines or root.signature_meta):
        preamble_text = " ".join(ln for ln, _ in root.preamble_lines).strip()
        p_pages = [p for _, p in root.preamble_lines if p > 0]
        date_match = RE_NOTIFICATION_DATE.search(preamble_text)
        no_match = RE_NOTIFICATION_NO.search(preamble_text)
        result.append(
            {
                "kind": "preamble",
                "level": "preamble",
                "depth": 0,
                "number": "0",
                "cite": "Preamble",
                "path": "Preamble",
                "text": preamble_text,
                "notification_date": date_match.group(1) if date_match else None,
                "notification_number": no_match.group(1) if no_match else None,
                "signatory": root.signature_meta.get("signatory"),
                "advt_number": root.signature_meta.get("advt_number"),
                "page_start": min(p_pages) if p_pages else 0,
                "page_end": max(p_pages) if p_pages else 0,
            }
        )

    def walk(node: Node) -> None:
        if node.level in {RULE, SCHEDULE, SCHED_SECTION, PROVISO} or node.level >= SUBRULE:
            ann_texts = [item.get("text", "").strip() for item in node.provisos if item.get("text", "").strip()]
            full_text = " ".join(part for part in [node.text, *ann_texts] if part).strip()
            record: dict[str, Any] = {
                "kind": "provision",
                "level": _record_level_name(node.level),
                "depth": node.depth(),
                "number": node.number,
                "cite": node.cite(),
                "path": node.path(),
                "text": full_text,
                "page_start": node.page_start,
                "page_end": node.page_end,
            }
            if node.y_start is not None:
                record["_y_start"] = node.y_start
            if node.table_markers:
                record["_table_markers"] = list(node.table_markers)
            if node.provisos:
                record["provisos"] = node.provisos
                record["annotations"] = node.provisos
            result.append(record)
        for child in node.children:
            walk(child)

    walk(root)
    seen = {}
    for r in result:
        k = (str(r["cite"]), int(r["page_start"]))
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            r["cite"] = f"{r['cite']} [dup {seen[k]}]"
    return result


def _extract_bullets(cell: str | None) -> list[str]:
    if not cell:
        return []
    lines = [ln.strip() for ln in cell.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    has_glyph_bullets = any(RE_GLYPH_BULLET.match(ln) for ln in lines)
    pattern = RE_GLYPH_BULLET if has_glyph_bullets else RE_ENUM_BULLET

    items: list[str] = []
    for line in lines:
        if pattern.match(line):
            items.append(pattern.sub("", line).strip())
        elif items:
            sep = "" if items[-1].endswith(("-", "/")) else " "
            items[-1] = f"{items[-1]}{sep}{line}".strip()
    return items if len(items) >= 2 else []


def _merge_continuation_cell(prev: str | None, nxt: str | None) -> str | None:
    if not nxt:
        return prev
    if not prev:
        return nxt
    first_line = nxt.lstrip().splitlines()[0].strip()
    if RE_GLYPH_BULLET.match(first_line) or RE_ENUM_BULLET.match(first_line):
        return f"{prev.rstrip()}\n{nxt.lstrip()}"
    sep = "" if prev.endswith(("-", "/")) else " "
    return f"{prev.rstrip()}{sep}{nxt.lstrip()}"


def _parse_slno(cell: str | None) -> int | None:
    if not cell:
        return None
    m = re.fullmatch(r"(\d{1,3})\.?", cell.strip())
    return int(m.group(1)) if m else None


def _row_is_header(row: list[str | None]) -> bool:
    first = (row[0] or "").strip()
    if not first:
        return False
    if _parse_slno(first) is not None or RE_DATA_ROW_START.match(first):
        return False
    trailing = " ".join((c or "").strip() for c in row[1:])
    if RE_MEASUREMENT_UNIT.search(trailing):
        return False
    return True


def _normalize_header_row(row: list[str | None]) -> list[str | None]:
    return [" ".join(cell.split()) if isinstance(cell, str) else cell for cell in row]


def _find_table_footnotes(page: Any, table_bbox: list[float] | None) -> list[str]:
    if not table_bbox or len(table_bbox) != 4:
        return []
    table_bottom = float(table_bbox[3])
    notes: list[str] = []
    for block in _page_attr(page, "text_blocks", []) or []:
        text = str(block.get("text", "") if isinstance(block, Mapping) else getattr(block, "text", "")).strip()
        raw_bbox = block.get("bbox") if isinstance(block, Mapping) else getattr(block, "bbox", None)
        if not raw_bbox or len(raw_bbox) != 4 or not RE_TABLE_FOOTNOTE.match(text):
            continue
        gap = float(raw_bbox[1]) - table_bottom
        if -2.0 <= gap <= 35.0:
            notes.append(" ".join(text.split()))
    return notes


def link_multipage_tables(pages: Iterable[Any]) -> list[dict[str, Any]]:
    """Stitch cross-page tables, normalize headers, attach footnotes, and extract bullets."""
    logical_tables: list[dict[str, Any]] = []
    ordered_pages = sorted(pages, key=lambda item: int(_page_attr(item, "page", 0)))

    for page in ordered_pages:
        p_num = int(_page_attr(page, "page", 0))
        p_kind = _page_attr(page, "kind", "")
        p_tables = [
            tbl for tbl in (_page_attr(page, "tables", []) or [])
            if isinstance(tbl, Mapping) and not _is_lettered_list_table(tbl)
        ]
        if p_kind in {"skipped", "blank"} or not p_tables:
            continue

        indexed_tables = list(enumerate(p_tables))
        if all(tbl.get("bbox") and len(tbl["bbox"]) == 4 for _, tbl in indexed_tables):
            indexed_tables.sort(
                key=lambda item: (float(item[1]["bbox"][1]), float(item[1]["bbox"][0]))
            )

        for seq_pos, (orig_idx, raw_tbl) in enumerate(indexed_tables):
            rows = [list(r) for r in (raw_tbl.get("rows") or [])]
            if not rows:
                continue
            bbox = raw_tbl.get("bbox")
            table_number, caption, _ = _table_caption_meta(page, bbox)
            footnotes = _find_table_footnotes(page, bbox)
            col_count = max((len(row) for row in rows), default=0)

            merged_into_prev = False
            if logical_tables and seq_pos == 0:
                prev = logical_tables[-1]
                if prev["page_end"] == p_num - 1 and prev["col_count"] == col_count:
                    prev_header = prev["headers"]
                    first_row_norm = _normalize_header_row(rows[0])
                    repeated_header = (
                        prev_header is not None
                        and [(c or "").casefold() for c in first_row_norm]
                        == [(h or "").casefold() for h in prev_header]
                    )
                    first_sl = _parse_slno(rows[0][0]) if rows[0] else None
                    prev_last_sl = next(
                        (sl for r in reversed(prev["rows"]) if (sl := _parse_slno(r[0])) is not None),
                        None,
                    )
                    mid_row_split = rows[0][0] is None and any(c is not None for c in rows[0][1:])
                    sequential_sl = (
                        first_sl is not None
                        and prev_last_sl is not None
                        and first_sl == prev_last_sl + 1
                    )
                    header_only_prev = (
                        prev_header is not None
                        and prev_last_sl is None
                        and first_sl == 1
                        and not _row_is_header(rows[0])
                    )

                    if repeated_header or mid_row_split or sequential_sl or header_only_prev:
                        data_rows = rows[1:] if repeated_header else rows
                        if data_rows and data_rows[0][0] is None and prev["rows"]:
                            cont = data_rows[0]
                            target_row = prev["rows"][-1]
                            for c_idx in range(min(len(target_row), len(cont))):
                                target_row[c_idx] = _merge_continuation_cell(target_row[c_idx], cont[c_idx])
                            data_rows = data_rows[1:]
                        prev["rows"].extend(data_rows)
                        prev["page_end"] = p_num
                        prev["pages"].append(p_num)
                        if prev.get("table_number") is None and table_number is not None:
                            prev["table_number"] = table_number
                        if prev.get("caption") is None and caption is not None:
                            prev["caption"] = caption
                        if footnotes:
                            prev.setdefault("footnotes", []).extend(footnotes)
                        merged_into_prev = True

            if not merged_into_prev:
                has_header = _row_is_header(rows[0])
                headers = _normalize_header_row(rows[0]) if has_header else None
                data_rows = rows[1:] if has_header else rows
                entry: dict[str, Any] = {
                    "page_start": p_num,
                    "page_end": p_num,
                    "pages": [p_num],
                    "bbox_start": bbox,
                    "table_number": table_number,
                    "caption": caption,
                    "col_count": col_count,
                    "headers": headers,
                    "rows": data_rows,
                    "source": raw_tbl.get("source", "pymupdf:lines"),
                    "_source_key": (p_num, orig_idx),
                }
                if footnotes:
                    entry["footnotes"] = footnotes
                logical_tables.append(entry)

    for tbl in logical_tables:
        bullets_by_row: list[dict[str, list[str]]] = []
        for row in tbl["rows"]:
            row_map = {
                str(idx): b_list
                for idx, cell in enumerate(row)
                if (b_list := _extract_bullets(cell))
            }
            bullets_by_row.append(row_map)
        if any(bullets_by_row):
            tbl["row_bullets"] = bullets_by_row

    return logical_tables


def attach_tables_to_records(
    records: list[dict[str, Any]],
    pages: Iterable[Any],
    *,
    emit_standalone_table_records: bool = True,
) -> list[dict[str, Any]]:
    """Attach stitched tables to owning records and emit standalone kind='table' records."""
    owner_by_marker: dict[tuple[int, int], dict[str, Any]] = {}
    for rec in records:
        for marker in rec.pop("_table_markers", ()):
            owner_by_marker[tuple(marker)] = rec

    logical_tables = link_multipage_tables(pages)
    if not logical_tables:
        for rec in records:
            rec.pop("_y_start", None)
        return records

    anchors: list[tuple[int, float, dict[str, Any]]] = []
    for rec in records:
        if rec.get("level") in {"schedule", "schedule_section", "rule", "subrule", "clause"}:
            p = int(rec.get("page_start", 0))
            y = float(rec.get("_y_start", 0.0))
            anchors.append((p, y, rec))
    anchors.sort(key=lambda item: (item[0], item[1]))

    standalone_tables: list[dict[str, Any]] = []
    table_seq_by_owner: dict[str, int] = defaultdict(int)

    for tbl in logical_tables:
        t_page = tbl["page_start"]
        bbox = tbl.get("bbox_start")
        t_y = float(bbox[1]) if bbox and len(bbox) == 4 else 0.0

        owner: dict[str, Any] | None = owner_by_marker.get(tbl.get("_source_key"))

        table_number = tbl.get("table_number")
        if owner is None and table_number:
            ref_pattern = re.compile(
                rf"\bTable\s*[-–—]?\s*{re.escape(str(table_number))}\b",
                re.IGNORECASE,
            )
            referenced = [
                rec for rec in records
                if rec.get("level") in {"rule", "subrule", "clause"}
                and ref_pattern.search(str(rec.get("text", "")))
                and int(rec.get("page_start", 0)) <= t_page <= int(rec.get("page_end", 0))
            ]
            if referenced:
                owner = max(
                    referenced,
                    key=lambda rec: (
                        int(rec.get("page_start", 0)),
                        float(rec.get("_y_start", 0.0)),
                    ),
                )

        if owner is None:
            for a_page, a_y, rec in anchors:
                if (a_page, a_y) <= (t_page, t_y + 2.0):
                    owner = rec
                else:
                    break

        if owner is not None:
            clean_tbl = {k: v for k, v in tbl.items() if k not in {"col_count", "_source_key"}}
            owner.setdefault("tables", []).append(clean_tbl)
            owner["page_end"] = max(int(owner.get("page_end", t_page)), int(tbl["page_end"]))
            if emit_standalone_table_records:
                owner_cite = str(owner["cite"])
                table_seq_by_owner[owner_cite] += 1
                t_label = f"Table {table_number}" if table_number else f"Table {table_seq_by_owner[owner_cite]}"
                standalone_tables.append(
                    {
                        "kind": "table",
                        "level": "table",
                        "depth": int(owner.get("depth", 0)) + 1,
                        "number": str(table_number or table_seq_by_owner[owner_cite]),
                        "cite": f"{owner_cite} [{t_label}]",
                        "parent_cite": owner_cite,
                        "path": f"{owner.get('path', owner_cite)} > {t_label}",
                        "caption": tbl.get("caption"),
                        "headers": tbl.get("headers"),
                        "rows": tbl.get("rows", []),
                        **({"row_bullets": tbl["row_bullets"]} if tbl.get("row_bullets") else {}),
                        **({"footnotes": tbl["footnotes"]} if tbl.get("footnotes") else {}),
                        "page_start": tbl["page_start"],
                        "page_end": tbl["page_end"],
                        "pages": tbl["pages"],
                        "bbox_start": tbl.get("bbox_start"),
                        "source": tbl.get("source", "pymupdf:lines"),
                    }
                )

    for rec in records:
        rec.pop("_y_start", None)
    records.extend(standalone_tables)
    return records