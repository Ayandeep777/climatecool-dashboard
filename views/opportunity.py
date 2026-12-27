"""Opportunity sizing & interactive Climate Intelligence Index (CII) weight simulator."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from config import CATEGORY_COLORS, PALETTE
from src.climate_engine import ClimateEngine
from utils.helpers import df_to_csv_bytes, format_currency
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
    district_df = app_data.get("DIM_DISTRICT", pd.DataFrame())
    weather_df = app_data.get("FACT_WEATHER", pd.DataFrame())

    render_hero(
        "Opportunity & District Prioritization",
        "Stress-test the Climate Intelligence Index (CII) weighting model in real time to re-rank launch waves and capture the ₹2,200 Cr working TAM.",
        pills=["Interactive Weight Simulator", "Wave 1–3 GTM Rollout"],
    )

    if district_df.empty:
        st.info("No district data matches the current filters.")
        return

    with st.expander("🎛️ Interactive CII Weight Simulator (adjust priorities & watch districts re-rank live)", expanded=True):
        c1, c2, c3, c4, c5 = st.columns(5)
        w_heat = c1.slider("Heat Intensity", 0, 100, 30, 5, help="May peak temperature intensity")
        w_hum = c2.slider("Humidity Suitability", 0, 100, 20, 5, help="Dryness favorability for evaporative cooling")
        w_urb = c3.slider("Urban Households", 0, 100, 20, 5, help="Addressable urban household base")
        w_dist = c4.slider("Dist. Readiness", 0, 100, 15, 5, help="Existing V-Guard branch & channel reach")
        w_ac = c5.slider("AC Affordability Gap", 0, 100, 15, 5, help="Share of households priced out of ACs")

        total = max(1, w_heat + w_hum + w_urb + w_dist + w_ac)
        st.caption(
            f"Normalized weights — Heat **{w_heat/total*100:.0f}%** · Humidity **{w_hum/total*100:.0f}%** · "
            f"Urban **{w_urb/total*100:.0f}%** · Distribution **{w_dist/total*100:.0f}%** · AC Gap **{w_ac/total*100:.0f}%**"
        )

    sim_df = ClimateEngine(weather_df, district_df).simulate_cii(w_heat, w_hum, w_urb, w_dist, w_ac)
    top = sim_df.iloc[0]
    wave1 = sim_df[sim_df["Launch_Wave"].str.startswith("Wave 1")]
    tot_tam = float(sim_df["Modelled_TAM_Cr"].sum()) if "Modelled_TAM_Cr" in sim_df.columns else 0.0
    wave1_tam = float(wave1["Modelled_TAM_Cr"].sum()) if "Modelled_TAM_Cr" in wave1.columns else 0.0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Focus Working TAM", f"₹{tot_tam:,.1f} Cr", f"{len(sim_df)} districts", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Wave 1 Core TAM", f"₹{wave1_tam:,.1f} Cr", f"{wave1_tam/max(1,tot_tam)*100:.1f}% of TAM", delta_kind="positive", accent_color=PALETTE["emerald"])
    with k3:
        render_kpi_card("#1 Priority District", str(top["District_Name"]), f"CII {top['Simulated_CII']:.1f}", accent_color=PALETTE["red"])
    with k4:
        movers = int((sim_df["Rank_Shift"].abs() > 0).sum())
        max_up = int(sim_df["Rank_Shift"].max())
        render_kpi_card("Districts Re-Ranked", str(movers), f"Max rise: +{max_up}" if max_up > 0 else "Baseline weights", accent_color=PALETTE["amber"])

    st.write("")
    left, right = st.columns([1.2, 1.0], gap="medium")

    with left:
        render_section_title("💎 CII Score vs. Modelled TAM Bubble Matrix")
        fig_bub = px.scatter(
            sim_df,
            x="Simulated_CII",
            y="Modelled_TAM_Cr",
            size="Pop_M",
            color="Launch_Wave",
            text="District_Name",
            hover_data=["State", "Baseline_Rank", "Simulated_Rank", "Rank_Shift", "Dist_Readiness", "AC_Gap"],
            color_discrete_map={
                "Wave 1 · Core Launch": PALETTE["red"],
                "Wave 2 · Scale-Up": PALETTE["amber"],
                "Wave 3 · Selective": PALETTE["teal"],
            },
            labels={"Simulated_CII": "Simulated CII Score (0–100)", "Modelled_TAM_Cr": "Modelled TAM (₹ Cr)"},
        )
        fig_bub.update_traces(textposition="top center", textfont=dict(size=10))
        style_plotly_fig(fig_bub, height=390)
        render_chart(fig_bub, key="opp_bubble")

    with right:
        render_section_title("🏅 Top 12 Districts (Simulated CII)")
        top12 = sim_df.head(12).sort_values("Simulated_CII", ascending=True)
        fig_bar = px.bar(
            top12,
            x="Simulated_CII",
            y="District_Name",
            color="Sim_Category",
            orientation="h",
            text="Simulated_CII",
            color_discrete_map=CATEGORY_COLORS,
            labels={"Simulated_CII": "Simulated CII", "District_Name": ""},
        )
        fig_bar.update_traces(texttemplate="%{text:.1f}", textposition="outside")
        fig_bar.update_xaxes(range=[0, 100])
        style_plotly_fig(fig_bar, height=390)
        render_chart(fig_bar, key="opp_bar")

    # Geographic Rollout Waves
    g1, g2 = st.columns([1.2, 1.0], gap="medium")
    with g1:
        render_section_title("🗺️ Wave Rollout Footprint")
        fig_map = px.scatter_map(
            sim_df,
            lat="Latitude",
            lon="Longitude",
            size="Modelled_TAM_Cr",
            color="Launch_Wave",
            hover_name="District_Name",
            hover_data={"State": True, "Simulated_CII": ":.1f", "Simulated_Rank": True, "Modelled_TAM_Cr": ":.1f", "Latitude": False, "Longitude": False},
            color_discrete_map={
                "Wave 1 · Core Launch": PALETTE["red"],
                "Wave 2 · Scale-Up": PALETTE["amber"],
                "Wave 3 · Selective": PALETTE["teal"],
            },
            size_max=26,
            zoom=3.8,
            center=dict(lat=22.6, lon=79.0),
            map_style="carto-positron",
        )
        fig_map.update_layout(height=360, margin=dict(l=0, r=0, t=6, b=0), legend=dict(orientation="h", y=1.02))
        render_chart(fig_map, key="opp_map")

    with g2:
        render_section_title("📊 State-Level Opportunity Summary")
        st_agg = (
            sim_df.groupby("State", as_index=False)
            .agg(
                Districts=("District_ID", "count"),
                TAM_Cr=("Modelled_TAM_Cr", "sum"),
                Avg_CII=("Simulated_CII", "mean"),
                Pop_M=("Pop_M", "sum"),
            )
            .sort_values("TAM_Cr", ascending=False)
        )
        fig_st = px.bar(
            st_agg, x="State", y="TAM_Cr", color="Avg_CII",
            color_continuous_scale="Blues", text="TAM_Cr",
            labels={"TAM_Cr": "Modelled TAM (₹ Cr)", "State": ""},
        )
        fig_st.update_traces(texttemplate="₹%{text:.0f} Cr", textposition="outside")
        style_plotly_fig(fig_st, height=360)
        render_chart(fig_st, key="opp_state_tam")

    # Full ranking table + CSV export
    hl, hr = st.columns([3, 1])
    with hl:
        render_section_title("📋 Prioritized District GTM Matrix")
    show_cols = [
        c for c in [
            "Simulated_Rank", "Baseline_Rank", "Rank_Shift", "District_Name", "State", "Region", "Network_Tier",
            "Launch_Wave", "Simulated_CII", "Baseline_CII", "Modelled_TAM_Cr",
            "Pop_M", "Urban_Pct", "Dist_Readiness", "AC_Gap", "Cooling_Zone",
        ] if c in sim_df.columns
    ]
    with hr:
        st.download_button(
            "⬇ Export GTM Matrix CSV",
            data=df_to_csv_bytes(sim_df[show_cols]),
            file_name="climatecool_district_gtm_matrix.csv",
            mime="text/csv",
            width="stretch",
        )
    render_df(
        sim_df[show_cols],
        height=390,
        column_config={
            "Simulated_CII": st.column_config.ProgressColumn("Sim CII", min_value=0, max_value=100, format="%.1f"),
            "Baseline_CII": st.column_config.NumberColumn("Base CII", format="%.1f"),
            "Modelled_TAM_Cr": st.column_config.NumberColumn("TAM (₹ Cr)", format="₹%.1f Cr"),
            "Rank_Shift": st.column_config.NumberColumn("Rank Δ", format="%+d"),
            "Pop_M": st.column_config.NumberColumn("Pop (M)", format="%.2f"),
            "Urban_Pct": st.column_config.NumberColumn("Urban %", format="%.1f%%"),
        },
    )

    render_provenance_badge(
        f"Population & urbanization from Census India (DP-02); CII & AC Gap are modelled proxy scores (DP-18–DP-20); "
        f"Working TAM calibrated to {format_currency(tot_tam * 1e7)} across filtered markets (DP-09)."
    )
