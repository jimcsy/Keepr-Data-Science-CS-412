"""FastAPI APIRouter exposing Keepr Data Science endpoints (/api/ds/*).

Mount in backend/main.py via:
    from ds_routes import router as ds_router
    app.include_router(ds_router)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints, field_validator

try:
    from ds_pipeline import (
        DEFAULT_DECILE,
        DEFAULT_REGION,
        INCOME_COLUMNS,
        compute_user_share_pct,
        extract_category_from_name,
        get_region_benchmarks,
        list_locations,
    )
    from macro import compute_inflation_erosion, get_macro_benchmarks
except ImportError:
    from backend.ds_pipeline import (  # type: ignore[no-redef]
        DEFAULT_DECILE,
        DEFAULT_REGION,
        INCOME_COLUMNS,
        compute_user_share_pct,
        extract_category_from_name,
        get_region_benchmarks,
        list_locations,
    )
    from backend.macro import compute_inflation_erosion, get_macro_benchmarks  # type: ignore[no-redef]

router = APIRouter(prefix="/api/ds", tags=["Data Science"])


class LiveTransactionItem(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        ..., description="Transaction name (optionally prefixed with [Category])"
    )
    amount: float = Field(..., ge=0.0, allow_inf_nan=False, description="Amount in PHP pesos (centavos / 100.0)")
    type: Literal["expense", "income"] = Field("expense", description="'expense' or 'income'")
    timestamp: Optional[str] = Field(None, description="ISO-8601 timestamp")
    wallet_type: Literal["solo", "group"] = Field("solo", description="'solo' or 'group'")

    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            try:
                datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value)
                if len(value) < 11 or value[10] not in ("T", "t", " "):
                    raise ValueError("Missing time component")
            except ValueError as exc:
                raise ValueError("timestamp must be an ISO-8601 date and time") from exc
        return value


class AnalyzeLiveRequest(BaseModel):
    region: str = Field(DEFAULT_REGION, description="Any of the 138 PSA FIES 2023 locations")
    decile: str = Field(DEFAULT_DECILE, description="Income decile column name")
    transactions: List[LiveTransactionItem] = Field(default_factory=list)


def _safe_benchmarks(region: str, decile: str) -> Dict[str, Any]:
    try:
        return get_region_benchmarks(region=region, decile=decile)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/locations")
def get_ds_locations() -> Dict[str, Any]:
    """Return all 138 available PSA FIES 2023 locations and 11 income deciles."""
    locations = list_locations()
    return {
        "count": len(locations),
        "default_region": DEFAULT_REGION,
        "default_decile": DEFAULT_DECILE,
        "income_deciles": INCOME_COLUMNS,
        "locations": locations,
    }


@router.get("/benchmarks")
def get_ds_benchmarks(
    region: str = Query(DEFAULT_REGION, description="PSA FIES 2023 region, province, or HUC"),
    decile: str = Query(DEFAULT_DECILE, description="Income decile indicator"),
) -> Dict[str, Any]:
    """Return PSA FIES 2023 total expenditure (millions) and percentage budget shares."""
    return _safe_benchmarks(region=region, decile=decile)


@router.get("/macro-benchmarks")
def get_ds_macro_benchmarks() -> Dict[str, Any]:
    """Return live or cached World Bank Philippine annual CPI inflation (%)."""
    return get_macro_benchmarks()


@router.get("/insights")
def get_ds_insights(
    region: str = Query(DEFAULT_REGION, description="PSA FIES 2023 region, province, or HUC"),
    decile: str = Query(DEFAULT_DECILE, description="Income decile indicator"),
) -> Dict[str, Any]:
    """Return aggregated PSA FIES 2023 insights merged with live World Bank PH CPI."""
    bench = _safe_benchmarks(region=region, decile=decile)
    decile_1 = _safe_benchmarks(region=bench["region"], decile="1st Decile")
    decile_10 = _safe_benchmarks(region=bench["region"], decile="10th Decile")
    macro = get_macro_benchmarks()

    keepr_shares: Dict[str, float] = bench["keepr_category_benchmarks"]
    ranked = sorted(keepr_shares.items(), key=lambda kv: kv[1], reverse=True)
    top_category = ranked[0][0] if ranked else "Food"

    # Reference annual budget (PHP 360,000/yr = PHP 30,000/mo) for CPI erosion display
    sample_annual_budget_php = 360000.0
    erosion = compute_inflation_erosion(
        sample_annual_budget_php, float(macro["ph_cpi_inflation_pct"])
    )

    return {
        "source": "psa_fies_2023",
        "region": bench["region"],
        "decile": bench["decile"],
        "total_expenditure_millions": bench["total_expenditure_millions"],
        "top_category": top_category,
        "top_categories": [
            {"category": cat, "psa_benchmark_pct": pct} for cat, pct in ranked[:5]
        ],
        "engels_law_food_shift": {
            "first_decile_food_pct": decile_1["keepr_category_benchmarks"]["Food"],
            "tenth_decile_food_pct": decile_10["keepr_category_benchmarks"]["Food"],
            "delta_pct": round(
                decile_1["keepr_category_benchmarks"]["Food"]
                - decile_10["keepr_category_benchmarks"]["Food"],
                2,
            ),
        },
        "sample_annual_budget_php": sample_annual_budget_php,
        "inflation_erosion_php": erosion["erosion_php"],
        "real_value_php": erosion["real_value_php"],
        "macro": macro,
    }


@router.post("/analyze-live")
def post_ds_analyze_live(payload: AnalyzeLiveRequest) -> Dict[str, Any]:
    """Benchmark Keepr's local transactions against PSA FIES 2023 + live World Bank PH CPI."""
    bench = _safe_benchmarks(region=payload.region, decile=payload.decile)
    macro = get_macro_benchmarks()
    psa_cat_map: Dict[str, float] = bench["keepr_category_benchmarks"]

    total_expense = 0.0
    total_income = 0.0
    cat_spend: Dict[str, float] = defaultdict(float)

    for tx in payload.transactions:
        tx_type = (tx.type or "expense").strip().lower()
        amt = max(0.0, float(tx.amount))
        if tx_type == "income":
            total_income += amt
        else:
            total_expense += amt
            cat = extract_category_from_name(tx.name)
            cat_spend[cat] += amt

    # If no local expenses exist yet, gracefully return PSA FIES benchmark fallback.
    if total_expense <= 0.0:
        ranked = sorted(psa_cat_map.items(), key=lambda kv: kv[1], reverse=True)
        top_cat = ranked[0][0] if ranked else "Food"
        comparison = [
            {
                "category": cat,
                "user_spend_php": 0.0,
                "user_share_pct": 0.0,
                "psa_benchmark_pct": pct,
                "variance_pct": round(-pct, 2),
            }
            for cat, pct in ranked
        ]
        return {
            "source": "dataset_fallback",
            "region": bench["region"],
            "decile": bench["decile"],
            "total_expense_php": 0.0,
            "total_income_php": round(total_income, 2),
            "top_category": top_cat,
            "category_comparison": comparison,
            "inflation_erosion_php": 0.0,
            "real_value_php": 0.0,
            "macro": macro,
        }

    comparison: List[Dict[str, Any]] = []
    for cat, spend in sorted(cat_spend.items(), key=lambda kv: kv[1], reverse=True):
        user_share = compute_user_share_pct(spend, total_expense)
        psa_pct = float(psa_cat_map.get(cat, 0.0))
        comparison.append(
            {
                "category": cat,
                "user_spend_php": round(spend, 2),
                "user_share_pct": user_share,
                "psa_benchmark_pct": psa_pct,
                "variance_pct": round(user_share - psa_pct, 2),
            }
        )

    top_category = comparison[0]["category"] if comparison else "Others"
    erosion = compute_inflation_erosion(
        total_expense, float(macro["ph_cpi_inflation_pct"])
    )

    return {
        "source": "live",
        "region": bench["region"],
        "decile": bench["decile"],
        "total_expense_php": round(total_expense, 2),
        "total_income_php": round(total_income, 2),
        "top_category": top_category,
        "category_comparison": comparison,
        "inflation_erosion_php": erosion["erosion_php"],
        "real_value_php": erosion["real_value_php"],
        "macro": macro,
    }
