"""Live World Bank Philippine Annual CPI Inflation fetcher with cached offline fallback.

Indicator: FP.CPI.TOTL.ZG (Inflation, consumer prices - annual %) for PHL.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import requests

WORLD_BANK_CPI_URL = (
    "https://api.worldbank.org/v2/country/PHL/indicator/"
    "FP.CPI.TOTL.ZG?format=json&per_page=10"
)
REQUEST_TIMEOUT_SECONDS = 1.0
CACHE_TTL_SECONDS = 3600.0
FALLBACK_CACHE_TTL_SECONDS = 15.0

# Realistic World Bank WDI Philippines annual CPI (%) fallback for offline demos.
FALLBACK_HISTORY: List[Dict[str, Any]] = [
    {"year": 2018, "cpi_pct": 5.31},
    {"year": 2019, "cpi_pct": 2.39},
    {"year": 2020, "cpi_pct": 2.39},
    {"year": 2021, "cpi_pct": 3.93},
    {"year": 2022, "cpi_pct": 5.82},
    {"year": 2023, "cpi_pct": 5.98},
    {"year": 2024, "cpi_pct": 3.20},
]

_cached_payload: Optional[Dict[str, Any]] = None
_cached_at: float = 0.0


def _build_fallback_response() -> Dict[str, Any]:
    latest = FALLBACK_HISTORY[-1]
    return {
        "country": "PHL",
        "indicator": "FP.CPI.TOTL.ZG",
        "indicator_name": "Inflation, consumer prices (annual %)",
        "ph_cpi_inflation_pct": latest["cpi_pct"],
        "cpi_year": latest["year"],
        "history": [dict(item) for item in FALLBACK_HISTORY],
        "is_cached_fallback": True,
    }


def _parse_world_bank_response(payload: Any) -> Dict[str, Any]:
    """Extract chronological multi-year PH CPI history and latest non-null entry."""
    if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
        raise ValueError("Unexpected World Bank API response structure.")

    history: List[Dict[str, Any]] = []
    indicator_name = "Inflation, consumer prices (annual %)"

    for row in payload[1]:
        if not isinstance(row, dict):
            continue
        raw_val = row.get("value")
        raw_date = row.get("date")
        if raw_val is None or raw_date is None:
            continue
        try:
            year = int(str(raw_date).strip())
            cpi_pct = round(float(raw_val), 2)
        except (TypeError, ValueError):
            continue
        if isinstance(row.get("indicator"), dict) and row["indicator"].get("value"):
            indicator_name = str(row["indicator"]["value"])
        history.append({"year": year, "cpi_pct": cpi_pct})

    if not history:
        raise ValueError("No non-null CPI observations returned by World Bank API.")

    history.sort(key=lambda item: item["year"])
    latest = history[-1]

    return {
        "country": "PHL",
        "indicator": "FP.CPI.TOTL.ZG",
        "indicator_name": indicator_name,
        "ph_cpi_inflation_pct": latest["cpi_pct"],
        "cpi_year": latest["year"],
        "history": history,
        "is_cached_fallback": False,
    }


def clear_macro_cache() -> None:
    """Clear the in-memory cache (useful for testing)."""
    global _cached_payload, _cached_at
    _cached_payload = None
    _cached_at = 0.0


def get_macro_benchmarks(
    force_refresh: bool = False,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Return live Philippine annual CPI benchmarks, falling back cleanly if offline."""
    global _cached_payload, _cached_at

    now = time.monotonic()
    if (
        not force_refresh
        and _cached_payload is not None
        and (now - _cached_at) < (
            FALLBACK_CACHE_TTL_SECONDS
            if _cached_payload.get("is_cached_fallback") else CACHE_TTL_SECONDS
        )
    ):
        return dict(_cached_payload)

    try:
        resp = requests.get(WORLD_BANK_CPI_URL, timeout=timeout)
        resp.raise_for_status()
        parsed = _parse_world_bank_response(resp.json())
        _cached_payload = parsed
        _cached_at = now
        return dict(parsed)
    except Exception:
        if _cached_payload is not None:
            stale = dict(_cached_payload)
            stale["is_cached_fallback"] = True
            _cached_payload = stale
        else:
            _cached_payload = _build_fallback_response()
        _cached_at = time.monotonic()
        return dict(_cached_payload)


def compute_inflation_erosion(amount_php: float, cpi_pct: float) -> Dict[str, float]:
    """Compute nominal annual inflation erosion and real purchasing power in PHP."""
    nominal = max(0.0, float(amount_php))
    rate = float(cpi_pct)
    erosion = nominal * (rate / 100.0)
    real_value = nominal / (1.0 + (rate / 100.0)) if (1.0 + rate / 100.0) > 0 else nominal
    return {
        "nominal_php": round(nominal, 2),
        "cpi_pct": round(rate, 2),
        "erosion_php": round(erosion, 2),
        "real_value_php": round(real_value, 2),
    }


def _verify_macro() -> None:
    """Verify both live World Bank CPI fetch and offline fallback behavior."""
    from unittest.mock import patch

    # 1) Live fetch check
    clear_macro_cache()
    live = get_macro_benchmarks(force_refresh=True)
    print(
        f"[LIVE] PH CPI ({live['cpi_year']}): {live['ph_cpi_inflation_pct']}% "
        f"(fallback={live['is_cached_fallback']}, history_points={len(live['history'])})"
    )
    assert isinstance(live["ph_cpi_inflation_pct"], float)
    assert isinstance(live["cpi_year"], int)
    assert len(live["history"]) >= 5

    # 2) Simulated offline / timeout fallback check (with empty cache)
    clear_macro_cache()
    with patch("requests.get", side_effect=requests.Timeout("Simulated offline")):
        offline = get_macro_benchmarks(force_refresh=True)
    assert offline["is_cached_fallback"] is True
    assert offline["ph_cpi_inflation_pct"] > 0
    assert len(offline["history"]) >= 5
    print(
        f"[OFFLINE FALLBACK] PH CPI ({offline['cpi_year']}): "
        f"{offline['ph_cpi_inflation_pct']}% (fallback={offline['is_cached_fallback']})"
    )

    # 3) Inflation erosion math check
    erosion = compute_inflation_erosion(10000.0, live["ph_cpi_inflation_pct"])
    assert erosion["erosion_php"] > 0
    assert erosion["real_value_php"] < 10000.0
    print(f"[EROSION CHECK] PHP 10,000 -> erosion PHP {erosion['erosion_php']}, real PHP {erosion['real_value_php']}")


if __name__ == "__main__":
    _verify_macro()
