"""Standalone Data Science FastAPI application for Keepr (CS-412).

Run from repo root:
    python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

Run from backend/:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

try:
    from .ds_pipeline import KEEPR_CATEGORIES, list_locations
    from .ds_routes import router as ds_router
except ImportError:
    from ds_pipeline import KEEPR_CATEGORIES, list_locations
    from ds_routes import router as ds_router

app = FastAPI(
    title="Keepr Data Science API (CS-412)",
    version="1.0.0",
    description="PSA OpenSTAT 2023 FIES (138 Philippine locations) & Live World Bank PH CPI Analytics API for Keepr.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ds_router)


@app.get("/health")
def health() -> dict:
    """Quick connectivity check for Flutter emulators, devices, and Swagger /docs."""
    return {
        "status": "ok",
        "service": "keepr-data-science-cs412",
        "locations_loaded": len(list_locations()),
        "categories": KEEPR_CATEGORIES,
    }
