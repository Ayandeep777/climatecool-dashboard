"""V-Guard ClimateCool — Pan-India Climate-to-Commerce Control Tower (Streamlit Entrypoint)."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent.resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import APP_TITLE, APP_VERSION, WEATHER_REFRESH_OPTIONS
from src.data_loader import DataLoader, filter_fact_tables
from src.india_cities import build_pan_india_districts
from src.weather_api import WeatherAPI
from utils.ui import inject_css, render_brand_sidebar
from views import (
    climate_intelligence,
    control_tower,
    data_sources,
    demand_engine,
    financials,
    heat_trigger_marketing,
    inventory_command,
    opportunity,
    sku_dealer,
    stage_gates,
)

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def _load_default_workbook() -> tuple[dict[str, pd.DataFrame], bool, str]:
    loader = DataLoader()
    data = loader.load_all()
    return data, loader.is_sample, loader.source_label


@st.cache_data(show_spinner=False)
def _load_uploaded_workbook(file_bytes: bytes, file_name: str) -> tuple[dict[str, pd.DataFrame], bool, str]:
    loader = DataLoader(source=file_bytes)
    data = loader.load_all()
    return data, loader.is_sample, file_name if not loader.is_sample else loader.source_label


@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_live_weather_30m(district_df: pd.DataFrame, refresh_token: int) -> tuple[pd.DataFrame, str, str]:
    _ = refresh_token
    api = WeatherAPI()
    df = api.fetch_all_districts_live(district_df)
    return df, api.last_source, datetime.now().strftime("%H:%M:%S")


@st.cache_data(ttl=2400, show_spinner=False)
def _fetch_live_weather_40m(district_df: pd.DataFrame, refresh_token: int) -> tuple[pd.DataFrame, str, str]:
    _ = refresh_token
    api = WeatherAPI()
    df = api.fetch_all_districts_live(district_df)
    return df, api.last_source, datetime.now().strftime("%H:%M:%S")


@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_forecast_cached(
    lat: float, lon: float, city_name: str, base_tmax_may: float, base_rh_may: float
) -> tuple[pd.DataFrame, str]:
    api = WeatherAPI()
    return api.get_district_forecast(
        lat=lat, lon=lon, city_name=city_name, days=7,
        base_tmax_may=base_tmax_may, base_rh_may=base_rh_may,
    )


def _fetch_weather_with_ttl(district_df: pd.DataFrame, ttl_sec: int, refresh_token: int) -> tuple[pd.DataFrame, str, str]:
    if ttl_sec == 2400:
        return _fetch_live_weather_40m(district_df, refresh_token)
    return _fetch_live_weather_30m(district_df, refresh_token)


def _refresh_weather_cache() -> None:
    st.session_state["weather_refresh_token"] = st.session_state.get("weather_refresh_token", 0) + 1
    _fetch_live_weather_30m.clear()
    _fetch_live_weather_40m.clear()


def _render_live_ticker_bar(district_df: pd.DataFrame, refresh_label: str, ttl_sec: int) -> tuple[pd.DataFrame, str]:
    """Render live Pan-India weather status bar synced at the configured interval."""
    token = st.session_state.get("weather_refresh_token", 0)
    live_df, src, synced_at = _fetch_weather_with_ttl(district_df, ttl_sec, token)

    if not live_df.empty:
        hottest = live_df.sort_values("Heat_Index_C", ascending=False).iloc[0]
        red_n = int((live_df["Trigger_Tier"] == "RED").sum())
        amb_n = int((live_df["Trigger_Tier"] == "AMBER").sum())
        n_states = int(live_df["State"].nunique()) if "State" in live_df.columns else 0
        next_sync = (datetime.now() + timedelta(seconds=ttl_sec)).strftime("%H:%M") if ttl_sec > 0 else "Manual"
        dot_color = "#10B981" if "Live" in src else "#F59E0B"
        st.markdown(
            f"""
            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.6rem;
              background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;padding:0.45rem 0.9rem;
              margin-bottom:0.75rem;font-size:0.78rem;color:#334155;box-shadow:0 1px 2px rgba(15,23,42,0.03);">
              <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">
                <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{dot_color};box-shadow:0 0 0 3px {dot_color}30;"></span>
                <strong>LIVE TRACKER</strong> · {src} · <strong>{len(live_df)} cities</strong> across <strong>{n_states} states/UTs</strong>
                &nbsp;|&nbsp; 🔥 Hottest: <strong>{hottest['District_Name']}</strong> ({hottest['Temperature_C']:.1f}°C, HI {hottest['Heat_Index_C']:.1f}°C)
                &nbsp;|&nbsp; Red: <strong style="color:#DC2626;">{red_n}</strong> · Amber: <strong style="color:#D97706;">{amb_n}</strong>
              </div>
              <div style="color:#64748B;">
                Auto-refresh: <strong>{refresh_label}</strong> · Synced {synced_at} · Next ~{next_sync}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    return live_df, src


def main() -> None:
    inject_css()
    render_brand_sidebar()

    if "weather_refresh_token" not in st.session_state:
        st.session_state["weather_refresh_token"] = 0

    # --- Optional in-session workbook upload ---
    with st.sidebar.expander("📂 Data Workbook", expanded=False):
        uploaded = st.file_uploader("Upload Excel (.xlsx)", type=["xlsx"], key="wb_upload")
        if uploaded is not None:
            raw_data, is_sample, source_label = _load_uploaded_workbook(uploaded.getvalue(), uploaded.name)
        else:
            raw_data, is_sample, source_label = _load_default_workbook()

        st.caption(f"Source: **{source_label}**")
        if is_sample:
            st.warning("Using built-in fallback dataset.")
        else:
            st.success("Star-schema workbook loaded.")

    # --- Unified Navigation ---
    nav_items = [
        ("🏢  Control Tower", "control_tower"),
        ("📍  Opportunity & CII", "opportunity"),
        ("🌤️  Climate Intelligence", "climate_intelligence"),
        ("📈  ML Demand Engine", "demand_engine"),
        ("📦  Inventory Command", "inventory_command"),
        ("🛒  SKU & Dealer", "sku_dealer"),
        ("📢  Heat-Trigger Marketing", "heat_trigger_marketing"),
        ("💰  Financials & Scenarios", "financials"),
        ("🚀  Stage Gates & Risk", "stage_gates"),
        ("🛡️  Data Governance", "data_sources"),
    ]
    labels = [label for label, _ in nav_items]
    page_map = dict(nav_items)

    st.sidebar.markdown("---")
    selected_label = st.sidebar.radio("Navigation", labels, label_visibility="collapsed")
    page = page_map[selected_label]

    # --- Pan-India Network & Auto-Refresh Controls ---
    st.sidebar.markdown("---")
    st.sidebar.markdown("**Live Network & Refresh**")
    include_pan_india = st.sidebar.toggle(
        "Pan-India 63 Cities (23 States/UTs)",
        value=True,
        help="Combines the 22 core workbook districts with 41 major Indian expansion cities for live weather tracking and CII mapping.",
    )
    refresh_label = st.sidebar.selectbox(
        "Live Weather Auto-Refresh",
        list(WEATHER_REFRESH_OPTIONS.keys()),
        index=0,
        key="refresh_cadence",
    )
    ttl_sec = WEATHER_REFRESH_OPTIONS[refresh_label]
    if st.sidebar.button("🔄 Refresh Weather Now", width="stretch"):
        _refresh_weather_cache()
        st.rerun()

    # Build expanded Pan-India district table for live tracking, maps, CII & marketing
    expanded_dist_all = build_pan_india_districts(raw_data.get("DIM_DISTRICT", pd.DataFrame()), include_expansion=include_pan_india)
    # Keep core raw_data untouched for ML training, SQL warehouse, and Governance audit
    expanded_raw = dict(raw_data)
    expanded_raw["DIM_DISTRICT"] = expanded_dist_all

    # --- Global Analytical Filters ---
    st.sidebar.markdown("---")
    st.sidebar.markdown("**Global Filters**")

    dim_date = raw_data.get("DIM_DATE", pd.DataFrame())
    dim_sku = raw_data.get("DIM_SKU", pd.DataFrame())

    regions_all = sorted(expanded_dist_all["Region"].dropna().unique().tolist()) if "Region" in expanded_dist_all.columns else []
    sel_regions = st.sidebar.multiselect("Region(s)", regions_all, default=[])
    dist_after_reg = (
        expanded_dist_all[expanded_dist_all["Region"].isin(sel_regions)]
        if sel_regions and "Region" in expanded_dist_all.columns
        else expanded_dist_all
    )

    states_all = sorted(dist_after_reg["State"].dropna().unique().tolist()) if "State" in dist_after_reg.columns else []
    sel_states = st.sidebar.multiselect("State(s) / UT", states_all, default=[])

    years_all = sorted(dim_date["Year"].dropna().astype(int).unique().tolist()) if "Year" in dim_date.columns else []
    sel_years = st.sidebar.multiselect("Year(s)", years_all, default=years_all[-2:] if len(years_all) >= 2 else years_all)

    phases_all = dim_date["Season_Phase"].dropna().unique().tolist() if "Season_Phase" in dim_date.columns else []
    sel_phases = st.sidebar.multiselect("Season Phase", phases_all, default=[])

    sku_opts = dim_sku["SKU_ID"].dropna().tolist() if "SKU_ID" in dim_sku.columns else []
    sku_labels = (
        dict(zip(dim_sku["SKU_ID"], dim_sku["SKU_Name"].str.replace("ClimateCool ", "", regex=False)))
        if {"SKU_ID", "SKU_Name"}.issubset(dim_sku.columns)
        else {s: s for s in sku_opts}
    )
    sel_skus = st.sidebar.multiselect(
        "SKU(s)", sku_opts, default=[], format_func=lambda s: f"{s} · {sku_labels.get(s, s)}"
    )

    active_states = sel_states or (
        sorted(dist_after_reg["State"].dropna().unique().tolist()) if sel_regions else None
    )
    filtered_data = filter_fact_tables(
        expanded_raw,
        years=sel_years or None,
        states=active_states,
        phases=sel_phases or None,
        skus=sel_skus or None,
    )

    # Auto-refreshing live weather ticker fragment (fires every 30 min / 40 min when enabled)
    if ttl_sec > 0 and hasattr(st, "fragment"):
        @st.fragment(run_every=ttl_sec)
        def _auto_ticker():
            _render_live_ticker_bar(filtered_data.get("DIM_DISTRICT", pd.DataFrame()), refresh_label, ttl_sec)

        _auto_ticker()
        live_weather_df, weather_source, _ = _fetch_weather_with_ttl(
            filtered_data.get("DIM_DISTRICT", pd.DataFrame()),
            ttl_sec,
            st.session_state["weather_refresh_token"],
        )
    else:
        live_weather_df, weather_source = _render_live_ticker_bar(
            filtered_data.get("DIM_DISTRICT", pd.DataFrame()), refresh_label, ttl_sec
        )

    st.sidebar.markdown("---")
    st.sidebar.caption(f"v{APP_VERSION} · Ayandeep Maji · IIM Jammu")

    # --- Dispatch Active Module ---
    if page == "control_tower":
        control_tower.render(filtered_data, raw_data, live_weather_df, weather_source)
    elif page == "opportunity":
        opportunity.render(filtered_data)
    elif page == "climate_intelligence":
        climate_intelligence.render(
            filtered_data,
            live_weather_df,
            weather_source,
            on_refresh_weather=_refresh_weather_cache,
            forecast_loader=_fetch_forecast_cached,
        )
    elif page == "demand_engine":
        demand_engine.render(filtered_data, raw_data)
    elif page == "inventory_command":
        inventory_command.render(filtered_data, live_weather_df)
    elif page == "sku_dealer":
        sku_dealer.render(filtered_data, live_weather_df)
    elif page == "heat_trigger_marketing":
        heat_trigger_marketing.render(filtered_data, live_weather_df)
    elif page == "financials":
        financials.render(filtered_data)
    elif page == "stage_gates":
        stage_gates.render(filtered_data)
    elif page == "data_sources":
        data_sources.render(raw_data, source_label, is_sample)


if __name__ == "__main__":
    main()
