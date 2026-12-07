from pathlib import Path

import pymupdf
from PIL import Image

from app.config import Settings
from app.ingestion.blocks import (
    TextBlock,
    collapse_overprint_repeats,
    content_blocks,
    page_language_of,
)
from app.ingestion.page_router import (
    PageInfo,
    _deduplicate_rectangles,
    _safe_stem,
    extract_tables,
    read_pdf,
    render_png,
    sections,
    to_blocks,
)


def _settings(tmp_path):
    return Settings(
        gemini_api_key=None,
        gemini_model="gemini-2.5-flash",
        asset_dir=tmp_path / "assets",
        ocr_cache_dir=tmp_path / "cache",
        max_pdf_pages=100,
        max_ocr_pages_per_run=100,
        max_render_pixels=1_000_000,
        ocr_dpi=300,
        figure_dpi=150,
        gemini_max_output_tokens=8192,
        gemini_max_retries=1,
        gemini_retry_base_seconds=0,
    )


def test_overprinted_heading_is_collapsed():
    line = "साधारण सिद्धांत 4. साधारण सिद्धांत 4. साधारण सिद्धांत 4. साधारण सिद्धांत 4."
    assert collapse_overprint_repeats(line) == "साधारण सिद्धांत 4."


def test_safe_stem_removes_path_and_unicode_characters():
    assert _safe_stem("../../अधिनियम file") == "file"


def test_hindi_page_with_short_english_abbreviation_is_not_mixed():
    text = ("यह खाद्य नियमों का हिंदी पाठ है। " * 30) + "(Mfg by, Mfd by)"
    assert page_language_of(text) == "hi"


def test_page_is_mixed_only_when_both_scripts_are_substantive():
    text = ("यह हिंदी नियमों का पाठ है। " * 30) + ("The package shall display its name. " * 20)
    assert page_language_of(text) == "mixed"


def test_gazette_running_header_is_removed_from_content_blocks():
    header = TextBlock(
        "2 THE GAZETTE OF INDIA : EXTRAORDINARY [PART III—SEC. 4]",
        [60, 32, 535, 52],
        [595, 842],
        language="en",
    )
    body = TextBlock(
        "खाद्य सुरक्षा और मानक विनियमों का पाठ।",
        [60, 60, 535, 90],
        [595, 842],
        language="hi",
    )
    assert content_blocks(2, [header, body]) == [body]


def test_rectangle_deduplication_does_not_union_chained_boxes():
    candidates = [
        (pymupdf.Rect(0, 0, 100, 100), "drawing"),
        (pymupdf.Rect(2, 2, 98, 98), "image"),
        (pymupdf.Rect(90, 90, 180, 180), "drawing"),
    ]
    result = _deduplicate_rectangles(candidates)
    assert len(result) == 2
    assert result[0][0] == pymupdf.Rect(0, 0, 100, 100)
    assert result[1][0] == pymupdf.Rect(90, 90, 180, 180)


def test_render_respects_pixel_budget(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page(width=7200, height=7200)
    png = render_png(page, dpi=300, max_pixels=250_000)
    image_path = tmp_path / "render.png"
    image_path.write_bytes(png)
    with Image.open(image_path) as image:
        assert image.width * image.height <= 250_000
    pdf.close()


def test_read_pdf_uses_injected_ocr_for_scan_and_retains_output(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page(width=300, height=300)
    image = Image.new("RGB", (500, 500), "white")
    image_path = tmp_path / "scan.png"
    image.save(image_path)
    page.insert_image(page.rect, filename=str(image_path))
    pdf_path = tmp_path / "scan.pdf"
    pdf.save(pdf_path)
    pdf.close()

    calls = []

    def fake_ocr(_image):
        calls.append(True)
        return "The package shall display the net quantity and MRP."

    pages = read_pdf(pdf_path, tmp_path / "assets", ocr=fake_ocr, config=_settings(tmp_path))
    assert calls == [True]
    assert pages[0].kind == "ocr"
    assert "net quantity" in pages[0].text
    assert pages[0].warnings


def test_suspicious_ocr_is_saved_and_not_sent_to_hierarchy(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page(width=300, height=300)
    image = Image.new("RGB", (500, 500), "white")
    image_path = tmp_path / "scan.png"
    image.save(image_path)
    page.insert_image(page.rect, filename=str(image_path))
    pdf_path = tmp_path / "scan.pdf"
    pdf.save(pdf_path)
    pdf.close()

    pages = read_pdf(
        pdf_path,
        tmp_path / "assets",
        ocr=lambda _image: "पैकेज\x04 की जानकारी",
        config=_settings(tmp_path),
    )
    assert pages[0].kind == "ocr_failed"
    assert pages[0].text == ""
    raw_files = list((tmp_path / "assets").rglob("page_0001_raw.txt"))
    assert raw_files
    assert "\x04" in raw_files[0].read_text(encoding="utf-8")
    assert to_blocks(pages) == []


def test_hindi_skip_does_not_keep_mixed_text():
    english = TextBlock("The product shall display its name.", [0, 10, 250, 40], [300, 300], language="en")
    hindi = TextBlock("उत्पाद का नाम घोषित किया जाए।", [0, 50, 250, 80], [300, 300], language="hi")
    page = PageInfo(
        page=1,
        lang="mixed",
        kind="text",
        text=english.text + "\n" + hindi.text,
        text_blocks=[english, hindi],
    )
    language, runs = sections([page])[0]
    assert language == "en"
    assert to_blocks(runs)[0]["text"] == english.text


def test_mixed_page_sections_preserve_vertical_source_order():
    header = TextBlock(
        "[भाग III—खण्ड 4] भारत का राजपत्र : असाधारण 27",
        [60, 32, 531, 52],
        [595, 842],
        language="hi",
    )
    hindi = TextBlock(
        "ग्लूटेन मुक्त उत्पादों की लेबलिंग।",
        [60, 60, 535, 120],
        [595, 842],
        language="hi",
    )
    english = TextBlock(
        "FOOD SAFETY AND STANDARDS AUTHORITY OF INDIA NOTIFICATION",
        [60, 400, 535, 450],
        [595, 842],
        language="en",
    )
    page = PageInfo(
        page=27,
        lang="mixed",
        kind="text",
        text=header.text + "\n" + hindi.text + "\n" + english.text,
        text_blocks=[header, hindi, english],
        page_size=[595, 842],
    )

    runs = sections([page])
    assert [language for language, _ in runs] == ["hi", "en"]
    assert [run[0].page for _, run in runs] == [27, 27]
    assert all("THE GAZETTE" not in block["text"] for _, run in runs for block in to_blocks(run))


def test_unsplittable_mixed_page_is_never_passed_to_hierarchy():
    block = TextBlock(
        "English text और हिन्दी पाठ",
        [0, 10, 250, 40],
        [300, 300],
        language="mixed",
    )
    page = PageInfo(page=1, lang="mixed", kind="mixed_review", text=block.text, text_blocks=[block])
    language, run = sections([page])[0]
    assert language == "mixed"
    assert to_blocks(run) == []


def test_review_pages_are_excluded_unless_explicitly_requested():
    block = TextBlock("Read this text.", [0, 0, 100, 30], [300, 300], source="ocr", language="en")
    page = PageInfo(page=1, lang="en", kind="ocr_review", text=block.text, text_blocks=[block])
    assert to_blocks([page]) == []
    assert to_blocks([page], include_review=True)[0]["text"] == block.text


def test_ocr_page_budget_stops_excessive_ocr_calls(tmp_path):
    pdf = pymupdf.open()
    image = Image.new("RGB", (500, 500), "white")
    image_path = tmp_path / "scan.png"
    image.save(image_path)
    for _ in range(2):
        page = pdf.new_page(width=300, height=300)
        page.insert_image(page.rect, filename=str(image_path))
    pdf_path = tmp_path / "two_scans.pdf"
    pdf.save(pdf_path)
    pdf.close()

    base = _settings(tmp_path)
    limited = Settings(
        gemini_api_key=None,
        gemini_model=base.gemini_model,
        asset_dir=base.asset_dir,
        ocr_cache_dir=base.ocr_cache_dir,
        max_pdf_pages=base.max_pdf_pages,
        max_ocr_pages_per_run=1,
        max_render_pixels=base.max_render_pixels,
        ocr_dpi=base.ocr_dpi,
        figure_dpi=base.figure_dpi,
        gemini_max_output_tokens=base.gemini_max_output_tokens,
        gemini_max_retries=base.gemini_max_retries,
        gemini_retry_base_seconds=base.gemini_retry_base_seconds,
    )
    calls = []
    pages = read_pdf(
        pdf_path,
        tmp_path / "assets",
        ocr=lambda _image: calls.append(True) or "The package shall show its name and net quantity.",
        config=limited,
    )
    assert calls == [True]
    assert pages[0].kind == "ocr"
    assert pages[1].kind == "ocr_failed"
    assert any("budget reached" in warning for warning in pages[1].warnings)


def test_skipped_hindi_page_does_not_write_figure_assets(tmp_path, monkeypatch):
    import app.ingestion.page_router as router

    pdf = pymupdf.open()
    pdf.new_page(width=300, height=300)
    pdf_path = tmp_path / "hindi.pdf"
    pdf.save(pdf_path)
    pdf.close()

    def fake_blocks(_page):
        return [TextBlock("हिन्दी का मूल पाठ", [10, 10, 200, 40], [300, 300], language="hi")]

    monkeypatch.setattr(router, "extract_native_blocks", fake_blocks)
    monkeypatch.setattr(router, "_classify_with_blocks", lambda _page, _blocks: ("hi", "text", "हिन्दी का मूल पाठ"))
    monkeypatch.setattr(
        router,
        "extract_figures",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("figures should not be extracted")),
    )
    pages = router.read_pdf(
        pdf_path,
        tmp_path / "assets",
        hindi_mode="skip",
        config=_settings(tmp_path),
    )
    assert pages[0].kind == "skipped"
    assert not (tmp_path / "assets").exists()


def test_text_strategy_does_not_misclassify_legal_enumeration_as_table():
    pdf = pymupdf.open()
    page = pdf.new_page(width=300, height=300)
    page.insert_text(
        (50, 60),
        "1. General requirements\n"
        "(1) Every package shall carry information\n"
        "(a) name of food\n"
        "(b) net quantity",
    )

    tables = extract_tables(page)
    assert tables == []
    pdf.close()


def test_ruled_native_table_is_still_extracted():
    pdf = pymupdf.open()
    page = pdf.new_page(width=300, height=200)
    for x in (20, 150, 280):
        page.draw_line((x, 30), (x, 130))
    for y in (30, 80, 130):
        page.draw_line((20, y), (280, y))
    for x, y, value in (
        (25, 50, "Nutrient"),
        (155, 50, "Value"),
        (25, 100, "Energy"),
        (155, 100, "450 kcal"),
    ):
        page.insert_text((x, y), value)

    tables = extract_tables(page)
    assert tables
    assert tables[0]["rows"] == [["Nutrient", "Value"], ["Energy", "450 kcal"]]
    pdf.close()


def test_text_strategy_does_not_capture_wrapped_paragraphs_as_narrow_table():
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)
    page.insert_text((55, 70), "CHAPTER I - GENERAL")
    page.insert_text(
        (55, 110),
        "1. General requirements.- (1) Every package shall carry the following information:",
    )
    page.insert_text(
        (75, 145),
        "(a) the name of food; (b) the net quantity; and (c) the manufacturer name.",
    )
    page.insert_text((55, 190), "(2) The information shall be clear and legible.")
    page.insert_text((55, 250), "SCHEDULE I - NUTRITIONAL CLAIMS")
    page.insert_text((55, 285), "1. Energy shall be not more than 40 kcal.")

    tables = extract_tables(page)
    assert tables == []
    pdf.close()


def test_unruled_text_table_candidate_does_not_mask_native_legal_text():
    block = TextBlock(
        "5. Labelling requirements. Every package shall carry the following information.",
        [60, 100, 530, 130],
        [595, 842],
        language="en",
    )
    page = PageInfo(
        page=30,
        lang="en",
        kind="text",
        text=block.text,
        text_blocks=[block],
        tables=[{
            "bbox": [60, 40, 535, 780],
            "rows": [["5.", "Labelling", "requirements"]],
            "source": "pymupdf:text",
        }],
    )
    assert to_blocks([page])[0]["text"] == block.text


def test_ruled_table_cells_are_still_excluded_from_hierarchy_text():
    block = TextBlock(
        "Ingredients | Declaration",
        [60, 100, 530, 130],
        [595, 842],
        language="en",
    )
    page = PageInfo(
        page=22,
        lang="en",
        kind="text",
        text=block.text,
        text_blocks=[block],
        tables=[{
            "bbox": [50, 80, 540, 150],
            "rows": [["Ingredients", "Declaration"]],
            "source": "pymupdf:lines",
        }],
    )
    assert to_blocks([page]) == []


def test_text_table_candidate_requires_repeated_coherent_rows():
    from app.ingestion.page_router import _looks_like_structured_text_table

    fragmented_prose = [
        ["(1)", "Every", "package", "shall", "carry", "the", "following", "information"]
        for _ in range(15)
    ]
    real_table = [
        ["Ingredient name", "Required declaration", "Reference"],
        ["Polyols", "May have laxative effect", "10% or more"],
        ["Polydextrose", "May have laxative effect", "10% or more"],
        ["Added caffeine", "Contains caffeine", "Declare ppm"],
        ["Isomaltulose", "Contains isomaltulose", "Per 100 g"],
        ["Sodium", "Additional sodium declaration", "As applicable"],
        ["Artificial sweetener", "Not recommended for children", "As applicable"],
        ["Aspartame", "Not for phenylketonurics", "As applicable"],
        ["Glutamate", "Contains monosodium glutamate", "As applicable"],
        ["Trehalose", "Contains trehalose", "As applicable"],
        ["Dietary fibre", "Contains dietary fibre", "As applicable"],
        ["Plant sterol", "Use under medical supervision", "As applicable"],
    ]
    assert not _looks_like_structured_text_table(fragmented_prose)
    assert _looks_like_structured_text_table(real_table)


def test_mixed_language_text_table_candidate_is_not_trusted():
    from app.ingestion.page_router import _looks_like_structured_text_table

    # A page transition from Hindi clauses to an English translation can look
    # columnar to PyMuPDF, but it is not a table.
    rows = [
        ["हिंदी प्रावधान और व्याख्या जो इस पंक्ति में लिखे गए हैं", "English notification and translation"],
        ["खाद्य सुरक्षा और मानक विनियम", "Food Safety and Standards Regulations"],
    ] * 8
    assert _looks_like_structured_text_table(rows)
    assert page_language_of(" ".join(cell for row in rows for cell in row)) == "mixed"


def _write_empty_pdf(path, *, width=300, height=600):
    pdf = pymupdf.open()
    pdf.new_page(width=width, height=height)
    pdf.save(path)
    pdf.close()


def test_hindi_ocr_mode_replaces_native_hindi_text_even_when_text_layer_exists(tmp_path, monkeypatch):
    import app.ingestion.page_router as router

    pdf_path = tmp_path / "hindi.pdf"
    _write_empty_pdf(pdf_path)
    hindi_block = TextBlock(
        "यह हिंदी कानूनी प्रावधान का मूल पाठ है।",
        [20, 340, 280, 470],
        [300, 600],
        language="hi",
    )
    monkeypatch.setattr(router, "extract_native_blocks", lambda _page: [hindi_block])
    monkeypatch.setattr(
        router,
        "_classify_with_blocks",
        lambda _page, _blocks: ("hi", "text", hindi_block.text),
    )

    rendered_sizes = []

    def fake_ocr(png_bytes):
        with Image.open(__import__("io").BytesIO(png_bytes)) as image:
            rendered_sizes.append(image.size)
        return "यह खाद्य सुरक्षा और मानक विनियमों का सत्यापित हिंदी पाठ है। " * 8

    pages = read_pdf(
        pdf_path,
        tmp_path / "assets",
        hindi_mode="ocr",
        ocr=fake_ocr,
        config=_settings(tmp_path),
    )

    assert len(rendered_sizes) == 1
    assert rendered_sizes[0][1] < 600  # OCR renders the Hindi text region, not the full page.
    assert pages[0].kind == "ocr"
    assert pages[0].lang == "hi"
    assert pages[0].text_blocks[0].source == "ocr:custom"
    assert "सत्यापित हिंदी पाठ" in pages[0].text
    assert "मूल पाठ" not in pages[0].text


def test_mixed_transition_page_ocr_replaces_only_hindi_and_preserves_english(tmp_path, monkeypatch):
    import app.ingestion.page_router as router

    pdf_path = tmp_path / "transition.pdf"
    _write_empty_pdf(pdf_path)
    hindi_block = TextBlock(
        "यह हिंदी अधिसूचना का अंतिम भाग है।",
        [20, 350, 280, 440],
        [300, 600],
        language="hi",
    )
    english_block = TextBlock(
        "FOOD SAFETY AND STANDARDS AUTHORITY OF INDIA. The regulations shall apply.",
        [20, 490, 280, 570],
        [300, 600],
        language="en",
    )
    monkeypatch.setattr(
        router, "extract_native_blocks", lambda _page: [hindi_block, english_block]
    )
    monkeypatch.setattr(
        router,
        "_classify_with_blocks",
        lambda _page, _blocks: ("mixed", "text", hindi_block.text + "\\n" + english_block.text),
    )

    rendered_sizes = []

    def fake_ocr(png_bytes):
        with Image.open(__import__("io").BytesIO(png_bytes)) as image:
            rendered_sizes.append(image.size)
        return "यह हिंदी अधिसूचना का सही अंतिम भाग है। " * 8

    pages = read_pdf(
        pdf_path,
        tmp_path / "assets",
        hindi_mode="ocr",
        ocr=fake_ocr,
        config=_settings(tmp_path),
    )

    page = pages[0]
    assert len(rendered_sizes) == 1
    assert rendered_sizes[0][1] < 600  # crop excludes the English translation below it.
    assert page.kind == "ocr"
    assert page.lang == "mixed"
    assert any(block.source == "ocr:custom" and block.language == "hi" for block in page.text_blocks)
    assert any(block.source == "native" and block.language == "en" for block in page.text_blocks)
    assert "सही अंतिम भाग" in page.text
    assert "FOOD SAFETY AND STANDARDS AUTHORITY" in page.text

    runs = sections(page for page in pages)
    assert [language for language, _ in runs] == ["hi", "en"]
    english_blocks = to_blocks(runs[1][1])
    assert any("FOOD SAFETY" in block["text"] for block in english_blocks)


def test_hindi_native_mode_explicitly_bypasses_forced_ocr(tmp_path, monkeypatch):
    import app.ingestion.page_router as router

    pdf_path = tmp_path / "hindi-native.pdf"
    _write_empty_pdf(pdf_path)
    hindi_block = TextBlock(
        "यह हिंदी पाठ है।",
        [20, 50, 280, 160],
        [300, 600],
        language="hi",
    )
    monkeypatch.setattr(router, "extract_native_blocks", lambda _page: [hindi_block])
    monkeypatch.setattr(
        router,
        "_classify_with_blocks",
        lambda _page, _blocks: ("hi", "text", hindi_block.text),
    )

    def unexpected_ocr(_png_bytes):
        raise AssertionError("OCR must not run in explicit native mode")

    pages = read_pdf(
        pdf_path,
        tmp_path / "assets",
        hindi_mode="native",
        ocr=unexpected_ocr,
        config=_settings(tmp_path),
    )

    assert pages[0].kind == "text"
    assert pages[0].text == hindi_block.text


def test_source_review_is_language_specific_on_bilingual_ocr_page():
    from scripts.ingest_pdf import _source_review_for_language

    page = PageInfo(
        page=27,
        lang="mixed",
        kind="ocr",
        text_blocks=[
            TextBlock("हिंदी अनुवाद", [0, 50, 300, 300], [595, 842], source="ocr:gemini", language="hi"),
            TextBlock("English translation", [0, 330, 300, 500], [595, 842], source="native", language="en"),
        ],
    )

    assert _source_review_for_language("hi", [page]) == "ocr_transcription_pending_human_verification"
    assert _source_review_for_language("en", [page]) == "native_text"
