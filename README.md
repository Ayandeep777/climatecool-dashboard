# V-Guard ClimateCool — Pan-India Climate-to-Commerce Control Tower (v3.1)

> **Live Interactive Dashboard:** **[https://climatecool-dashboard-m6kvouixzgueu6aa2wzqqb.streamlit.app/](https://climatecool-dashboard-m6kvouixzgueu6aa2wzqqb.streamlit.app/)**

An enterprise-grade commercial analytics, ML forecasting, mathematical optimization, and **live weather tracking** platform built for V-Guard's **ClimateCool** air-cooler strategy — tracking **63 real Indian cities across 23 states & UTs** with **auto-refresh every 30 or 40 minutes**.

[![Live Streamlit App](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B.svg)](https://climatecool-dashboard-m6kvouixzgueu6aa2wzqqb.streamlit.app/)
[![ClimateCool CI](https://github.com/Ayandeep777/climatecool-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayandeep777/climatecool-dashboard/actions/workflows/ci.yml)
[![Daily Weather Snapshot](https://github.com/Ayandeep777/climatecool-dashboard/actions/workflows/weather_snapshot.yml/badge.svg)](https://github.com/Ayandeep777/climatecool-dashboard/actions/workflows/weather_snapshot.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-0B5FFF.svg)](https://www.python.org/)

---

## Visual Previews (Generated Directly From Model Data)

### 1. Executive Revenue & Heat Score Synchrony
![Revenue and Heat Score Synchrony](./assets/preview_control_tower.png)

### 2. Climate Intelligence Index (CII) vs. District TAM Opportunity
![CII vs TAM Opportunity Matrix](./assets/preview_opportunity_matrix.png)

### 3. ML Demand Holdout Validation & 12-Month Scenario Forecast
![ML Demand Forecast](./assets/preview_ml_forecast.png)

### 4. Cumulative Commercial P&L Waterfall Bridge
![P&L Waterfall Bridge](./assets/preview_pnl_waterfall.png)

---

## Key Capabilities (v3.0)

| Module | What It Delivers |
|---|---|
| **Control Tower** | Executive KPI strip with YoY deltas, live **Action Center** alerts, interactive **India Geo-Map** (`scatter_map`), Revenue–Heat synchrony chart, SKU donut, district leaderboard & CSV export |
| **Opportunity & CII** | **Interactive CII Weight Simulator** (live re-ranking across Heat, Humidity, Urban Households, Distribution Readiness & AC Gap), Wave 1–3 GTM expansion matrix, TAM bubble chart & rollout map |
| **Climate Intelligence** | Batched **Open-Meteo live weather** (no API key required!) + optional OpenWeather API, **NOAA Rothfusz Heat Index**, **Stull Wet-Bulb Evaporative Cooling Efficacy**, 7-day forecast deep-dive & District × Month anomaly heatmap |
| **ML Demand Engine** | Real **Scikit-Learn multi-model pipeline** (`Gradient Boosting`, `Random Forest`, `Ridge Regression`) with temporal 2026 holdout validation (`MAPE`, `MAE`, `RMSE`, `R²`), feature importance, residuals & **interactive 12-month P10/P50/P90 simulator** |
| **Inventory Command** | District × SKU Days-of-Cover heatmap, dynamic **Amber (+15%) / Red (+30%)** heat-adjusted safety stock triggers (`DP-13`), supply-chain flow chart & **exact SciPy HiGHS LP freight-minimizing rebalancing optimizer** (Haversine road distance × ₹/unit-km) |
| **SKU & Dealer** | Unit economics, volume-mix gap, **Empirical OLS Heat Elasticity + Parametric Price Optimizer** (profit-optimal ASP curves), climate-aware **SKU Recommender** & searchable **348-dealer network** |
| **Heat-Trigger Marketing** | Heat-to-ROAS elasticity curve, spend vs. attributed revenue trend, live trigger campaign playbook & diminishing-returns **budget reallocation optimizer** |
| **Financials & Scenarios** | Interactive **P&L Waterfall Bridge**, Bear/Base/Bull presets, **Tornado sensitivity analysis (±10%)**, annual trajectory, break-even volume & 3-year strategic plan (`Y1 ₹20 Cr → Y2 ₹40 Cr → Y3 ₹70 Cr`) |
| **Stage Gates & Risk** | Gate 1–5 visual capital-release timeline, pass/fail audit table, Likelihood × Impact enterprise risk heatmap & mitigation playbook |
| **Data Governance & SQL** | **Interactive Read-Only SQL Explorer** (in-memory SQLite star schema with 6 curated executive queries & ms timing), full **23-row Data Provenance Ledger** (`DP-01`–`DP-23`), schema health audit & Excel upload |

---

## Architecture

```text
climatecool-dashboard/
├── app.py                              # Unified Streamlit entrypoint, filters & caching
├── config.py                           # Domain constants, DP-13 rules & freight parameters
├── data/                               # Star-schema Excel workbook (10 sheets) + daily CSV log
├── assets/                             # Real-data 2x-DPI preview charts
├── scripts/
│   ├── capture_weather_snapshot.py     # Idempotent daily Open-Meteo snapshot collector
│   └── generate_assets.py              # Reproducible Plotly/Kaleido chart exporter
├── src/                                # Modular analytics, ML, SQL & optimization engines
│   ├── data_loader.py                  # Loader, normalizer, filter engine & health audit
│   ├── warehouse.py                    # Read-only SQLite star-schema SQL explorer
│   ├── weather_api.py                  # OpenWeather (opt.) -> Open-Meteo -> Climatology
│   ├── climate_engine.py               # Heat score, CII simulator & anomaly matrix
│   ├── demand_engine.py                # Scikit-learn multi-model benchmark & 12-mo forecast
│   ├── inventory_engine.py             # Dynamic buffers + SciPy HiGHS LP freight optimizer
│   ├── elasticity_engine.py            # OLS heat elasticity + price optimization curves
│   ├── sku_engine.py                   # Unit economics & climate-aware SKU recommender
│   ├── marketing_engine.py             # Elasticity & budget reallocation optimizer
│   ├── dealer_engine.py                # Dealer segmentation & credit exposure
│   ├── financial_engine.py             # P&L cascade, annual summary & break-even
│   ├── decision_engine.py              # Cross-module action alert engine
│   └── scenario_engine.py              # Scenario presets & Tornado sensitivity
├── views/                              # 10 decoupled interactive dashboard modules
├── utils/                              # Formatting helpers & enterprise UI/CSS system
├── tests/test_engines.py               # Automated unit, LP, SQL, ML & security tests
└── .github/workflows/
    ├── ci.yml                          # GitHub Actions CI (Python 3.11 & 3.12)
    └── weather_snapshot.yml            # Daily cron job collecting live Open-Meteo snapshots
```

---

## Data Transparency & Provenance

Every metric in the workbook is audited under six classifications in `DATA_PROVENANCE`:
- **Actual External Data**: IMD Pune climate norms, Census India demographics, IMARC Group market share, Google Trends
- **V-Guard Reported Data**: FY26 audited NSE filings (segment revenue, net cash, CFO, non-South mix)
- **ClimateCool Case Assumptions**: Working TAM (`₹2,200 Cr`), Y1–Y3 revenue plan, pilot investment (`₹2.0 Cr`), DP-13 buffer rules
- **Derived / Calculated**: Target units, working capital (10% of sales), TAM penetration, temperature anomalies
- **Modelled Estimate / Proxy**: CII, AC affordability gap, distribution readiness
- **Illustrative Synthetic Data (Seed 42)**: Monthly district sales, inventory, dealer & ad-campaign simulation

*(Note: Because `ASP_INR` is constant per SKU in the illustrative dataset, heat elasticity is estimated empirically via OLS while own-price elasticity in the Pricing Optimizer is explicitly parameterized with adjustable sliders.)*

---

## Quick Start

```bash
# 1. Clone (Windows/macOS/Linux safe)
git clone https://github.com/Ayandeep777/climatecool-dashboard.git
cd climatecool-dashboard

# 2. Install dependencies (Python 3.11+)
pip install -r requirements.txt

# 3. Optional: configure OpenWeather API key (otherwise Open-Meteo live feed runs automatically)
cp .streamlit/secrets.toml.example .streamlit/secrets.toml

# 4. Run automated tests
python -m unittest discover -s tests -v

# 5. Launch the Control Tower
streamlit run app.py
```

---

## Automated Pipelines & Deployment

- **Daily Live Weather Ingestion**: `.github/workflows/weather_snapshot.yml` executes every day at `03:00 UTC (08:30 IST)` to append deduplicated Open-Meteo snapshots for all 22 districts to `data/weather_snapshots.csv`.
- **Streamlit Community Cloud (2-Minute Live Hosting)**:
  1. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
  2. Select `Ayandeep777/climatecool-dashboard`, branch `main`, main file `app.py`.
  3. *(Optional)* Add `WEATHER_API_KEY` under **Advanced Settings → Secrets**.
  4. Share the live URL on your Portfolio, GitHub About box, and LinkedIn / résumé!

---

## Security Notes

- **Zero hardcoded credentials**: API keys load solely from environment variables or `.streamlit/secrets.toml` (git-ignored).
- If an older commit exposed an OpenWeather key, **rotate/revoke it** in your OpenWeather account dashboard.

---

**Author:** Ayandeep Maji — MBA Candidate, IIM Jammu · [GitHub](https://github.com/Ayandeep777) · [Portfolio](https://ayandeep777.github.io/Portfolio/)
