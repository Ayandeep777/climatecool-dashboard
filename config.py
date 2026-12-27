"""Central configuration and domain constants for the Climate-to-Commerce Control Tower."""

from pathlib import Path

# --- Paths ---
PROJECT_ROOT = Path(__file__).parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
EXCEL_FILENAME = "V-Guard ClimateCool PowerBI Data Model and Datasets.xlsx"


def resolve_excel_path() -> Path | None:
    """Return the first available Excel workbook path in data/ or project root."""
    candidates = []
    if DATA_DIR.exists():
        candidates.extend(sorted(DATA_DIR.glob("*.xlsx")))
    candidates.extend(sorted(PROJECT_ROOT.glob("*.xlsx")))
    preferred = DATA_DIR / EXCEL_FILENAME
    if preferred.exists():
        return preferred
    return candidates[0] if candidates else None


# --- Business Plan / Case Assumptions (DP-09 to DP-15) ---
WORKING_TAM_CR = 2200.0
PLANNED_Y1_REVENUE_CR = 20.0
PLANNED_Y2_REVENUE_CR = 40.0
PLANNED_Y3_REVENUE_CR = 70.0
BLENDED_NET_REALIZATION_INR = 10500.0
INITIAL_PILOT_INVESTMENT_CR = 2.0
WORKING_CAPITAL_PCT = 0.10
DEFAULT_OPEX_PCT_OF_NET_REV = 0.12
TRADE_DISCOUNT_PCT = 0.04

# --- Heat-Trigger Thresholds (DP-13) ---
HEAT_TRIGGER_RULES = {
    "RED": {
        "label": "Red Surge",
        "min_heat_index": 43.0,
        "min_heat_score": 70.0,
        "inventory_buffer_pct": 30,
        "ad_bid_multiplier": 1.60,
        "color": "#DC2626",
        "bg": "#FEF2F2",
        "action": "Activate emergency replenishment (+30% buffer), dispatch inter-district transfers, and scale search/social bids 1.6x.",
    },
    "AMBER": {
        "label": "Amber Watch",
        "min_heat_index": 38.0,
        "min_heat_score": 50.0,
        "inventory_buffer_pct": 15,
        "ad_bid_multiplier": 1.30,
        "color": "#D97706",
        "bg": "#FFFBEB",
        "action": "Pre-position +15% safety stock at Tier-A dealers and turn on geo-fenced hyperlocal ads.",
    },
    "WATCH": {
        "label": "Pre-Peak",
        "min_heat_index": 33.0,
        "min_heat_score": 30.0,
        "inventory_buffer_pct": 5,
        "ad_bid_multiplier": 1.10,
        "color": "#0284C7",
        "bg": "#F0F9FF",
        "action": "Warm up dealer pre-orders, refresh showroom displays, and run awareness creatives.",
    },
    "NORMAL": {
        "label": "Baseline",
        "min_heat_index": 0.0,
        "min_heat_score": 0.0,
        "inventory_buffer_pct": 0,
        "ad_bid_multiplier": 1.00,
        "color": "#059669",
        "bg": "#ECFDF5",
        "action": "Maintain steady-state replenishment and focus budget on off-season B2B/institutional leads.",
    },
}

# --- Brand & Enterprise Chart Palette ---
PALETTE = {
    "navy": "#0F172A",
    "slate": "#334155",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "surface": "#F8FAFC",
    "primary": "#0B5FFF",
    "primary_dark": "#0040C1",
    "teal": "#0D9488",
    "cyan": "#0891B2",
    "amber": "#D97706",
    "red": "#DC2626",
    "emerald": "#059669",
    "violet": "#6366F1",
}

CATEGORY_COLORS = {
    "High": "#DC2626",
    "Medium": "#D97706",
    "Medium-Low": "#0284C7",
    "Low": "#059669",
}

TIER_COLORS = {
    "Tier A": "#0B5FFF",
    "Tier B": "#0D9488",
    "Tier C": "#94A3B8",
}

# --- Freight / LP Rebalancing Defaults ---
FREIGHT_RATE_INR_PER_UNIT_KM = 1.65
ROAD_TORTUOSITY_FACTOR = 1.25

# --- App Metadata ---
APP_TITLE = "ClimateCool Control Tower"
APP_SUBTITLE = "V-Guard Industries · Pan-India Climate-to-Commerce Intelligence"
APP_VERSION = "3.1.0"
LIVE_APP_URL = "https://climatecool-dashboard-m6kvouixzgueu6aa2wzqqb.streamlit.app/"
DATA_MODEL_YEAR = 2026
WEATHER_REFRESH_OPTIONS = {
    "Every 30 min": 1800,
    "Every 40 min": 2400,
    "Manual only": 0,
}
OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
OPENWEATHER_BASE_URL = "https://api.openweathermap.org/data/2.5"
