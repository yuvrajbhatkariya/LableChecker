"""Extract clean, page-aware native text blocks from a PDF page."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

import pymupdf

Language = Literal["en", "hi", "mixed", "unknown"]
_DEVA_RE = re.compile(r"[\u0900-\u097f]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_SPACE_RE = re.compile(r"[ \t\r\f\v\u00a0]+")
_SOFT_HYPHEN_RE = re.compile(r"\u00ad")

# Roman numerals used as legal enumeration markers are not English prose.
_ROMAN_ENUM_RE = re.compile(
    r"(?i)\(\s*[ivxlcdm]{1,8}\s*\)|(?<=[-–—])\s*[ivxlcdm]{1,4}\b"
)

# Indian Gazette headers occur in English, Unicode Hindi, and older Chanakya
# font encodings that appear as Latin-looking strings in the extracted text.
# The Romanized alternatives are deliberately specific: do not treat arbitrary
# Latin text near the top of a page as furniture.
_GAZETTE_HEADER_RE = re.compile(
    r"(?:THE\s+GAZETTE\s+OF\s+INDIA|"
    r"भारत\s+का\s+रा[जि]पत्र|"
    r"Hkkjr\s+dk\s+jkti=k|"
    r"EXTRAORDINARY|असाधारण|vlk/kj.k|"
    r"PART\s+III|भाग\s*III|Hkkx\s*III|"
    r"PUBLISHED\s+BY\s+AUTHORITY|प्राधिकार\s+से\s+प्रकाशित|"
    r"REGD\.\s*NO\.)",
    re.IGNORECASE,
)
_GAZETTE_FOOTER_RE = re.compile(
    r"(?:\b\d+\s*GI/\s*\d{4}\b|Uploaded\s+by\s+Dte\.|"
    r"Published\s+by\s+the\s+Controller|Digitally\s+signed\s+by)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class TextBlock:
    text: str
    bbox: list[float]
    page_size: list[float]
    source: str = "native"
    language: Language = "unknown"

    def as_dict(self, page: int) -> dict:
        return {
            "text": self.text,
            "page": page,
            "bbox": self.bbox,
            "page_size": self.page_size,
            "source": self.source,
            "language": self.language,
        }


def language_of(text: str) -> Language:
    text_for_count = _ROMAN_ENUM_RE.sub(" ", text)
    letters = [char for char in text_for_count if char.isalpha()]
    if not letters:
        return "unknown"

    deva_count = sum(bool(_DEVA_RE.fullmatch(char)) for char in letters)
    latin_count = sum(bool(_LATIN_RE.fullmatch(char)) for char in letters)
    total = len(letters)
    deva_share = deva_count / total
    latin_share = latin_count / total

    if deva_share >= 0.08 and latin_share >= 0.15:
        return "mixed"
    if deva_share >= 0.08:
        return "hi"
    if latin_share >= 0.65:
        return "en"
    return "unknown"


def page_language_of(text: str, *, min_mixed_script_chars: int = 120) -> Language:
    """Classify page-body language without letting short labels dominate."""
    normalized = _ROMAN_ENUM_RE.sub(" ", text)
    devanagari_count = len(_DEVA_RE.findall(normalized))
    latin_count = len(_LATIN_RE.findall(normalized))

    if (
        devanagari_count >= min_mixed_script_chars
        and latin_count >= min_mixed_script_chars
    ):
        return "mixed"
    if devanagari_count > latin_count and devanagari_count >= 15:
        return "hi"
    if latin_count > devanagari_count and latin_count >= 15:
        return "en"
    return language_of(normalized)


def is_page_furniture(block: TextBlock, page_number: int) -> bool:
    """Identify Gazette mastheads, odd/even running headers, and printing footers.

    The position check is paired with a Gazette-specific text signature. This
    avoids deleting legitimate legal content simply because it begins near the
    top of a page.
    """
    if len(block.bbox) != 4 or len(block.page_size) != 2:
        return False

    _, y0, _, y1 = block.bbox
    page_height = block.page_size[1]
    if page_height <= 0:
        return False

    text = _SPACE_RE.sub(" ", block.text).strip()

    # The first Gazette page has a large masthead occupying much of the page.
    if page_number == 1 and page_height >= 600 and y0 < page_height * 0.50:
        return True

    # Running header is normally within the top 11.5% on A4/Letter Gazette
    # pages. This catches Unicode Hindi and legacy Chanakya transliteration.
    if (
        y1 <= page_height * 0.115
        and len(text) <= 220
        and _GAZETTE_HEADER_RE.search(text)
    ):
        return True

    # Publication/signature footers occur at the bottom of final pages.
    if y0 >= page_height * 0.85 and _GAZETTE_FOOTER_RE.search(text):
        return True

    return False


def content_blocks(page_number: int, blocks: list[TextBlock]) -> list[TextBlock]:
    """Return substantive body blocks, leaving raw blocks intact for provenance."""
    return [block for block in blocks if not is_page_furniture(block, page_number)]


def collapse_overprint_repeats(line: str) -> str:
    """Collapse exact 3–6-fold text overprints used to simulate bold headings."""
    cleaned = _SOFT_HYPHEN_RE.sub("", line)
    tokens = cleaned.strip().split()
    if len(tokens) < 6:
        return " ".join(tokens)

    norm_tokens = [token.rstrip(".:;-–—") for token in tokens]
    for chunk_size in range(1, len(tokens) // 3 + 1):
        if len(tokens) % chunk_size:
            continue
        repetitions = len(tokens) // chunk_size
        if not 3 <= repetitions <= 6:
            continue
        chunk = norm_tokens[:chunk_size]
        if len(" ".join(chunk)) >= 6 and all(
            norm_tokens[index : index + chunk_size] == chunk
            for index in range(chunk_size, len(tokens), chunk_size)
        ):
            return " ".join(tokens[:chunk_size])
    return " ".join(tokens)


def _rect_area(rect: pymupdf.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def _bbox_iou(first: pymupdf.Rect, second: pymupdf.Rect) -> float:
    intersection = first & second
    inter_area = _rect_area(intersection)
    union = _rect_area(first) + _rect_area(second) - inter_area
    return inter_area / union if union else 0.0


def extract_native_blocks(page: pymupdf.Page) -> list[TextBlock]:
    """Extract text blocks, collapse repeated overprints, and remove duplicates."""
    extracted: list[tuple[str, pymupdf.Rect]] = []
    seen: dict[str, list[pymupdf.Rect]] = {}

    for raw in page.get_text("blocks", sort=True):
        if len(raw) < 7 or int(raw[6]) != 0:
            continue

        text = "\n".join(
            collapse_overprint_repeats(line)
            for line in str(raw[4] or "").splitlines()
            if line.strip()
        ).strip()
        if not text:
            continue

        rect = pymupdf.Rect(raw[:4]) & page.rect
        if rect.is_empty or not rect.is_valid:
            continue

        key = _SPACE_RE.sub(" ", text).strip().casefold()
        if any(_bbox_iou(rect, previous) >= 0.80 for previous in seen.get(key, [])):
            continue

        extracted.append((text, rect))
        seen.setdefault(key, []).append(rect)

    page_size = [round(page.rect.width, 2), round(page.rect.height, 2)]
    return [
        TextBlock(
            text=text,
            bbox=[round(value, 2) for value in rect],
            page_size=page_size,
            language=language_of(text),
        )
        for text, rect in extracted
    ]
