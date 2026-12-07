"""FastAPI application entrypoint for LabelCompliance."""
from __future__ import annotations

from fastapi import FastAPI

from app.api.v1.inspections import router as inspections_router

app = FastAPI(title="LabelCompliance API", version="0.1.0")
app.include_router(inspections_router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}