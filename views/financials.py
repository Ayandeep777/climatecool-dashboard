"""Financials & What-If Scenario Simulator: P&L Waterfall, Tornado Sensitivity, and 3-Year Plan."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import INITIAL_PILOT_INVESTMENT_CR, PALETTE, PLANNED_Y1_REVENUE_CR, PLANNED_Y2_REVENUE_CR, PLANNED_Y3_REVENUE_CR
from src.financial_engine import FinancialEngine
from src.scenario_engine import SCENARIO_PRESETS, ScenarioEngine, ScenarioParams
from utils.helpers import format_currency, format_number
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(app_data: dict[str, pd.DataFrame]) -> None:
    sales_df = app_data.get("FACT_SALES", pd.DataFrame())
    mkt_df = app_data.get("FACT_MARKETING", pd.DataFrame())
    inv_df = app_data.get("FACT_INVENTORY", pd.DataFrame())
    date_df = app_data.get("DIM_DATE", pd.DataFrame())

    render_hero(
        "Financials & Scenario Simulator",
        "Interactive P&L waterfall, Bear/Base/Bull stress testing, Tornado sensitivity analysis, working capital discipline, and 3-year strategic trajectory.",
        pills=["Y1 ₹20 Cr → Y2 ₹40 Cr → Y3 ₹70 Cr", "Live Tornado Sensitivity"],
    )

    if sales_df.empty:
        st.info("No sales records match the current filters.")
        return

    fin_eng = FinancialEngine(sales_df, mkt_df, inv_df)
    scen_eng = ScenarioEngine()
    base = fin_eng.get_financial_summary()

    # Interactive Scenario Controls
    render_section_title("🎛️ Scenario & Stress-Test Controls")
    preset_name = st.radio("Quick Scenario Preset", list(SCENARIO_PRESETS.keys()), horizontal=True, key="fin_preset")
    pr = SCENARIO_PRESETS[preset_name]

    c1, c2, c3, c4, c5 = st.columns(5)
    vol_d = c1.slider("Volume Δ (%)", -40, 50, int(pr.volume_delta_pct), 5)
    asp_d = c2.slider("ASP / Price Δ (%)", -15, 20, int(pr.asp_delta_pct), 1)
    cogs_d = c3.slider("COGS Δ (%)", -10, 20, int(pr.cogs_delta_pct), 1)
    mkt_d = c4.slider("Marketing Δ (%)", -30, 50, int(pr.marketing_delta_pct), 5)
    opex_p = c5.slider("OpEx (% Net Rev)", 6.0, 22.0, float(pr.opex_pct_of_net), 0.5)

    sim = scen_eng.evaluate_pnl(
        base,
        ScenarioParams(vol_d, asp_d, cogs_d, mkt_d, opex_p, 10.0),
        fixed_pilot_cr=INITIAL_PILOT_INVESTMENT_CR,
    )

    st.write("")
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Scenario Net Rev", format_currency(sim["net_revenue"]), f"Base {format_currency(base['net_revenue'])}", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Gross Margin %", f"{sim['gross_margin_pct']:.1f}%", format_currency(sim["gross_margin"]), delta_kind="positive" if sim["gross_margin_pct"] >= 26 else "negative", accent_color=PALETTE["teal"])
    with k3:
        delta_e = sim["ebitda_delta"]
        render_kpi_card("Scenario EBITDA", format_currency(sim["ebitda"]), f"{delta_e/1e7:+.2f} Cr vs base", delta_kind="positive" if delta_e >= 0 else "negative", accent_color=PALETTE["emerald"] if sim["ebitda"] >= 0 else PALETTE["red"])
    with k4:
        render_kpi_card("EBITDA Margin", f"{sim['ebitda_pct']:.1f}%", "Gate 5 hurdle ≥5.0%", delta_kind="positive" if sim["ebitda_pct"] >= 5 else "negative", accent_color=PALETTE["amber"])
    with k5:
        render_kpi_card("Est. ROCE / WC", f"{sim['roce_pct']:.1f}%", f"WC {format_currency(sim['working_capital'])}", accent_color=PALETTE["violet"])

    st.write("")
    w_left, w_right = st.columns([1.25, 1.0], gap="medium")

    with w_left:
        render_section_title("💧 P&L Waterfall Bridge (₹ Cr, Filtered Scenario)")
        # Waterfall uses scenario net_rev, cogs, mkt, opex -> EBITDA
        gross_est = base["gross_revenue"] * (1 + vol_d / 100) * (1 + asp_d / 100)
        disc_est = gross_est - sim["net_revenue"]
        fig_wf = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "total", "relative", "total", "relative", "relative", "total"],
            x=["Gross Rev", "Trade Disc.", "Net Rev", "COGS", "Gross Margin", "Marketing", "OpEx", "EBITDA"],
            y=[
                gross_est / 1e7, -disc_est / 1e7, 0,
                -sim["cogs"] / 1e7, 0,
                -sim["marketing_spend"] / 1e7, -sim["opex"] / 1e7, 0,
            ],
            text=[
                f"₹{gross_est/1e7:.1f}", f"-₹{disc_est/1e7:.1f}", f"₹{sim['net_revenue']/1e7:.1f}",
                f"-₹{sim['cogs']/1e7:.1f}", f"₹{sim['gross_margin']/1e7:.1f}",
                f"-₹{sim['marketing_spend']/1e7:.1f}", f"-₹{sim['opex']/1e7:.1f}", f"₹{sim['ebitda']/1e7:.1f}",
            ],
            textposition="outside",
            increasing={"marker": {"color": PALETTE["emerald"]}},
            decreasing={"marker": {"color": PALETTE["red"]}},
            totals={"marker": {"color": PALETTE["primary"]}},
            connector={"line": {"color": "#94A3B8", "width": 1.2}},
        ))
        style_plotly_fig(fig_wf, height=370)
        render_chart(fig_wf, key="fin_waterfall")

    with w_right:
        render_section_title("🌪️ EBITDA Tornado Sensitivity (±10% Driver Swing)")
        torn = scen_eng.tornado_sensitivity(base, swing_pct=10.0)
        fig_tn = go.Figure()
        fig_tn.add_trace(go.Bar(
            y=torn["Driver"], x=torn["Downside_Delta_INR"] / 1e7, name="-10% Shock",
            orientation="h", marker_color=PALETTE["red"],
        ))
        fig_tn.add_trace(go.Bar(
            y=torn["Driver"], x=torn["Upside_Delta_INR"] / 1e7, name="+10% Shock",
            orientation="h", marker_color=PALETTE["emerald"],
        ))
        fig_tn.update_layout(barmode="overlay")
        fig_tn.update_xaxes(title_text="EBITDA Impact (₹ Cr)")
        fig_tn.add_vline(x=0, line_color=PALETTE["navy"], line_width=1.4)
        style_plotly_fig(fig_tn, height=370)
        render_chart(fig_tn, key="fin_tornado")

    # Annual Trajectory + 3-Year Strategic Plan
    a1, a2 = st.columns([1.2, 1.0], gap="medium")
    with a1:
        render_section_title("📆 Year-by-Year Historical P&L Trend")
        ann = fin_eng.get_annual_pnl(date_df, opex_pct_of_net=opex_p / 100.0)
        if not ann.empty:
            ann_plot = ann.copy()
            ann_plot["Net Revenue (₹ Cr)"] = ann_plot["Net_Revenue_INR"] / 1e7
            ann_plot["Gross Margin (₹ Cr)"] = ann_plot["Gross_Margin_INR"] / 1e7
            ann_plot["EBITDA (₹ Cr)"] = ann_plot["EBITDA_INR"] / 1e7
            fig_ann = px.bar(
                ann_plot, x="Year", y=["Net Revenue (₹ Cr)", "Gross Margin (₹ Cr)", "EBITDA (₹ Cr)"],
                barmode="group",
                color_discrete_sequence=[PALETTE["primary"], PALETTE["teal"], PALETTE["emerald"]],
            )
            style_plotly_fig(fig_ann, height=310)
            render_chart(fig_ann, key="fin_annual_pnl")

    with a2:
        render_section_title("🚀 3-Year ClimateCool Strategic Plan (DP-10)")
        plan = scen_eng.project_3yr_plan(
            PLANNED_Y1_REVENUE_CR, PLANNED_Y2_REVENUE_CR, PLANNED_Y3_REVENUE_CR,
            ebitda_pct=max(1.0, sim["ebitda_pct"]) if sim["ebitda_pct"] else 5.2,
            wc_pct=10.0,
        )
        fig_plan = px.bar(
            plan, x="Year", y="Planned_Revenue_Cr", text="Planned_Revenue_Cr",
            color_discrete_sequence=[PALETTE["primary"]],
            labels={"Planned_Revenue_Cr": "Revenue (₹ Cr)", "Year": ""},
        )
        fig_plan.update_traces(texttemplate="₹%{text:.0f} Cr", textposition="outside")
        style_plotly_fig(fig_plan, height=240)
        render_chart(fig_plan, key="fin_3yr_plan")
        st.caption(f"Estimated Break-Even Volume (current cost mix): **{format_number(base['breakeven_units'])} units** · Pilot Investment: ₹{INITIAL_PILOT_INVESTMENT_CR:.2f} Cr")

    render_provenance_badge(
        "Case assumptions (Working TAM ₹2,200 Cr, Y1–Y3 targets, ₹2.0 Cr fixed pilot, 10% working capital) sourced from DP-09–DP-15. "
        "V-Guard FY26 audited benchmarks are linked in Data Governance."
    )
