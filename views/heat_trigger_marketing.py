"""Heat-Trigger Marketing Hub: elasticity curve, live trigger playbook, and budget reallocation optimizer."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from config import HEAT_TRIGGER_RULES, PALETTE
from src.marketing_engine import MarketingEngine
from utils.helpers import df_to_csv_bytes, format_currency, format_number, safe_div
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(app_data: dict[str, pd.DataFrame], live_weather_df: pd.DataFrame) -> None:
    mkt_df = app_data.get("FACT_MARKETING", pd.DataFrame())
    weather_df = app_data.get("FACT_WEATHER", pd.DataFrame())
    dist_df = app_data.get("DIM_DISTRICT", pd.DataFrame())

    render_hero(
        "Heat-Trigger Marketing Command",
        "Connect live ambient heat triggers to automated ad-bid multipliers, empirical heat-response curves, and diminishing-returns budget optimization.",
        pills=["Dynamic Bid Multipliers", "Budget Optimizer"],
    )

    eng = MarketingEngine(mkt_df, weather_df, dist_df)
    enr = eng.build_enriched_marketing()

    tot_spend = float(mkt_df["Spend_INR"].sum()) if not mkt_df.empty else 0.0
    tot_attr = float(mkt_df["Attributed_Revenue_INR"].sum()) if not mkt_df.empty else 0.0
    tot_conv = float(mkt_df["Conversions"].sum()) if not mkt_df.empty else 0.0
    avg_ctr = float(mkt_df["CTR_Pct"].mean()) if not mkt_df.empty else 0.0
    blended_roas = safe_div(tot_attr, tot_spend)
    cac = safe_div(tot_spend, tot_conv)

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Total Ad Spend", format_currency(tot_spend), f"{format_number(mkt_df['Clicks'].sum() if not mkt_df.empty else 0)} clicks", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Attributed Revenue", format_currency(tot_attr), f"{format_number(tot_conv)} conversions", delta_kind="positive", accent_color=PALETTE["emerald"])
    with k3:
        render_kpi_card("Blended ROAS", f"{blended_roas:.2f}×", "Target >= 6.0×", delta_kind="positive" if blended_roas >= 6 else "negative", accent_color=PALETTE["teal"])
    with k4:
        render_kpi_card("Avg CTR", f"{avg_ctr:.2f}%", "Hyperlocal search/social", accent_color=PALETTE["amber"])
    with k5:
        render_kpi_card("Est. CAC", f"₹{cac:,.0f}", "Per converted unit", accent_color=PALETTE["violet"])

    st.write("")
    if not enr.empty:
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            render_section_title("🌡️ Heat-to-ROAS Elasticity Curve")
            fig_el = px.scatter(
                enr.sample(min(len(enr), 600), random_state=42),
                x="Heat_Score",
                y="ROAS",
                color="Trigger_Tier",
                size="Spend_INR",
                hover_data=["District_Name", "Conversion_Rate_Pct", "Tmax_Observed"],
                color_discrete_map={k: v["color"] for k, v in HEAT_TRIGGER_RULES.items()},
                labels={"Heat_Score": "Monthly Heat Score (0–100)", "ROAS": "Return on Ad Spend (×)"},
            )
            style_plotly_fig(fig_el, height=340)
            render_chart(fig_el, key="mkt_heat_roas")

        with c2:
            render_section_title("📈 Spend vs. Attributed Revenue Trend")
            ts = enr.groupby("Date_Key", as_index=False).agg(
                Spend_L=("Spend_INR", lambda s: s.sum() / 1e5),
                Attr_Rev_L=("Attributed_Revenue_INR", lambda s: s.sum() / 1e5),
            )
            ts["Date"] = pd.to_datetime(ts["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
            ts = ts.sort_values("Date")
            fig_ts = px.area(
                ts, x="Date", y=["Attr_Rev_L", "Spend_L"],
                color_discrete_sequence=[PALETTE["primary"], PALETTE["amber"]],
                labels={"value": "₹ Lakhs", "variable": "Metric"},
            )
            style_plotly_fig(fig_ts, height=340)
            render_chart(fig_ts, key="mkt_ts_area")

    # Live Budget Reallocation Optimizer
    render_section_title("💰 Dynamic Heat-Trigger Budget Reallocation Optimizer")
    playbook = eng.build_campaign_playbook(live_weather_df=live_weather_df)
    if not playbook.empty:
        budget_l = st.slider("Monthly Hyperlocal Campaign Budget (₹ Lakhs)", 5.0, 150.0, 30.0, 2.5, key="mkt_opt_budget")
        opt = eng.optimize_budget(playbook, budget_l)
        proj_rev = float(opt["Projected_Revenue_INR"].sum())
        proj_roas = safe_div(proj_rev, budget_l * 1e5)

        b1, b2, b3 = st.columns(3)
        b1.metric("Budget Deployed", f"₹{budget_l:.1f} L")
        b2.metric("Projected Attributed Revenue", format_currency(proj_rev))
        b3.metric("Projected Saturated ROAS", f"{proj_roas:.2f}×")

        fig_opt = px.bar(
            opt.head(12).sort_values("Allocated_Budget_INR", ascending=True),
            x="Allocated_Budget_INR",
            y="District_Name",
            color="Trigger_Tier",
            orientation="h",
            text="Budget_Share_Pct",
            color_discrete_map={k: v["color"] for k, v in HEAT_TRIGGER_RULES.items()},
            labels={"Allocated_Budget_INR": "Recommended Budget (₹)", "District_Name": ""},
        )
        fig_opt.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        style_plotly_fig(fig_opt, height=350, title="Top 12 Recommended District Allocations (Heat × CII × ROAS)")
        render_chart(fig_opt, key="mkt_opt_bar")

        hl, hr = st.columns([3, 1])
        with hl:
            render_section_title("📣 Active District Campaign Playbook")
        with hr:
            st.download_button(
                "⬇ Export Playbook CSV",
                data=df_to_csv_bytes(opt),
                file_name="climatecool_marketing_playbook.csv",
                mime="text/csv",
                width="stretch",
            )
        show = [
            c for c in [
                "District_Name", "State", "Trigger_Tier", "Heat_Index_C", "Bid_Multiplier",
                "Allocated_Budget_INR", "Budget_Share_Pct", "Projected_ROAS", "Projected_Revenue_INR",
                "Recommended_Channels", "Creative_Hook",
            ] if c in opt.columns
        ]
        render_df(
            opt[show],
            height=360,
            column_config={
                "Allocated_Budget_INR": st.column_config.NumberColumn("Budget", format="₹%,.0f"),
                "Projected_Revenue_INR": st.column_config.NumberColumn("Proj. Rev", format="₹%,.0f"),
                "Bid_Multiplier": st.column_config.NumberColumn("Bid ×", format="%.2f×"),
                "Heat_Index_C": st.column_config.NumberColumn("Heat Index", format="%.1f°C"),
                "Budget_Share_Pct": st.column_config.NumberColumn("Share", format="%.1f%%"),
            },
        )
    else:
        st.info("No district data available to generate a marketing playbook.")

    render_provenance_badge("Hyperlocal spend, CTR, conversions, and ROAS follow deterministic campaign simulation (DP-23). Optimizer applies concave diminishing returns to avoid unrealistic linear scaling.")
