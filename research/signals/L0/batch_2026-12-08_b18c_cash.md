# L0 batch 18c: cash residual reversion hedged with cash (pre-registration, results-informed)

Written 2026-12-08 07:30 New York by Claude **after reading batch 18's development results**
(`batch_2026-12-08_b18_cash.md`, Results). Two independent screens showed the residual mechanism is
real (residuals of bought bonds decay from +0.93 to +0.24 bp over ten sessions; gross 11x the round
trip; every year positive) but a long-cash, short-futures book is long the cash-futures basis, which
dominated the variance (March 2020: top five days 102% of net). This batch removes that factor by
hedging with other cash bonds. Because the design was chosen after seeing development results, its
development numbers are weaker evidence: a development pass only earns a validation read under the
stricter rule in section 4, and this batch counts as a separate trial family in `trials.csv`.

Everything in batch 18b applies (causal eligibility, OTR and first off-the-run excluded, stale-quote
filter, GSW-style price fit with equal bucket weights, spike rule, settlement and financing, daily
mark-to-market with conservation, SE floor, regime, delay and cost-stress gates, C0 items, no entries
whose exit would fall after the window), except the hedge.

## 1. The hedge (fixed now)

- For a bought bond B (largest s >= 2.0 in its hedge bucket that day), the hedge is a short of the two
  **fair** eligible bonds nearest B in remaining maturity, one shorter (L) and one longer (H), where
  fair means |s| < 1.0 that day and the bond is not B and not held long by another open trade. Weights
  on L and H match B's DV01 and modified duration (so the hedge is level- and slope-neutral locally).
  If no fair bond exists on one side within 3 years of B, or a hedge order would be below the desk-v1
  fitted size range, the hedge is the single nearest fair bond at B's full DV01 (logged).
- Short cash legs are financed at general collateral (SOFR, EFFR before 2018-04-02) minus the SOMA
  securities-lending fee above 5 bp on every night the CUSIP appears in the New York Fed's lending
  results (`ustalpha.data.funding.seclending_details`, joined at its publication time, never later
  than the night it applies to). This is a partial specials charge; the share of hedge shorts with a
  fee above 5 bp is reported.
- Costs: desk-v1 for all six cash orders (B in and out, L and H in and out), each at its own size and
  its own cash bucket.
- The trade's P&L is B's total return minus the hedge legs' total returns, in yield bp per unit of
  B's DV01; daily mark-to-market at each session's `eod_px` (spike rule of 18b applies to every leg).

## 2. Cards

- **H1 (`CRES-1/H1c/cashhedge10`):** selection as 18b H1 (one bond per hedge bucket per day,
  s >= 2.0, next-ranked if held), cash bracket hedge, held 10 sessions.
- **S1 (`CRES-1/S1c/single10`):** hedge with the single nearest fair bond only.
- **S2 (`CRES-1/S2c/cashhedge5`):** 5-session hold.
- Diagnostics: s thresholds 1.5 and 2.5; by bucket and year; residual decay of B and of the hedge
  bonds; correlation of daily P&L with 18b H1 and with a cash-futures basis proxy (the daily mean
  of eligible bonds' cash return minus their bucket futures' return); share of P&L from March-April
  2020; specials-charge sensitivity (fee threshold 0 bp and no charge).

## 3. Gates (development, H1 decides)

As 18b section "Statistics and gates", items 1-5, unchanged.

## 4. Validation rule for this results-informed batch

Read once, only after Claude reviews a development pass: net mean > 0 with daily NW t >= 1.0
(SE floor as 18b), net positive in both 2021 and 2022, and net without the best five days > 0.

## 5. Who screens what

| work | who | output |
|---|---|---|
| engine revision for 18b and 18c; D0, C0, 18b C1, 18c H1/S1/S2 | Codex | `research/signals/L0/codex/b18b/` |
| independent 18b H1 and 18c H1 from its own code | Antigravity | `research/signals/L0/agy/b18b/` |

Run ids `codex-r1-20261208`, `gemini-r1-20261208`; candidate ids as above.

## Results

Screened with batch 18b (same run, same screeners).

| card | screener | trades | net bp/trade | floored daily t | gates failed | verdict |
|---|---|---|---|---|---|---|
| CRES-1 H1c | Codex | 933 | +0.24 | 0.50 | t; cost stress (-3.48 bp/day) | rejected at L0 |
| CRES-1 H1c | Antigravity | 973 | +0.22 | 1.62 | t; cost stress (-2.79 bp/trade) | rejected at L0 |

The cash hedge does what it should: daily SD falls 3.3x, basis correlation falls from 0.86 to 0.28 and
the annualised Sharpe doubles (to 1.2 in Antigravity's screen). But what is left is small and comes
from one episode: 2019 earns about nothing (+0.04 to +0.06 bp/trade, so batch 18's good 2019 was
basis drift), and March-April 2020 is 75-77% of development net. The FedInvest survey half-spread of
off-the-run bonds (mid minus bid, about 0.75-1.5 bp a side) is far above desk-v1, and charging it
turns every version negative. Secondaries (S1c, S2c) and sensitivities (s >= 1.5, 2.5; SOMA charge)
change nothing. Book admission would fail on concentration as well.

**Conclusion for CRES-1:** daily fitted-curve residual reversion on FedInvest prices is real in the
residuals but too small and too episodic to trade at daily frequency; it is closed at L0 (batches
18, 18b, 18c; five independent screens).
