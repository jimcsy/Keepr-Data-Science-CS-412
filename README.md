# Keepr — Data Science (CS-412)

**Keepr Intelligence (Data Science Track)** extends **Keepr**—an existing 3rd-year Flutter personal and group expense-tracking app (CS-312)—with an official Philippine household expenditure benchmarking and macroeconomic inflation analytics backend, designed in the **ASEAN Data Science Explorers (ASEAN DSE)** storyboard format.

> **UN SDG Alignment:** **SDG 1 (No Poverty)** · **SDG 8 (Decent Work & Economic Growth)** · **SDG 10 (Reduced Inequalities)**
>
> *Note: Per course guidelines, the AI Final Project track is maintained separately in [`Xandrex17/Keepr`](https://github.com/Xandrex17/Keepr).*

---

## 1. Official Data Sources (Zero Kaggle Datasets)

1. **PSA OpenSTAT 2023 Family Income and Expenditure Survey (FIES Table 7)** (`backend/data/psa_fies_2023.csv`)
   - Full nationwide export covering **138 Philippine geographic entities** (`PHILIPPINES`, all 17 regions including `NATIONAL CAPITAL REGION` and `REGION IVA - CALABARZON`, plus all provinces and HUCs including `BATANGAS`, `City of Manila`, `Quezon City`, `City of Las Piñas`, and `City of Parañaque`).
   - **5,658 data rows** across **41 Major Expenditure Groups** and **11 Income Decile indicators** (`All Income Groups` + `1st` to `10th Decile`).
2. **World Bank Open Data API — Philippine Annual CPI Inflation (`FP.CPI.TOTL.ZG`)**
   - Live endpoint: `https://api.worldbank.org/v2/country/PHL/indicator/FP.CPI.TOTL.ZG?format=json&per_page=10`
   - 10-year Philippine CPI series (`2016–2025`, latest `2025: 1.66%`, peak `2023: 5.98%`) with null-safe parsing, `1.0s` upstream timeout, 1-hour in-memory cache, and `15s` offline fallback cache so demos never crash without internet.

---

## 2. Key Exploratory Data Analysis Findings

All 4 charts are plotted directly from `psa_fies_2023.csv` and live World Bank PH CPI data via `backend/ds_pipeline.py`:

| Insight | Key Verified Finding | Chart |
| :--- | :--- | :--- |
| **Regional Cost-of-Living Disparities** | NCR households spend **28.8%** on Utilities & Housing (vs. **22.9%** nationally), while provincial regions allocate higher shares to Food (e.g., Central Visayas **41.9%**). | `backend/artifacts/charts/01_regional_budget_comparison.png` |
| **Engel's Law Across Income Deciles** | Food share drops **30.9 percentage points** from the poorest **1st Decile (57.6%)** to the richest **10th Decile (26.7%)**, while Housing (`16.6% → 26.1%`), Transport (`5.4% → 7.5%`), Health (`1.4% → 4.3%`), and Financial Services rise. | `backend/artifacts/charts/02_engels_law_decile_curve.png` |
| **Staple Vulnerability & Urban Dining** | Bread & Cereals alone consume **23.3%** of 1st-decile total budgets (vs. **4.5%** for 10th decile), while NCR spends **9.9%** dining outside the home (>3× Davao Region's **3.0%**). | `backend/artifacts/charts/03_food_subcategory_breakdown.png` |
| **CPI Inflation & Purchasing Power Erosion** | Multi-year World Bank PH CPI peaked at **5.98% (2023)** before easing to **1.66% (2025)**—translated directly into real annual peso purchasing power lost on household budgets. | `backend/artifacts/charts/04_ph_cpi_inflation_erosion.png` |

### Exported EDA Visualizations

![Regional Budget Shares](./backend/artifacts/charts/01_regional_budget_comparison.png)
![Engel's Law Decile Curve](./backend/artifacts/charts/02_engels_law_decile_curve.png)
![Food Subcategory Breakdown](./backend/artifacts/charts/03_food_subcategory_breakdown.png)
![Philippine CPI & Purchasing Power Erosion](./backend/artifacts/charts/04_ph_cpi_inflation_erosion.png)

---

## 3. Reusable Data Science REST API (`backend/`)

FastAPI server (`backend/main.py` + `backend/ds_routes.py`) exposing 6 endpoints documented via Swagger UI (`/docs`):

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /health` | Server health check (`locations_loaded: 138`, 10 unified Keepr categories). |
| `GET /api/ds/locations` | Lists all **138** PSA FIES 2023 locations and **11** income deciles (default: `PHILIPPINES`). |
| `GET /api/ds/benchmarks?region=PHILIPPINES&decile=All+Income+Groups` | Returns total annual family expenditure (millions PHP), major group `%` shares, implied peso millions, and Keepr's 10 category `%` benchmarks. |
| `GET /api/ds/macro-benchmarks` | Returns live or cached World Bank PH annual CPI `%`, latest non-null year, and 10-year history. |
| `GET /api/ds/insights?region=PHILIPPINES&decile=All+Income+Groups` | Returns top spending categories, Engel's Law 1st vs. 10th decile Food shift, and CPI purchasing power erosion. |
| `POST /api/ds/analyze-live` | Accepts Keepr's local SQLite transactions (in PHP pesos, `centavos / 100.0`), computes user category budget shares (`%`), compares them against PSA FIES 2023 benchmarks (`variance_pct`), and merges live World Bank CPI erosion. Falls back cleanly to `dataset_fallback` when empty. |

---

## 4. Project Structure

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

## 5. Quick Start (Backend & Tests)

### Setup Python Environment
```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
```

### Run Data Cleaning & Regenerate All 4 EDA Charts
```bash
python backend/ds_pipeline.py
```

### Run Unit Tests (9 / 9 Passing)
```bash
pip install httpx
python -m unittest backend/test_ds_pipeline.py backend/test_ds_validation.py -v
```

### Start the Standalone Data Science FastAPI Server
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **Swagger UI** at `http://127.0.0.1:8000/docs` to test every endpoint interactively.

### Run the Keepr Flutter App
```bash
flutter pub get
flutter run
```

---

## 6. Credits & Baseline Attribution

- **Keepr Baseline App (Mobile Computing CS-312):** Originally built by 3rd-year developers **Harry D. Canalita**, **Shanlee Yvonne T. Gupilan**, and **Laurence Mendoza**.
- **Data Science Extension (CS-412):** 4th-year integration built on top of Keepr with zero modifications to Keepr's local SQLite schema.
