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


def _split_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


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
    auth_secret_key: str = "dev-insecure-change-me-in-production"
    auth_token_ttl_hours: int = 168
    google_oauth_client_id: str | None = None
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    gemini_api_keys: tuple[str, ...] = ()
    vision_api_keys: tuple[str, ...] = ()
    draft_api_keys: tuple[str, ...] = ()
    vision_models: tuple[str, ...] = ()
    draft_models: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.gemini_api_keys and self.gemini_api_key:
            object.__setattr__(self, "gemini_api_keys", (self.gemini_api_key,))
        if not self.vision_api_keys and self.gemini_api_keys:
            object.__setattr__(self, "vision_api_keys", self.gemini_api_keys)
        if not self.draft_api_keys and self.gemini_api_keys:
            object.__setattr__(self, "draft_api_keys", self.gemini_api_keys)
        if not self.vision_models and self.gemini_model:
            object.__setattr__(self, "vision_models", (self.gemini_model,))
        if not self.draft_models and self.gemini_model:
            object.__setattr__(self, "draft_models", (self.gemini_model,))

    @classmethod
    def from_env(cls) -> "Settings":
        retry_delay_raw = os.getenv("GEMINI_RETRY_BASE_SECONDS", "1.5")
        try:
            retry_delay = float(retry_delay_raw)
        except ValueError as exc:
            raise ValueError("GEMINI_RETRY_BASE_SECONDS must be numeric") from exc
        if retry_delay < 0:
            raise ValueError("GEMINI_RETRY_BASE_SECONDS cannot be negative")

        primary_key = (os.getenv("GEMINI_API_KEY") or "").strip() or None
        pool_keys = _split_csv(os.getenv("GEMINI_API_KEYS"))
        all_keys: list[str] = []
        for k in ([primary_key] if primary_key else []) + pool_keys:
            if k not in all_keys:
                all_keys.append(k)

        vision_specific = _split_csv(os.getenv("GEMINI_VISION_API_KEY")) + _split_csv(
            os.getenv("GEMINI_VISION_API_KEYS")
        )
        draft_specific = _split_csv(os.getenv("GEMINI_DRAFT_API_KEY")) + _split_csv(
            os.getenv("GEMINI_DRAFT_API_KEYS")
        )

        vision_keys = tuple(dict.fromkeys(vision_specific + all_keys))
        draft_keys = tuple(dict.fromkeys(draft_specific + all_keys))

        model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        fallback_models = _split_csv(os.getenv("GEMINI_FALLBACK_MODELS"))

        vision_cfg = _split_csv(os.getenv("GEMINI_VISION_MODELS")) or ([model] + fallback_models)
        draft_cfg = _split_csv(os.getenv("GEMINI_DRAFT_MODELS")) or ([model] + fallback_models)

        return cls(
            gemini_api_key=primary_key or (all_keys[0] if all_keys else None),
            gemini_model=model,
            asset_dir=Path(os.getenv("ASSET_DIR", "clause_assets")),
            ocr_cache_dir=Path(os.getenv("OCR_CACHE_DIR", "build/ocr_cache")),
            max_pdf_pages=_env_int("MAX_PDF_PAGES", 1500),
            max_ocr_pages_per_run=_env_int("MAX_OCR_PAGES_PER_RUN", 100),
            max_render_pixels=_env_int("MAX_RENDER_PIXELS", 16_000_000),
            ocr_dpi=_env_int("OCR_DPI", 300, minimum=72),
            figure_dpi=_env_int("FIGURE_DPI", 200, minimum=72),
            gemini_max_output_tokens=_env_int("GEMINI_MAX_OUTPUT_TOKENS", 8192),
            gemini_max_retries=_env_int("GEMINI_MAX_RETRIES", 3),
            gemini_retry_base_seconds=retry_delay,
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql+asyncpg://checker:checker@localhost:5433/checker",
            ),
            auth_secret_key=(
                os.getenv("AUTH_SECRET_KEY", "").strip()
                or "dev-insecure-change-me-in-production"
            ),
            auth_token_ttl_hours=_env_int("AUTH_TOKEN_TTL_HOURS", 168, minimum=1),
            google_oauth_client_id=(os.getenv("GOOGLE_OAUTH_CLIENT_ID") or "").strip() or None,
            embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
            embedding_dim=_env_int("EMBEDDING_DIM", 768),
            gemini_api_keys=tuple(all_keys),
            vision_api_keys=vision_keys,
            draft_api_keys=draft_keys,
            vision_models=tuple(dict.fromkeys(vision_cfg)),
            draft_models=tuple(dict.fromkeys(draft_cfg)),
        )


settings = Settings.from_env()