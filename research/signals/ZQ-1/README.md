# ZQ-1 · The risk premium in Fed funds futures: pre-registration

Written by Claude on 2026-12-01, before any excess return on the data below was computed (only
contract counts and the match between exchange final settlements and EFFR averages were looked at).
Changes after this point go under "Amendments" with a date and a reason; the original text stays.

```
name / family / version: ZQ-1 / stir.policy_risk_premium / v1
lineage:        idea GM-237 (risk-premium bias in deferred Fed funds futures), CL-023; evidence:
                Piazzesi and Swanson, "Futures prices as risk-adjusted forecasts of monetary
                policy", Journal of Monetary Economics 55(4), 2008, 677-691; Diercks and Carl,
                "A Simple Macro-Finance Measure of Risk Premia in Fed Funds Futures", FEDS Notes
                2019-01-08; Cieslak, "Short-Rate Expectations and Unexpected Returns in Treasury
                Bonds", Review of Financial Studies 31(9), 2018.
mechanism:      Fed funds futures are not pure forecasts: buyers (who receive the fixed rate)
                have earned a premium because the futures rate sat above the rate later realized.
                Piazzesi and Swanson (1988-2005): buying the n-month-ahead contract at a month end
                and holding it to settlement earned 2.9 bp (n = 1) to 30.7 bp (n = 6), 35-61 bp a
                year, HAC t 2.7-3.7; 25-43 bp a year after 1994. The premium is countercyclical:
                larger in recessions and when payroll growth is weak, and higher when the futures
                rate itself is high. Cieslak: forecasters overestimate the short rate most in
                downturns and Fed easings. Diercks and Carl: measured against surveys the premium
                has been about -1 bp a month since 2000, i.e. the futures-minus-realized gap has
                come from rate paths that surprised, not from a steady premium.
question:       Did buying deferred Fed funds futures and holding them to settlement earn money
                after costs in 2010-2022 and after, outside the zero lower bound; and does the
                published predictor turn it into a better trade?
target:         H1 (decides the status): long the ZQ contract six months ahead, entered at the
                settlement on the last trading day of each month, held to final settlement.
                H2: the same contract, long or short by the sign of a real-time Piazzesi-Swanson
                forecast. P&L in bp of rate (USD 41.67 per bp per contract).
inputs+latency: ZQ daily settlements (known at the settlement); the contract month's realized rate
                (calendar-day average of the official EFFR; known after the month); nonfarm
                payrolls (latest vintage, reference month t-1, published in month t).
universe/time:  ZQ contracts for months 2010-12 .. 2026-10; SR3 (3-month SOFR) from 2018 secondary.
landing shape:  book E (weeks to months), STIR.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

Data from the study extract (`ustalpha.studies.zq1`; nothing after 2022-12-30).

1. **Entry.** The settlement price on the last trading day of calendar month t (the last date in the
   month with a ZQ settlement), for the contract of month t+n.
2. **Realized rate** of month m: the calendar-day average of the official EFFR, non-business days
   taking the previous business day's rate (the contract's settlement rule). Checked on the 68
   contracts whose exchange final settlement is in the data: the largest difference is 0.05 bp.
   Final price = 100 − realized rate.
3. **Excess return** (bp of rate) \(rx^{(n)}_t = 100 \times (P_{final} - P_{entry})\) = futures rate
   at entry minus realized rate (Piazzesi and Swanson's definition, forward-contract approximation).
4. **Costs.** One tick of that contract on the entry date (0.0025 or 0.005 price points = 0.25 or
   0.5 bp) + USD 2.50 per contract (0.06 bp), once per trade (cash settlement, no exit trade).
5. **Units.** bp of rate per trade (unannualized); annualized = × 12 / n.

### H1 · unconditional

Long one contract six months ahead (n = 6) at every month end; hold to final settlement.

### H2 · the published predictor, in real time

At each month end t, fit by OLS on every earlier trade whose contract has already settled
(contract month ≤ t; overlapping trades included):
\(rx^{(6)} = a + b f^{(6)} + c\, \Delta NFP\), with \(f^{(6)}\) the futures rate at entry and
\(\Delta NFP\) the 12-month log growth of nonfarm payrolls (latest vintage) for reference month
t−1, in bp. Position = sign of the fitted value at t (long if positive, short if negative); no
trade until 36 settled trades exist. Same contract, entry, holding and costs as H1.

## 2. Windows (declared in `configs/holdouts.toml`, section `[zq1]`, by contract month)

| window | contract months | H1 trades (n = 6) | use |
|---|---|---|---|
| development | 2010-12 .. 2018-12 | 97 | all design work |
| validation | 2019-01 .. 2022-12 | 48 | confirm, no re-tuning |
| holdout | 2023-01 .. 2026-10 | 46 | run once, by Claude, at the end |

The extract physically removes every settlement after 2022-12-30 (and every final settlement of a
contract expiring after 2022-12-31); EFFR, SOFR and payrolls are cut at the same date. No earlier
study read Fed funds or SOFR futures. The realized policy path of 2023-2026 is public knowledge;
the holdout tests what the futures priced against it.

## 3. Statistics

- Per trade: mean net, NW t with lag max(floor(4(T/100)^(2/9)), n−1) (the n−1 overlapping months,
  as Hansen-Hodrick), median, hit rate, mean gross, annualized mean, per-trade Sharpe.
- By year of contract month; zero lower bound (front-month futures rate below 0.25% at entry)
  versus not.

## 4. Power, written down now

Piazzesi and Swanson's 6-month premium, +30.7 bp per trade with t 2.7 on 207 monthly trades, would
give t ≈ 1.85 on 97 development trades; their post-1994 size (about +21 bp) t ≈ 1.3. The holdout
(46 trades, overlapping) can show t ≥ 1 only for an effect at least that large.

## 5. Secondary family (development only; every variant counted; Holm)

- Horizon: ZQ n = 1 .. 12 months, H1's rule (12 cells).
- Conditioners on H1 (two-sided contrasts): **H-Z1** payroll growth below its expanding median;
  **H-Z2** futures rate f(6) above its expanding median; **H-Z3** the curve prices hikes
  (f(6) − f(1) > 0); **H-Z4** easing (f(1) below its level six month ends earlier); **H-Z5** zero
  lower bound (f(1) < 0.25%).
17 tests. SR3 (3-month SOFR, 1-4 quarters ahead, held to final settlement; realized rate =
compounded SOFR over the reference quarter) is reported for validation only (it starts in 2018).

Robustness (reported): costs at 1.5 ticks; 2010-2015 versus 2016-2018; entry on the 15th instead of
the month end; payrolls lagged two months.

## 6. Expectations written down now

Development spans the zero lower bound (2010-2015), when futures repeatedly priced a liftoff that
came later (gains for buyers), and the 2016-2018 hikes, which futures underpriced (losses).
Validation holds the 2019-2020 cuts (large gains) and the 2022 hikes (large losses). The holdout
holds the end of the hikes and the 2024-2025 cuts, which futures priced earlier than they came
(likely losses). H1 is a long-only bet on rate paths surprising downward; H2 is where the published
evidence says the money is.

## 7. Kill criteria (fixed now)

H1 (decides the status of ZQ-1):
1. **Development:** mean net ≤ 0, or NW t < 1.0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Outside the zero lower bound:** development trades whose contract month is in 2016-2018 have a
   mean net ≤ 0 → reject (a premium that exists only at the zero lower bound is not one a desk can
   use).
4. **Holdout** (run once, only if 1-3 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0,
   else `watch`.

H2 (decided separately):
1. **Development:** mean net ≤ 0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Holdout** (only if 1-2 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`.

The desk's execution-cost model covers Treasury futures and cash only, so ZQ-1 has no desk view;
its research cost is already small next to the premium.

## Amendments

(none yet)

### Amendment (2026-12-02, after peer review, no result changes)
H2's "contract month ≤ t" is read as **strictly before t**: month t's average rate is not published
at its own month end, so including it would look ahead. Claude's and Codex's studies already did
this; Grok's literal reading (≤ t) is reported beside them and gives the same rejection. The payroll
series is the latest vintage, so H2 is not strictly a real-time forecast.
