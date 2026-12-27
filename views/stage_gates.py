"""Stage Gates & Governance: visual Gate 1-5 timeline, interactive readiness checks, and Risk Matrix."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from config import PALETTE
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(app_data: dict[str, pd.DataFrame]) -> None:
    sg_df = app_data.get("FACT_STAGE_GATE", pd.DataFrame())

    render_hero(
        "Stage-Gate Governance & Risk Register",
        "Disciplined capital-release checkpoints (Gates 1–5), decision recommendations, and quantified operational risk mitigation.",
        pills=["Capital Discipline", "5 Release Checkpoints"],
    )

    if not sg_df.empty:
        sg_sorted = sg_df.sort_values("Gate_Number").reset_index(drop=True)
        passed = int((sg_sorted["Pass_Fail_Status"].str.upper() == "PASS").sum())
        st.progress(passed / max(1, len(sg_sorted)), text=f"Overall Governance Readiness: **{passed}/{len(sg_sorted)} Gates Passed** ({passed/max(1,len(sg_sorted))*100:.0f}%)")

        st.write("")
        cols = st.columns(len(sg_sorted))
        for col, (_, row) in zip(cols, sg_sorted.iterrows()):
            status = str(row.get("Pass_Fail_Status", "PENDING")).upper()
            clr = "#059669" if status == "PASS" else ("#DC2626" if status == "FAIL" else "#D97706")
            bg = "#ECFDF5" if status == "PASS" else ("#FEF2F2" if status == "FAIL" else "#FFFBEB")
            col.markdown(
                f"""
                <div class="cc-gate" style="border-top:4px solid {clr};">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;">
                    <span style="font-size:0.72rem;font-weight:700;color:#64748B;">GATE {int(row['Gate_Number'])}</span>
                    <span class="cc-badge" style="color:{clr};background:{bg};border:1px solid {clr}40;">{status}</span>
                  </div>
                  <div style="font-size:0.95rem;font-weight:700;color:#0F172A;margin-bottom:0.2rem;">{row['Gate_Name']}</div>
                  <div style="font-size:0.74rem;color:#64748B;margin-bottom:0.45rem;">{row['Evaluation_Period']}</div>
                  <div style="font-size:0.76rem;color:#334155;"><strong>Hurdle:</strong> {row['Hurdle_Threshold']}</div>
                  <div style="font-size:0.76rem;color:#0F172A;margin-top:0.2rem;"><strong>Actual:</strong> {row['Actual_Value']}</div>
                  <div style="font-size:0.72rem;font-weight:600;color:{clr};margin-top:0.5rem;border-top:1px solid #E2E8F0;padding-top:0.35rem;">
                    → {row['Decision_Recommendation']}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.write("")
        render_section_title("📋 Detailed Stage-Gate Audit Table")
        render_df(sg_sorted)
    else:
        st.info("No stage-gate records available.")

    # Risk Matrix (Likelihood vs Impact)
    st.write("")
    left, right = st.columns([1.15, 1.0], gap="medium")
    risks = pd.DataFrame([
        ("R1", "Early Monsoon / Mild Summer", 3, 5, "Commercial", "Shift budget to B2B institutional SKUs & offer pre-season dealer rebates."),
        ("R2", "Peak Heatwave Stockout", 4, 4, "Supply Chain", "Dynamic +15%/+30% Amber/Red buffers + inter-district transfer playbook."),
        ("R3", "Working Capital Stretch", 3, 4, "Finance", "Tie dealer credit limits to Tier A/B sell-through velocity; cap WC at 10%."),
        ("R4", "High-Humidity Performance Complaints", 2, 3, "Product", "Position evaporative coolers strictly in hot-dry CII zones; add airflow guide."),
        ("R5", "Ad Spend Inflation in May", 4, 3, "Marketing", "Pre-book vernacular inventory in March; enforce ROAS circuit-breaker at 5×."),
        ("R6", "Weather API / Data Pipeline Outage", 2, 2, "Technology", "Dual provider (OpenWeather + Open-Meteo) with climatology fallback."),
    ], columns=["ID", "Risk", "Likelihood", "Impact", "Domain", "Mitigation"])
    risks["Severity"] = risks["Likelihood"] * risks["Impact"]

    with left:
        render_section_title("⚠️ Enterprise Risk Heatmap (Likelihood × Impact)")
        fig_r = px.scatter(
            risks, x="Likelihood", y="Impact", size="Severity", color="Severity",
            text="ID", hover_name="Risk", hover_data=["Domain", "Mitigation"],
            color_continuous_scale="RdYlGn_r", range_x=[0.5, 5.5], range_y=[0.5, 5.5],
            size_max=34,
        )
        fig_r.update_traces(textposition="middle center", textfont=dict(color="#FFFFFF", size=11))
        style_plotly_fig(fig_r, height=340)
        render_chart(fig_r, key="sg_risk_matrix")

    with right:
        render_section_title("🛡️ Risk Mitigation Playbook")
        render_df(risks[["ID", "Risk", "Domain", "Severity", "Mitigation"]].sort_values("Severity", ascending=False), height=340)

    render_provenance_badge("Stage-gate KPIs reflect the ClimateCool commercial rollout blueprint; actual production gates should pull directly from ERP/BI telemetry.")
