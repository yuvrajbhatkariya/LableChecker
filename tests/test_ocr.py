import sys
from types import ModuleType, SimpleNamespace

from app.config import Settings
from app.integrations.gemini_ocr import (
    GeminiOCR,
    native_text_garble,
    validate_ocr_text,
)


def _settings(tmp_path, *, api_key="test-key"):
    return Settings(
        gemini_api_key=api_key,
        gemini_model="gemini-2.5-flash",
        asset_dir=tmp_path / "assets",
        ocr_cache_dir=tmp_path / "cache",
        max_pdf_pages=100,
        max_ocr_pages_per_run=100,
        max_render_pixels=1_000_000,
        ocr_dpi=200,
        figure_dpi=150,
        gemini_max_output_tokens=8192,
        gemini_max_retries=2,
        gemini_retry_base_seconds=0,
    )


def test_valid_hindi_legal_numbers_are_not_rejected():
    text = "विनियम 5क, 15ख, 1ली अनुसूची, 2रा भाग और 100ग्रा मात्रा।"
    assert validate_ocr_text(text).status == "ok"


def test_single_embedded_ascii_character_is_warning_not_rejection():
    text = "इस प्रावधान का उदाहरण िस9ांत है। " + "सामान्य हिंदी वाक्य। " * 10
    verdict = validate_ocr_text(text)
    assert verdict.status == "warn"
    assert verdict.text == text.strip()


def test_dense_legacy_corruption_is_rejected():
    text = " ".join(["िस9ांत", "सM य", "पb ट", "उपभोD ता"] * 8)
    assert validate_ocr_text(text).status == "reject"


def test_legacy_ascii_hindi_transcription_is_rejected():
    assert validate_ocr_text("lk/kkj vf/kfu fu;e Hkkjr").status == "reject"


def test_control_characters_are_rejected():
    verdict = validate_ocr_text("पैकेज\x04 की जानकारी")
    assert verdict.status == "reject"
    assert "U+0004" in verdict.issues[0]


def test_illegible_placeholder_requires_review():
    verdict = validate_ocr_text("Food label [ILLEGIBLE] mandatory text")
    assert verdict.status == "warn"


def test_legacy_font_and_kruti_artifact_detection():
    garbled, hindi = native_text_garble("plain English string", ("ABCDEE+Kruti Dev 010",))
    assert (garbled, hindi) == (True, True)
    garbled, hindi = native_text_garble("lk/kkj vf/kfu fu;e")
    assert (garbled, hindi) == (True, True)


def test_valid_hindi_text_layer_is_not_marked_garbled():
    text = "खाद्य सुरक्षा और मानक अधिनियम के अंतर्गत बने विनियमों का पालन किया जाए।"
    assert native_text_garble(text) == (False, True)


def test_symbol_font_bullet_is_not_mistaken_for_hindi_font_corruption():
    text = "निम्नलिखित घोषणाएं हों: \uf0b7 उत्पाद में यह घोषणा होनी चाहिए।"
    assert native_text_garble(text) == (False, True)


def test_unrecognized_private_use_character_is_still_flagged():
    text = "निम्नलिखित घोषणाएं हों: \ue123 उत्पाद में यह घोषणा होनी चाहिए।"
    assert native_text_garble(text) == (True, True)


def test_gemini_ocr_cache_avoids_repeated_provider_call(tmp_path, monkeypatch):
    calls = {"client": 0, "request": 0}

    class FakePart:
        @staticmethod
        def from_bytes(**kwargs):
            return kwargs

    fake_types = SimpleNamespace(
        Part=FakePart,
        GenerateContentConfig=lambda **kwargs: kwargs,
        AutomaticFunctionCallingConfig=lambda **kwargs: kwargs,
    )
    fake_genai_module = ModuleType("google.genai")
    fake_genai_module.types = fake_types
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai_module)

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["request"] += 1
            return SimpleNamespace(text="Transcribed legal text.", candidates=[])

    class FakeClient:
        models = FakeModels()

    def client_factory(api_key):
        calls["client"] += 1
        assert api_key == "test-key"
        return FakeClient()

    ocr = GeminiOCR(_settings(tmp_path), client_factory=client_factory, prompt="prompt-v1")
    assert ocr(b"png-bytes") == "Transcribed legal text."
    assert ocr(b"png-bytes") == "Transcribed legal text."
    assert calls == {"client": 1, "request": 1}


def test_gemini_ocr_fails_clearly_without_api_key(tmp_path):
    ocr = GeminiOCR(_settings(tmp_path, api_key=None), prompt="prompt")
    try:
        ocr(b"png-bytes")
    except RuntimeError as exc:
        assert "GEMINI_API_KEY" in str(exc)
    else:
        raise AssertionError("Expected missing API key to fail")


def test_gemini_ocr_retries_retryable_provider_failure(tmp_path, monkeypatch):
    import sys
    from types import ModuleType

    class FakePart:
        @staticmethod
        def from_bytes(**kwargs):
            return kwargs

    fake_types = SimpleNamespace(
        Part=FakePart,
        GenerateContentConfig=lambda **kwargs: kwargs,
        AutomaticFunctionCallingConfig=lambda **kwargs: kwargs,
    )
    fake_genai_module = ModuleType("google.genai")
    fake_genai_module.types = fake_types
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai_module)

    calls = {"request": 0}

    class TemporaryFailure(Exception):
        code = 503

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["request"] += 1
            if calls["request"] == 1:
                raise TemporaryFailure("temporary provider failure")
            return SimpleNamespace(text="The legal text is readable.", candidates=[])

    class FakeClient:
        models = FakeModels()

    ocr = GeminiOCR(
        _settings(tmp_path),
        client_factory=lambda _key: FakeClient(),
        prompt="retry-test",
    )
    assert ocr(b"retry-image") == "The legal text is readable."
    assert calls["request"] == 2


def test_gemini_ocr_rejects_truncated_response(tmp_path, monkeypatch):
    import sys
    from types import ModuleType

    class FakePart:
        @staticmethod
        def from_bytes(**kwargs):
            return kwargs

    fake_types = SimpleNamespace(
        Part=FakePart,
        GenerateContentConfig=lambda **kwargs: kwargs,
        AutomaticFunctionCallingConfig=lambda **kwargs: kwargs,
    )
    fake_genai_module = ModuleType("google.genai")
    fake_genai_module.types = fake_types
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai_module)

    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(
                text="Incomplete transcription",
                candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="MAX_TOKENS"))],
            )

    class FakeClient:
        models = FakeModels()

    ocr = GeminiOCR(
        _settings(tmp_path),
        client_factory=lambda _key: FakeClient(),
        prompt="truncation-test",
    )
    try:
        ocr(b"truncated-image")
    except RuntimeError as exc:
        assert "truncated" in str(exc).lower()
    else:
        raise AssertionError("Expected truncated response to be rejected")


def test_gemini_ocr_retries_status_code_503(tmp_path, monkeypatch):
    class FakePart:
        @staticmethod
        def from_bytes(**kwargs):
            return kwargs

    fake_types = SimpleNamespace(
        Part=FakePart,
        GenerateContentConfig=lambda **kwargs: kwargs,
        AutomaticFunctionCallingConfig=lambda **kwargs: kwargs,
    )
    fake_genai_module = ModuleType("google.genai")
    fake_genai_module.types = fake_types
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai_module)

    calls = {"count": 0}

    class TemporaryFailure(Exception):
        status_code = 503

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                raise TemporaryFailure("temporary service failure")
            return SimpleNamespace(text="Complete legal transcription.", candidates=[])

    class FakeClient:
        models = FakeModels()

    ocr = GeminiOCR(
        _settings(tmp_path),
        client_factory=lambda _key: FakeClient(),
        prompt="status-code-retry-test",
    )
    assert ocr(b"status-code-retry-image") == "Complete legal transcription."
    assert calls["count"] == 2


def test_missing_prompt_is_reported_when_ocr_is_initialized(tmp_path, monkeypatch):
    import app.integrations.gemini_ocr as module

    monkeypatch.setattr(module, "PROMPT_PATH", tmp_path / "missing_prompt.md")
    try:
        GeminiOCR(_settings(tmp_path))
    except RuntimeError as exc:
        assert "app/prompts/pdf_ocr.md" in str(exc)
    else:
        raise AssertionError("Expected a clear missing-prompt error")
