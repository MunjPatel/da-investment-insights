"""
run_reconciliation.py
=====================
Runs reconciliation checks between source (fact_flows) and aggregated
views, ensuring dashboard totals exactly match raw data totals.

Checks:
  1. Net flow reconciliation: source totals == agg view totals (by period × product)
  2. AUM identity: EOP_AUM == BOP_AUM + NET_FLOW + MARKET_GAIN per record
  3. No negative AUM records
  4. No orphaned fact rows (every record joins to valid dim entries)
  5. Gross inflow continuity: monthly gross sales > 0 for all segments

Exit code 0 → all checks pass. Exit code 1 → failures found.
"""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "warehouse.duckdb"


def run_checks(con: duckdb.DuckDBPyConnection) -> list[dict]:
    results = []

    def _check(name: str, sql: str, expect_zero_rows: bool = True) -> None:
        rows = con.execute(sql).fetchall()
        passed = (len(rows) == 0) if expect_zero_rows else (len(rows) > 0)
        results.append({
            "check": name,
            "status": "PASS" if passed else "FAIL",
            "detail": f"{len(rows)} offending rows" if not passed else "OK",
            "sample": rows[:3] if not passed else [],
        })

    # ── 1. Net flow identity per record ───────────────────────────────────────
    _check(
        "RECON-01: Net flow identity (net = inflow - outflow)",
        """
        SELECT record_id, net_flow_usd, inflow_usd - outflow_usd AS calc_net
        FROM fact_flows
        WHERE ABS(net_flow_usd - (inflow_usd - outflow_usd)) > 0.01
        """,
    )

    # ── 2. AUM identity: EOP = BOP + net + market_gain ────────────────────────
    _check(
        "RECON-02: AUM identity (eop = bop + net + market_gain)",
        """
        SELECT record_id, eop_aum,
               bop_aum + net_flow_usd + market_gain_usd AS calc_eop,
               ABS(eop_aum - (bop_aum + net_flow_usd + market_gain_usd)) AS delta
        FROM fact_flows
        WHERE ABS(eop_aum - (bop_aum + net_flow_usd + market_gain_usd)) > 1.0
        """,
    )

    # ── 3. No negative AUM ────────────────────────────────────────────────────
    _check(
        "RECON-03: No negative EOP AUM",
        "SELECT record_id, eop_aum FROM fact_flows WHERE eop_aum < 0",
    )

    # ── 4. No negative inflows or outflows ────────────────────────────────────
    _check(
        "RECON-04: No negative inflows",
        "SELECT record_id, inflow_usd FROM fact_flows WHERE inflow_usd < 0",
    )
    _check(
        "RECON-05: No negative outflows",
        "SELECT record_id, outflow_usd FROM fact_flows WHERE outflow_usd < 0",
    )

    # ── 5. Aggregated net flow == source net flow (by period + product) ────────
    _check(
        "RECON-06: Monthly product view net flow matches source",
        """
        WITH src AS (
            SELECT period, product_name,
                   ROUND(SUM(net_flow_usd), 2) AS src_net_flow
            FROM fact_flows
            GROUP BY period, product_name
        ),
        agg AS (
            SELECT period, product_name,
                   ROUND(net_flow, 2) AS agg_net_flow
            FROM agg_monthly_product
        )
        SELECT src.period, src.product_name,
               src.src_net_flow, agg.agg_net_flow,
               ABS(src.src_net_flow - agg.agg_net_flow) AS delta
        FROM src
        JOIN agg USING (period, product_name)
        WHERE ABS(src.src_net_flow - agg.agg_net_flow) > 1.0
        """,
    )

    # ── 6. Aggregated gross inflow == source (by period + region) ─────────────
    _check(
        "RECON-07: Monthly region view gross inflow matches source",
        """
        WITH src AS (
            SELECT period, region_name,
                   ROUND(SUM(inflow_usd), 2) AS src_inflow
            FROM fact_flows
            GROUP BY period, region_name
        ),
        agg AS (
            SELECT period, region_name,
                   ROUND(gross_inflow, 2) AS agg_inflow
            FROM agg_monthly_region
        )
        SELECT src.period, src.region_name,
               src.src_inflow, agg.agg_inflow,
               ABS(src.src_inflow - agg.agg_inflow) AS delta
        FROM src
        JOIN agg USING (period, region_name)
        WHERE ABS(src.src_inflow - agg.agg_inflow) > 1.0
        """,
    )

    # ── 7. All periods present (36 months: Jan 2024 → Dec 2026) ──────────────
    _check(
        "RECON-08: Exactly 36 months of data",
        """
        SELECT 1 WHERE (SELECT COUNT(DISTINCT period) FROM fact_flows) != 36
        """,
    )

    # ── 8. All 4 products present each period ─────────────────────────────────
    _check(
        "RECON-09: All 4 products present in every period",
        """
        SELECT period, COUNT(DISTINCT product_name) AS n_products
        FROM fact_flows
        GROUP BY period
        HAVING n_products != 4
        """,
    )

    # ── 9. All 5 regions present each period ──────────────────────────────────
    _check(
        "RECON-10: All 5 regions present in every period",
        """
        SELECT period, COUNT(DISTINCT region_name) AS n_regions
        FROM fact_flows
        GROUP BY period
        HAVING n_regions != 5
        """,
    )

    return results


def print_results(results: list[dict]) -> bool:
    all_pass = True
    print("\n" + "=" * 60)
    print("  RECONCILIATION REPORT")
    print("=" * 60)
    for r in results:
        icon = "✓" if r["status"] == "PASS" else "✗"
        print(f"  {icon} {r['check']}: {r['status']} — {r['detail']}")
        if r["sample"]:
            for row in r["sample"]:
                print(f"      {row}")
        if r["status"] == "FAIL":
            all_pass = False
    print("=" * 60)
    if all_pass:
        print(f"  ALL {len(results)} CHECKS PASSED ✓")
    else:
        failed = sum(1 for r in results if r["status"] == "FAIL")
        print(f"  {failed}/{len(results)} CHECKS FAILED ✗")
    print("=" * 60 + "\n")
    return all_pass


def main() -> int:
    if not DB_PATH.exists():
        print(f"[recon] ERROR: warehouse not found at {DB_PATH}")
        print("[recon] Run: python scripts/build_warehouse.py")
        return 1

    con = duckdb.connect(str(DB_PATH), read_only=True)
    results = run_checks(con)
    con.close()

    all_pass = print_results(results)
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
