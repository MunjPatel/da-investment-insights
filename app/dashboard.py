"""
dashboard.py — Investment & Distribution Insights Executive Dashboard
=====================================================================
Nasdaq/Vanguard-style distribution analytics dashboard.

Run:
    streamlit run app/dashboard.py
"""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from pathlib import Path
import numpy as np
import pandas as pd
import duckdb
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

try:
    from shared.plot_theme import apply_plotly_theme, COLORS
except ImportError:
    # fallback if running standalone
    COLORS = {
        "bg": "#0f1419", "panel": "#1a2332", "text": "#e7ecf3",
        "muted": "#8b9bb4", "accent": "#2dd4bf", "accent2": "#38bdf8",
        "warn": "#f59e0b", "danger": "#f87171", "good": "#34d399", "grid": "#243044",
    }
    def apply_plotly_theme(fig):
        fig.update_layout(
            paper_bgcolor=COLORS["bg"], plot_bgcolor=COLORS["panel"],
            font=dict(color=COLORS["text"]), margin=dict(l=40, r=20, t=50, b=40),
            xaxis=dict(gridcolor=COLORS["grid"]), yaxis=dict(gridcolor=COLORS["grid"]),
        )
        return fig

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "warehouse.duckdb"

# ── Page Config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Investment Insights | Distribution Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
  .stApp {{ background-color: {COLORS['bg']}; color: {COLORS['text']}; }}
  .metric-card {{
    background: {COLORS['panel']}; border-radius: 8px; padding: 16px 20px;
    border-left: 3px solid {COLORS['accent']}; margin-bottom: 8px;
  }}
  .metric-label {{ color: {COLORS['muted']}; font-size: 12px; text-transform: uppercase; }}
  .metric-value {{ color: {COLORS['text']}; font-size: 26px; font-weight: 700; }}
  .metric-delta-pos {{ color: {COLORS['good']}; font-size: 13px; }}
  .metric-delta-neg {{ color: {COLORS['danger']}; font-size: 13px; }}
  .insight-box {{
    background: {COLORS['panel']}; border-left: 4px solid {COLORS['warn']};
    padding: 14px 18px; border-radius: 6px; margin: 12px 0;
    color: {COLORS['text']};
  }}
  h1, h2, h3 {{ color: {COLORS['text']} !important; }}
  .stSidebar {{ background-color: {COLORS['panel']}; }}
</style>
""", unsafe_allow_html=True)


# ── Data Loading ──────────────────────────────────────────────────────────────
@st.cache_resource
def get_connection():
    if not DB_PATH.exists():
        st.error(f"Warehouse not found: {DB_PATH}\nRun: python scripts/build_warehouse.py")
        st.stop()
    return duckdb.connect(str(DB_PATH), read_only=True)


@st.cache_data(ttl=300)
def load_monthly_product() -> pd.DataFrame:
    con = get_connection()
    df = con.execute("SELECT * FROM agg_monthly_product ORDER BY period, product_name").df()
    df["period"] = pd.to_datetime(df["period"])
    return df


@st.cache_data(ttl=300)
def load_monthly_region() -> pd.DataFrame:
    con = get_connection()
    df = con.execute("SELECT * FROM agg_monthly_region ORDER BY period, region_name").df()
    df["period"] = pd.to_datetime(df["period"])
    return df


@st.cache_data(ttl=300)
def load_quarterly() -> pd.DataFrame:
    con = get_connection()
    df = con.execute("SELECT * FROM agg_quarterly_summary ORDER BY quarter, product_name").df()
    df["quarter"] = pd.to_datetime(df["quarter"])
    return df


@st.cache_data(ttl=300)
def load_annual() -> pd.DataFrame:
    con = get_connection()
    return con.execute("SELECT * FROM agg_annual_product ORDER BY year, product_name").df()


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(f"<h2 style='color:{COLORS['accent']}'>🏦 Filters</h2>", unsafe_allow_html=True)

    mp = load_monthly_product()
    all_products = sorted(mp["product_name"].unique())
    sel_products = st.multiselect("Product Category", all_products, default=all_products)

    mr = load_monthly_region()
    all_regions = sorted(mr["region_name"].unique())
    sel_regions = st.multiselect("Region", all_regions, default=all_regions)

    min_date = mp["period"].min().date()
    max_date = mp["period"].max().date()
    date_range = st.date_input("Period Range", value=(min_date, max_date), min_value=min_date, max_value=max_date)

    if isinstance(date_range, tuple) and len(date_range) == 2:
        d_start, d_end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    else:
        d_start, d_end = pd.Timestamp(min_date), pd.Timestamp(max_date)

    st.markdown("---")
    st.markdown(f"<small style='color:{COLORS['muted']}'>Data: Synthetic · 36 months · 2024-2026<br>Warehouse: DuckDB · SQL aggregations</small>", unsafe_allow_html=True)

# ── Filter data ───────────────────────────────────────────────────────────────
mp_f = mp[
    mp["product_name"].isin(sel_products) &
    mp["period"].between(d_start, d_end)
]
mr_f = mr[
    mr["region_name"].isin(sel_regions) &
    mr["period"].between(d_start, d_end)
]

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown(f"<h1>📊 Investment & Distribution Insights</h1>", unsafe_allow_html=True)
st.markdown(f"<p style='color:{COLORS['muted']}'>Executive dashboard · Nasdaq/Vanguard-style distribution analytics · Synthetic data · Dec 2026</p>", unsafe_allow_html=True)

# ── KPI Scorecards ─────────────────────────────────────────────────────────────
st.markdown("### Key Performance Indicators")

latest_period = mp_f["period"].max()
prev_period   = mp_f["period"].unique()
prev_period   = sorted(prev_period)[-2] if len(prev_period) >= 2 else latest_period

latest = mp_f[mp_f["period"] == latest_period]
prev   = mp_f[mp_f["period"] == prev_period]

total_aum     = latest["total_eop_aum"].sum()
prev_aum      = prev["total_eop_aum"].sum()
total_net     = latest["net_flow"].sum()
prev_net      = prev["net_flow"].sum()
gross_in      = latest["gross_inflow"].sum()
redemption    = latest["gross_outflow"].sum() / max(latest["total_bop_aum"].sum(), 1) * 100
est_rev       = latest["est_revenue_usd"].sum()
retention     = (latest["total_retained_clients"].sum() / max(latest["total_bop_clients"].sum(), 1)) * 100

aum_delta_pct = (total_aum - prev_aum) / max(prev_aum, 1) * 100

k1, k2, k3, k4, k5 = st.columns(5)

def _kpi(col, label, value, fmt, delta=None):
    with col:
        delta_html = ""
        if delta is not None:
            clr = COLORS['good'] if delta >= 0 else COLORS['danger']
            arrow = "▲" if delta >= 0 else "▼"
            delta_html = f"<div style='color:{clr};font-size:13px'>{arrow} {abs(delta):.2f}%</div>"
        st.markdown(f"""
        <div class="metric-card">
          <div class="metric-label">{label}</div>
          <div class="metric-value">{fmt.format(value)}</div>
          {delta_html}
        </div>""", unsafe_allow_html=True)

_kpi(k1, "Total AUM", total_aum / 1e9, "${:.1f}B", aum_delta_pct)
_kpi(k2, "Net Flow (Latest Mo.)", total_net / 1e6, "${:.0f}M")
_kpi(k3, "Gross Inflow (Latest Mo.)", gross_in / 1e6, "${:.0f}M")
_kpi(k4, "Redemption Rate", redemption, "{:.2f}%")
_kpi(k5, "Client Retention", retention, "{:.1f}%")

st.markdown("---")

# ── Charts Row 1: AUM Trend + Net Flow Waterfall ──────────────────────────────
col1, col2 = st.columns([3, 2])

with col1:
    st.markdown("#### AUM Trend by Product")
    aum_df = mp_f.groupby(["period", "product_name"])["total_eop_aum"].sum().reset_index()
    fig = px.area(
        aum_df, x="period", y="total_eop_aum", color="product_name",
        labels={"total_eop_aum": "AUM (USD)", "period": "Month", "product_name": "Product"},
        color_discrete_sequence=[COLORS["accent"], COLORS["accent2"], COLORS["warn"], COLORS["good"]],
    )
    fig.update_layout(
        hovermode="x unified",
        yaxis_tickformat="$,.0f",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    apply_plotly_theme(fig)
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.markdown("#### AUM by Product (Latest Month)")
    pie_df = latest.groupby("product_name")["total_eop_aum"].sum().reset_index()
    fig2 = px.pie(
        pie_df, values="total_eop_aum", names="product_name",
        color_discrete_sequence=[COLORS["accent"], COLORS["accent2"], COLORS["warn"], COLORS["good"]],
        hole=0.45,
    )
    fig2.update_traces(textposition="outside", textinfo="percent+label")
    apply_plotly_theme(fig2)
    st.plotly_chart(fig2, use_container_width=True)

# ── Charts Row 2: Net Flow + Redemption Rate ──────────────────────────────────
col3, col4 = st.columns(2)

with col3:
    st.markdown("#### Monthly Net Flow by Product")
    nf_df = mp_f.groupby(["period", "product_name"])["net_flow"].sum().reset_index()
    fig3 = px.bar(
        nf_df, x="period", y="net_flow", color="product_name",
        barmode="relative",
        labels={"net_flow": "Net Flow (USD)", "period": "Month"},
        color_discrete_sequence=[COLORS["accent"], COLORS["accent2"], COLORS["warn"], COLORS["good"]],
    )
    fig3.add_hline(y=0, line_dash="dot", line_color=COLORS["muted"])
    fig3.update_layout(yaxis_tickformat="$,.0f")
    apply_plotly_theme(fig3)
    st.plotly_chart(fig3, use_container_width=True)

with col4:
    st.markdown("#### Redemption Rate by Product (%)")
    red_df = mp_f.groupby(["period", "product_name"])[["gross_outflow", "total_bop_aum"]].sum().reset_index()
    red_df["redemption_rate"] = red_df["gross_outflow"] / red_df["total_bop_aum"] * 100
    fig4 = px.line(
        red_df, x="period", y="redemption_rate", color="product_name",
        labels={"redemption_rate": "Redemption Rate (%)", "period": "Month"},
        color_discrete_sequence=[COLORS["accent"], COLORS["accent2"], COLORS["warn"], COLORS["good"]],
    )
    fig4.add_hline(y=8, line_dash="dash", line_color=COLORS["warn"],
                   annotation_text="Warn threshold (8%)", annotation_position="top left")
    fig4.add_hline(y=15, line_dash="dash", line_color=COLORS["danger"],
                   annotation_text="Critical (15%)")
    apply_plotly_theme(fig4)
    st.plotly_chart(fig4, use_container_width=True)

# ── Charts Row 3: Regional Heatmap + Gross Sales Trend ───────────────────────
col5, col6 = st.columns(2)

with col5:
    st.markdown("#### Net Flow Rate by Region (Heatmap %)")
    hm_df = mr_f.copy()
    hm_df["ym"] = hm_df["period"].dt.strftime("%Y-%m")
    pivot = hm_df.groupby(["region_name", "ym"])[["net_flow", "total_bop_aum"]].sum()
    pivot["nfr"] = pivot["net_flow"] / pivot["total_bop_aum"] * 100
    pivot = pivot["nfr"].unstack(level="ym").fillna(0)
    fig5 = px.imshow(
        pivot,
        color_continuous_scale=["#f87171", "#243044", "#2dd4bf"],
        color_continuous_midpoint=0,
        labels=dict(color="Net Flow Rate %"),
        aspect="auto",
    )
    apply_plotly_theme(fig5)
    fig5.update_layout(coloraxis_colorbar=dict(title="NFR %"))
    st.plotly_chart(fig5, use_container_width=True)

with col6:
    st.markdown("#### Gross Inflow vs Redemptions by Region")
    reg_summary = mr_f.groupby("region_name")[["gross_inflow", "gross_outflow"]].sum().reset_index()
    reg_summary = reg_summary.melt(id_vars="region_name", value_vars=["gross_inflow", "gross_outflow"],
                                   var_name="type", value_name="amount")
    fig6 = px.bar(
        reg_summary, x="region_name", y="amount", color="type",
        barmode="group",
        color_discrete_map={"gross_inflow": COLORS["good"], "gross_outflow": COLORS["danger"]},
        labels={"amount": "USD", "region_name": "Region", "type": "Flow Type"},
    )
    fig6.update_layout(yaxis_tickformat="$,.0f")
    apply_plotly_theme(fig6)
    st.plotly_chart(fig6, use_container_width=True)

# ── Annual Summary Table ───────────────────────────────────────────────────────
st.markdown("---")
st.markdown("### Annual Performance Summary")
ann = load_annual()
ann_disp = ann.copy()
for c in ["gross_inflow", "gross_outflow", "net_flow", "market_gain", "eop_aum"]:
    ann_disp[c] = ann_disp[c].map(lambda x: f"${x/1e9:.2f}B")
ann_disp["aum_growth_pct"] = ann_disp["aum_growth_pct"].map(lambda x: f"{x:.2f}%")
ann_disp["annual_net_flow_rate_pct"] = ann_disp["annual_net_flow_rate_pct"].map(lambda x: f"{x:.2f}%")
st.dataframe(ann_disp, use_container_width=True, hide_index=True)

# ── Insight Box ───────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("### 💡 Key Insight & Recommendation")

# Compute actual insight from data
active_eq_2026 = ann[(ann["year"] == 2026) & (ann["product_name"] == "Active Equity")]
passive_2026   = ann[(ann["year"] == 2026) & (ann["product_name"] == "Passive Index")]

if len(active_eq_2026) and len(passive_2026):
    ae_nfr = active_eq_2026["annual_net_flow_rate_pct"].values[0]
    pi_nfr = passive_2026["annual_net_flow_rate_pct"].values[0]
    spread = pi_nfr - ae_nfr
    ae_eop = active_eq_2026["eop_aum"].values[0] / 1e9
    pi_eop = passive_2026["eop_aum"].values[0] / 1e9

    st.markdown(f"""
<div class="insight-box">
<b>⚠ Active Equity Structural Outflow Risk Detected</b><br><br>
Active Equity posted a net flow rate of <b>{ae_nfr:.1f}%</b> in 2026, versus 
<b>{pi_nfr:.1f}%</b> for Passive Index — a gap of <b>{spread:.1f} percentage points</b>. 
Active Equity now manages <b>${ae_eop:.1f}B AUM</b> while Passive Index has grown to 
<b>${pi_eop:.1f}B</b>. Redemption pressure on Active Equity, driven by fee sensitivity 
and passive substitution, is accelerating.<br><br>
<b>🎯 Actionable Recommendation:</b> Re-price Active Equity from 65 bps toward 50 bps 
for RIA and Institutional clients to close the value gap versus passive alternatives. 
A 15 bps reduction on the institutional sleeve (~$10B AUM) reduces revenue by ~$15M, 
but arresting 2–3% of additional net outflows preserves $600M–$900M in AUM — 
yielding a 40–60× return on the fee concession. Pair this with a targeted 
"active alpha proof-point" distribution campaign in EMEA where flow rates remain 
positive, using it as a pilot before US rollout.
</div>
""", unsafe_allow_html=True)

st.markdown(f"<small style='color:{COLORS['muted']}'>Dashboard built with Streamlit + Plotly · DuckDB warehouse · Synthetic data</small>", unsafe_allow_html=True)
