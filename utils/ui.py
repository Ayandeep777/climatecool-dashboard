"""Shared UI components, enterprise CSS design system, and Plotly chart styling."""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import HEAT_TRIGGER_RULES, PALETTE

CUSTOM_CSS = """
<style>
  /* --- Global Layout --- */
  .block-container {
    padding-top: 1.2rem;
    padding-bottom: 2.5rem;
    max-width: 1480px;
  }

  /* --- Sidebar Styling --- */
  section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0F172A 0%, #16223A 100%);
    border-right: 1px solid rgba(148, 163, 184, 0.16);
  }
  section[data-testid="stSidebar"] * {
    color: #E2E8F0 !important;
  }
  section[data-testid="stSidebar"] .stRadio > div {
    gap: 0.25rem;
  }
  section[data-testid="stSidebar"] label[data-baseweb="radio"] {
    padding: 0.42rem 0.65rem;
    border-radius: 8px;
    transition: background-color 0.15s ease;
    border: 1px solid transparent;
  }
  section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
    background: rgba(255, 255, 255, 0.08);
  }
  section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] > div,
  section[data-testid="stSidebar"] .stMultiSelect [data-baseweb="select"] > div {
    background: rgba(15, 23, 42, 0.72) !important;
    border: 1px solid rgba(148, 163, 184, 0.28) !important;
  }
  section[data-testid="stSidebar"] [data-baseweb="popover"] *,
  section[data-testid="stSidebar"] .stFileUploader section {
    background: rgba(30, 41, 59, 0.9) !important;
    color: #F8FAFC !important;
  }
  section[data-testid="stSidebar"] hr {
    border-color: rgba(148, 163, 184, 0.2);
    margin: 0.85rem 0;
  }

  /* --- Brand Header --- */
  .cc-brand {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    padding: 0.15rem 0 0.5rem 0;
  }
  .cc-brand-badge {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: linear-gradient(135deg, #0B5FFF 0%, #06B6D4 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.2rem;
    font-weight: 700;
    color: #FFFFFF !important;
    box-shadow: 0 6px 16px rgba(11, 95, 255, 0.35);
    flex-shrink: 0;
  }
  .cc-brand-title {
    font-size: 1.08rem;
    font-weight: 700;
    letter-spacing: -0.01em;
    color: #FFFFFF !important;
    line-height: 1.15;
  }
  .cc-brand-sub {
    font-size: 0.72rem;
    color: #94A3B8 !important;
    letter-spacing: 0.02em;
    text-transform: uppercase;
  }

  /* --- Page Hero Banner --- */
  .cc-hero {
    background: linear-gradient(135deg, #0F172A 0%, #1E3A5F 58%, #0B5FFF 100%);
    color: #FFFFFF;
    border-radius: 14px;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1.1rem;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.10);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.8rem;
  }
  .cc-hero-title {
    font-size: 1.55rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin: 0;
    color: #FFFFFF;
  }
  .cc-hero-sub {
    font-size: 0.88rem;
    color: rgba(241, 245, 249, 0.88);
    margin: 0.25rem 0 0 0;
  }
  .cc-pill-row {
    display: flex;
    gap: 0.45rem;
    flex-wrap: wrap;
    align-items: center;
  }
  .cc-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    font-size: 0.73rem;
    font-weight: 600;
    padding: 0.3rem 0.68rem;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.24);
    color: #FFFFFF;
    letter-spacing: 0.01em;
  }

  /* --- KPI Cards --- */
  .cc-kpi {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.95rem 1.05rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    height: 100%;
    position: relative;
    overflow: hidden;
    transition: transform 0.15s ease, box-shadow 0.15s ease;
  }
  .cc-kpi:hover {
    transform: translateY(-1px);
    box-shadow: 0 6px 18px rgba(15, 23, 42, 0.07);
  }
  .cc-kpi-accent {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
  }
  .cc-kpi-label {
    font-size: 0.73rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.045em;
    color: #64748B;
    margin-bottom: 0.32rem;
  }
  .cc-kpi-value {
    font-size: 1.55rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: #0F172A;
    line-height: 1.15;
  }
  .cc-kpi-foot {
    margin-top: 0.38rem;
    font-size: 0.75rem;
    display: flex;
    align-items: center;
    gap: 0.35rem;
    flex-wrap: wrap;
    color: #64748B;
  }
  .cc-delta-pos {
    color: #059669;
    background: #ECFDF5;
    padding: 0.12rem 0.42rem;
    border-radius: 999px;
    font-weight: 600;
  }
  .cc-delta-neg {
    color: #DC2626;
    background: #FEF2F2;
    padding: 0.12rem 0.42rem;
    border-radius: 999px;
    font-weight: 600;
  }
  .cc-delta-neu {
    color: #475569;
    background: #F1F5F9;
    padding: 0.12rem 0.42rem;
    border-radius: 999px;
    font-weight: 600;
  }

  /* --- Section Card Header --- */
  .cc-section-title {
    font-size: 1.02rem;
    font-weight: 700;
    color: #0F172A;
    margin: 0.9rem 0 0.45rem 0;
    letter-spacing: -0.01em;
    display: flex;
    align-items: center;
    gap: 0.45rem;
  }

  /* --- Alert & Status Cards --- */
  .cc-alert {
    border-radius: 10px;
    padding: 0.72rem 0.92rem;
    margin-bottom: 0.5rem;
    border-left: 4px solid;
    background: #FFFFFF;
    border-top: 1px solid #E2E8F0;
    border-right: 1px solid #E2E8F0;
    border-bottom: 1px solid #E2E8F0;
    font-size: 0.84rem;
    color: #1E293B;
  }
  .cc-alert strong {
    color: #0F172A;
  }
  .cc-alert-meta {
    font-size: 0.73rem;
    color: #64748B;
    margin-top: 0.18rem;
  }

  /* --- Stage Gate Cards --- */
  .cc-gate {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.9rem;
    height: 100%;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  }
  .cc-badge {
    display: inline-block;
    padding: 0.16rem 0.55rem;
    border-radius: 999px;
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }

  /* --- Provenance Bar --- */
  .cc-prov-note {
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 9px;
    padding: 0.55rem 0.85rem;
    font-size: 0.77rem;
    color: #475569;
    margin-top: 0.45rem;
  }

  /* --- Tabs & Metrics Refinement --- */
  button[data-baseweb="tab"] {
    font-weight: 600 !important;
    font-size: 0.86rem !important;
  }
</style>
"""


def inject_css() -> None:
    """Inject the enterprise CSS stylesheet once per render."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_brand_sidebar() -> None:
    """Render the ClimateCool sidebar logo header."""
    st.sidebar.markdown(
        """
        <div class="cc-brand">
          <div class="cc-brand-badge">CC</div>
          <div>
            <div class="cc-brand-title">ClimateCool</div>
            <div class="cc-brand-sub">V-Guard Control Tower</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title: str, subtitle: str, pills: list[str] | None = None) -> None:
    """Render a crisp dark-navy executive hero header."""
    pills_html = ""
    if pills:
        pills_html = '<div class="cc-pill-row">' + "".join(
            f'<span class="cc-pill">{html.escape(p)}</span>' for p in pills
        ) + "</div>"
    st.markdown(
        f"""
        <div class="cc-hero">
          <div>
            <h1 class="cc-hero-title">{html.escape(title)}</h1>
            <p class="cc-hero-sub">{html.escape(subtitle)}</p>
          </div>
          {pills_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    delta_text: str | None = None,
    delta_kind: str = "neutral",
    foot_note: str | None = None,
    accent_color: str = PALETTE["primary"],
) -> None:
    """Render a styled KPI metric card with optional delta pill."""
    delta_cls = {"positive": "cc-delta-pos", "negative": "cc-delta-neg"}.get(
        delta_kind, "cc-delta-neu"
    )
    foot_parts = []
    if delta_text:
        foot_parts.append(f'<span class="{delta_cls}">{html.escape(delta_text)}</span>')
    if foot_note:
        foot_parts.append(f"<span>{html.escape(foot_note)}</span>")
    foot_html = f'<div class="cc-kpi-foot">{"".join(foot_parts)}</div>' if foot_parts else ""
    st.markdown(
        f"""
        <div class="cc-kpi">
          <div class="cc-kpi-accent" style="background:{accent_color};"></div>
          <div class="cc-kpi-label">{html.escape(label)}</div>
          <div class="cc-kpi-value">{html.escape(value)}</div>
          {foot_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_title(text: str) -> None:
    """Render a consistent section subheader."""
    st.markdown(f'<div class="cc-section-title">{html.escape(text)}</div>', unsafe_allow_html=True)


def render_alert_card(
    title: str,
    message: str,
    meta: str = "",
    color: str = PALETTE["amber"],
    bg: str = "#FFFBEB",
) -> None:
    """Render an action alert card with left accent border."""
    meta_html = f'<div class="cc-alert-meta">{html.escape(meta)}</div>' if meta else ""
    st.markdown(
        f"""
        <div class="cc-alert" style="border-left-color:{color}; background:{bg};">
          <strong>{html.escape(title)}</strong> — {html.escape(message)}
          {meta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_provenance_badge(text: str) -> None:
    """Render a discreet transparent data-lineage footnote."""
    st.markdown(f'<div class="cc-prov-note">🛡️ <strong>Data Lineage:</strong> {html.escape(text)}</div>', unsafe_allow_html=True)


def trigger_badge_html(tier: str) -> str:
    """Return inline HTML badge for RED/AMBER/WATCH/NORMAL trigger tier."""
    rule = HEAT_TRIGGER_RULES.get(tier, HEAT_TRIGGER_RULES["NORMAL"])
    return (
        f'<span class="cc-badge" style="color:{rule["color"]};background:{rule["bg"]};'
        f'border:1px solid {rule["color"]}40;">{html.escape(rule["label"])}</span>'
    )


def style_plotly_fig(fig: go.Figure, height: int = 360, title: str | None = None) -> go.Figure:
    """Apply uniform executive styling to Plotly figures."""
    layout_kwargs: dict[str, Any] = dict(
        height=height,
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color=PALETTE["navy"], size=12),
        margin=dict(l=18, r=18, t=44 if title else 24, b=18),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#F8FAFC", bordercolor="#0F172A"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, bgcolor="rgba(0,0,0,0)"),
    )
    if title is not None:
        layout_kwargs["title"] = dict(
            text=title, x=0.0, xanchor="left", font=dict(size=14, color=PALETTE["navy"])
        )
    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1", tickfont=dict(color="#475569", size=11))
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1", tickfont=dict(color="#475569", size=11))
    return fig


def render_chart(fig: go.Figure, key: str | None = None) -> None:
    """Render a Plotly figure cleanly with Streamlit 1.61+ API compatibility."""
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, key=key)


def render_df(df: pd.DataFrame, height: int | None = None, column_config: dict | None = None) -> None:
    """Render a DataFrame cleanly without index clutter."""
    kwargs: dict[str, Any] = {"width": "stretch", "hide_index": True}
    if height is not None:
        kwargs["height"] = height
    if column_config is not None:
        kwargs["column_config"] = column_config
    st.dataframe(df, **kwargs)
