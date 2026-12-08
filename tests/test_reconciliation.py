"""
test_reconciliation.py
======================
pytest suite validating:
  1. Warehouse exists and loads
  2. All reconciliation checks pass
  3. KPI definitions are well-formed JSON
  4. Aggregation views return expected row counts / shapes
  5. Key business logic assertions
"""

from __future__ import annotations

import json
import sys
import os

import pytest

# Make sure project root is on path
PROJECT_ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, PROJECT_ROOT)

from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "warehouse.duckdb"
KPI_PATH = ROOT / "src" / "kpi_definitions.json"


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def con():
    """Read-only connection to the warehouse."""
    if not DB_PATH.exists():
        pytest.skip(f"Warehouse not found at {DB_PATH}. Run build_warehouse.py first.")
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


# ── Warehouse structure tests ──────────────────────────────────────────────────

def test_warehouse_exists():
    assert DB_PATH.exists(), f"Warehouse not found: {DB_PATH}"


def test_tables_present(con):
    tables = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE'"
    ).fetchall()}
    assert "fact_flows" in tables
    assert "dim_product" in tables
    assert "dim_region" in tables
    assert "dim_client_type" in tables


def test_views_present(con):
    views = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='VIEW'"
    ).fetchall()}
    assert "agg_monthly_product" in views
    assert "agg_monthly_region" in views
    assert "agg_quarterly_summary" in views
    assert "agg_annual_product" in views


def test_fact_flows_row_count(con):
    # 36 months × 4 products × 5 regions × 3 client_types = 2160
    n = con.execute("SELECT COUNT(*) FROM fact_flows").fetchone()[0]
    assert n == 2160, f"Expected 2160 rows, got {n}"


def test_all_periods_present(con):
    n_periods = con.execute("SELECT COUNT(DISTINCT period) FROM fact_flows").fetchone()[0]
    assert n_periods == 36, f"Expected 36 distinct periods, got {n_periods}"


def test_all_products_present(con):
    products = {r[0] for r in con.execute("SELECT DISTINCT product_name FROM fact_flows").fetchall()}
    assert products == {"Active Equity", "Passive Index", "Fixed Income", "Multi-Asset"}


def test_all_regions_present(con):
    regions = {r[0] for r in con.execute("SELECT DISTINCT region_name FROM fact_flows").fetchall()}
    assert regions == {"US-East", "US-West", "EMEA", "APAC", "LatAm"}


# ── Reconciliation checks ──────────────────────────────────────────────────────

def test_net_flow_identity(con):
    """net_flow_usd must equal inflow_usd - outflow_usd for every record."""
    bad = con.execute("""
        SELECT COUNT(*) FROM fact_flows
        WHERE ABS(net_flow_usd - (inflow_usd - outflow_usd)) > 0.01
    """).fetchone()[0]
    assert bad == 0, f"{bad} records violate net_flow_usd = inflow - outflow"


def test_aum_identity(con):
    """EOP AUM must equal BOP AUM + net flow + market gain."""
    bad = con.execute("""
        SELECT COUNT(*) FROM fact_flows
        WHERE ABS(eop_aum - (bop_aum + net_flow_usd + market_gain_usd)) > 1.0
    """).fetchone()[0]
    assert bad == 0, f"{bad} records violate AUM identity"


def test_no_negative_aum(con):
    bad = con.execute("SELECT COUNT(*) FROM fact_flows WHERE eop_aum < 0").fetchone()[0]
    assert bad == 0, f"{bad} records have negative EOP AUM"


def test_no_negative_inflows(con):
    bad = con.execute("SELECT COUNT(*) FROM fact_flows WHERE inflow_usd < 0").fetchone()[0]
    assert bad == 0, f"{bad} records have negative inflows"


def test_no_negative_outflows(con):
    bad = con.execute("SELECT COUNT(*) FROM fact_flows WHERE outflow_usd < 0").fetchone()[0]
    assert bad == 0, f"{bad} records have negative outflows"


def test_agg_product_net_flow_matches_source(con):
    """Monthly product view net flow must exactly match source totals."""
    bad = con.execute("""
        WITH src AS (
            SELECT period, product_name, ROUND(SUM(net_flow_usd), 2) AS src_net
            FROM fact_flows GROUP BY period, product_name
        ),
        agg AS (
            SELECT period, product_name, ROUND(net_flow, 2) AS agg_net
            FROM agg_monthly_product
        )
        SELECT COUNT(*) FROM src JOIN agg USING (period, product_name)
        WHERE ABS(src_net - agg_net) > 1.0
    """).fetchone()[0]
    assert bad == 0, f"{bad} period×product combinations fail net flow reconciliation"


def test_agg_region_gross_inflow_matches_source(con):
    """Monthly region view gross inflow must exactly match source."""
    bad = con.execute("""
        WITH src AS (
            SELECT period, region_name, ROUND(SUM(inflow_usd), 2) AS src_inflow
            FROM fact_flows GROUP BY period, region_name
        ),
        agg AS (
            SELECT period, region_name, ROUND(gross_inflow, 2) AS agg_inflow
            FROM agg_monthly_region
        )
        SELECT COUNT(*) FROM src JOIN agg USING (period, region_name)
        WHERE ABS(src_inflow - agg_inflow) > 1.0
    """).fetchone()[0]
    assert bad == 0, f"{bad} period×region combinations fail gross inflow reconciliation"


# ── Business logic assertions ──────────────────────────────────────────────────

def test_passive_index_has_positive_net_flow(con):
    """Passive Index should have positive aggregate net flow (trend assumption)."""
    total_net = con.execute("""
        SELECT SUM(net_flow_usd) FROM fact_flows WHERE product_name = 'Passive Index'
    """).fetchone()[0]
    assert total_net > 0, f"Expected Passive Index net flow > 0, got {total_net:.0f}"


def test_total_aum_exceeds_200b(con):
    """Total AUM at end of period should be meaningful ($200B+ synthetic)."""
    total = con.execute("""
        SELECT SUM(eop_aum) FROM fact_flows WHERE period = '2026-12-01'
    """).fetchone()[0]
    assert total > 200e9, f"Total AUM too low: {total/1e9:.1f}B"


def test_active_equity_higher_redemption_in_2026(con):
    """Active Equity should have a higher redemption rate than Passive Index in 2026."""
    result = con.execute("""
        SELECT product_name,
               SUM(outflow_usd) / SUM(bop_aum) * 100 AS redemption_rate
        FROM fact_flows
        WHERE YEAR(period) = 2026
          AND product_name IN ('Active Equity', 'Passive Index')
        GROUP BY product_name
    """).df()
    ae_rate = result[result["product_name"] == "Active Equity"]["redemption_rate"].values[0]
    pi_rate = result[result["product_name"] == "Passive Index"]["redemption_rate"].values[0]
    assert ae_rate > pi_rate, (
        f"Expected Active Equity redemption rate ({ae_rate:.2f}%) > "
        f"Passive Index ({pi_rate:.2f}%)"
    )


def test_annual_view_has_3_years(con):
    years = con.execute("SELECT DISTINCT year FROM agg_annual_product").fetchall()
    year_set = {r[0] for r in years}
    assert {2024, 2025, 2026}.issubset(year_set)


# ── KPI definitions schema tests ──────────────────────────────────────────────

def test_kpi_definitions_valid_json():
    with open(KPI_PATH, "r") as f:
        data = json.load(f)
    assert "kpis" in data
    assert len(data["kpis"]) >= 8


def test_kpi_definitions_required_fields():
    with open(KPI_PATH, "r") as f:
        data = json.load(f)
    required = {"id", "name", "category", "definition", "formula", "unit"}
    for kpi in data["kpis"]:
        missing = required - kpi.keys()
        assert not missing, f"KPI {kpi.get('id','?')} missing fields: {missing}"


def test_kpi_ids_unique():
    with open(KPI_PATH, "r") as f:
        data = json.load(f)
    ids = [k["id"] for k in data["kpis"]]
    assert len(ids) == len(set(ids)), "Duplicate KPI IDs found"


# ── Aggregation shape tests ────────────────────────────────────────────────────

def test_quarterly_summary_has_correct_quarters(con):
    """36 months → 12 quarters."""
    n = con.execute("SELECT COUNT(DISTINCT quarter) FROM agg_quarterly_summary").fetchone()[0]
    assert n == 12, f"Expected 12 quarters, got {n}"


def test_monthly_product_view_complete(con):
    """36 months × 4 products = 144 rows in agg_monthly_product."""
    n = con.execute("SELECT COUNT(*) FROM agg_monthly_product").fetchone()[0]
    assert n == 144, f"Expected 144 rows in agg_monthly_product, got {n}"


def test_monthly_region_view_complete(con):
    """36 months × 5 regions = 180 rows in agg_monthly_region."""
    n = con.execute("SELECT COUNT(*) FROM agg_monthly_region").fetchone()[0]
    assert n == 180, f"Expected 180 rows in agg_monthly_region, got {n}"
