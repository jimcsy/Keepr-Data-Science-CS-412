"""PSA OpenSTAT 2023 FIES Table 7 data cleaning and budget-share benchmarking pipeline.

Covers all 138 Philippine geographic entities (PHILIPPINES, 17 regions, provinces,
and HUCs) across 41 Major Expenditure Group rows and 11 income decile indicators.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

DATA_PATH = Path(__file__).resolve().parent / "data" / "psa_fies_2023.csv"
CHARTS_DIR = Path(__file__).resolve().parent / "artifacts" / "charts"

REGION_COL = "Region, Province, and HUC"
GROUP_COL = "Major Expenditure Group"
TOTAL_ROW_LABEL = "Total Family Expenditure (in millions)"

DEFAULT_REGION = "PHILIPPINES"
DEFAULT_DECILE = "All Income Groups"

INCOME_COLUMNS: List[str] = [
    "All Income Groups",
    "1st Decile",
    "2nd Decile",
    "3rd Decile",
    "4th Decile",
    "5th Decile",
    "6th Decile",
    "7th Decile",
    "8th Decile",
    "9th Decile",
    "10th Decile",
]

# PSA OpenSTAT omits the leading ".." on "Fish and Other Seafood" even though it
# is a subcategory of "Food Consumed at Home".
UNPREFIXED_SUBCATEGORIES = {"Fish and Other Seafood"}

# PSA splits Ready Made Food across two row labels depending on region; coalesce them.
READY_MADE_FOOD_ALIASES = {
    "Ready Made Food and Other Food Not Elsewhere Classified",
    "Ready Made Food and Other Food nec",
}
READY_MADE_FOOD_CANONICAL = "Ready Made Food and Other Food nec"

# Partition of PSA FIES top-level Major Expenditure Groups into Keepr's 10 unified categories.
KEEPR_TO_PSA_GROUPS: Dict[str, List[str]] = {
    "Food": [
        "Food and Non-Alcoholic Beverages",
    ],
    "Utilities & Housing": [
        "Housing, Water, Electricity, Gas and Other Fuels",
    ],
    "Transport": [
        "Transport",
    ],
    "Communication": [
        "Information and Communication",
    ],
    "Health": [
        "Health",
    ],
    "Education": [
        "Education",
    ],
    "Shopping & Clothing": [
        "Clothing and Footwear",
        "Furnishings and Routine Household Maintenance",
        "Durable Furniture and Equipment",
    ],
    "Entertainment": [
        "Recreation, Sport and Culture",
        "Hotels (Accommodation Services)",
        "Alcoholic Beverages and Tobacco",
    ],
    "Personal Care": [
        "Personal care, social protection and miscellaneous goods and services",
    ],
    "Others": [
        "Other Expenditures",
        "Special Family Occasion",
        "Insurance and Financial Services",
        "Other Vegetable-Based Products",
        "Alcohol Production Services",
    ],
}

KEEPR_CATEGORIES: List[str] = list(KEEPR_TO_PSA_GROUPS.keys())

# Case-insensitive aliases including 3rd-year Keepr quick names & wallet icons.
KEEPR_CATEGORY_ALIASES: Dict[str, str] = {
    "food": "Food",
    "groceries": "Food",
    "grocery": "Food",
    "dining": "Food",
    "restaurant": "Food",
    "utilities & housing": "Utilities & Housing",
    "utilities": "Utilities & Housing",
    "ultilities": "Utilities & Housing",
    "housing": "Utilities & Housing",
    "home": "Utilities & Housing",
    "bills": "Utilities & Housing",
    "payment": "Utilities & Housing",
    "rent": "Utilities & Housing",
    "transport": "Transport",
    "transportation": "Transport",
    "travels": "Transport",
    "travel": "Transport",
    "commute": "Transport",
    "communication": "Communication",
    "internet": "Communication",
    "load": "Communication",
    "telecom": "Communication",
    "health": "Health",
    "medical": "Health",
    "pharmacy": "Health",
    "emergency": "Health",
    "education": "Education",
    "school": "Education",
    "books": "Education",
    "tuition": "Education",
    "shopping & clothing": "Shopping & Clothing",
    "shopping": "Shopping & Clothing",
    "clothing": "Shopping & Clothing",
    "entertainment": "Entertainment",
    "leisure": "Entertainment",
    "personal care": "Personal Care",
    "personal": "Personal Care",
    "pet": "Personal Care",
    "others": "Others",
    "other": "Others",
    "miscellaneous": "Others",
}

_TAG_REGEX = re.compile(r"^\s*\[([^\]]+)\]\s*")


@dataclass(frozen=True)
class PsaFiesData:
    """Cleaned PSA OpenSTAT 2023 FIES Table 7 tables."""

    raw: pd.DataFrame
    totals: pd.DataFrame
    major_groups: pd.DataFrame
    subcategories: pd.DataFrame
    locations: Tuple[str, ...]
    location_lookup: Dict[str, str]


def _normalize_whitespace(value: object) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()


def _coalesce_ready_made_food(sub_df: pd.DataFrame) -> pd.DataFrame:
    """Merge PSA's split Ready Made Food subcategory rows per location."""
    mask = sub_df["group_clean"].isin(READY_MADE_FOOD_ALIASES)
    if not mask.any():
        return sub_df

    other = sub_df.loc[~mask].copy()
    rmf = sub_df.loc[mask].copy()
    rmf["group_clean"] = READY_MADE_FOOD_CANONICAL

    # First non-null value across the duplicate rows for each location.
    agg_map = {col: "first" for col in INCOME_COLUMNS}
    merged_rmf = (
        rmf.groupby([REGION_COL, "group_clean"], sort=False, as_index=False)
        .agg(agg_map)
    )
    merged_rmf[GROUP_COL] = f"..{READY_MADE_FOOD_CANONICAL}"
    merged_rmf["is_subcategory"] = True

    combined = pd.concat([other, merged_rmf], ignore_index=True)
    return combined


@lru_cache(maxsize=1)
def load_psa_fies(csv_path: Path = DATA_PATH) -> PsaFiesData:
    """Load and clean PSA OpenSTAT 2023 FIES Table 7 CSV (cp1252, skiprows=2)."""
    df = pd.read_csv(
        csv_path,
        skiprows=2,
        encoding="cp1252",
        na_values=[".."],
    )

    df.columns = [_normalize_whitespace(c) for c in df.columns]
    df[REGION_COL] = df[REGION_COL].map(_normalize_whitespace)
    df[GROUP_COL] = df[GROUP_COL].map(_normalize_whitespace)

    for col in INCOME_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    is_total = df[GROUP_COL] == TOTAL_ROW_LABEL
    is_sub = (~is_total) & (
        df[GROUP_COL].str.startswith("..")
        | df[GROUP_COL].isin(UNPREFIXED_SUBCATEGORIES)
    )

    df["is_total"] = is_total
    df["is_subcategory"] = is_sub
    df["group_clean"] = df[GROUP_COL].str.lstrip(".").str.strip()

    totals = (
        df.loc[is_total, [REGION_COL, *INCOME_COLUMNS]]
        .set_index(REGION_COL)
        .copy()
    )
    major_groups = df.loc[(~is_total) & (~is_sub)].copy().reset_index(drop=True)
    subcategories = _coalesce_ready_made_food(
        df.loc[is_sub].copy().reset_index(drop=True)
    )

    locations = tuple(dict.fromkeys(df[REGION_COL].tolist()))
    location_lookup = {loc.casefold(): loc for loc in locations}

    return PsaFiesData(
        raw=df,
        totals=totals,
        major_groups=major_groups,
        subcategories=subcategories,
        locations=locations,
        location_lookup=location_lookup,
    )


def list_locations() -> List[str]:
    """Return all 138 available PSA FIES 2023 locations."""
    return list(load_psa_fies().locations)


def resolve_location(region: Optional[str] = None) -> str:
    """Resolve a case-insensitive location name, defaulting to PHILIPPINES."""
    data = load_psa_fies()
    if not region or not region.strip():
        return DEFAULT_REGION
    key = _normalize_whitespace(region).casefold()
    if key in data.location_lookup:
        return data.location_lookup[key]
    raise ValueError(
        f"Unknown PSA FIES location '{region}'. "
        f"Use list_locations() to see all {len(data.locations)} supported locations."
    )


def resolve_decile(decile: Optional[str] = None) -> str:
    """Resolve a case-insensitive income decile column name."""
    if not decile or not decile.strip():
        return DEFAULT_DECILE
    lookup = {col.casefold(): col for col in INCOME_COLUMNS}
    key = _normalize_whitespace(decile).casefold()
    if key in lookup:
        return lookup[key]
    raise ValueError(
        f"Unknown income decile '{decile}'. "
        f"Supported values: {', '.join(INCOME_COLUMNS)}."
    )


def compute_implied_millions(total_millions: float, share_pct: float) -> float:
    """Convert a PSA percentage budget share into implied expenditure (in million PHP)."""
    return round(float(total_millions) * (float(share_pct) / 100.0), 2)


def compute_user_share_pct(category_spend: float, total_expense: float) -> float:
    """Compute a Keepr user's category share (% of total expense)."""
    if total_expense <= 0:
        return 0.0
    return round((float(category_spend) / float(total_expense)) * 100.0, 2)


def map_keepr_category(label: Optional[str]) -> str:
    """Normalize a category tag or Keepr quick-name into one of the 10 unified categories."""
    if not label or not label.strip():
        return "Others"
    cleaned = _normalize_whitespace(label).casefold()
    if cleaned in KEEPR_CATEGORY_ALIASES:
        return KEEPR_CATEGORY_ALIASES[cleaned]
    for canonical in KEEPR_CATEGORIES:
        if canonical.casefold() == cleaned:
            return canonical
    return "Others"


def extract_category_from_name(name: str) -> str:
    """Extract [Category] prefix from a Keepr transaction name, or match built-in quick names."""
    match = _TAG_REGEX.match(name or "")
    if match:
        return map_keepr_category(match.group(1))
    return map_keepr_category(name)


def get_region_benchmarks(
    region: Optional[str] = DEFAULT_REGION,
    decile: Optional[str] = DEFAULT_DECILE,
) -> Dict[str, object]:
    """Return cleaned PSA FIES 2023 total expenditure and budget shares for a location & decile."""
    data = load_psa_fies()
    resolved_region = resolve_location(region)
    resolved_decile = resolve_decile(decile)

    total_millions = float(data.totals.loc[resolved_region, resolved_decile])

    region_major = data.major_groups.loc[
        data.major_groups[REGION_COL] == resolved_region
    ]
    major_group_shares: Dict[str, float] = {}
    major_group_millions: Dict[str, float] = {}

    for _, row in region_major.iterrows():
        grp = str(row["group_clean"])
        val = row[resolved_decile]
        share = 0.0 if pd.isna(val) else round(float(val), 2)
        major_group_shares[grp] = share
        major_group_millions[grp] = compute_implied_millions(total_millions, share)

    keepr_benchmarks: Dict[str, float] = {}
    for keepr_cat, psa_groups in KEEPR_TO_PSA_GROUPS.items():
        cat_share = sum(major_group_shares.get(g, 0.0) for g in psa_groups)
        keepr_benchmarks[keepr_cat] = round(cat_share, 2)

    return {
        "region": resolved_region,
        "decile": resolved_decile,
        "total_expenditure_millions": round(total_millions, 2),
        "major_group_sum_pct": round(sum(major_group_shares.values()), 2),
        "major_group_shares": major_group_shares,
        "major_group_millions": major_group_millions,
        "keepr_category_benchmarks": keepr_benchmarks,
    }


def export_eda_charts(output_dir: Path = CHARTS_DIR) -> List[Path]:
    """Generate and save the 4 PSA FIES 2023 + World Bank PH CPI EDA charts."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns

    try:
        from .macro import compute_inflation_erosion, get_macro_benchmarks
    except ImportError:
        from macro import compute_inflation_erosion, get_macro_benchmarks

    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")

    data = load_psa_fies()
    exported: List[Path] = []

    featured_regions = [
        ("PHILIPPINES", "Philippines\n(National)"),
        ("NATIONAL CAPITAL REGION", "NCR"),
        ("REGION IVA - CALABARZON", "CALABARZON"),
        ("REGION VII - CENTRAL VISAYAS", "Central Visayas"),
        ("REGION XI - DAVAO REGION", "Davao Region"),
    ]
    provinces = [
        loc for loc in data.locations
        if loc not in (DEFAULT_REGION, "CARAGA", "Pateros")
        and "REGION" not in loc.upper()
        and not loc.lstrip(".").casefold().startswith("city of ")
        and not loc.casefold().endswith(" city")
    ]
    province_food = {
        loc: get_region_benchmarks(loc)["keepr_category_benchmarks"]["Food"]
        for loc in provinces
    }
    province_highlights = [
        (min(province_food, key=province_food.get), "lowest"),
        (max(province_food, key=province_food.get), "highest"),
    ]
    chart1_locations = featured_regions + [
        (loc, f"{loc.title()}\n({rank} province Food share)")
        for loc, rank in province_highlights
    ]

    # ------------------------------------------------------------------
    # Chart 1: National & Regional Budget Shares (Top 6 Keepr Categories)
    # ------------------------------------------------------------------
    top_cats = [
        "Food",
        "Utilities & Housing",
        "Transport",
        "Health",
        "Communication",
        "Education",
    ]
    rows_c1 = []
    for raw_loc, short_label in chart1_locations:
        bench = get_region_benchmarks(raw_loc, DEFAULT_DECILE)
        cat_map = bench["keepr_category_benchmarks"]
        for cat in top_cats:
            rows_c1.append(
                {"Region": short_label, "Category": cat, "Share (%)": cat_map[cat]}
            )
    df_c1 = pd.DataFrame(rows_c1)

    fig, ax = plt.subplots(figsize=(13, 8))
    sns.barplot(
        data=df_c1,
        y="Category",
        x="Share (%)",
        hue="Region",
        palette="viridis",
        ax=ax,
    )
    ax.set_title(
        "PSA FIES 2023: Household Budget Shares Across Philippine Regions (All Income Groups)",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Share of Total Annual Family Expenditure (%)")
    ax.set_ylabel("")
    ax.set_xlim(0, max(50, df_c1["Share (%)"].max() + 6))
    ax.legend(title="Location", loc="lower right", frameon=True)
    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f%%", fontsize=7.5, padding=2)
    p1 = output_dir / "01_regional_budget_comparison.png"
    fig.savefig(p1, dpi=150, bbox_inches="tight")
    plt.close(fig)
    exported.append(p1)

    # ------------------------------------------------------------------
    # Chart 2: Engel's Law — Income Decile Spending Shift (1st -> 10th)
    # ------------------------------------------------------------------
    deciles = INCOME_COLUMNS[1:]  # 1st Decile .. 10th Decile
    decile_labels = [d.replace(" Decile", "") for d in deciles]
    tracked_cats = [
        ("Food", "#d95f02", (0, 8), (6, 7)),
        ("Utilities & Housing", "#1b9e77", (0, 8), (6, -9)),
        ("Transport", "#7570b3", (0, 7), (6, 4)),
        ("Health", "#e7298a", (0, -11), (6, 7)),
        ("Education", "#66a61e", (0, 7), (6, -2)),
        ("Communication", "#e6ab02", (0, -2), (6, -11)),
        ("Insurance and Financial Services", "#a6761d", (0, -13), (6, 12)),
    ]

    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    for cat, color, left_off, right_off in tracked_cats:
        vals = [
            get_region_benchmarks(DEFAULT_REGION, dec)[
                "major_group_shares" if cat == "Insurance and Financial Services"
                else "keepr_category_benchmarks"
            ][cat]
            for dec in deciles
        ]
        ax.plot(
            decile_labels,
            vals,
            marker="o",
            linewidth=2.4,
            label=cat,
            color=color,
        )
        # Keep labels on the three largest curves; the smaller curves are
        # identified by the legend rather than overlapping endpoint labels.
        if cat not in ("Food", "Utilities & Housing", "Transport"):
            continue
        # Annotate 1st and 10th decile endpoints with non-overlapping offsets
        ax.annotate(
            f"{vals[0]:.1f}%",
            (decile_labels[0], vals[0]),
            textcoords="offset points",
            xytext=left_off,
            ha="center",
            fontsize=8,
            color=color,
            fontweight="bold",
        )
        ax.annotate(
            f"{vals[-1]:.1f}%",
            (decile_labels[-1], vals[-1]),
            textcoords="offset points",
            xytext=right_off,
            fontsize=8,
            color=color,
            fontweight="bold",
        )

    ax.set_title(
        "Engel's Law in the Philippines (PSA FIES 2023): Budget Share Shift from 1st to 10th Income Decile",
        fontsize=12.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Per Capita Income Decile (Poorest 1st -> Richest 10th)")
    ax.set_ylabel("Share of Total Family Expenditure (%)")
    ax.set_ylim(0, 64)
    ax.legend(
        title="Expense Category", loc="upper center", bbox_to_anchor=(0.5, -0.19),
        ncol=3, frameon=True, fontsize=8,
    )
    p2 = output_dir / "02_engels_law_decile_curve.png"
    fig.savefig(p2, dpi=150, bbox_inches="tight")
    plt.close(fig)
    exported.append(p2)

    # ------------------------------------------------------------------
    # Chart 3: Food at Home vs. Food Outside & Key Staples Breakdown
    # ------------------------------------------------------------------
    sub_df = data.subcategories
    food_home_col = "Food Consumed at Home"
    food_out_col = "Food Regularly Consumed Outside the Home"
    staples = [
        "Bread and Cereals",
        "Meat",
        "Fish and Other Seafood",
        "Vegetables",
        "Milk, Dairy Products, Egg",
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.4))

    # Left panel: Food at Home vs Outside the Home (stacked bar)
    reg_labels = [short for _, short in featured_regions]
    home_vals = []
    out_vals = []
    for raw_loc, _ in featured_regions:
        loc_sub = sub_df.loc[sub_df[REGION_COL] == raw_loc].set_index("group_clean")
        home_vals.append(float(loc_sub.loc[food_home_col, DEFAULT_DECILE]))
        out_vals.append(float(loc_sub.loc[food_out_col, DEFAULT_DECILE]))

    ax1.bar(reg_labels, home_vals, label="Food Consumed at Home", color="#2b8cbe")
    ax1.bar(
        reg_labels,
        out_vals,
        bottom=home_vals,
        label="Food Outside the Home",
        color="#f03b20",
    )
    for i, (h, o) in enumerate(zip(home_vals, out_vals)):
        ax1.text(i, h / 2, f"{h:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=8.5)
        ax1.text(i, h + o / 2, f"{o:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=8.5)
    ax1.set_title("Food at Home vs. Dining Out (% of Total Budget)", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Share of Total Family Expenditure (%)")
    ax1.set_ylim(0, max(h + o for h, o in zip(home_vals, out_vals)) + 8)
    ax1.tick_params(axis="x", labelsize=8.5)
    ax1.legend(loc="upper right", frameon=True)

    # Right panel: Top Philippine Food Staples (1st vs All vs 10th Decile)
    ph_sub = sub_df.loc[sub_df[REGION_COL] == DEFAULT_REGION].set_index("group_clean")
    staple_rows = []
    for st in staples:
        for dec in ["1st Decile", "All Income Groups", "10th Decile"]:
            staple_rows.append(
                {
                    "Staple": st.replace(", Dairy Products, Egg", "\n& Dairy/Egg").replace(" and Other ", "\n& "),
                    "Income Group": dec,
                    "Share (%)": float(ph_sub.loc[st, dec]),
                }
            )
    df_staples = pd.DataFrame(staple_rows)
    sns.barplot(
        data=df_staples,
        x="Staple",
        y="Share (%)",
        hue="Income Group",
        palette="Set2",
        ax=ax2,
    )
    ax2.set_title("Philippines Key Food Staples by Income Decile", fontsize=11, fontweight="bold")
    ax2.set_xlabel("")
    ax2.set_ylabel("Share of Total Family Expenditure (%)")
    ax2.tick_params(axis="x", labelsize=8.5)
    for container in ax2.containers:
        ax2.bar_label(container, fmt="%.1f%%", fontsize=7.5, padding=2)
    ax2.legend(title="Income Tier", loc="upper right", frameon=True)

    fig.suptitle(
        "PSA FIES 2023: Philippine Food Expenditure Subcategory Breakdown",
        fontsize=13,
        fontweight="bold",
        y=1.02,
    )
    p3 = output_dir / "03_food_subcategory_breakdown.png"
    fig.savefig(p3, dpi=150, bbox_inches="tight")
    plt.close(fig)
    exported.append(p3)

    # ------------------------------------------------------------------
    # Chart 4: World Bank PH Annual CPI Trend & Purchasing Power Erosion
    # ------------------------------------------------------------------
    macro = get_macro_benchmarks()
    hist = macro["history"]
    years = [str(item["year"]) for item in hist]
    cpis = [float(item["cpi_pct"]) for item in hist]
    latest_cpi = float(macro["ph_cpi_inflation_pct"])
    latest_year = int(macro["cpi_year"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))

    # Left: Multi-year PH CPI trend
    ax1.plot(years, cpis, marker="o", linewidth=2.5, color="#c51b8a")
    ax1.fill_between(years, cpis, alpha=0.15, color="#c51b8a")
    for x, y in zip(years, cpis):
        ax1.annotate(f"{y:.2f}%", (x, y), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8)
    ax1.set_title(
        f"Philippines Annual CPI Inflation Trend (World Bank, Latest {latest_year}: {latest_cpi:.2f}%)",
        fontsize=10.5,
        fontweight="bold",
    )
    ax1.set_xlabel("Year")
    ax1.set_ylabel("Annual CPI Inflation (%)")
    ax1.set_ylim(0, max(cpis) + 1.5)
    ax1.tick_params(axis="x", rotation=30)

    # Right: Annual Purchasing Power Erosion on Sample Monthly Household Budgets
    monthly_budgets = [15000, 30000, 50000, 100000]
    labels_b = [f"PHP {b:,}/mo\n(PHP {b*12:,}/yr)" for b in monthly_budgets]
    erosions = [compute_inflation_erosion(b * 12, latest_cpi)["erosion_php"] for b in monthly_budgets]
    bars = ax2.bar(labels_b, erosions, color="#3182bd")
    ax2.bar_label(bars, labels=[f"PHP {v:,.0f}" for v in erosions], fontsize=8.5, padding=3)
    ax2.set_title(
        f"Estimated Annual Purchasing Power Erosion at {latest_cpi:.2f}% CPI ({latest_year})",
        fontsize=10.5,
        fontweight="bold",
    )
    ax2.set_ylabel("Annual Real Value Lost (PHP)")
    ax2.set_ylim(0, max(erosions) * 1.2)
    ax2.tick_params(axis="x", labelsize=8.5)

    source_note = "Cached Fallback" if macro.get("is_cached_fallback") else "Live World Bank API"
    fig.suptitle(
        f"Macroeconomic Impact on Keepr Budgets — Philippine CPI & Purchasing Power ({source_note})",
        fontsize=12.5,
        fontweight="bold",
        y=1.02,
    )
    p4 = output_dir / "04_ph_cpi_inflation_erosion.png"
    fig.savefig(p4, dpi=150, bbox_inches="tight")
    plt.close(fig)
    exported.append(p4)

    return exported


def _verify_pipeline() -> None:
    """Run Issue #2 acceptance checks on psa_fies_2023.csv and export Issue #4 EDA charts."""
    data = load_psa_fies()
    assert len(data.locations) == 138, f"Expected 138 locations, got {len(data.locations)}"
    assert "City of Las Piñas" in data.locations
    assert "City of Parañaque" in data.locations

    # Verify top-level major groups sum to ~100% across all 138 locations for All Income Groups.
    sums = (
        data.major_groups.groupby(REGION_COL)[DEFAULT_DECILE]
        .sum()
    )
    min_sum, max_sum = float(sums.min()), float(sums.max())
    assert 98.5 <= min_sum and max_sum <= 101.5, (
        f"Major group share sums out of range: [{min_sum:.2f}, {max_sum:.2f}]"
    )

    # Verify default PHILIPPINES benchmark and Keepr category mapping.
    ph = get_region_benchmarks()
    assert ph["region"] == "PHILIPPINES"
    assert ph["decile"] == "All Income Groups"
    assert set(ph["keepr_category_benchmarks"].keys()) == set(KEEPR_CATEGORIES)
    assert extract_category_from_name("[Food] Jollibee") == "Food"
    assert extract_category_from_name("Groceries") == "Food"
    assert extract_category_from_name("Travels") == "Transport"

    print(f"PSA FIES 2023 loaded cleanly: {len(data.raw)} rows, {len(data.locations)} locations")
    print(f"Major group share sum range (All Income Groups): {min_sum:.2f}% .. {max_sum:.2f}%")
    print(f"Default benchmark ({ph['region']} / {ph['decile']}):")
    print(f"  Total Family Expenditure: PHP {ph['total_expenditure_millions']:,.2f}M")
    for cat, pct in sorted(ph["keepr_category_benchmarks"].items(), key=lambda x: -x[1]):
        print(f"  - {cat:22s}: {pct:5.2f}%")

    charts = export_eda_charts()
    print(f"\nExported {len(charts)} EDA charts:")
    for path in charts:
        print(f"  - {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    _verify_pipeline()
