"""V-Guard ClimateCool — Climate-to-Commerce Control Tower (Streamlit Entrypoint)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent.resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import APP_TITLE, APP_VERSION
from src.data_loader import DataLoader, filter_fact_tables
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
def _fetch_live_weather_cached(district_df: pd.DataFrame, refresh_token: int) -> tuple[pd.DataFrame, str]:
    _ = refresh_token
    api = WeatherAPI()
    df = api.fetch_all_districts_live(district_df)
    return df, api.last_source


@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_forecast_cached(
    lat: float, lon: float, city_name: str, base_tmax_may: float, base_rh_may: float
) -> tuple[pd.DataFrame, str]:
    api = WeatherAPI()
    return api.get_district_forecast(
        lat=lat, lon=lon, city_name=city_name, days=7,
        base_tmax_may=base_tmax_may, base_rh_may=base_rh_may,
    )


def _refresh_weather_cache() -> None:
    st.session_state["weather_refresh_token"] = st.session_state.get("weather_refresh_token", 0) + 1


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

    # --- Global Analytical Filters ---
    st.sidebar.markdown("---")
    st.sidebar.markdown("**Global Filters**")

    dim_date = raw_data.get("DIM_DATE", pd.DataFrame())
    dim_dist = raw_data.get("DIM_DISTRICT", pd.DataFrame())
    dim_sku = raw_data.get("DIM_SKU", pd.DataFrame())

    years_all = sorted(dim_date["Year"].dropna().astype(int).unique().tolist()) if "Year" in dim_date.columns else []
    sel_years = st.sidebar.multiselect("Year(s)", years_all, default=years_all[-2:] if len(years_all) >= 2 else years_all)

    states_all = sorted(dim_dist["State"].dropna().unique().tolist()) if "State" in dim_dist.columns else []
    sel_states = st.sidebar.multiselect("State(s)", states_all, default=[])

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

    filtered_data = filter_fact_tables(
        raw_data,
        years=sel_years or None,
        states=sel_states or None,
        phases=sel_phases or None,
        skus=sel_skus or None,
    )

    # Fetch live weather once per 30 min across filtered districts (batched 1 HTTP call via Open-Meteo)
    with st.sidebar.status("Syncing weather...", expanded=False) as wstatus:
        live_weather_df, weather_source = _fetch_live_weather_cached(
            filtered_data.get("DIM_DISTRICT", pd.DataFrame()),
            st.session_state["weather_refresh_token"],
        )
        wstatus.update(label=f"Weather: {weather_source}", state="complete")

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
