"""
build_warehouse.py
==================
Generates synthetic investment/distribution data and loads it into a
DuckDB warehouse at data/warehouse.duckdb.

Synthetic design mirrors Nasdaq/Vanguard-style distribution reporting:
  - 4 product categories (Active Equity, Passive Index, Fixed Income, Multi-Asset)
  - 5 regions (US-East, US-West, EMEA, APAC, LatAm)
  - 3 client types (Retail, RIA, Institutional)
  - 36 months of monthly flow data (2024-01 → 2026-12)

Run:
    python scripts/build_warehouse.py
"""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path
import numpy as np
import pandas as pd
import duckdb

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "warehouse.duckdb"

# ── Seed for reproducibility ──────────────────────────────────────────────────
RNG = np.random.default_rng(42)

# ── Dimension tables ───────────────────────────────────────────────────────────
PRODUCTS = {
    "Active Equity":  {"fee_bps": 65, "volatility": 0.14, "base_aum_bn": 42.0},
    "Passive Index":  {"fee_bps":  5, "volatility": 0.12, "base_aum_bn": 95.0},
    "Fixed Income":   {"fee_bps": 32, "volatility": 0.06, "base_aum_bn": 61.0},
    "Multi-Asset":    {"fee_bps": 48, "volatility": 0.10, "base_aum_bn": 28.0},
}

REGIONS = {
    "US-East":  {"weight": 0.35},
    "US-West":  {"weight": 0.25},
    "EMEA":     {"weight": 0.20},
    "APAC":     {"weight": 0.14},
    "LatAm":    {"weight": 0.06},
}

CLIENT_TYPES = {
    "Retail":        {"weight": 0.45, "retention": 0.87, "fee_mult": 1.0},
    "RIA":           {"weight": 0.30, "retention": 0.91, "fee_mult": 0.95},
    "Institutional": {"weight": 0.25, "retention": 0.94, "fee_mult": 0.88},
}

PERIODS = pd.date_range("2024-01-01", "2026-12-01", freq="MS")  # 36 months


def _build_dim_product() -> pd.DataFrame:
    rows = []
    for pid, (name, meta) in enumerate(PRODUCTS.items(), 1):
        rows.append({
            "product_id": pid,
            "product_name": name,
            "fee_bps": meta["fee_bps"],
            "volatility": meta["volatility"],
        })
    return pd.DataFrame(rows)


def _build_dim_region() -> pd.DataFrame:
    rows = []
    for rid, (name, meta) in enumerate(REGIONS.items(), 1):
        rows.append({
            "region_id": rid,
            "region_name": name,
            "region_weight": meta["weight"],
        })
    return pd.DataFrame(rows)


def _build_dim_client_type() -> pd.DataFrame:
    rows = []
    for cid, (name, meta) in enumerate(CLIENT_TYPES.items(), 1):
        rows.append({
            "client_type_id": cid,
            "client_type": name,
            "typical_retention_rate": meta["retention"],
        })
    return pd.DataFrame(rows)


def _build_fact_flows() -> pd.DataFrame:
    """
    Build monthly client flow records for each product × region × client_type.
    Models:
      - Base inflows drawn from lognormal with product/region weights
      - Outflows driven by redemption rate that shifts over time
      - Market gain via monthly return drawn from N(mu, sigma)
      - AUM recalculated recursively period-over-period
    """
    rows = []
    aum_state: dict[tuple, float] = {}  # (product_name, region_name, client_type) -> current AUM

    # Initialise AUM state
    for pname, pmeta in PRODUCTS.items():
        for rname, rmeta in REGIONS.items():
            for cname, cmeta in CLIENT_TYPES.items():
                key = (pname, rname, cname)
                aum_state[key] = (
                    pmeta["base_aum_bn"] * 1e9
                    * rmeta["weight"]
                    * cmeta["weight"]
                )

    # --- trend factor: Passive Index and Fixed Income grow faster 2025 onward ---
    def _trend_mult(product: str, period: pd.Timestamp) -> float:
        yr = period.year
        if product == "Passive Index":
            return 1.0 + 0.02 * max(0, yr - 2024)
        if product == "Fixed Income" and yr >= 2025:
            return 1.05  # rate-cut tailwinds
        if product == "Active Equity" and yr == 2026:
            return 0.93  # fee pressure headwind
        return 1.0

    record_id = 1
    for period in PERIODS:
        for pname, pmeta in PRODUCTS.items():
            for rname, rmeta in REGIONS.items():
                for cname, cmeta in CLIENT_TYPES.items():
                    key = (pname, rname, cname)
                    bop_aum = aum_state[key]

                    # Monthly market return
                    monthly_mu = 0.007  # ~8.4% annualised
                    monthly_sigma = pmeta["volatility"] / (12 ** 0.5)
                    market_return = RNG.normal(monthly_mu, monthly_sigma)
                    market_gain = bop_aum * market_return

                    # Gross inflow — proportional to cell AUM (~14% gross annual rate)
                    trend = _trend_mult(pname, period)
                    base_inflow_rate = 0.014 * trend  # monthly gross inflow rate
                    inflow = bop_aum * base_inflow_rate * RNG.lognormal(0, 0.15)

                    # Outflow / redemption rate varies by product, client type & period
                    # Monthly rates: Passive ~0.6%, Active ~0.9%, AE 2026 ~1.2%
                    base_redemption = 0.009  # ~10.8% annual
                    if pname == "Active Equity" and period.year == 2026:
                        base_redemption = 0.012  # fee-pressure driven redemptions
                    elif pname == "Passive Index":
                        base_redemption = 0.006  # stickier (net flow stays positive)
                    if cname == "Institutional":
                        base_redemption *= 0.80  # institutional stickier

                    outflow = bop_aum * base_redemption * RNG.lognormal(0, 0.12)

                    net_flow = inflow - outflow
                    eop_aum = bop_aum + net_flow + market_gain

                    # Clients (synthetic count)
                    base_clients = int(bop_aum / 2_500_000)  # ~1 client per $2.5M
                    retained = int(base_clients * cmeta["retention"])
                    new_clients = max(0, int(inflow / 2_800_000))

                    # Round inflow/outflow first, then derive net_flow and eop_aum
                    # to guarantee: net_flow == inflow - outflow exactly (no fp drift)
                    r_inflow  = round(inflow, 2)
                    r_outflow = round(outflow, 2)
                    r_net     = round(r_inflow - r_outflow, 2)
                    r_mktgain = round(market_gain, 2)
                    r_bop     = round(bop_aum, 2)
                    r_eop     = round(r_bop + r_net + r_mktgain, 2)

                    rows.append({
                        "record_id": record_id,
                        "period": period.date(),
                        "product_name": pname,
                        "region_name": rname,
                        "client_type": cname,
                        "bop_aum": r_bop,
                        "inflow_usd": r_inflow,
                        "outflow_usd": r_outflow,
                        "net_flow_usd": r_net,
                        "market_gain_usd": r_mktgain,
                        "eop_aum": r_eop,
                        "fee_bps": pmeta["fee_bps"],
                        "bop_clients": base_clients,
                        "retained_clients": retained,
                        "new_clients": new_clients,
                        "eop_clients": retained + new_clients,
                    })

                    aum_state[key] = max(r_eop, 0.0)
                    record_id += 1

    return pd.DataFrame(rows)


# ── SQL Aggregations ───────────────────────────────────────────────────────────
AGG_VIEWS_SQL = """
-- ============================================================
-- agg_monthly_product: KPIs rolled up by product & month
-- ============================================================
CREATE OR REPLACE VIEW agg_monthly_product AS
SELECT
    period,
    product_name,
    SUM(bop_aum)         AS total_bop_aum,
    SUM(inflow_usd)      AS gross_inflow,
    SUM(outflow_usd)     AS gross_outflow,
    SUM(net_flow_usd)    AS net_flow,
    SUM(market_gain_usd) AS market_gain,
    SUM(eop_aum)         AS total_eop_aum,
    -- Net Flow Rate
    CASE WHEN SUM(bop_aum) > 0
         THEN ROUND(SUM(net_flow_usd) / SUM(bop_aum) * 100, 4)
         ELSE NULL END   AS net_flow_rate_pct,
    -- Redemption Rate
    CASE WHEN SUM(bop_aum) > 0
         THEN ROUND(SUM(outflow_usd) / SUM(bop_aum) * 100, 4)
         ELSE NULL END   AS redemption_rate_pct,
    -- Estimated Revenue (fee_bps * avg_aum / 10000)
    SUM((inflow_usd + eop_aum) / 2 * fee_bps / 10000.0) AS est_revenue_usd,
    SUM(bop_clients)     AS total_bop_clients,
    SUM(retained_clients)AS total_retained_clients,
    SUM(new_clients)     AS total_new_clients,
    ROUND(SUM(retained_clients) * 100.0 / NULLIF(SUM(bop_clients), 0), 2) AS retention_rate_pct
FROM fact_flows
GROUP BY period, product_name;

-- ============================================================
-- agg_monthly_region: KPIs rolled up by region & month
-- ============================================================
CREATE OR REPLACE VIEW agg_monthly_region AS
SELECT
    period,
    region_name,
    SUM(bop_aum)         AS total_bop_aum,
    SUM(inflow_usd)      AS gross_inflow,
    SUM(outflow_usd)     AS gross_outflow,
    SUM(net_flow_usd)    AS net_flow,
    SUM(eop_aum)         AS total_eop_aum,
    CASE WHEN SUM(bop_aum) > 0
         THEN ROUND(SUM(net_flow_usd) / SUM(bop_aum) * 100, 4)
         ELSE NULL END   AS net_flow_rate_pct,
    CASE WHEN SUM(bop_aum) > 0
         THEN ROUND(SUM(outflow_usd) / SUM(bop_aum) * 100, 4)
         ELSE NULL END   AS redemption_rate_pct
FROM fact_flows
GROUP BY period, region_name;

-- ============================================================
-- agg_quarterly_summary: board-level quarterly snapshot
-- ============================================================
CREATE OR REPLACE VIEW agg_quarterly_summary AS
SELECT
    DATE_TRUNC('quarter', period)              AS quarter,
    product_name,
    region_name,
    SUM(inflow_usd)                            AS gross_inflow,
    SUM(outflow_usd)                           AS gross_outflow,
    SUM(net_flow_usd)                          AS net_flow,
    SUM(market_gain_usd)                       AS market_gain,
    LAST(eop_aum ORDER BY period)              AS eop_aum,
    ROUND(SUM(net_flow_usd) /
          NULLIF(FIRST(bop_aum ORDER BY period), 0) * 100, 3) AS net_flow_rate_pct
FROM fact_flows
GROUP BY DATE_TRUNC('quarter', period), product_name, region_name;

-- ============================================================
-- agg_annual_product: annual AUM growth & flow analysis
-- Uses a CTE to get sum of AUM per period first, then pick first/last
-- ============================================================
CREATE OR REPLACE VIEW agg_annual_product AS
WITH monthly_totals AS (
    SELECT
        YEAR(period)       AS year,
        period,
        product_name,
        SUM(inflow_usd)    AS gross_inflow,
        SUM(outflow_usd)   AS gross_outflow,
        SUM(net_flow_usd)  AS net_flow,
        SUM(market_gain_usd) AS market_gain,
        SUM(eop_aum)       AS total_eop_aum,
        SUM(bop_aum)       AS total_bop_aum
    FROM fact_flows
    GROUP BY YEAR(period), period, product_name
)
SELECT
    year,
    product_name,
    SUM(gross_inflow)   AS gross_inflow,
    SUM(gross_outflow)  AS gross_outflow,
    SUM(net_flow)       AS net_flow,
    SUM(market_gain)    AS market_gain,
    LAST(total_eop_aum ORDER BY period) AS eop_aum,
    FIRST(total_bop_aum ORDER BY period) AS bop_aum,
    ROUND((LAST(total_eop_aum ORDER BY period) -
           FIRST(total_bop_aum ORDER BY period)) /
          NULLIF(FIRST(total_bop_aum ORDER BY period), 0) * 100, 2) AS aum_growth_pct,
    ROUND(SUM(net_flow) /
          NULLIF(FIRST(total_bop_aum ORDER BY period), 0) * 100, 3) AS annual_net_flow_rate_pct
FROM monthly_totals
GROUP BY year, product_name;
"""


def build_warehouse() -> None:
    print(f"[build_warehouse] Writing to {DB_PATH}")

    # Remove old DB
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))

    # Dimension tables
    dim_product = _build_dim_product()
    dim_region = _build_dim_region()
    dim_client_type = _build_dim_client_type()
    fact_flows = _build_fact_flows()

    con.execute("CREATE TABLE dim_product AS SELECT * FROM dim_product")
    con.execute("CREATE TABLE dim_region AS SELECT * FROM dim_region")
    con.execute("CREATE TABLE dim_client_type AS SELECT * FROM dim_client_type")
    con.execute("CREATE TABLE fact_flows AS SELECT * FROM fact_flows")

    # Build aggregation views — split on CREATE OR REPLACE VIEW boundaries
    import re as _re
    view_stmts = _re.split(r'(?=CREATE OR REPLACE VIEW)', AGG_VIEWS_SQL)
    for stmt in view_stmts:
        stmt = stmt.strip()
        if stmt.startswith("CREATE"):
            con.execute(stmt)

    # Quick sanity print
    row_count = con.execute("SELECT COUNT(*) FROM fact_flows").fetchone()[0]
    total_aum = con.execute("SELECT SUM(eop_aum)/1e9 FROM fact_flows WHERE period = '2026-12-01'").fetchone()[0]
    print(f"[build_warehouse] fact_flows rows: {row_count:,}")
    print(f"[build_warehouse] Dec-2026 total EOP AUM: ${total_aum:.1f}B")

    # Export aggregation snapshots to CSV for transparency
    outputs_dir = ROOT / "outputs"
    outputs_dir.mkdir(exist_ok=True)

    for view in ["agg_monthly_product", "agg_monthly_region", "agg_quarterly_summary", "agg_annual_product"]:
        df = con.execute(f"SELECT * FROM {view}").df()
        df.to_csv(outputs_dir / f"{view}.csv", index=False)
        print(f"[build_warehouse] Exported {view}.csv ({len(df)} rows)")

    con.close()
    print("[build_warehouse] ✓ Done")


if __name__ == "__main__":
    build_warehouse()
