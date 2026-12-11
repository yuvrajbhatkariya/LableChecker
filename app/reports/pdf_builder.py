"""Zero-dependency pure-Python PDF report builder for inspections and personal advisories."""
from __future__ import annotations

import textwrap
from typing import Any
import zlib


def _pdf_escape(text: str) -> str:
    """Escape non-ASCII and PDF special characters for WinAnsi / PDF literal strings."""
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return (
        ascii_safe.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _wrap_lines(text: str, width: int) -> list[str]:
    clean = " ".join(str(text or "—").split())
    if not clean:
        return ["—"]
    return textwrap.wrap(clean, width=width, break_long_words=True, break_on_hyphens=True) or ["—"]


def _assemble_pdf(pages: list[tuple[list[str], list[tuple[float, float, float, float, str]]]]) -> bytes:
    """Build a valid multi-page PDF 1.4 document with URI link annotations and compressed streams."""
    # A4 portrait in PDF points (1 pt = 1/72 inch): 595.28 x 841.89
    page_w, page_h = 595.28, 841.89

    # Object numbering:
    # 1: Catalog
    # 2: Pages
    # 3: Font F1 (Helvetica)
    # 4: Font F2 (Helvetica-Bold)
    # For each page i (0..N-1):
    #   content_obj = 5 + 2*i
    #   page_obj    = 6 + 2*i
    #   plus optional link annot objects appended after page objects.
    objects: dict[int, bytes] = {}
    page_obj_ids: list[int] = []
    annot_records: list[tuple[int, int, tuple[float, float, float, float, str]]] = []

    next_obj_id = 5 + 2 * len(pages)

    for idx, (ops, links) in enumerate(pages):
        content_id = 5 + 2 * idx
        page_id = 6 + 2 * idx
        page_obj_ids.append(page_id)

        stream_raw = ("\n".join(ops) + "\n").encode("latin-1", errors="replace")
        stream_comp = zlib.compress(stream_raw, level=6)
        objects[content_id] = (
            f"<< /Length {len(stream_comp)} /Filter /FlateDecode >>\nstream\n".encode("latin-1")
            + stream_comp
            + b"\nendstream"
        )

        page_annot_ids: list[int] = []
        for rect in links:
            annot_id = next_obj_id
            next_obj_id += 1
            page_annot_ids.append(annot_id)
            annot_records.append((annot_id, page_id, rect))

        annots_entry = (
            f" /Annots [{' '.join(f'{aid} 0 R' for aid in page_annot_ids)}]"
            if page_annot_ids
            else ""
        )
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >>{annots_entry} "
            f"/Contents {content_id} 0 R >>"
        ).encode("latin-1")

    for annot_id, page_id, (x1, y1, x2, y2, uri) in annot_records:
        safe_uri = _pdf_escape(uri)
        objects[annot_id] = (
            f"<< /Type /Annot /Subtype /Link /Rect [{x1:.1f} {y1:.1f} {x2:.1f} {y2:.1f}] "
            f"/Border [0 0 0] /Page {page_id} 0 R "
            f"/A << /S /URI /URI ({safe_uri}) >> >>"
        ).encode("latin-1")

    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("latin-1")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

    max_id = max(objects.keys())
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}

    for obj_id in range(1, max_id + 1):
        if obj_id not in objects:
            continue
        offsets[obj_id] = len(out)
        out.extend(f"{obj_id} 0 obj\n".encode("latin-1"))
        out.extend(objects[obj_id])
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {max_id + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, max_id + 1):
        if obj_id in offsets:
            out.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("latin-1"))
        else:
            out.extend(b"0000000000 65535 f \n")

    out.extend(
        f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(out)


def build_inspection_pdf(inspection_data: dict[str, Any]) -> bytes:
    """Render an inspection payload into a downloadable PDF byte stream without external deps."""
    margin_x = 42.0
    top_y = 800.0
    bottom_y = 45.0
    line_h = 12.5

    pages: list[tuple[list[str], list[tuple[float, float, float, float, str]]]] = []
    cur_ops: list[str] = []
    cur_links: list[tuple[float, float, float, float, str]] = []
    y = top_y

    def _new_page() -> None:
        nonlocal cur_ops, cur_links, y
        if cur_ops:
            pages.append((cur_ops, cur_links))
        cur_ops = []
        cur_links = []
        y = top_y

    def _ensure_space(needed_pts: float) -> None:
        if y - needed_pts < bottom_y:
            _new_page()

    def _add_text(
        text: str,
        *,
        bold: bool = False,
        size: float = 9.5,
        indent: float = 0.0,
        link_uri: str | None = None,
    ) -> None:
        nonlocal y
        _ensure_space(line_h + 2.0)
        font = "/F2" if bold else "/F1"
        x = margin_x + indent
        esc_txt = _pdf_escape(text)
        cur_ops.append(f"BT {font} {size:.1f} Tf {x:.1f} {y:.1f} Td ({esc_txt}) Tj ET")
        if link_uri and link_uri.startswith(("http://", "https://")):
            approx_w = min(510.0 - indent, max(40.0, len(esc_txt) * size * 0.46))
            cur_links.append((x, y - 2.0, x + approx_w, y + size, link_uri))
        y -= line_h if size <= 10.5 else size + 4.0

    def _add_wrapped(
        text: str,
        *,
        width: int = 88,
        bold: bool = False,
        size: float = 9.0,
        indent: float = 0.0,
    ) -> None:
        for line in _wrap_lines(text, width):
            _add_text(line, bold=bold, size=size, indent=indent)

    def _add_rule() -> None:
        nonlocal y
        _ensure_space(10.0)
        cur_ops.append(f"0.75 w {margin_x:.1f} {y:.1f} m 553.0 {y:.1f} l S")
        y -= 10.0

    insp_id = inspection_data.get("inspection_id", "")
    prod_name = inspection_data.get("product_name") or "Unnamed Product"
    category = inspection_data.get("product_category") or "packaged_food"
    overall_status = inspection_data.get("overall_status") or "UNKNOWN"
    findings: list[dict[str, Any]] = inspection_data.get("findings") or []

    counts = {"COMPLIANT": 0, "NON_COMPLIANT": 0, "NEEDS_REVIEW": 0, "NOT_APPLICABLE": 0}
    for f in findings:
        st = str(f.get("status") or "").upper()
        if st in counts:
            counts[st] += 1

    _add_text("Food Label Compliance & Personal Advisory Report", bold=True, size=14.5)
    _add_text(
        f"Inspection #{insp_id} | Product: {prod_name} | Category: {category} | Verdict: {overall_status}",
        bold=True,
        size=9.5,
    )
    _add_text(
        f"Summary: {counts['COMPLIANT']} Compliant | {counts['NON_COMPLIANT']} Non-Compliant | "
        f"{counts['NEEDS_REVIEW']} Needs Review | {counts['NOT_APPLICABLE']} Not Applicable",
        size=9.0,
    )
    _add_rule()

    # Personal Advisory Section (distinct from statutory verdict)
    advisory = inspection_data.get("personal_advisory") or {}
    fit = advisory.get("overall_fit") or "NO_PROFILE"
    _add_text("1. Personal Health & Allergy Advisory (Consumer Profile)", bold=True, size=11.0)
    _add_text(f"Personal Fit: {fit} (Mode: {advisory.get('advisor_mode') or 'none'})", bold=True, size=9.0, indent=6.0)
    _add_wrapped(f"Summary: {advisory.get('summary') or ''}", width=86, size=8.8, indent=6.0)
    for alert in advisory.get("alerts") or []:
        _add_wrapped(
            f"- [{alert.get('type')}] {alert.get('message')}",
            width=84,
            size=8.5,
            indent=12.0,
        )
    if advisory.get("disclaimer"):
        _add_wrapped(f"Note: {advisory['disclaimer']}", width=92, size=8.0, indent=6.0)
    _add_rule()

    # Statutory Findings Section
    _add_text("2. Statutory Compliance Findings", bold=True, size=11.0)
    for f in findings:
        st = str(f.get("status") or "")
        rc = str(f.get("rule_code") or "RULE")
        cit = f.get("citation") or {}
        cite_str = ""
        if cit.get("cite") or cit.get("page_start"):
            cite_str = f" [Sec. {cit.get('cite') or '?'}, p. {cit.get('page_start') or '?'}]"

        _add_text(f"[{st}] {rc}{cite_str}", bold=True, size=9.0, indent=4.0)
        _add_wrapped(f"Observed: {f.get('observed_value') if f.get('observed_value') is not None else 'None'}", width=86, size=8.5, indent=12.0)
        _add_wrapped(f"Expected: {f.get('expected_rule') or '—'}", width=86, size=8.5, indent=12.0)
        _add_wrapped(f"Rationale: {f.get('rationale') or '—'}", width=86, size=8.3, indent=12.0)
        y -= 3.0

    _add_rule()

    # Legal Sources & Verification Appendix (Official + Drive Links)
    _add_text("3. Legal Sources & Verification Appendix", bold=True, size=11.0)
    legal_sources: list[dict[str, Any]] = inspection_data.get("legal_sources") or []
    if not legal_sources:
        _add_text("No document citations attached to this inspection.", size=8.8, indent=6.0)
    else:
        for src in legal_sources:
            sha_short = str(src.get("document_sha256") or "")[:12] or "—"
            _add_text(
                f"{src.get('title') or 'Regulation'} (SHA-256: {sha_short})",
                bold=True,
                size=9.2,
                indent=6.0,
            )
            if src.get("official_url"):
                _add_text(
                    f"Official Govt Link: {src['official_url']}",
                    size=8.2,
                    indent=14.0,
                    link_uri=str(src["official_url"]),
                )
            if src.get("mirror_url"):
                _add_text(
                    f"Drive Archive Link: {src['mirror_url']}",
                    size=8.2,
                    indent=14.0,
                    link_uri=str(src["mirror_url"]),
                )
            cited = src.get("cited_clauses") or []
            if cited:
                c_txt = ", ".join(
                    f"{c.get('cite')} (p.{c.get('page_start')})"
                    for c in cited[:8]
                    if c.get("cite")
                )
                if c_txt:
                    _add_wrapped(f"Referenced Clauses: {c_txt}", width=84, size=8.2, indent=14.0)
            y -= 4.0

    if cur_ops:
        pages.append((cur_ops, cur_links))
    if not pages:
        pages.append((["BT /F1 10 Tf 42 780 Td (Empty Report) Tj ET"], []))

    return _assemble_pdf(pages)