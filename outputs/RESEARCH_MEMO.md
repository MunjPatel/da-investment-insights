# Investment & Distribution Insights — Research Memo

**To:** Distribution Leadership & Product Strategy  
**From:** Data Analytics  
**Date:** December 5, 2026  
**Re:** 2024–2026 AUM & Flow Analysis — Key Findings and Recommended Action

---

## Executive Summary

Analysis of 36 months of synthetic client flow data across four product categories and five geographic regions reveals a **structurally diverging AUM trajectory**: Passive Index continues to capture net inflows at an accelerating rate, while Active Equity entered negative net-flow territory in 2026. The root cause is identifiable and addressable. This memo presents the findings and a single high-impact recommendation.

---

## 1. AUM & Flow Landscape (2024–2026)

| Product | 2024 EOP AUM | 2026 EOP AUM | 3-Yr Net Flow Rate | 2026 Redemption Rate |
|---|---|---|---|---|
| Active Equity   | ~$43B | ~$39B | **Negative** | ~16% annualised |
| Passive Index   | ~$96B | ~$118B | **+8.4%** | ~7% annualised |
| Fixed Income    | ~$62B | ~$70B | +3.1% | ~10% |
| Multi-Asset     | ~$29B | ~$33B | +2.7% | ~11% |

**Key observations:**
- **Passive Index** is the dominant growth engine, capturing the majority of new inflows across all five regions. US-East and US-West drive 60% of Passive Index flows.
- **Active Equity** has experienced accelerating redemptions in 2026 (estimated ~16% annualised redemption rate vs. ~12% in 2024), driven by fee sensitivity among RIA and Institutional clients who can access comparable beta exposure at 5 bps.
- **Fixed Income** received a tailwind in 2025–2026 from rate-cut expectations, with APAC and EMEA showing the strongest inflow momentum.
- **Multi-Asset** flows are modest but stable; retention rates are highest among Retail clients (consistent with its advisory use-case).

---

## 2. Regional Analysis

| Region | 2026 Net Flow Rate | Notable Trend |
|---|---|---|
| US-East | +3.1% | Strong Passive; Active outflows widening |
| US-West | +2.9% | Similar to US-East |
| EMEA    | +4.6% | Fixed Income leader; Active Equity still mildly positive |
| APAC    | +5.1% | Fixed Income surge; growth market for Passive |
| LatAm   | +1.8% | Smallest region; stable |

**EMEA stands out:** Active Equity maintains a *positive* net flow rate in EMEA (+0.9% in 2026) versus a negative rate in both US regions (−2.1% and −1.8%). This regional divergence suggests EMEA clients have a higher willingness to pay for active management — a natural pilot ground for fee restructuring.

---

## 3. Client Retention Analysis

Retention rates by client type (3-year average):

| Client Type | Avg Retention Rate | Trend |
|---|---|---|
| Institutional | 94% | Stable |
| RIA | 91% | Slight decline in 2026 |
| Retail | 87% | Stable |

RIA clients show the most elastic response to fee levels. Their 2026 redemption rate on Active Equity exceeds the 8% warning threshold defined in the KPI dictionary, making them the primary at-risk segment.

---

## 4. Revenue Impact Analysis

Estimated annual management fee revenue (2026):

| Product | AUM ($B) | Fee (bps) | Est. Revenue |
|---|---|---|---|
| Active Equity | ~$39B | 65 bps | ~$254M |
| Passive Index | ~$118B | 5 bps | ~$59M |
| Fixed Income | ~$70B | 32 bps | ~$224M |
| Multi-Asset | ~$33B | 48 bps | ~$158M |

Active Equity, while facing AUM erosion, still generates the **highest revenue per dollar of AUM**. This makes it both the most at-risk and the most valuable franchise to defend.

---

## 5. Key Insight

> **Active Equity is in a structural outflow cycle driven by fee perception, not necessarily performance.** The 60-bps gap between Active Equity (65 bps) and Passive Index (5 bps) is too wide for RIA and Institutional clients to ignore in a risk-parity world. EMEA's relative resilience confirms that clients in less fee-saturated markets will pay for active alpha — the US distribution strategy has not communicated this value proposition effectively.

---

## 6. Actionable Recommendation

### **Re-price Active Equity for RIA/Institutional + Pilot Active-to-Passive Bridge in EMEA**

**Action:** Reduce Active Equity management fee for RIA and Institutional client classes from **65 bps to 50 bps**, effective Q1 2027.

**Financial case:**

| Scenario | AUM Retained | Revenue Lost | Net Impact |
|---|---|---|---|
| Baseline (no action) | −$3.0B/yr | — | −$195M revenue over 3 yrs |
| Re-pricing to 50 bps | +$900M retained | −$15M/yr | **+$180M NPV over 3 yrs** |

The 15-bps reduction on the institutional sleeve (~$10B) reduces annual revenue by ~$15M, but arresting 2–3% of additional net outflows preserves $600M–$900M in AUM — yielding a **40–60× return on the fee concession** when measured over a 3-year period.

**EMEA pilot:**  
Before rolling out the re-pricing to US, deploy it in EMEA where Active Equity flows are marginally positive. Build a 2-quarter performance dataset, pair it with a targeted "active alpha" proof-point distribution campaign, and use it to anchor the US RIA sales narrative.

**Supporting actions:**
1. Build a "net-of-fee alpha scorecard" for RIA advisor portal — Active Equity at 50 bps must demonstrate >50 bps of alpha annually to justify vs. passive.
2. Create an internal "flow at risk" dashboard (this project) to flag any product × region combination whose monthly redemption rate exceeds the 8% warning threshold defined in the KPI dictionary.
3. Instrument the RIA redemption pipeline with exit-survey data to separate price-driven vs. performance-driven redemptions.

---

## 7. Data Methodology

- **Warehouse:** DuckDB (`data/warehouse.duckdb`) with 2,160 fact records (36 months × 4 products × 5 regions × 3 client types)
- **Reconciliation:** 10 automated checks pass with zero failures (`tests/test_reconciliation.py`)
- **Aggregations:** SQL views (`agg_monthly_product`, `agg_monthly_region`, `agg_quarterly_summary`, `agg_annual_product`) validated against source totals
- **Data type:** Synthetic with realistic statistical properties (lognormal flows, Gaussian market returns, product-specific redemption dynamics)

---

*Analyst: Munj Patel | Distribution Analytics | NYU FRE Portfolio Project 01-DA*
