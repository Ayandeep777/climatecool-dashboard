"""Formatting, classification, and export utilities for ClimateCool Control Tower."""

from __future__ import annotations

import numpy as np
import pandas as pd

from config import HEAT_TRIGGER_RULES


def format_currency(value: float | int | None, prefix: str = "₹", decimals: int = 2) -> str:
    """Format INR amounts cleanly in Cr / L / exact rupees."""
    if value is None or pd.isna(value):
        return f"{prefix}0"
    sign = "-" if value < 0 else ""
    abs_val = abs(float(value))
    if abs_val >= 1e7:
        return f"{sign}{prefix}{abs_val / 1e7:,.{decimals}f} Cr"
    if abs_val >= 1e5:
        return f"{sign}{prefix}{abs_val / 1e5:,.{decimals}f} L"
    return f"{sign}{prefix}{abs_val:,.0f}"


def format_number(value: float | int | None, decimals: int = 1) -> str:
    """Format counts compactly with Indian scale suffixes."""
    if value is None or pd.isna(value):
        return "0"
    sign = "-" if value < 0 else ""
    abs_val = abs(float(value))
    if abs_val >= 1e7:
        return f"{sign}{abs_val / 1e7:,.{decimals}f} Cr"
    if abs_val >= 1e5:
        return f"{sign}{abs_val / 1e5:,.{decimals}f} L"
    if abs_val >= 1e3:
        return f"{sign}{abs_val:,.0f}"
    return f"{sign}{abs_val:,.0f}"


def safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Guard against zero/NaN divisions."""
    if denominator is None or pd.isna(denominator) or float(denominator) == 0.0:
        return default
    return float(numerator) / float(denominator)


def format_pct(value: float | None, decimals: int = 1, signed: bool = False) -> str:
    """Format percentage strings cleanly."""
    if value is None or pd.isna(value):
        return "0.0%"
    fmt = f"{{:{'+' if signed else ''}.{decimals}f}}%"
    return fmt.format(float(value))


def classify_heat_trigger(heat_index: float | None = None, heat_score: float | None = None) -> str:
    """Return RED / AMBER / WATCH / NORMAL trigger key using DP-13 thresholds."""
    hi = float(heat_index) if heat_index is not None and not pd.isna(heat_index) else 0.0
    hs = float(heat_score) if heat_score is not None and not pd.isna(heat_score) else 0.0

    for tier in ("RED", "AMBER", "WATCH"):
        rule = HEAT_TRIGGER_RULES[tier]
        if hi >= rule["min_heat_index"] or hs >= rule["min_heat_score"]:
            return tier
    return "NORMAL"


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes for Streamlit download buttons."""
    return df.to_csv(index=False).encode("utf-8")


def compute_yoy_delta(current: float, previous: float) -> float | None:
    """Return percent change vs prior period, or None if prior is unavailable/zero."""
    if previous is None or pd.isna(previous) or abs(float(previous)) < 1e-9:
        return None
    return (float(current) - float(previous)) / abs(float(previous)) * 100.0


def clamp(val: float, low: float, high: float) -> float:
    """Clamp numeric value into [low, high]."""
    return float(np.clip(val, low, high))
