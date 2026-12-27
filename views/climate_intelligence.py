"""Climate Intelligence page: live weather grid, 7-day forecast, wet-bulb cooling efficacy, and anomaly heatmap."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import HEAT_TRIGGER_RULES, PALETTE
from src.climate_engine import ClimateEngine
from src.weather_api import WeatherAPI
from utils.helpers import df_to_csv_bytes
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(
    app_data: dict[str, pd.DataFrame],
    live_weather_df: pd.DataFrame,
    weather_source: str,
    on_refresh_weather,
    forecast_loader,
) -> None:
    district_df = app_data.get("DIM_DISTRICT", pd.DataFrame())
    weather_df = app_data.get("FACT_WEATHER", pd.DataFrame())

    render_hero(
        "Climate Intelligence & Heat Triggers",
        "Batched real-time monitoring, NOAA Heat Index, wet-bulb evaporative cooling physics, 7-day forecast, and 5-year IMD-style anomaly tracking.",
        pills=[f"Feed: {weather_source}", "NOAA Rothfusz Heat Index", "Stull Wet-Bulb Model"],
    )

    if not live_weather_df.empty:
        hottest = live_weather_df.sort_values("Heat_Index_C", ascending=False).iloc[0]
        driest = live_weather_df.sort_values("Cooling_Efficacy", ascending=False).iloc[0]
        ts_label = str(live_weather_df["Timestamp"].iloc[0])
        k1, k2, k3, k4, k5 = st.columns([1, 1, 1, 1, 0.7])
        with k1:
            render_kpi_card("Hottest District", str(hottest["District_Name"]), f"HI {hottest['Heat_Index_C']:.1f}°C · {hottest['Temperature_C']:.1f}°C", delta_kind="negative", accent_color=PALETTE["red"])
        with k2:
            render_kpi_card("Best Cooler Efficacy", str(driest["District_Name"]), f"Score {driest['Cooling_Efficacy']:.0f}/100", delta_kind="positive", accent_color=PALETTE["teal"])
        with k3:
            red_n = int((live_weather_df["Trigger_Tier"] == "RED").sum())
            amber_n = int((live_weather_df["Trigger_Tier"] == "AMBER").sum())
            render_kpi_card("Active Triggers", f"{red_n} Red / {amber_n} Amb", "Buffer rule DP-13", delta_kind="negative" if red_n else "neutral", accent_color=PALETTE["amber"])
        with k4:
            render_kpi_card("Avg Humidity", f"{live_weather_df['Humidity_Pct'].mean():.0f}%", f"Last sync {ts_label[-5:]}", accent_color=PALETTE["cyan"])
        with k5:
            st.write("")
            if st.button("🔄 Refresh Live", width="stretch"):
                on_refresh_weather()
                st.rerun()

    st.write("")
    # District 7-day forecast deep dive
    render_section_title("📅 7-Day District Forecast & Heat Trigger Outlook")
    if not district_df.empty:
        f_col1, f_col2 = st.columns([1.0, 2.5], gap="medium")
        with f_col1:
            names = district_df["District_Name"].tolist()
            sel_name = st.selectbox("Inspect District", names, index=0, key="ci_dist_sel")
            drow = district_df[district_df["District_Name"] == sel_name].iloc[0]
            fc_df, fc_src = forecast_loader(
                float(drow.get("Latitude", 28.61)),
                float(drow.get("Longitude", 77.21)),
                sel_name,
                float(drow.get("Base_Tmax_May", 40.5)),
                float(drow.get("Base_RH_May", 32.0)),
            )
            st.caption(f"Forecast source: **{fc_src}**")
            if not live_weather_df.empty:
                lw = live_weather_df[live_weather_df["District_Name"] == sel_name]
                if not lw.empty:
                    r = lw.iloc[0]
                    rule = HEAT_TRIGGER_RULES.get(str(r["Trigger_Tier"]), HEAT_TRIGGER_RULES["NORMAL"])
                    st.markdown(
                        f"""
                        <div style="background:{rule['bg']};border:1px solid {rule['color']}45;border-radius:12px;padding:0.9rem;margin-top:0.5rem;">
                          <div style="font-size:0.72rem;font-weight:700;color:{rule['color']};text-transform:uppercase;">{rule['label']} · {r['Weather_Desc']}</div>
                          <div style="font-size:1.7rem;font-weight:700;color:#0F172A;margin:0.15rem 0;">{r['Temperature_C']:.1f}°C</div>
                          <div style="font-size:0.8rem;color:#334155;">
                            Heat Index: <strong>{r['Heat_Index_C']:.1f}°C</strong> · Wet-Bulb: <strong>{r['Wet_Bulb_C']:.1f}°C</strong><br/>
                            Humidity: <strong>{r['Humidity_Pct']:.0f}%</strong> · Wind: <strong>{r['Wind_kmh']:.1f} km/h</strong><br/>
                            Cooling Zone: <strong>{r['Cooling_Zone']}</strong> ({r['Cooling_Efficacy']:.0f}/100)
                          </div>
                          <div style="font-size:0.75rem;color:#475569;margin-top:0.45rem;border-top:1px solid {rule['color']}25;padding-top:0.4rem;">
                            {rule['action']}
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        with f_col2:
            if not fc_df.empty:
                fig_fc = go.Figure()
                fig_fc.add_trace(go.Scatter(
                    x=fc_df["Date"], y=fc_df["Heat_Index_C"], name="Heat Index (°C)",
                    mode="lines+markers", line=dict(color=PALETTE["red"], width=2.6),
                ))
                fig_fc.add_trace(go.Scatter(
                    x=fc_df["Date"], y=fc_df["Temp_Max_C"], name="Max Temp (°C)",
                    mode="lines+markers", line=dict(color=PALETTE["amber"], width=2, dash="dash"),
                ))
                fig_fc.add_trace(go.Scatter(
                    x=fc_df["Date"], y=fc_df["Temp_Min_C"], name="Min Temp (°C)",
                    mode="lines+markers", line=dict(color=PALETTE["cyan"], width=1.8),
                ))
                fig_fc.add_hline(y=38, line_dash="dot", line_color=PALETTE["amber"], annotation_text="Amber 38°C")
                fig_fc.add_hline(y=43, line_dash="dot", line_color=PALETTE["red"], annotation_text="Red 43°C")
                style_plotly_fig(fig_fc, height=320, title=f"7-Day Temperature & Heat Index Forecast — {sel_name}")
                render_chart(fig_fc, key="ci_fc_chart")
            else:
                st.info("Forecast temporarily unavailable.")

    # Cooling efficacy physics + Historical Anomaly Heatmap
    left, right = st.columns([1.0, 1.25], gap="medium")
    with left:
        render_section_title("💧 Evaporative Cooling Efficacy Zone")
        if not live_weather_df.empty:
            fig_eff = px.scatter(
                live_weather_df,
                x="Humidity_Pct",
                y="Temperature_C",
                color="Cooling_Zone",
                size="Cooling_Efficacy",
                text="District_Name",
                hover_data=["Heat_Index_C", "Wet_Bulb_C", "Trigger_Tier"],
                color_discrete_map={
                    "Optimal (Hot-Dry)": PALETTE["emerald"],
                    "Moderate": PALETTE["amber"],
                    "Humid-Constrained": PALETTE["red"],
                },
                labels={"Humidity_Pct": "Relative Humidity (%)", "Temperature_C": "Temperature (°C)"},
            )
            fig_eff.add_vrect(x0=0, x1=45, fillcolor="#ECFDF5", opacity=0.35, layer="below", line_width=0, annotation_text="Dry Sweet Spot")
            fig_eff.update_traces(textposition="top center", textfont=dict(size=9))
            style_plotly_fig(fig_eff, height=370)
            render_chart(fig_eff, key="ci_eff_scatter")

    with right:
        render_section_title("🔥 Historical Temperature Anomaly Heatmap (°C vs 30-Yr Normal)")
        anom = ClimateEngine(weather_df, district_df).build_anomaly_matrix()
        if not anom.empty:
            fig_hm = px.imshow(
                anom,
                color_continuous_scale="RdBu_r",
                color_continuous_midpoint=0.0,
                aspect="auto",
                labels=dict(color="Anomaly (°C)"),
            )
            style_plotly_fig(fig_hm, height=370)
            render_chart(fig_hm, key="ci_anom_hm")
        else:
            st.info("No historical weather records in the current filter.")

    # Live Heatwave Days Historical Trend + Full Live Table
    if not weather_df.empty and "Heatwave_Days" in weather_df.columns:
        render_section_title("🌡️ Monthly Heatwave Days & Temperature Anomaly Trend")
        w_ts = weather_df.groupby("Date_Key", as_index=False).agg(
            Heatwave_Days=("Heatwave_Days", "sum"),
            Avg_Anomaly=("Temp_Anomaly", "mean"),
        )
        w_ts["Date"] = pd.to_datetime(w_ts["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
        w_ts = w_ts.sort_values("Date")
        fig_hw = px.bar(
            w_ts, x="Date", y="Heatwave_Days", color="Avg_Anomaly",
            color_continuous_scale="YlOrRd",
            labels={"Heatwave_Days": "Total District Heatwave Days", "Avg_Anomaly": "Avg Anomaly (°C)"},
        )
        style_plotly_fig(fig_hw, height=280)
        render_chart(fig_hw, key="ci_hw_trend")

    if not live_weather_df.empty:
        hl, hr = st.columns([3, 1])
        with hl:
            render_section_title("📡 All-District Live Weather Command Table")
        with hr:
            st.download_button(
                "⬇ Export Live Feed CSV",
                data=df_to_csv_bytes(live_weather_df),
                file_name="climatecool_live_weather.csv",
                mime="text/csv",
                width="stretch",
            )
        show = [
            "District_Name", "State", "Region", "Network_Tier", "Temperature_C", "Humidity_Pct", "Heat_Index_C",
            "Wet_Bulb_C", "Cooling_Efficacy", "Cooling_Zone", "Wind_kmh", "Trigger_Tier", "Source",
        ]
        render_df(
            live_weather_df[[c for c in show if c in live_weather_df.columns]].sort_values("Heat_Index_C", ascending=False),
            height=340,
            column_config={
                "Cooling_Efficacy": st.column_config.ProgressColumn("Efficacy", min_value=0, max_value=100, format="%.0f"),
                "Temperature_C": st.column_config.NumberColumn("Temp", format="%.1f°C"),
                "Heat_Index_C": st.column_config.NumberColumn("Heat Index", format="%.1f°C"),
                "Wet_Bulb_C": st.column_config.NumberColumn("Wet-Bulb", format="%.1f°C"),
                "Humidity_Pct": st.column_config.NumberColumn("RH", format="%.0f%%"),
            },
        )

    render_provenance_badge(
        "Historical climate series grounded in IMD Pune patterns (DP-01); live weather powered by Open-Meteo (no key required) "
        "or optional OpenWeather API key from st.secrets/environment."
    )
