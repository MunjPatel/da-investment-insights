# KPI Dictionary — Investment & Distribution Insights Pack

**Owner:** Distribution Analytics  
**Version:** 1.0  
**Last Updated:** 2026-12-05

---

## Overview

This document defines the governed KPIs used in the Investment & Distribution Insights Pack. All metrics are computed from the DuckDB warehouse (`data/warehouse.duckdb`) and must reconcile to source totals (see `scripts/run_reconciliation.py`).

---

## KPI Reference

### 1. Net Client Flow (`NET_FLOW`)
- **Category:** Flow  
- **Formula:** `SUM(inflow_usd) - SUM(outflow_usd)`  
- **Unit:** USD  
- **Interpretation:** Positive net flow indicates client growth via new money. Negative net flow signals distribution pressure — clients withdrawing faster than new assets arrive.  
- **Thresholds:** Warn at −5% of AUM; Critical at −15% of AUM  

### 2. Net Flow Rate (`NET_FLOW_RATE`)
- **Category:** Flow  
- **Formula:** `NET_FLOW / BOP_AUM × 100`  
- **Unit:** Percent  
- **Interpretation:** Normalizes flows to account for fund size. The industry average for active equity is ~2% annually; passive index funds avg 5–8%.  
- **Benchmark:** 2.0%  

### 3. Assets Under Management (`AUM`)
- **Category:** AUM  
- **Formula:** `BOP_AUM + NET_FLOW + MARKET_GAIN`  
- **Unit:** USD  
- **Interpretation:** End-of-period total. Market gain represents price appreciation independent of client activity.  

### 4. Redemption Rate (`REDEMPTION_RATE`)
- **Category:** Risk  
- **Formula:** `SUM(outflow_usd) / BOP_AUM × 100`  
- **Unit:** Percent  
- **Interpretation:** High redemption rate is a leading indicator of AUM erosion. Flag any segment exceeding 8%.  
- **Thresholds:** Warn at 8%; Critical at 15%  

### 5. Client Retention Rate (`CLIENT_RETENTION_RATE`)
- **Category:** Client  
- **Formula:** `retained_clients / bop_clients × 100`  
- **Unit:** Percent  
- **Benchmark:** 92% institutional, 85% retail  

### 6. Revenue Yield (`REVENUE_YIELD`)
- **Category:** Revenue  
- **Formula:** `fee_bps × AVG_AUM / 10,000`  
- **Unit:** USD  
- **Notes:** Active equity 50–75 bps; passive index 3–10 bps; fixed income 25–40 bps  

### 7. Gross Sales (`GROSS_SALES`)
- **Category:** Flow  
- **Formula:** `SUM(inflow_usd)`  
- **Unit:** USD  
- **Interpretation:** Tracks new money coming in, decoupled from redemption. Strong gross sales with high redemptions indicates churn risk.  

### 8. Flow Market Share (`MARKET_SHARE_FLOW`)
- **Category:** Competitive  
- **Formula:** `FIRM_NET_FLOW / INDUSTRY_NET_FLOW × 100`  
- **Unit:** Percent  
- **Notes:** Synthetic proxy used here; production version requires ICI / Morningstar data feed  

---

## Reconciliation Rules

All aggregated dashboard metrics must satisfy:
1. `SUM(dashboard_net_flow) == SUM(source_net_flow)` per period × category × region
2. `EOP_AUM == BOP_AUM + NET_FLOW + MARKET_GAIN` per entity per period
3. No negative AUM values
4. No orphaned transactions (every flow record must join to a valid product + region)

Reconciliation tests are automated in `scripts/run_reconciliation.py` and `tests/test_reconciliation.py`.
