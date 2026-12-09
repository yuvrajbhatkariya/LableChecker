"""Resilient Gemini client wrapper with task key pools, fast retries, and model fallback."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.config import settings

logger = logging.getLogger(__name__)

_TRANSIENT_CODES = {429, 500, 503, 504}
_FAILOVER_CODES = {403, 404, 429, 500, 503, 504}

_BLOCKED_KEYS: set[str] = set()
_DEAD_MODELS: set[str] = set()


def _keys_for_task(task: str) -> list[str]:
    if task == "vision" and settings.vision_api_keys:
        return list(settings.vision_api_keys)
    if task == "draft" and settings.draft_api_keys:
        return list(settings.draft_api_keys)
    return list(settings.gemini_api_keys)


def _models_for_task(task: str, model_override: str | None = None) -> list[str]:
    if model_override:
        base = [model_override]
    elif task == "vision":
        base = list(settings.vision_models)
    elif task == "draft":
        base = list(settings.draft_models)
    else:
        base = [settings.gemini_model]
    return [m for m in dict.fromkeys(base) if m and m not in _DEAD_MODELS]


async def generate_content_resilient(
    contents: Any,
    *,
    task: str = "draft",
    model: str | None = None,
    config: types.GenerateContentConfig | None = None,
    attempt_timeout_s: float = 20.0,
) -> types.GenerateContentResponse:
    """Call Gemini across usable keys and models with bounded timeouts and fast failover."""
    keys = [k for k in _keys_for_task(task) if k not in _BLOCKED_KEYS]
    if not keys:
        raise RuntimeError(
            "No usable Gemini API key available (all configured keys are missing or blocked with 403)."
        )

    models = _models_for_task(task, model)
    if not models:
        raise RuntimeError("No usable Gemini models available after excluding 404 models.")

    # Keep per-model retries tight (max 2) so failover stays fast during traffic spikes.
    max_retries = max(1, min(settings.gemini_max_retries, 2))
    base_delay = min(settings.gemini_retry_base_seconds, 1.5)

    last_exc: Exception | None = None

    for model_name in models:
        if model_name in _DEAD_MODELS:
            continue

        active_keys = [k for k in keys if k not in _BLOCKED_KEYS]
        if not active_keys:
            break

        for key_idx, api_key in enumerate(active_keys, start=1):
            client = genai.Client(api_key=api_key)
            for attempt in range(1, max_retries + 1):
                try:
                    return await asyncio.wait_for(
                        asyncio.to_thread(
                            client.models.generate_content,
                            model=model_name,
                            contents=contents,
                            config=config,
                        ),
                        timeout=attempt_timeout_s,
                    )
                except asyncio.TimeoutError as exc:
                    last_exc = exc
                    logger.warning(
                        "Task=%s model=%s key#%d timed out after %.1fs (attempt %d/%d)",
                        task,
                        model_name,
                        key_idx,
                        attempt_timeout_s,
                        attempt,
                        max_retries,
                    )
                    if attempt < max_retries:
                        await asyncio.sleep(base_delay)
                        continue
                    break
                except APIError as exc:
                    last_exc = exc
                    code = getattr(exc, "code", None)
                    if code == 403:
                        _BLOCKED_KEYS.add(api_key)
                        logger.warning(
                            "Task=%s model=%s key#%d returned HTTP 403; blocking key for this run.",
                            task,
                            model_name,
                            key_idx,
                        )
                        break
                    if code == 404:
                        _DEAD_MODELS.add(model_name)
                        logger.warning(
                            "Task=%s model=%s returned HTTP 404; skipping model for this run.",
                            task,
                            model_name,
                        )
                        break
                    if code in _TRANSIENT_CODES and attempt < max_retries:
                        delay = base_delay * attempt
                        logger.warning(
                            "Task=%s model=%s key#%d HTTP %s (attempt %d/%d); retrying in %.1fs",
                            task,
                            model_name,
                            key_idx,
                            code,
                            attempt,
                            max_retries,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    if code in _FAILOVER_CODES:
                        logger.warning(
                            "Task=%s model=%s key#%d failed with HTTP %s; trying next key/model.",
                            task,
                            model_name,
                            key_idx,
                            code,
                        )
                        break
                    raise
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    logger.warning(
                        "Task=%s model=%s key#%d error: %s; trying next key/model.",
                        task,
                        model_name,
                        key_idx,
                        exc,
                    )
                    break

        if model_name in _DEAD_MODELS:
            continue

    raise RuntimeError(
        f"All API keys and models failed for task={task!r} (tried models={models}, keys={len(keys)}): {last_exc}"
    )