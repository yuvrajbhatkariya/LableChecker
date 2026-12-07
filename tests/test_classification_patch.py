import pymupdf

from app.ingestion.blocks import TextBlock, content_blocks, is_page_furniture
from app.ingestion.page_router import _classify_with_blocks, _legacy_font_names
from app.integrations.gemini_ocr import native_text_garble


def test_romanized_chanakya_gazette_header_is_furniture():
    header = TextBlock(
        "¹Hkkx IIIµ[k.M 4º Hkkjr dk jkti=k % vlk/kj.k 13",
        [77.9, 40.0, 537.5, 51.9],
        [612.0, 792.0],
        language="unknown",
    )
    assert is_page_furniture(header, 13)
    body = TextBlock(
        "3. General Requirements. Every food business operator shall ensure compliance.",
        [76.6, 60.0, 536.0, 110.0],
        [612.0, 792.0],
        language="en",
    )
    assert not is_page_furniture(body, 13)
    assert content_blocks(13, [header, body]) == [body]


def test_known_wingdings_bullets_do_not_mark_hindi_text_garbled():
    text = "खाद्य पैकेजिंग की आवश्यकताएँ  \uf0a7  मानक सूची"
    assert native_text_garble(text) == (False, True)


def test_single_embedded_ascii_character_does_not_mark_native_hindi_garbled():
    assert native_text_garble("पैकेजिंग a सामग्री की जाँच") == (False, True)


def test_dense_embedded_ascii_corruption_is_still_detected():
    text = "पैaकेbजिंग cसामdग्री eनिfयम"
    garbled, likely_hindi = native_text_garble(text)
    assert garbled is True
    assert likely_hindi is True


def test_legacy_font_in_header_does_not_classify_english_body_as_garbled():
    class FakePage:
        number = 12
        rect = pymupdf.Rect(0, 0, 612, 792)

        def get_image_info(self, **_kwargs):
            return []

        def get_text(self, kind):
            assert kind == "dict"
            return {
                "blocks": [
                    {
                        "lines": [
                            {
                                "spans": [
                                    {
                                        "text": "¹Hkkx IIIµ[k.M 4º Hkkjr dk jkti=k % vlk/kj.k 13",
                                        "font": "Devnagari-ChanakyaNormal",
                                        "bbox": [77.9, 40.0, 537.5, 51.9],
                                    },
                                    {
                                        "text": "3. General Requirements. Every food business operator shall ensure compliance.",
                                        "font": "Times-Roman",
                                        "bbox": [76.6, 60.0, 536.0, 110.0],
                                    },
                                ]
                            }
                        ]
                    }
                ]
            }

    page = FakePage()
    header = TextBlock(
        "¹Hkkx IIIµ[k.M 4º Hkkjr dk jkti=k % vlk/kj.k 13",
        [77.9, 40.0, 537.5, 51.9],
        [612.0, 792.0],
        language="unknown",
    )
    body = TextBlock(
        "3. General Requirements. Every food business operator shall ensure compliance.",
        [76.6, 60.0, 536.0, 110.0],
        [612.0, 792.0],
        language="en",
    )
    assert _legacy_font_names(page, [body]) == ("Times-Roman",)
    lang, kind, _ = _classify_with_blocks(page, [header, body])
    assert (lang, kind) == ("en", "text")
