# TREND-1 · Daily multi-speed trend following in 10-year and Ultra 10-year futures: pre-registration

Written by Claude on 2026-12-07, before any ZN or TN daily trend statistic was computed by this
project. Looked at so far: the row counts of the extract `data/studies/trend1` (no price). Changes
after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Momentum › Daily trend following (book D: days to weeks). Study level **L1** (`PROCESS.md`
section 1), fast track (section 2a): Claude and Codex study it alone and in parallel; Grok and
Antigravity red-team after round 1.

```
name / family / version: TREND-1 / momentum.daily_trend_multispeed / v1
lineage:        owner request 2026-12-07 ("technical analysis, chart, trend following for UXY or TY;
                find a signal there"); Moskowitz, Ooi and Pedersen, JFE 2012 (time-series momentum,
                bond futures among the strongest); Hurst, Ooi and Pedersen, "A Century of Evidence on
                Trend-Following Investing", JPM 2017; Baltas and Kosowski 2013 (multi-speed blends);
                Carver, "Systematic Trading" 2015 (EWMAC forecasts, scaling, caps, buffering).
                Counter-evidence: Huang, Li, Wang and Zhou, JFE 2020 (TSMOM weak per asset);
                our TSM-1 (ZT one-month sign, rejected) and Gemini DR#29 (price-only TSMOM weak after 2015).
mechanism:      The Fed moves gradually and markets under-forecast how far a cycle runs, so the
                expected policy path and term premium trend over weeks to months (Cieslak 2018);
                CTAs and risk-parity de-risking add flow in the trend's direction.
question:       Does a pre-set blend of daily moving-average crossovers, volatility-scaled and
                buffered, earn money in ZN after the desk's cost, beyond always-long, in development
                and validation?
target:         H1 (decides): daily net P&L of ZN in yield bp per USD 3k DV01 unit, and USD.
inputs+latency: front-contract 1-minute bars (data/studies/trend1), 15:00 New York marks.
universe/time:  sessions 2010-06-07 .. 2022-12-31 (holdout 2023-01-01 .. 2026-11-20 not extracted).
landing shape:  book D sleeve, one decision a session, holds of weeks.
kill criteria:  section 7, fixed now.
```

## 0. Candidate card (PROCESS section 1)

- **question:** as above; benchmark always-long ZN and the 1-speed rule; falsified if development
  net is not positive with t >= 1.0, or the gain is only the long-bond premium.
- **sample:** about 3,150 development and 1,000 validation sessions; trend holds last weeks, so the
  effective sample is a few hundred independent holds; an annual Sharpe s gives t ~ s x sqrt(years).
- **portfolio fit:** EOM-1 (month-end long, two sessions) overlaps little in time; FOMC-1 is event
  days. A trend sleeve is short bonds in sell-offs, which is the stress the other sleeves do not hedge.
- **level:** L1 (development + validation, holdout declared and not run).
- **counterparty:** investors who learn the policy cycle slowly (forecast under-reaction), hedgers
  and liability managers who rebalance on calendars, not on price; trend is crowded by CTAs, so the
  edge is small and may be gone: that is what the test is for.
- **expression:** outright ZN (TN for the owner's UXY interest), one listed contract, 15:00 mark.
- **power gate:** for the book's sleeve bar (dev+val NW t >= 1.0, `BOOK_2026-12-07.md` section 2)
  the 12.5 years detect an annual Sharpe of about 0.3; the literature's bond-trend Sharpe per asset
  is 0.3-0.7 gross before 2012 and lower after: on the edge, so L1, not L2.
- **regimes and execution (pre-mortem):** 2010-12 falling yields: long trend earns; 2013 taper:
  whipsaw then short trend; 2014-16 falling yields: long earns; 2016-18 range with hikes: losses
  likely; 2019-20 rally: long earns; 2021 whipsaw; 2022 sell-off: short earns large (validation is
  flattered by 2022, so section 7 reads validation without 2022 too). Trades at 15:00, the most
  liquid minute of the day; buffering keeps turnover low.

## 1. Definitions

1. **Mark, return, roll.** PROCESS 2b (C1, ticks, rolls): the close of the 14:59 New York bar of the
   session's front contract; daily return in yield bp `r_d = (P_d / P_{d-1} - 1) x 10^4 / D` within
   one contract, D the project's duration proxy (ZT 1.9, ZF 4.4, ZN 6.3, TN 8.0, ZB 15, UB 22).
   Long-bond sign: r > 0 means prices rose. The trend price is the cumulative sum `X_t = sum r_d`.
2. **Volatility.** `sigma_t` = exponentially weighted sd of r_d, span 36 sessions, using returns up
   to and including t; floor at 0.5 x its trailing 252-session median.
3. **Speed forecasts.** For (f, s) in (8, 32), (16, 64), (32, 128), (64, 256): `raw = EMA_f(X) -
   EMA_s(X)` (span convention, adjust = False), `F_fs = raw / sigma_t`, scaled by a constant `k_fs`
   so that mean |k_fs F_fs| = 1 over **development sessions only** (frozen, written to the study
   output), then capped at +-2.
4. **H1 forecast.** `F_t = 1.2 x mean of the four scaled speed forecasts`, capped at +-2. (1.2 is a
   fixed diversification multiplier, not fitted.)
5. **Position.** `w*_t = F_t x (sigma_ref / sigma_t)` units of USD 3k DV01, sigma_ref = the median
   of sigma over development sessions (frozen), capped at +-3 units. **Buffer:** trade to `w*` only
   when `|w*_t - w_{t-1}| > 0.5` units, otherwise keep `w_{t-1}`. The first 256 sessions are flat.
6. **Clock.** The forecast uses the mark of session t; the trade fills at the close of the 15:00 bar
   of session t (one minute later); P&L accrues from that fill to the next session's fill:
   `pnl_t+1 = w_t x r(15:00 fill t -> 15:00 fill t+1)`. A session without a mark carries the position.
7. **Costs (decision, `desk-v1`).** The desk's cost per order at USD 3k DV01 from the extract's
   `desk_cost.toml`, applied per unit traded (|Delta w| units = |Delta w| orders at 3k); a roll
   trades 2|w| units. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[trend1]`; by session)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design: scalars k_fs and sigma_ref are fitted here only |
| validation | 2019-01-01 .. 2022-12-31 | veto |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1; not in the extract |

TN (UXY) starts 2016-01-11: TN's development is 2016-2018 (its scalars are taken from ZN's
development, scaled by the ratio of sigma medians over 2016-2018, so TN fits nothing of its own).

## 3. Statistics

Per window and contract: sessions, share long/short/flat, mean |w|, turnover (units a year), mean
daily gross and net (bp per unit and USD), NW t (lag 10), annualised Sharpe, hit rate of 20-session
holds, max drawdown, worst rolling 20 sessions, cost share of gross, stress net; by year; long and
short sessions apart. PROCESS 2c: impulse path (mean cumulative r over -60..+60 sessions around
forecast sign changes), gross register, concentration (best day, best month, leave-one-year-out,
without the best 1% of days), the regime table (2010-15, 2016-18, 2019-21, 2022), execution one
session later.

**Benchmarks (reported):** always long (rolls only); H1 regressed on always-long daily returns:
alpha (bp a day) and its NW t.

## 4. Secondary family (reported; Holm across the six, development only)

1. TN (UXY) with the same rule (the owner's contract).
2. Each speed alone (the four).
3. Donchian breakout (20-session entry, 10-session exit) and (55, 20), one unit, same clock and
   cost (the classic chart-breakout rule at daily scale).
4. Long-only form of H1 (negative forecasts flat).
5. Breadth: the H1 rule on ZT, ZF, ZB, UB, and their equal-risk average with ZN and TN.
6. A 5-session confirmation filter: trade only when F has kept its sign for 5 sessions.

Reported, not counted: the stress cost, the benchmarks, the 2c tables.

## 5. Power, written down now

Development 8.6 years: t ~ s x 2.9; a Sharpe of 0.35 gives t ~ 1.0, 0.7 gives t ~ 2.0. Validation
4 years: t ~ s x 2. The test separates "no trend edge" from the literature's pre-2012 size; it cannot
confirm an edge of Sharpe 0.2.

## 6. Expectations written down now

Development: positive in 2010-12 and 2014-16, negative in 2013 and 2016-18; a development Sharpe
of 0-0.4 is the likely outcome. Validation: positive and large, dominated by 2022; without 2022 it is
likely flat. Most of the gross is likely long-bond premium before 2020: the alpha against always-long
decides whether there is a trend edge at all.

## 7. Kill criteria (fixed now)

1. **Development (ZN):** mean daily net <= 0 or NW t < 1.0 -> reject.
2. **Alpha:** H1's development alpha against always-long <= 0 -> reject (no trend edge, only premium).
3. **Validation:** mean daily net <= 0, or mean daily net <= 0 with calendar 2022 removed -> reject.
4. **Concentration:** more than half of development + validation net from one calendar year -> reject.
5. **Pass** (1-4 hold): TREND-1 is a book sleeve candidate (`BOOK_2026-12-07.md` section 2: dev+val
   t >= 1.0, correlation with EOM-1 below 0.3); raising it to L2 needs Grok and Antigravity blind
   studies, round 2 and one holdout run by Claude (`validated` only at holdout NW t >= 2.0).

## 8. Process

This file and `[trend1]` are pushed before dispatch; dispatch times in `runs/trend1_r1.log`. Claude
(subagent) and Codex study it alone from `research/briefs/signal_trend1_study.md`; outputs
`research/signals/TREND-1/claude/` and `codex/`; Claude reviews (`review_r1.md`), then FINAL,
`decision.json`, trials, registry, page.

## Amendments
