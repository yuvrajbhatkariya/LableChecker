"""Small, centralized environment configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    gemini_api_key: str | None
    gemini_model: str
    asset_dir: Path
    ocr_cache_dir: Path
    max_pdf_pages: int
    max_ocr_pages_per_run: int
    max_render_pixels: int
    ocr_dpi: int
    figure_dpi: int
    gemini_max_output_tokens: int
    gemini_max_retries: int
    gemini_retry_base_seconds: float
    database_url: str = "postgresql+asyncpg://checker:checker@localhost:5433/checker"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768

    @classmethod
    def from_env(cls) -> "Settings":
        retry_delay_raw = os.getenv("GEMINI_RETRY_BASE_SECONDS", "1.5")
        try:
            retry_delay = float(retry_delay_raw)
        except ValueError as exc:
            raise ValueError("GEMINI_RETRY_BASE_SECONDS must be numeric") from exc
        if retry_delay < 0:
            raise ValueError("GEMINI_RETRY_BASE_SECONDS cannot be negative")

        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model=model,
            asset_dir=Path(os.getenv("ASSET_DIR", "clause_assets")),
            ocr_cache_dir=Path(os.getenv("OCR_CACHE_DIR", "build/ocr_cache")),
            max_pdf_pages=_env_int("MAX_PDF_PAGES", 1500),
            max_ocr_pages_per_run=_env_int("MAX_OCR_PAGES_PER_RUN", 100),
            max_render_pixels=_env_int("MAX_RENDER_PIXELS", 16_000_000),
            ocr_dpi=_env_int("OCR_DPI", 300, minimum=72),
            figure_dpi=_env_int("FIGURE_DPI", 200, minimum=72),
            gemini_max_output_tokens=_env_int("GEMINI_MAX_OUTPUT_TOKENS", 8192),
            gemini_max_retries=_env_int("GEMINI_MAX_RETRIES", 4),
            gemini_retry_base_seconds=retry_delay,
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql+asyncpg://checker:checker@localhost:5433/checker",
            ),
            embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
            embedding_dim=_env_int("EMBEDDING_DIM", 768),
        )


settings = Settings.from_env()
