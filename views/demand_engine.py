"""Demand Forecasting Engine: Scikit-Learn multi-model benchmark + interactive 12-month scenario forecast."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import PALETTE
from src.demand_engine import DemandEngine
from utils.helpers import df_to_csv_bytes, format_number
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


@st.cache_data(show_spinner=False, ttl=1800)
def _cached_train(
    sales_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    district_df: pd.DataFrame,
    date_df: pd.DataFrame,
    marketing_df: pd.DataFrame,
):
    eng = DemandEngine(sales_df, weather_df, district_df, date_df, marketing_df)
    panel = eng.build_panel()
    result = eng.train_and_benchmark(panel)
    return panel, result


def render(app_data: dict[str, pd.DataFrame], raw_data: dict[str, pd.DataFrame]) -> None:
    # Always train ML models on full multi-year raw history (filtered optionally by State/SKU if desired)
    scope_states = sorted(app_data.get("DIM_DISTRICT", pd.DataFrame()).get("State", pd.Series(dtype=str)).dropna().unique())
    raw_dist = raw_data.get("DIM_DISTRICT", pd.DataFrame())
    raw_sales = raw_data.get("FACT_SALES", pd.DataFrame())
    raw_weather = raw_data.get("FACT_WEATHER", pd.DataFrame())
    raw_date = raw_data.get("DIM_DATE", pd.DataFrame())
    raw_mkt = raw_data.get("FACT_MARKETING", pd.DataFrame())

    render_hero(
        "ML Demand Forecasting Engine",
        "Genuine Scikit-Learn pipeline comparing Gradient Boosting, Random Forest, and Ridge Regression using temporal out-of-sample validation.",
        pills=["Temporal Holdout Validation", "P10 / P50 / P90 Bands", "12-Month Scenario Simulator"],
    )

    if scope_states and len(scope_states) < raw_dist["State"].nunique():
        dist_use = raw_dist[raw_dist["State"].isin(scope_states)].copy()
        dids = set(dist_use["District_ID"])
        sales_use = raw_sales[raw_sales["District_ID"].isin(dids)].copy()
        weather_use = raw_weather[raw_weather["District_ID"].isin(dids)].copy()
        mkt_use = raw_mkt[raw_mkt["District_ID"].isin(dids)].copy() if not raw_mkt.empty else raw_mkt
    else:
        dist_use, sales_use, weather_use, mkt_use = raw_dist, raw_sales, raw_weather, raw_mkt

    with st.spinner("Training & benchmarking 3 Scikit-Learn forecasting models..."):
        panel, result = _cached_train(sales_use, weather_use, dist_use, raw_date, mkt_use)

    if "error" in result:
        st.warning(result["error"])
        return

    benchmarks = result["benchmarks"]
    best = benchmarks[0]
    eval_df = result["eval_df"]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Winning Model", best.name, f"Holdout {result['test_year']}", delta_kind="positive", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Out-of-Sample WMAPE", f"{best.wmape:.1f}%", f"MAPE* {best.mape:.1f}% (Gate ≤15%)", delta_kind="positive" if best.wmape <= 15 else "negative", accent_color=PALETTE["emerald"] if best.wmape <= 15 else PALETTE["amber"])
    with k3:
        render_kpi_card("Holdout R²", f"{best.r2:.3f}", f"RMSE {best.rmse:.1f} units", accent_color=PALETTE["teal"])
    with k4:
        render_kpi_card("Training Rows", format_number(result["train_rows"]), f"Test: {result['test_rows']} district-mo", accent_color=PALETTE["violet"])

    st.write("")
    # Model Leaderboard & Feature Importance
    c_left, c_right = st.columns([1.05, 1.15], gap="medium")
    with c_left:
        render_section_title("🏁 Model Benchmark Leaderboard")
        lb_df = pd.DataFrame([
            {
                "Model": b.name,
                "WMAPE (%)": b.wmape,
                "MAPE* (%)": b.mape,
                "MAE (Units)": b.mae,
                "RMSE (Units)": b.rmse,
                "R² Score": b.r2,
            }
            for b in benchmarks
        ])
        render_df(lb_df, height=160)

        sel_model_name = st.selectbox(
            "Select model for 12-month projection",
            [b.name for b in benchmarks],
            index=0,
            key="de_model_sel",
        )
        sel_bm = next(b for b in benchmarks if b.name == sel_model_name)

        # Actual vs Predicted aggregate monthly line
        eval_m = eval_df.groupby("Date", as_index=False).agg(
            Actual=("Units_Sold", "sum"),
            Predicted=("Predicted_Units", "sum"),
        ).sort_values("Date")
        fig_ap = go.Figure()
        fig_ap.add_trace(go.Scatter(x=eval_m["Date"], y=eval_m["Actual"], name="Actual Units", mode="lines+markers", line=dict(color=PALETTE["navy"], width=2.4)))
        fig_ap.add_trace(go.Scatter(x=eval_m["Date"], y=eval_m["Predicted"], name=f"{best.name} Forecast", mode="lines+markers", line=dict(color=PALETTE["primary"], width=2.2, dash="dash")))
        style_plotly_fig(fig_ap, height=270, title=f"Holdout Validation ({result['test_year']}): Actual vs. Predicted")
        render_chart(fig_ap, key="de_actual_pred")

    with c_right:
        render_section_title(f"🧠 Feature Importance — {sel_model_name}")
        fi = sel_bm.feature_importance.sort_values("Importance", ascending=True)
        fig_fi = px.bar(
            fi, x="Importance", y="Feature", orientation="h",
            color="Importance", color_continuous_scale="Blues",
        )
        style_plotly_fig(fig_fi, height=250)
        fig_fi.update_layout(coloraxis_showscale=False)
        render_chart(fig_fi, key="de_feat_imp")

        render_section_title("📉 Residual Distribution (Error Check)")
        fig_res = px.histogram(
            eval_df, x="Residual", nbins=28, color_discrete_sequence=[PALETTE["teal"]],
            labels={"Residual": "Actual − Predicted (Units / District-Mo)"},
        )
        fig_res.add_vline(x=0, line_dash="dash", line_color=PALETTE["red"])
        style_plotly_fig(fig_res, height=220)
        render_chart(fig_res, key="de_residuals")

    # Interactive 12-Month Scenario Demand Forecast
    render_section_title("🔮 Interactive 12-Month Scenario Demand Simulator")
    s1, s2, s3 = st.columns(3)
    temp_shock = s1.slider("Expected Summer Temp Shock (°C)", -2.0, 4.0, 0.5, 0.5)
    mkt_mult = s2.slider("Marketing Spend Multiplier", 0.5, 2.0, 1.0, 0.1, format="%.1f×")
    growth_pct = s3.slider("Distribution Expansion / Base Growth (%)", -15, 45, 10, 5)

    residual_std = float(np.std(eval_df["Residual"])) if not eval_df.empty else 10.0
    eng = DemandEngine(sales_use, weather_use, dist_use, raw_date, mkt_use)
    fc_df = eng.forecast_next_12_months(
        panel=panel,
        model=result["fitted_models"][sel_model_name],
        residual_std=residual_std,
        temp_shock_c=temp_shock,
        marketing_mult=mkt_mult,
        growth_pct=growth_pct,
        model_label=sel_model_name,
    )

    if not fc_df.empty:
        fc_m = fc_df.groupby("Date", as_index=False).agg(
            P10=("P10_Units", "sum"),
            P50=("P50_Units", "sum"),
            P90=("P90_Units", "sum"),
        ).sort_values("Date")
        tot_p50 = float(fc_m["P50"].sum())
        tot_p90 = float(fc_m["P90"].sum())
        tot_p10 = float(fc_m["P10"].sum())

        m1, m2, m3 = st.columns(3)
        m1.metric("P10 Downside (12-Mo)", f"{tot_p10:,.0f} units")
        m2.metric("P50 Base Forecast (12-Mo)", f"{tot_p50:,.0f} units", delta=f"₹{tot_p50 * 10500 / 1e7:.2f} Cr est.")
        m3.metric("P90 Upside (12-Mo)", f"{tot_p90:,.0f} units")

        fig_fc = go.Figure()
        fig_fc.add_trace(go.Scatter(x=fc_m["Date"], y=fc_m["P90"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
        fig_fc.add_trace(go.Scatter(
            x=fc_m["Date"], y=fc_m["P10"], mode="lines", fill="tonexty",
            fillcolor="rgba(11, 95, 255, 0.14)", line=dict(width=0), name="P10–P90 Uncertainty Band",
        ))
        fig_fc.add_trace(go.Scatter(
            x=fc_m["Date"], y=fc_m["P50"], name="P50 Forecast",
            mode="lines+markers", line=dict(color=PALETTE["primary"], width=2.8),
        ))
        style_plotly_fig(fig_fc, height=320, title="Projected 12-Month Aggregate Demand (All Filtered Districts)")
        render_chart(fig_fc, key="de_12mo_fc")

        hl, hr = st.columns([3, 1])
        with hl:
            render_section_title("📋 District-Level 12-Month Forecast Summary")
        dist_fc = (
            fc_df.groupby(["District_ID", "District_Name"], as_index=False)
            .agg(P10_Units=("P10_Units", "sum"), P50_Units=("P50_Units", "sum"), P90_Units=("P90_Units", "sum"))
            .sort_values("P50_Units", ascending=False)
        )
        dist_fc["Est_Revenue_Cr"] = (dist_fc["P50_Units"] * 10500 / 1e7).round(2)
        with hr:
            st.download_button(
                "⬇ Export Forecast CSV",
                data=df_to_csv_bytes(dist_fc),
                file_name="climatecool_12mo_ml_forecast.csv",
                mime="text/csv",
                width="stretch",
            )
        render_df(
            dist_fc[["District_Name", "P10_Units", "P50_Units", "P90_Units", "Est_Revenue_Cr"]],
            height=300,
            column_config={"Est_Revenue_Cr": st.column_config.NumberColumn("Est. Revenue (₹ Cr)", format="₹%.2f Cr")},
        )

    render_provenance_badge(
        f"Models trained on {result['train_rows']:,} historical district-month observations with temporal holdout on {result['test_year']} "
        "to prevent future data leakage. Uncertainty bands derived from empirical holdout residual standard deviation."
    )
