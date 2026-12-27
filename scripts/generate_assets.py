"""Generate high-resolution real-data preview charts into assets/ for README & portfolio."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import PALETTE
from src.climate_engine import ClimateEngine
from src.data_loader import DataLoader
from src.demand_engine import DemandEngine
from src.financial_engine import FinancialEngine
from src.scenario_engine import ScenarioEngine

ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)


def _apply_export_theme(fig: go.Figure, title: str, subtitle: str, w: int = 1280, h: int = 680) -> go.Figure:
    fig.update_layout(
        width=w,
        height=h,
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#F8FAFC",
        font=dict(family="Segoe UI, Arial, sans-serif", color=PALETTE["navy"], size=13),
        title=dict(
            text=f"<b>{title}</b><br><span style='font-size:13px;color:#64748B'>{subtitle}</span>",
            x=0.04, y=0.95, xanchor="left", yanchor="top", font=dict(size=20, color=PALETTE["navy"]),
        ),
        margin=dict(l=64, r=48, t=100, b=64),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0, bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1")
    return fig


def main() -> None:
    data = DataLoader().load_all()
    sales = data["FACT_SALES"]
    weather = data["FACT_WEATHER"]
    dist = data["DIM_DISTRICT"]
    dates = data["DIM_DATE"]
    mkt = data["FACT_MARKETING"]
    inv = data["FACT_INVENTORY"]

    # 1. Revenue & Heat Score Synchrony
    rev_ts = sales.groupby("Date_Key", as_index=False).agg(Rev_Cr=("Gross_Revenue_INR", lambda s: s.sum() / 1e7))
    w_ts = weather.groupby("Date_Key", as_index=False)["Heat_Score"].mean()
    m_ts = rev_ts.merge(w_ts, on="Date_Key").merge(dates[["Date_Key", "Date"]], on="Date_Key").sort_values("Date")
    fig1 = make_subplots(specs=[[{"secondary_y": True}]])
    fig1.add_trace(
        go.Bar(x=m_ts["Date"], y=m_ts["Rev_Cr"], name="Gross Revenue (₹ Cr)", marker_color=PALETTE["primary"], opacity=0.88),
        secondary_y=False,
    )
    fig1.add_trace(
        go.Scatter(x=m_ts["Date"], y=m_ts["Heat_Score"], name="Avg Heat Score (0–100)", mode="lines+markers",
                   line=dict(color=PALETTE["red"], width=2.8), marker=dict(size=5)),
        secondary_y=True,
    )
    fig1.update_yaxes(title_text="Gross Revenue (₹ Cr)", secondary_y=False)
    fig1.update_yaxes(title_text="Heat Score (0–100)", range=[0, 105], secondary_y=True, showgrid=False)
    _apply_export_theme(
        fig1,
        "V-Guard ClimateCool — Revenue & Heat Score Synchrony (2022–2026)",
        "22 North India districts · Illustrative commercial simulation fused with IMD-grounded climate norms",
    )
    fig1.write_image(ASSETS / "preview_control_tower.png", scale=2)

    # 2. CII vs Modelled TAM Bubble Matrix
    sim = ClimateEngine(weather, dist).simulate_cii()
    fig2 = px.scatter(
        sim, x="Simulated_CII", y="Modelled_TAM_Cr", size="Pop_M", color="Launch_Wave",
        text="District_Name", size_max=48,
        color_discrete_map={
            "Wave 1 · Core Launch": PALETTE["red"],
            "Wave 2 · Scale-Up": PALETTE["amber"],
            "Wave 3 · Selective": PALETTE["teal"],
        },
        labels={"Simulated_CII": "Climate Intelligence Index (0–100)", "Modelled_TAM_Cr": "Modelled TAM (₹ Cr)"},
    )
    fig2.update_traces(textposition="top center", textfont=dict(size=11))
    _apply_export_theme(
        fig2,
        "Climate Intelligence Index (CII) vs. District TAM Opportunity",
        "Interactive weight simulator prioritizes Wave 1–3 GTM expansion across ₹2,200 Cr working TAM",
    )
    fig2.write_image(ASSETS / "preview_opportunity_matrix.png", scale=2)

    # 3. ML Demand Holdout + 12-Mo P10/P50/P90 Forecast
    eng = DemandEngine(sales, weather, dist, dates, mkt)
    panel = eng.build_panel()
    res = eng.train_and_benchmark(panel)
    best = res["benchmarks"][0]
    ev = res["eval_df"].groupby("Date", as_index=False).agg(Actual=("Units_Sold", "sum"), Predicted=("Predicted_Units", "sum")).sort_values("Date")
    resid_std = float(np.std(res["eval_df"]["Residual"]))
    fc = eng.forecast_next_12_months(panel, res["best_model"], resid_std, temp_shock_c=0.5, marketing_mult=1.0, growth_pct=10.0)
    fcm = fc.groupby("Date", as_index=False).agg(P10=("P10_Units", "sum"), P50=("P50_Units", "sum"), P90=("P90_Units", "sum")).sort_values("Date")

    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(x=ev["Date"], y=ev["Actual"], name="2026 Actual Units", mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.8)))
    fig3.add_trace(go.Scatter(x=ev["Date"], y=ev["Predicted"], name=f"{best.name} Holdout (WMAPE {best.wmape:.1f}%)", mode="lines+markers", line=dict(color=PALETTE["teal"], width=2.4, dash="dash")))
    fig3.add_trace(go.Scatter(x=fcm["Date"], y=fcm["P90"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig3.add_trace(go.Scatter(x=fcm["Date"], y=fcm["P10"], mode="lines", fill="tonexty", fillcolor="rgba(11, 95, 255, 0.16)", line=dict(width=0), name="2027 P10–P90 Band"))
    fig3.add_trace(go.Scatter(x=fcm["Date"], y=fcm["P50"], name="2027 P50 Forecast (+0.5°C, +10% GTM)", mode="lines+markers", line=dict(color=PALETTE["primary"], width=2.8)))
    _apply_export_theme(
        fig3,
        f"ML Demand Engine — {best.name} Holdout & 12-Month Scenario Forecast",
        f"Temporal validation on {res['test_year']} (WMAPE = {best.wmape:.1f}%, R² = {best.r2:.3f}, RMSE = {best.rmse:.1f} units/district-mo)",
    )
    fig3.write_image(ASSETS / "preview_ml_forecast.png", scale=2)

    # 4. P&L Waterfall Bridge (full dataset)
    base = FinancialEngine(sales, mkt, inv).get_financial_summary()
    fig4 = go.Figure(go.Waterfall(
        orientation="v",
        measure=["relative", "relative", "total", "relative", "total", "relative", "relative", "total"],
        x=["Gross Rev", "Trade Disc.", "Net Rev", "COGS", "Gross Margin", "Marketing", "OpEx", "EBITDA"],
        y=[
            base["gross_revenue"] / 1e7, -base["trade_discounts"] / 1e7, 0,
            -base["cogs"] / 1e7, 0,
            -base["marketing_spend"] / 1e7, -base["opex"] / 1e7, 0,
        ],
        text=[
            f"₹{base['gross_revenue']/1e7:.1f}", f"-₹{base['trade_discounts']/1e7:.1f}", f"₹{base['net_revenue']/1e7:.1f}",
            f"-₹{base['cogs']/1e7:.1f}", f"₹{base['gross_margin']/1e7:.1f}",
            f"-₹{base['marketing_spend']/1e7:.1f}", f"-₹{base['opex']/1e7:.1f}", f"₹{base['ebitda']/1e7:.1f}",
        ],
        textposition="outside",
        increasing={"marker": {"color": PALETTE["emerald"]}},
        decreasing={"marker": {"color": PALETTE["red"]}},
        totals={"marker": {"color": PALETTE["primary"]}},
        connector={"line": {"color": "#94A3B8", "width": 1.3}},
    ))
    fig4.update_yaxes(title_text="₹ Crores")
    _apply_export_theme(
        fig4,
        "Cumulative 5-Year Commercial P&L Waterfall Bridge (₹ Cr)",
        f"Gross Margin {base['gross_margin_pct']:.1f}% · EBITDA Margin {base['ebitda_pct']:.1f}% · Break-Even {base['breakeven_units']:,.0f} units",
    )
    fig4.write_image(ASSETS / "preview_pnl_waterfall.png", scale=2)
    print("Generated 4 preview PNGs in", ASSETS)


if __name__ == "__main__":
    main()
