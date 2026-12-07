"""OCR providers, OCR validation, and a small disk cache."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from app.config import Settings, settings

logger = logging.getLogger(__name__)
PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "pdf_ocr.md"

_DEVA = r"\u0900-\u097f"
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]")
_PUA_RE = re.compile(r"[\ue000-\uf8ff]")
# Common Wingdings/Symbol bullets found in Gazette tables are presentation
# glyphs, not evidence that the underlying native text is corrupt.
_KNOWN_PUA_SYMBOLS = {"\uf0b7", "\uf0a7", "\uf0d8", "\uf0fc"}
_EMBEDDED_ASCII_RE = re.compile(rf"(?<=[{_DEVA}])[A-Za-z0-9](?=[{_DEVA}])")
_KRUTIDEV_ARTIFACT_RE = re.compile(r"(?:lk/kkj|vf/kfu|ea=ky|fu;e|izkIr|Hkkjr)", re.IGNORECASE)
_LEGACY_FONT_RE = re.compile(
    r"(?:kruti|devlys|chanakya|shree.?dev|dv[-_ ]?tt|aps.?\d|krutidev)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class OCRValidation:
    status: str  # ok | warn | reject
    issues: list[str] = field(default_factory=list)
    text: str = ""


def _devanagari_count(text: str) -> int:
    return sum("\u0900" <= char <= "\u097f" for char in text)


def validate_ocr_text(raw_text: str) -> OCRValidation:
    """Reject clear corruption, warn on low-level anomalies, and preserve raw text."""
    text = raw_text.strip().removeprefix("```text").removesuffix("```").strip()
    if not text:
        return OCRValidation("reject", ["empty OCR response"], "")

    controls = sorted({f"U+{ord(char):04X}" for char in _CONTROL_RE.findall(text)})
    if controls:
        return OCRValidation("reject", [f"control/replacement characters: {', '.join(controls)}"], text)

    issues: list[str] = []
    krutidev_hits = len(_KRUTIDEV_ARTIFACT_RE.findall(text))
    if krutidev_hits >= 2:
        return OCRValidation(
            "reject",
            ["possible legacy Hindi font output detected in OCR text"],
            text,
        )
    if krutidev_hits:
        issues.append("possible legacy Hindi font token detected; verify the original page")

    embedded = len(_EMBEDDED_ASCII_RE.findall(text))
    devanagari = _devanagari_count(text)
    density = embedded * 1000 / max(devanagari, 1)
    if embedded >= 3 and density >= 5.0:
        return OCRValidation(
            "reject",
            [f"possible legacy-font corruption: {embedded} ASCII characters embedded in Devanagari words"],
            text,
        )
    if embedded:
        issues.append(f"{embedded} suspicious ASCII character(s) embedded in Devanagari words")
    if "[ILLEGIBLE]" in text:
        issues.append("OCR marked one or more regions as [ILLEGIBLE]")
    return OCRValidation("warn" if issues else "ok", issues, text)


def native_text_garble(text: str, font_names: tuple[str, ...] = ()) -> tuple[bool, bool]:
    """Return (garbled, likely_hindi) for native PDF text-layer output."""
    stripped = text.strip()
    has_devanagari = _devanagari_count(stripped) > 0
    if any(_LEGACY_FONT_RE.search(name) for name in font_names):
        return True, True
    if _KRUTIDEV_ARTIFACT_RE.search(stripped):
        return True, True
    if len(stripped) < 20:
        return False, has_devanagari
    if _CONTROL_RE.search(stripped):
        return True, has_devanagari
    unknown_pua = any(
        char not in _KNOWN_PUA_SYMBOLS for char in _PUA_RE.findall(stripped)
    )
    if has_devanagari and unknown_pua:
        return True, True

    # Match the conservative density threshold used by validate_ocr_text().
    # A single Latin/digit character between Devanagari characters is not
    # sufficient evidence to discard an otherwise readable native page.
    embedded = len(_EMBEDDED_ASCII_RE.findall(stripped))
    devanagari = _devanagari_count(stripped)
    density = embedded * 1000 / max(devanagari, 1)
    if embedded >= 3 and density >= 5.0:
        return True, True
    return False, has_devanagari


class OCRProviderError(RuntimeError):
    """Sanitized OCR provider failure suitable for API/CLI handling."""


class OCRTruncatedError(OCRProviderError):
    """The model stopped before returning a complete transcription."""


def load_ocr_prompt() -> str:
    """Load the version-controlled OCR prompt when OCR is initialized.

    Deliberately do not read prompt files at module import time: test discovery,
    API startup, and non-OCR workflows should work even if an optional prompt
    asset has not yet been installed. Actual Gemini OCR still fails clearly.
    """
    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise OCRProviderError(
            "OCR prompt file is missing. Expected app/prompts/pdf_ocr.md; "
            "restore that file from the project package."
        ) from exc
    if not prompt:
        raise OCRProviderError("OCR prompt file is empty: app/prompts/pdf_ocr.md")
    return prompt


class GeminiOCR:
    """Lazy Gemini OCR client with deterministic settings, disk cache and retries."""

    def __init__(
        self,
        config: Settings = settings,
        *,
        client_factory: Callable[[str], object] | None = None,
        prompt: str | None = None,
    ) -> None:
        self.config = config
        self.client_factory = client_factory
        self.prompt = prompt if prompt is not None else load_ocr_prompt()
        self._client: object | None = None
        self.config.ocr_cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_client(self) -> object:
        if self._client is not None:
            return self._client
        api_key = self.config.gemini_api_key
        if not api_key:
            raise OCRProviderError("GEMINI_API_KEY is not configured.")
        if self.client_factory:
            self._client = self.client_factory(api_key)
        else:
            try:
                from google import genai
            except ImportError as exc:
                raise OCRProviderError("Install google-genai to use Gemini OCR.") from exc
            self._client = genai.Client(api_key=api_key)
        return self._client

    def _cache_path(self, image: bytes) -> Path:
        identity = b"\0".join(
            (
                self.config.gemini_model.encode(),
                self.prompt.encode("utf-8"),
                image,
            )
        )
        digest = hashlib.sha256(identity).hexdigest()
        return self.config.ocr_cache_dir / f"{digest}.json"

    @staticmethod
    def _read_cache(path: Path) -> str | None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            text = payload.get("text")
            return text if isinstance(text, str) and text.strip() else None
        except (OSError, json.JSONDecodeError, AttributeError):
            path.unlink(missing_ok=True)
            return None

    @staticmethod
    def _write_cache(path: Path, text: str, model: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
            ) as handle:
                temporary_path = Path(handle.name)
                json.dump({"model": model, "text": text}, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path:
                temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _is_truncated(response: object) -> bool:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return False
        reason = getattr(candidates[0], "finish_reason", "")
        name = getattr(reason, "name", str(reason)).upper()
        return name.endswith("MAX_TOKENS")

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        response = getattr(exc, "response", None)
        status = (
            getattr(exc, "code", None)
            or getattr(exc, "status_code", None)
            or getattr(response, "status_code", None)
        )
        try:
            if int(status) in {429, 500, 502, 503, 504}:
                return True
        except (TypeError, ValueError):
            pass
        retryable_names = {"TimeoutException", "ConnectError", "ReadError", "WriteError"}
        return (
            isinstance(exc, (TimeoutError, ConnectionError, OSError))
            or exc.__class__.__name__ in retryable_names
        )

    def __call__(self, image: bytes) -> str:
        if not image:
            raise ValueError("OCR image payload is empty")

        cache_path = self._cache_path(image)
        cached = self._read_cache(cache_path) if cache_path.exists() else None
        if cached is not None:
            return cached

        client = self._get_client()
        try:
            from google.genai import types
        except ImportError as exc:
            raise OCRProviderError("Install google-genai to use Gemini OCR.") from exc

        request_config = types.GenerateContentConfig(
            temperature=0.0,
            max_output_tokens=self.config.gemini_max_output_tokens,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        for attempt in range(self.config.gemini_max_retries):
            try:
                response = client.models.generate_content(
                    model=self.config.gemini_model,
                    contents=[types.Part.from_bytes(data=image, mime_type="image/png"), self.prompt],
                    config=request_config,
                )
                if self._is_truncated(response):
                    raise OCRTruncatedError("Gemini OCR output was truncated by the token limit.")

                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    raise OCRProviderError("Gemini OCR returned an empty transcription.")
                self._write_cache(cache_path, text, self.config.gemini_model)
                return text
            except OCRTruncatedError:
                raise
            except OCRProviderError:
                raise
            except Exception as exc:
                if self._retryable(exc) and attempt + 1 < self.config.gemini_max_retries:
                    delay = self.config.gemini_retry_base_seconds * (2**attempt)
                    logger.warning("Transient Gemini OCR failure; retrying in %.1fs", delay)
                    time.sleep(delay)
                    continue
                logger.exception("Gemini OCR request failed")
                raise OCRProviderError(
                    "Gemini OCR request failed. Check application logs for provider details."
                ) from exc

        raise OCRProviderError("Gemini OCR exhausted its retry attempts.")


def tesseract_ocr(image: bytes, languages: str = "eng+hin") -> str:
    """Optional local OCR backend. Requires Tesseract binary and language data."""
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise OCRProviderError("Install Pillow and pytesseract for local OCR.") from exc

    try:
        import io

        with Image.open(io.BytesIO(image)) as page_image:
            return pytesseract.image_to_string(page_image, lang=languages, config="--psm 3")
    except Exception as exc:
        logger.exception("Tesseract OCR failed")
        raise OCRProviderError("Tesseract OCR failed. Check the local OCR installation.") from exc
