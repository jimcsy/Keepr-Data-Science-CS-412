# Keepr Intelligence — Data Science (CS-412)

### *Bridging the Philippine Household Cost-of-Living Blind Spot*

**Keepr Intelligence (Data Science Track)** extends [Keepr (`ry6969/Keepr`)](https://github.com/ry6969/Keepr) — a 3rd-year Flutter personal and group expense-tracking app (CS-312) — with an official Philippine household expenditure benchmarking and macroeconomic inflation analytics backend, designed in the **ASEAN Data Science Explorers (ASEAN DSE)** format.

> **Related Repositories & Storyboard**
> - **Original Base App (CS-312 Mobile Computing):** [github.com/ry6969/Keepr](https://github.com/ry6969/Keepr)
> - **Companion AI Final Project Track:** [github.com/Xandrex17/Keepr](https://github.com/Xandrex17/Keepr) *(maintained separately per course guidelines)*
> - **ASEAN DSE Storyboard Deck:** [`presentation/Keepr_ASEAN_DSE_Storyboard.pptx`](./presentation/Keepr_ASEAN_DSE_Storyboard.pptx)

---

## At a Glance

| **138 Locations** | **10 Years of CPI** | **6 REST Endpoints** | **Offline-First** |
| :---: | :---: | :---: | :---: |
| Philippine regions, provinces & HUCs benchmarked (PSA FIES 2023) | Live World Bank PH CPI series (`2016–2025`) with cached fallback | FastAPI `/health` + `/api/ds/*` with Swagger UI (`/docs`) | Zero SQLite schema changes; 9/9 unit tests passing |

---

## 1. Problem Statement & UN SDG Alignment

Filipino students and households log daily expenses (*Jollibee*, *Meralco*, *Jeepney fare*) without local household benchmarks or inflation context — masking real peso (`₱`) purchasing power loss and ignoring stark regional cost-of-living differences.

> **Research Question:** *How can we transform official PSA 2023 household expenditure statistics and live World Bank CPI inflation data into real-time, location-aware budget guidance inside an everyday mobile expense tracker?*

| UN SDG | Focus | How Keepr Data Science Contributes |
| --- | --- | --- |
| **SDG 1: No Poverty** | Protecting Vulnerable Budgets | Shows how 1st-decile families spend **57.6%** on food (**23.3%** on bread & cereals alone) and **74.2%** on Food + Housing combined — leaving almost zero buffer against inflation. |
| **SDG 8: Decent Work & Economic Growth** | Youth Financial Resilience | Equips students and young adults managing Solo & Group wallets with data-backed budgeting, supporting ASEAN digital financial literacy. |
| **SDG 10: Reduced Inequalities** | Regional & Decile Disparities | Exposes the **30.9-point** decile food-share gap and urban vs. provincial cost pressures (NCR housing **28.8%** vs. PH **22.9%**) across all **138** Philippine locations. |

---

## 2. Official Data Sources & Cleaning Pipeline

1. **PSA OpenSTAT 2023 Family Income and Expenditure Survey (FIES Table 7)** — [`backend/data/psa_fies_2023.csv`](./backend/data/psa_fies_2023.csv)
   - Nationwide export covering **138 Philippine geographic entities** (`PHILIPPINES`, all 17 regions, provinces, and HUCs including `BATANGAS`, `City of Manila`, `Quezon City`, `City of Las Piñas`, and `City of Parañaque`).
   - **5,658 data rows** across **41 Major Expenditure Groups** and **11 Income Decile indicators** (`All Income Groups` + `1st` to `10th Decile`).
2. **World Bank Open Data API — Philippine Annual CPI (`FP.CPI.TOTL.ZG`)** — [`backend/macro.py`](./backend/macro.py)
   - Live endpoint: `https://api.worldbank.org/v2/country/PHL/indicator/FP.CPI.TOTL.ZG?format=json&per_page=10`
   - 10-year PH CPI series (`2016–2025`, peak `2023: 5.98%`, latest `2025: 1.66%`) with null-safe parsing, `1.0s` upstream timeout, 1-hour in-memory cache, and `15s` offline fallback cache.

**Data Cleaning Highlights ([`backend/ds_pipeline.py`](./backend/ds_pipeline.py)):**
- Skips PSA's 2 title rows (`skiprows=2`) and decodes `cp1252` to preserve `ñ` in city names.
- Parses `".."` as `NaN` in numeric cells while flagging `".."`-prefixed rows (plus `"Fish and Other Seafood"`) as subcategories to prevent double-counting.
- Separates Row 1 (`Total Family Expenditure in millions`, `₱7.09T` nationally) from the 40 percentage-share rows (verified top-level sums across all 138 locations = `99.7%–100.8%`).
- Harmonizes all 18 top-level PSA groups into Keepr's 10 unified expense buckets.

---

## 3. Key Exploratory Data Analysis Findings

All four charts are generated programmatically from `psa_fies_2023.csv` and World Bank PH CPI data via [`backend/ds_pipeline.py`](./backend/ds_pipeline.py).

### Insight 1 — Regional Cost-of-Living Disparities
NCR households spend **28.8%** on Utilities & Housing (**+5.9 pts** above the **22.9%** national average), while provincial regions allocate higher shares to Food (Central Visayas **41.9%**, Davao Region **39.7%** vs. NCR **37.7%**). CALABARZON leads commuting share (**7.5%**).

![Regional Budget Shares](backend/artifacts/charts/01_regional_budget_comparison.png)

### Insight 2 — Engel's Law Across Income Deciles
Food share drops **30.9 percentage points** from the poorest **1st Decile (57.6%)** to the richest **10th Decile (26.7%)**, while Housing (`16.6% → 26.1%`), Transport (`5.4% → 7.5%`), Health (`1.4% → 4.3%`), Education (`2.7% → 4.2%`), and Financial Services rise.

![Engel's Law Decile Curve](backend/artifacts/charts/02_engels_law_decile_curve.png)

### Insight 3 — Staple Vulnerability & Urban Dining Out
Bread & Cereals alone consume **23.3%** of 1st-decile total budgets (vs. **4.5%** for the 10th decile), while NCR spends **9.9%** dining outside the home — over **3×** Davao Region (**3.0%**).

![Food Subcategory Breakdown](backend/artifacts/charts/03_food_subcategory_breakdown.png)

### Insight 4 — PH CPI Inflation & Real Purchasing Power Erosion
Philippine annual CPI surged to **5.82% (2022)** and **5.98% (2023)** before easing to **3.21% (2024)** and **1.66% (2025)**. Even at **1.66%**, a `₱30,000/month` household loses approximately **`₱5,976/year`** in real purchasing power — a metric Keepr computes directly on each user's live wallet spend.

![Philippine CPI & Purchasing Power Erosion](backend/artifacts/charts/04_ph_cpi_inflation_erosion.png)

---

## 4. Reusable Data Science REST API (`backend/`)

Standalone FastAPI server (`backend/main.py` + `backend/ds_routes.py`) exposing **6 endpoints** documented via Swagger UI (`/docs`):

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /health` | Server health check (`locations_loaded: 138`, 10 unified Keepr categories). |
| `GET /api/ds/locations` | Lists all **138** PSA FIES 2023 locations and **11** income deciles (default: `PHILIPPINES`). |
| `GET /api/ds/benchmarks?region=PHILIPPINES&decile=All+Income+Groups` | Returns total annual family expenditure (millions PHP), major group `%` shares, implied peso millions, and Keepr's 10 category `%` benchmarks. |
| `GET /api/ds/macro-benchmarks` | Returns live or cached World Bank PH annual CPI `%`, latest non-null year, and 10-year history. |
| `GET /api/ds/insights?region=PHILIPPINES&decile=All+Income+Groups` | Returns top spending categories, Engel's Law 1st vs. 10th decile Food shift, and CPI purchasing power erosion. |
| `POST /api/ds/analyze-live` | Accepts Keepr's local SQLite transactions (converted from centavos via `amount / 100.0`), computes user category budget shares (`%`), compares them against PSA FIES 2023 benchmarks (`variance_pct`), and merges live CPI erosion (with clean `dataset_fallback` when empty). |

**ASEAN Scalability:** Swap `PHL` → `IDN`, `VNM`, `THA`, `MYS`, or `SGP` in [`backend/macro.py`](./backend/macro.py) and plug in each ASEAN nation's household expenditure survey in [`backend/ds_pipeline.py`](./backend/ds_pipeline.py) to extend benchmarking across Southeast Asia.

---

## 5. Project Structure

```text
Keepr-CS412/
├── README.md
├── Context.md                                # Project context & engineering guardrails
├── PRD.md                                    # Product Requirements Document
├── ISSUES.md                                 # 15-issue sprint backlog
├── presentation/
│   └── Keepr_ASEAN_DSE_Storyboard.pptx       # 12-slide ASEAN DSE presentation deck
├── lib/                                      # Existing Keepr Flutter app (SQLite schema untouched)
└── backend/
    ├── requirements.txt                      # Python dependencies
    ├── data/
    │   └── psa_fies_2023.csv                 # PSA OpenSTAT 2023 FIES Table 7 (138 locations, cp1252)
    ├── ds_pipeline.py                        # Cleaning, budget-share math, Keepr mapping & chart export
    ├── macro.py                              # Live World Bank PH CPI fetcher + cached offline fallback
    ├── ds_routes.py                          # /api/ds/* FastAPI router with strict Pydantic validation
    ├── main.py                               # Standalone DS FastAPI app (/health + /api/ds/* + CORS)
    ├── test_ds_pipeline.py                   # Unit tests for pipeline, macro fallback & DS routes
    ├── test_ds_validation.py                 # Input validation tests for /api/ds/analyze-live
    └── artifacts/charts/                     # Exported PNG EDA charts (01–04)
```

---

## 6. Quick Start

### Python Backend & Tests (Python 3.10+)

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt

# Clean PSA FIES 2023 data & regenerate all 4 EDA charts
python backend/ds_pipeline.py

# Run unit tests (9 / 9 passing)
pip install httpx
python -m unittest backend/test_ds_pipeline.py backend/test_ds_validation.py -v

# Start standalone Data Science FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### Keepr Flutter App

```bash
flutter pub get
flutter run
```

> **Local backend URLs:** Android Emulator `http://10.0.2.2:8000` · iOS Simulator / Desktop `http://127.0.0.1:8000` · Physical device `http://<HOST_LAN_IP>:8000`

---

## 7. Credits & Baseline Attribution

- **Keepr Baseline App (Mobile Computing CS-312):** [github.com/ry6969/Keepr](https://github.com/ry6969/Keepr) — originally built by **Harry D. Canalita** ([ry6969](https://github.com/ry6969)), **Shanlee Yvonne T. Gupilan** ([Shanleegupilan8](https://github.com/Shanleegupilan8)), and **Laurence Mendoza** ([laur0819codes](https://github.com/laur0819codes)).
- **Data Science Extension (CS-412):** 4th-year ASEAN DSE Data Science integration built on top of Keepr with zero modifications to Keepr's local SQLite schema.
