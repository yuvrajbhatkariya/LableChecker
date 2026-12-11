"""Regulatory document catalog and automatic Gov -> Drive failover redirect."""
from __future__ import annotations

import asyncio
from pathlib import Path
import time
from typing import Any
import urllib.error
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document
from app.db.session import get_db_session

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

_HEALTH_CACHE: dict[str, tuple[float, bool]] = {}
_CACHE_TTL_SECONDS = 3600.0
_PROBE_TIMEOUT_SECONDS = 2.5
_USER_AGENT = "LabelCompliance-LinkVerifier/1.0"


def _probe_url_sync(url: str, timeout: float = _PROBE_TIMEOUT_SECONDS) -> bool:
    """Check if an official regulatory URL responds with HTTP 2xx/3xx."""
    for method, extra_headers in (
        ("HEAD", {}),
        ("GET", {"Range": "bytes=0-0"}),
    ):
        req = urllib.request.Request(
            url,
            method=method,
            headers={"User-Agent": _USER_AGENT, **extra_headers},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= getattr(resp, "status", 200) < 400:
                    return True
        except urllib.error.HTTPError as exc:
            # Some government servers return 405 on HEAD; retry with 1-byte GET
            if method == "HEAD" and exc.code in {403, 405, 501}:
                continue
            return False
        except Exception:  # noqa: BLE001
            return False
    return False


async def is_url_reachable(url: str) -> bool:
    """Cached async reachability check so repeated clicks stay instantaneous."""
    now = time.monotonic()
    cached = _HEALTH_CACHE.get(url)
    if cached is not None and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    reachable = await asyncio.to_thread(_probe_url_sync, url)
    _HEALTH_CACHE[url] = (now, reachable)
    return reachable


@router.get("")
async def list_documents(session: AsyncSession = Depends(get_db_session)) -> list[dict[str, Any]]:
    """Return all ingested regulatory documents with official, Drive mirror, and smart-open URLs."""
    docs = (await session.execute(select(Document).order_by(Document.id.asc()))).scalars().all()
    return [
        {
            "document_id": doc.id,
            "title": doc.title,
            "notification_number": doc.notification_number,
            "document_sha256": doc.document_sha256,
            "official_url": doc.official_url,
            "mirror_url": doc.mirror_url,
            "smart_open_url": f"/api/v1/documents/{doc.id}/open",
        }
        for doc in docs
    ]


@router.get("/{doc_id}/open")
async def open_document(
    doc_id: int,
    page: int | None = Query(default=None, ge=1),
    session: AsyncSession = Depends(get_db_session),
) -> Any:
    """Redirect to official gov PDF (#page=N); auto-fallback to Google Drive mirror if down."""
    doc = (await session.execute(select(Document).where(Document.id == doc_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")

    if doc.official_url and await is_url_reachable(doc.official_url):
        target = doc.official_url
        if page is not None and "#" not in target:
            target = f"{target}#page={page}"
        return RedirectResponse(url=target, status_code=302)

    if doc.mirror_url:
        return RedirectResponse(url=doc.mirror_url, status_code=302)

    if doc.local_pdf_path:
        pdf_path = Path(doc.local_pdf_path)
        if pdf_path.is_file():
            return FileResponse(path=pdf_path, media_type="application/pdf")

    raise HTTPException(
        status_code=404,
        detail=f"No accessible official, Drive mirror, or local PDF configured for document {doc_id}.",
    )