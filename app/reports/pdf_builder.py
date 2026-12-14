"""Zero-dependency pure-Python PDF report builder for inspections and personal advisories."""
from __future__ import annotations

from datetime import datetime, timezone
import textwrap
from typing import Any
import zlib

# Color palette (RGB 0..1)
_NAVY = (0.09, 0.16, 0.27)
_TEXT_DARK = (0.12, 0.16, 0.22)
_TEXT_MUTED = (0.38, 0.43, 0.50)
_WHITE = (1.0, 1.0, 1.0)
_BG_LIGHT = (0.97, 0.98, 0.99)
_BORDER = (0.85, 0.88, 0.92)
_LINK_BLUE = (0.10, 0.38, 0.76)

_STATUS_THEME: dict[str, tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = {
    # status: (accent/text RGB, light bg RGB, border RGB)
    "NON_COMPLIANT": ((0.73, 0.11, 0.11), (0.99, 0.93, 0.93), (0.91, 0.68, 0.68)),
    "AVOID": ((0.73, 0.11, 0.11), (0.99, 0.93, 0.93), (0.91, 0.68, 0.68)),
    "NEEDS_REVIEW": ((0.68, 0.39, 0.02), (0.99, 0.96, 0.89), (0.92, 0.78, 0.50)),
    "CAUTION": ((0.68, 0.39, 0.02), (0.99, 0.96, 0.89), (0.92, 0.78, 0.50)),
    "COMPLIANT": ((0.08, 0.47, 0.24), (0.92, 0.98, 0.94), (0.62, 0.86, 0.70)),
    "MATCH": ((0.08, 0.47, 0.24), (0.92, 0.98, 0.94), (0.62, 0.86, 0.70)),
    "SUITABLE": ((0.08, 0.47, 0.24), (0.92, 0.98, 0.94), (0.62, 0.86, 0.70)),
    "NOT_APPLICABLE": ((0.36, 0.41, 0.47), (0.95, 0.96, 0.97), (0.82, 0.85, 0.88)),
    "NO_PROFILE": ((0.36, 0.41, 0.47), (0.95, 0.96, 0.97), (0.82, 0.85, 0.88)),
}

_UNICODE_REPLACEMENTS = str.maketrans(
    {
        "\u2014": "-",  # em dash
        "\u2013": "-",  # en dash
        "\u2022": "-",  # bullet
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",  # nbsp
        "\u2264": "<=",
        "\u2265": ">=",
        "\u20b9": "Rs.",
    }
)


def _pdf_escape(text: str) -> str:
    """Normalize common Unicode symbols and escape PDF literal string characters for WinAnsi."""
    normalized = str(text or "").translate(_UNICODE_REPLACEMENTS)
    winansi_safe = normalized.encode("cp1252", errors="replace").decode("cp1252")
    return (
        winansi_safe.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _wrap_lines(text: str, width: int) -> list[str]:
    clean = " ".join(str(text if text is not None else "-").split())
    if not clean:
        return ["-"]
    return textwrap.wrap(clean, width=width, break_long_words=True, break_on_hyphens=True) or ["-"]


def _rgb_fill(rgb: tuple[float, float, float]) -> str:
    return f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg"


def _rgb_stroke(rgb: tuple[float, float, float]) -> str:
    return f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG"


def _assemble_pdf(
    pages: list[tuple[list[str], list[tuple[float, float, float, float, str]]]],
    *,
    footer_left: str = "LabelCompliance Verification Report",
) -> bytes:
    """Build a valid multi-page PDF 1.4 document with WinAnsi fonts, footers, and URI links."""
    page_w, page_h = 595.28, 841.89
    total_pages = len(pages)

    # Object numbering:
    # 1: Catalog, 2: Pages
    # 3: F1 Helvetica, 4: F2 Helvetica-Bold, 5: F3 Helvetica-Oblique
    # For page i (0..N-1): content_obj = 6 + 2*i, page_obj = 7 + 2*i
    objects: dict[int, bytes] = {}
    page_obj_ids: list[int] = []
    annot_records: list[tuple[int, tuple[float, float, float, float, str]]] = []

    next_obj_id = 6 + 2 * total_pages

    for idx, (ops, links) in enumerate(pages):
        content_id = 6 + 2 * idx
        page_id = 7 + 2 * idx
        page_obj_ids.append(page_id)

        # Append consistent page footer to every page
        footer_ops = list(ops)
        footer_ops.append("q")
        footer_ops.append(f"0.6 w {_rgb_stroke(_BORDER)} 40.0 34.0 m 555.3 34.0 l S")
        footer_ops.append(
            f"BT /F3 8.0 Tf {_rgb_fill(_TEXT_MUTED)} 40.0 21.0 Td ({_pdf_escape(footer_left)}) Tj ET"
        )
        page_label = f"Page {idx + 1} of {total_pages}"
        page_x = 555.3 - len(page_label) * 4.3
        footer_ops.append(
            f"BT /F1 8.0 Tf {_rgb_fill(_TEXT_MUTED)} {page_x:.1f} 21.0 Td ({_pdf_escape(page_label)}) Tj ET"
        )
        footer_ops.append("Q")

        stream_raw = ("\n".join(footer_ops) + "\n").encode("cp1252", errors="replace")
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
            annot_records.append((annot_id, rect))

        annots_entry = (
            f" /Annots [{' '.join(f'{aid} 0 R' for aid in page_annot_ids)}]"
            if page_annot_ids
            else ""
        )
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >>{annots_entry} "
            f"/Contents {content_id} 0 R >>"
        ).encode("latin-1")

    for annot_id, (x1, y1, x2, y2, uri) in annot_records:
        safe_uri = _pdf_escape(uri)
        objects[annot_id] = (
            f"<< /Type /Annot /Subtype /Link /Rect [{x1:.1f} {y1:.1f} {x2:.1f} {y2:.1f}] "
            f"/Border [0 0 0] /A << /S /URI /URI ({safe_uri}) >> >>"
        ).encode("latin-1")

    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("latin-1")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    objects[5] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>"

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


def _format_observed(val: Any) -> str:
    if val is None or val == "":
        return "Missing / Not Detected"
    if isinstance(val, list):
        preview = ", ".join(str(v) for v in val[:6])
        return f"{preview} (+{len(val) - 6} more)" if len(val) > 6 else preview
    if isinstance(val, dict):
        parts = [f"{k}={v}" for k, v in val.items() if v is not None]
        return ", ".join(parts) if parts else "-"
    return str(val)


def build_inspection_pdf(inspection_data: dict[str, Any]) -> bytes:
    """Render an inspection payload into an executive, mobile-friendly PDF report."""
    page_w = 595.28
    margin_x = 40.0
    content_w = page_w - 2 * margin_x  # 515.28 pt
    top_y = 800.0
    bottom_y = 48.0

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

    def _rect(
        x: float,
        y_bottom: float,
        w: float,
        h: float,
        *,
        fill: tuple[float, float, float] | None = None,
        stroke: tuple[float, float, float] | None = None,
        line_w: float = 0.6,
    ) -> None:
        cur_ops.append("q")
        if fill is not None:
            cur_ops.append(_rgb_fill(fill))
        if stroke is not None:
            cur_ops.append(f"{line_w:.2f} w {_rgb_stroke(stroke)}")
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        cur_ops.append(f"{x:.1f} {y_bottom:.1f} {w:.1f} {h:.1f} re {op}")
        cur_ops.append("Q")

    def _text(
        x: float,
        y_pos: float,
        text: str,
        *,
        font: str = "/F1",
        size: float = 9.5,
        color: tuple[float, float, float] = _TEXT_DARK,
        link_uri: str | None = None,
        underline: bool = False,
    ) -> None:
        esc_txt = _pdf_escape(text)
        cur_ops.append(f"BT {font} {size:.1f} Tf {_rgb_fill(color)} {x:.1f} {y_pos:.1f} Td ({esc_txt}) Tj ET")
        approx_w = min(content_w - (x - margin_x), max(36.0, len(esc_txt) * size * 0.48))
        if underline:
            cur_ops.append(
                f"q 0.5 w {_rgb_stroke(color)} {x:.1f} {y_pos - 1.5:.1f} m {x + approx_w:.1f} {y_pos - 1.5:.1f} l S Q"
            )
        if link_uri and link_uri.startswith(("http://", "https://")):
            cur_links.append((x, y_pos - 2.5, x + approx_w, y_pos + size + 1.0, link_uri))

    def _section_heading(title: str, subtitle: str | None = None) -> None:
        nonlocal y
        needed = 36.0 if subtitle else 24.0
        _ensure_space(needed)
        y -= 4.0
        _text(margin_x, y, title, font="/F2", size=12.0, color=_NAVY)
        y -= 5.0
        cur_ops.append(f"q 1.0 w {_rgb_stroke(_NAVY)} {margin_x:.1f} {y:.1f} m {margin_x + content_w:.1f} {y:.1f} l S Q")
        y -= 12.0
        if subtitle:
            for line in _wrap_lines(subtitle, 92):
                _text(margin_x, y, line, font="/F3", size=8.8, color=_TEXT_MUTED)
                y -= 11.5
            y -= 2.0

    # --- Extract payload data ---
    insp_id = inspection_data.get("inspection_id", "-")
    prod_name = str(inspection_data.get("product_name") or "Unnamed Product")
    category = str(inspection_data.get("product_category") or "packaged_food").replace("_", " ").title()
    overall_status = str(inspection_data.get("overall_status") or "UNKNOWN").upper()
    findings: list[dict[str, Any]] = inspection_data.get("findings") or []

    non_compliant: list[dict[str, Any]] = []
    needs_review: list[dict[str, Any]] = []
    compliant: list[dict[str, Any]] = []
    not_applicable: list[dict[str, Any]] = []

    for f in findings:
        st = str(f.get("status") or "").upper()
        if st == "NON_COMPLIANT":
            non_compliant.append(f)
        elif st == "NEEDS_REVIEW":
            needs_review.append(f)
        elif st == "COMPLIANT":
            compliant.append(f)
        else:
            not_applicable.append(f)

    applicable_total = len(compliant) + len(non_compliant) + len(needs_review)
    generated_ts = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    # =========================================================================
    # HEADER BANNER
    # =========================================================================
    banner_h = 74.0
    banner_y = top_y - banner_h + 12.0
    _rect(margin_x, banner_y, content_w, banner_h, fill=_NAVY)

    _text(margin_x + 14.0, banner_y + banner_h - 22.0, "Food Label Compliance Report", font="/F2", size=16.0, color=_WHITE)
    _text(
        margin_x + 14.0,
        banner_y + banner_h - 39.0,
        f"Product: {prod_name[:52]}   |   Category: {category}",
        font="/F1",
        size=9.8,
        color=(0.86, 0.90, 0.96),
    )
    _text(
        margin_x + 14.0,
        banner_y + 13.0,
        f"Inspection #{insp_id}   |   Generated: {generated_ts}",
        font="/F1",
        size=8.5,
        color=(0.72, 0.78, 0.87),
    )

    # Right-side Overall Verdict Badge
    badge_accent, badge_bg, badge_border = _STATUS_THEME.get(overall_status, (_TEXT_DARK, _BG_LIGHT, _BORDER))
    badge_label = overall_status.replace("_", " ")
    badge_w = max(96.0, len(badge_label) * 6.4 + 20.0)
    badge_x = margin_x + content_w - badge_w - 14.0
    badge_y = banner_y + banner_h - 40.0
    _rect(badge_x, badge_y, badge_w, 24.0, fill=badge_bg, stroke=badge_border, line_w=0.9)
    _text(badge_x + 10.0, badge_y + 8.0, badge_label, font="/F2", size=9.5, color=badge_accent)

    y = banner_y - 14.0

    # =========================================================================
    # KPI SUMMARY STRIP (4 Metric Cards)
    # =========================================================================
    kpi_h = 46.0
    kpi_gap = 8.0
    kpi_w = (content_w - 3 * kpi_gap) / 4.0
    kpi_y = y - kpi_h

    pass_sub = f"of {applicable_total} applicable" if applicable_total else "checked"
    kpis = [
        ("PASSED LAWS", str(len(compliant)), pass_sub, _STATUS_THEME["COMPLIANT"]),
        ("VIOLATIONS", str(len(non_compliant)), "action required" if non_compliant else "none found", _STATUS_THEME["NON_COMPLIANT"] if non_compliant else _STATUS_THEME["COMPLIANT"]),
        ("NEEDS REVIEW", str(len(needs_review)), "manual check" if needs_review else "none pending", _STATUS_THEME["NEEDS_REVIEW"] if needs_review else _STATUS_THEME["NOT_APPLICABLE"]),
        ("NOT APPLICABLE", str(len(not_applicable)), "exempt / N/A", _STATUS_THEME["NOT_APPLICABLE"]),
    ]

    for idx, (label, big_num, sub, (accent, bg, border)) in enumerate(kpis):
        kx = margin_x + idx * (kpi_w + kpi_gap)
        _rect(kx, kpi_y, kpi_w, kpi_h, fill=bg, stroke=border, line_w=0.7)
        _rect(kx, kpi_y, 3.2, kpi_h, fill=accent)
        _text(kx + 10.0, kpi_y + kpi_h - 12.0, label, font="/F2", size=7.2, color=_TEXT_MUTED)
        _text(kx + 10.0, kpi_y + 15.0, big_num, font="/F2", size=15.0, color=accent)
        _text(kx + 10.0, kpi_y + 5.0, sub, font="/F1", size=7.4, color=_TEXT_MUTED)

    y = kpi_y - 16.0

    # =========================================================================
    # SECTION 1: PERSONAL HEALTH & ALLERGY ADVISORY
    # =========================================================================
    advisory = inspection_data.get("personal_advisory") or {}
    fit = str(advisory.get("overall_fit") or "NO_PROFILE").upper()
    adv_accent, adv_bg, adv_border = _STATUS_THEME.get(fit, (_TEXT_DARK, _BG_LIGHT, _BORDER))
    adv_summary_lines = _wrap_lines(advisory.get("summary") or "No personal health profile configured.", 84)
    adv_alerts: list[str] = []
    for alert in advisory.get("alerts") or []:
        adv_alerts.extend(_wrap_lines(f"- [{alert.get('type', 'ALERT')}] {alert.get('message', '')}", 80))
    disclaimer_lines = _wrap_lines(advisory["disclaimer"], 88) if advisory.get("disclaimer") else []

    adv_card_h = (
        28.0
        + len(adv_summary_lines) * 12.5
        + (len(adv_alerts) * 11.8 + 4.0 if adv_alerts else 0.0)
        + (len(disclaimer_lines) * 10.5 + 4.0 if disclaimer_lines else 0.0)
        + 10.0
    )
    _ensure_space(adv_card_h + 26.0)
    _section_heading("1. Personal Health & Allergy Advisory")

    card_bottom = y - adv_card_h
    _rect(margin_x, card_bottom, content_w, adv_card_h, fill=adv_bg, stroke=adv_border, line_w=0.8)
    _rect(margin_x, card_bottom, 4.0, adv_card_h, fill=adv_accent)

    cy = y - 15.0
    mode_txt = advisory.get("advisor_mode") or "none"
    _text(margin_x + 12.0, cy, f"Personal Fit: {fit.replace('_', ' ')}", font="/F2", size=10.5, color=adv_accent)
    _text(margin_x + 210.0, cy, f"Mode: {mode_txt}", font="/F1", size=8.3, color=_TEXT_MUTED)
    cy -= 15.0

    for line in adv_summary_lines:
        _text(margin_x + 12.0, cy, line, font="/F1", size=9.3, color=_TEXT_DARK)
        cy -= 12.5

    if adv_alerts:
        cy -= 2.0
        for line in adv_alerts:
            _text(margin_x + 16.0, cy, line, font="/F2", size=8.8, color=adv_accent)
            cy -= 11.8

    if disclaimer_lines:
        cy -= 3.0
        for line in disclaimer_lines:
            _text(margin_x + 12.0, cy, line, font="/F3", size=8.0, color=_TEXT_MUTED)
            cy -= 10.5

    y = card_bottom - 14.0

    # =========================================================================
    # SECTION 2: ACTION REQUIRED (NON-COMPLIANT & NEEDS REVIEW)
    # =========================================================================
    def _draw_issue_card(f: dict[str, Any], status_key: str) -> None:
        nonlocal y
        accent, bg, border = _STATUS_THEME[status_key]
        rc = str(f.get("rule_code") or "RULE")
        cit = f.get("citation") or {}
        doc_title = cit.get("document_title") or ""
        cite_str = ""
        if cit.get("cite") or cit.get("page_start"):
            cite_str = f"Sec. {cit.get('cite') or '?'}, p. {cit.get('page_start') or '?'}"
        if doc_title and cite_str:
            cite_full = f"{doc_title} - {cite_str}"
        else:
            cite_full = cite_str or doc_title

        obs_lines = _wrap_lines(f"Observed: {_format_observed(f.get('observed_value'))}", 82)
        exp_lines = _wrap_lines(f"Requirement: {f.get('expected_rule') or '-'}", 82)
        rat_lines = _wrap_lines(f"Why Flagged: {f.get('rationale') or '-'}", 82)
        cite_lines = _wrap_lines(f"Citation: {cite_full}", 84) if cite_full else []

        card_h = (
            24.0
            + len(obs_lines) * 12.0
            + len(exp_lines) * 12.0
            + len(rat_lines) * 12.0
            + (len(cite_lines) * 11.0 + 3.0 if cite_lines else 0.0)
            + 10.0
        )
        _ensure_space(card_h + 8.0)

        cb = y - card_h
        _rect(margin_x, cb, content_w, card_h, fill=bg, stroke=border, line_w=0.7)
        _rect(margin_x, cb, 4.0, card_h, fill=accent)

        ty = y - 15.0
        tag = "VIOLATION" if status_key == "NON_COMPLIANT" else "REVIEW NEEDED"
        _text(margin_x + 12.0, ty, f"[{tag}]  {rc}", font="/F2", size=9.8, color=accent)
        ty -= 14.5

        for line in obs_lines:
            _text(margin_x + 12.0, ty, line, font="/F2", size=8.9, color=_TEXT_DARK)
            ty -= 12.0
        for line in exp_lines:
            _text(margin_x + 12.0, ty, line, font="/F1", size=8.9, color=_TEXT_DARK)
            ty -= 12.0
        for line in rat_lines:
            _text(margin_x + 12.0, ty, line, font="/F1", size=8.8, color=_TEXT_MUTED)
            ty -= 12.0
        if cite_lines:
            ty -= 2.0
            link_uri = cit.get("smart_open_url") or cit.get("official_url") or cit.get("mirror_url")
            for i, line in enumerate(cite_lines):
                _text(
                    margin_x + 12.0,
                    ty,
                    line,
                    font="/F3",
                    size=8.3,
                    color=_LINK_BLUE if (link_uri and i == 0) else _TEXT_MUTED,
                    link_uri=str(link_uri) if (link_uri and i == 0) else None,
                    underline=bool(link_uri and i == 0),
                )
                ty -= 11.0

        y = cb - 8.0

    _section_heading(
        "2. Action Required - Failed & Unverified Rules",
        "Prioritized list of statutory violations and physical label items requiring manual verification.",
    )

    if not non_compliant and not needs_review:
        _ensure_space(34.0)
        ok_accent, ok_bg, ok_border = _STATUS_THEME["COMPLIANT"]
        _rect(margin_x, y - 28.0, content_w, 28.0, fill=ok_bg, stroke=ok_border, line_w=0.7)
        _rect(margin_x, y - 28.0, 4.0, 28.0, fill=ok_accent)
        _text(
            margin_x + 12.0,
            y - 17.5,
            "All applicable statutory checks passed with zero violations and no pending manual reviews.",
            font="/F2",
            size=9.5,
            color=ok_accent,
        )
        y -= 38.0
    else:
        if non_compliant:
            _ensure_space(22.0)
            _text(
                margin_x,
                y,
                f"2A. Non-Compliant Rules ({len(non_compliant)} Violation{'s' if len(non_compliant) != 1 else ''})",
                font="/F2",
                size=10.2,
                color=_STATUS_THEME["NON_COMPLIANT"][0],
            )
            y -= 14.0
            for f in non_compliant:
                _draw_issue_card(f, "NON_COMPLIANT")

        if needs_review:
            _ensure_space(22.0)
            _text(
                margin_x,
                y,
                f"2B. Needs Manual Verification ({len(needs_review)} Item{'s' if len(needs_review) != 1 else ''})",
                font="/F2",
                size=10.2,
                color=_STATUS_THEME["NEEDS_REVIEW"][0],
            )
            y -= 14.0
            for f in needs_review:
                _draw_issue_card(f, "NEEDS_REVIEW")

    y -= 4.0

    # =========================================================================
    # SECTION 3: PASSED & EXEMPT LAWS (COMPACT SUMMARY)
    # =========================================================================
    _section_heading(
        f"3. Passed & Exempt Laws Summary ({len(compliant)} Passed / {len(not_applicable)} N/A)",
        f"Passed {len(compliant)} of {applicable_total} applicable statutory rules. Shown compactly for quick review.",
    )

    if compliant:
        ok_accent, _, _ = _STATUS_THEME["COMPLIANT"]
        row_h = 15.5
        for idx, f in enumerate(compliant):
            _ensure_space(row_h + 4.0)
            rc = str(f.get("rule_code") or "RULE")
            cit = f.get("citation") or {}
            cite_part = f"Sec. {cit.get('cite')} (p.{cit.get('page_start')})" if cit.get("cite") else "-"
            if idx % 2 == 0:
                _rect(margin_x, y - row_h + 4.0, content_w, row_h, fill=_BG_LIGHT)
            _text(margin_x + 6.0, y - 7.5, "[PASS]", font="/F2", size=8.2, color=ok_accent)
            _text(margin_x + 44.0, y - 7.5, rc[:54], font="/F1", size=8.5, color=_TEXT_DARK)
            _text(margin_x + 385.0, y - 7.5, cite_part[:26], font="/F1", size=8.2, color=_TEXT_MUTED)
            y -= row_h
        y -= 8.0
    else:
        _ensure_space(16.0)
        _text(margin_x + 6.0, y, "No rules recorded as COMPLIANT.", font="/F1", size=8.8, color=_TEXT_MUTED)
        y -= 16.0

    if not_applicable:
        na_codes = ", ".join(str(f.get("rule_code") or "RULE") for f in not_applicable)
        na_lines = _wrap_lines(f"Not Applicable ({len(not_applicable)} rules exempt for this product): {na_codes}", 88)
        box_h = len(na_lines) * 11.2 + 12.0
        _ensure_space(box_h + 6.0)
        _rect(margin_x, y - box_h, content_w, box_h, fill=_BG_LIGHT, stroke=_BORDER, line_w=0.6)
        ty = y - 13.0
        for line in na_lines:
            _text(margin_x + 8.0, ty, line, font="/F1", size=8.2, color=_TEXT_MUTED)
            ty -= 11.2
        y -= box_h + 12.0

    # =========================================================================
    # SECTION 4: LEGAL SOURCES & VERIFICATION LINKS
    # =========================================================================
    _section_heading("4. Legal Sources & Official Verification Links")
    legal_sources: list[dict[str, Any]] = inspection_data.get("legal_sources") or []
    if not legal_sources:
        _ensure_space(18.0)
        _text(margin_x + 6.0, y, "No document citations attached to this inspection.", font="/F1", size=8.8, color=_TEXT_MUTED)
        y -= 16.0
    else:
        for src in legal_sources:
            sha_short = str(src.get("document_sha256") or "")[:12] or "-"
            title_lines = _wrap_lines(f"{src.get('title') or 'Regulation'}  (SHA-256: {sha_short})", 82)
            cited = src.get("cited_clauses") or []
            c_txt = ", ".join(
                f"Sec. {c.get('cite')} (p.{c.get('page_start')})"
                for c in cited[:10]
                if c.get("cite")
            )
            cite_lines = _wrap_lines(f"Referenced Clauses: {c_txt}", 84) if c_txt else []
            has_off = bool(src.get("official_url"))
            has_mir = bool(src.get("mirror_url"))
            links_row = 13.0 if (has_off or has_mir) else 0.0

            src_h = len(title_lines) * 12.0 + len(cite_lines) * 11.0 + links_row + 14.0
            _ensure_space(src_h + 8.0)
            sb = y - src_h
            _rect(margin_x, sb, content_w, src_h, fill=_BG_LIGHT, stroke=_BORDER, line_w=0.6)

            ty = y - 14.0
            for line in title_lines:
                _text(margin_x + 10.0, ty, line, font="/F2", size=9.1, color=_NAVY)
                ty -= 12.0
            if has_off or has_mir:
                lx = margin_x + 10.0
                if has_off:
                    _text(
                        lx,
                        ty,
                        "Open Official Govt PDF",
                        font="/F2",
                        size=8.4,
                        color=_LINK_BLUE,
                        link_uri=str(src["official_url"]),
                        underline=True,
                    )
                    lx += 135.0
                if has_mir:
                    _text(
                        lx,
                        ty,
                        "Open Drive Backup PDF",
                        font="/F2",
                        size=8.4,
                        color=_LINK_BLUE,
                        link_uri=str(src["mirror_url"]),
                        underline=True,
                    )
                ty -= 13.0
            for line in cite_lines:
                _text(margin_x + 10.0, ty, line, font="/F1", size=8.2, color=_TEXT_MUTED)
                ty -= 11.0

            y = sb - 8.0

    if cur_ops:
        pages.append((cur_ops, cur_links))
    if not pages:
        pages.append((["BT /F1 10 Tf 40 780 Td (Empty Report) Tj ET"], []))

    return _assemble_pdf(
        pages,
        footer_left=f"LabelCompliance Report  |  Inspection #{insp_id}  |  {prod_name[:40]}",
    )