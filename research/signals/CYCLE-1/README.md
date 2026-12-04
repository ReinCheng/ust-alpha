# CYCLE-1 · Yields against trend inflation (the Cieslak-Povala cycle) and next-month ZF: pre-registration

Written by Claude on 2026-12-04, before this project computed any yield-versus-trend-inflation
statistic. Changes after this point go under "Amendments" with a date and a reason; the original text
stays.

Category: Rate risk premia › Duration value (book E: months). Study level **L1** (`PROCESS.md`
section 1; candidate card 24 in `QUEUE_proposal_2026-12-04.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: CYCLE-1 / risk_premia.duration_value_cycle / v1
lineage:        Cieslak and Povala, "Expected Returns in Treasury Bonds", RFS 28(10), 2015,
                2859-2901 (https://ideas.repec.org/a/oup/rfinst/v28y2015i10p2859-2901..html): yields
                net of a slow-moving trend-inflation component (the "cycle") forecast bond excess
                returns in and out of sample, mostly at annual horizons, 1971-2011. Brooks and
                Moskowitz (2017): level value against an inflation anchor, Sharpe 0.65 across countries.
mechanism:      Yields contain a persistent component tied to long-run inflation expectations and a
                transitory cycle that carries the risk premium; when yields sit far above trend, the
                premium is high and bonds tend to outperform.
question:       Does a ZF position sized by the 5-year cycle, held a month, earn money after the
                desk's cost after 2010, and more than a level-only value rule?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: GSW zero yields (a row is usable from its available_at); core CPI (FRED CPILFESL;
                observation month m is usable at the decision at the end of month m + 1); ZF and ZN
                1-minute bars (15:00 New York marks).
universe/time:  month ends 2010-06 .. 2026-11; regression history from 1971.
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 4.1 (ZF), 6.3 (ZN); rolls at 15:00
   on the session before the front switches.
2. **Decision month-ends.** The last trading session of each month (15:00 New York). The decision
   at the end of month M uses the latest GSW row usable at 15:00 that day and core CPI through month
   M − 1.
3. **Inflation.** π_m = 100 · ln(CPI_m / CPI_{m−12}) (year on year, percent).
4. **Trend inflation.** τ_M = Σ_{i=0}^{119} ν^i π_{M−1−i} / Σ_{i=0}^{119} ν^i, ν = 0.9868 (the paper's
   discounted moving average over 120 months), from the CPI usable at the decision.
5. **History series.** For every month-end decision from 1971-08 on, the pair (y5_M, τ_M): y5 the
   GSW 5-year zero yield (percent) from the row usable at that month-end, τ as in 4. All are public
   before the study window; they need no window of their own.
6. **Cycle.** At decision M, regress y5 on τ over all history months up to and including M
   (OLS, y5 = a + b·τ), and set c_M = y5_M − (â_M + b̂_M τ_M). z_M = c_M / (standard deviation of the
   regression residuals up to M).
7. **H1.** Hold w_M = clip(z_M, −1, 1) units of ZF long (one unit = USD 3k DV01), from the 15:00 mark
   of decision M to the 15:00 mark of the next decision; trade to the target each month.
8. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, |Δw| orders at
   each decision, 2|w| orders at a roll. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per
   round trip.

## 2. Windows (`configs/holdouts.toml`, `[cycle1]`; by decision month-end)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (about 102 months) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/cycle1` (reader `ustalpha.studies.cycle1`): the CARRY-1 extract copied unchanged
(futures bars to 2022-12-31; GSW rows available before 2023) plus core CPI for observation months
through 2022-11 (all published before 2023), built by `scripts/study_extract_cycle1.py`.

**Prior exposure, stated now.** EOM-1's holdout read month-end prices of 2022-2026; XMOM-1 computed
a 12-month ZF trend and TSM-1 a ZT/ZF trend before 2023; FLY-1 and HLW-1 use GSW for curve shape.
No yield-versus-trend-inflation statistic was computed in any year.

## 3. Statistics

Per window: months, mean |w|, share long / short, mean monthly gross and net (bp per unit), NW t
(lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst month and the mean
without each, leave-one-year-out t range, the stress, USD per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Always long ZF at one unit. (b) Level-only value: the same
rule with c replaced by y5 minus its expanding mean over the history months (z from its expanding
standard deviation); H1 minus (b) with its NW t answers whether the trend-inflation anchor adds
anything. **Diagnostics:** the correlation of w with TSM-1-style 21-session ZF momentum (sign), and
the share of months H1 is long while EOM-1 is active.

## 4. Power, written down now

About 102 development months. Annual Sharpe s gives t ≈ s × √8.5: t ≥ 1.5 needs s ≈ 0.51. The
paper's evidence is at annual horizons in 1971-2011; the one-month effect after 2010, at the zero
bound for half of development, is not known. Under-powered unless the cycle explains several percent
of monthly returns.

## 5. Secondary family (development only; every variant counted; Holm)

1. The paper's multi-maturity factor: cycles c^(n) for n = 1, 2, 5, 7, 10 years as in 6; regress the
   average across n of the realised 12-month excess returns (GSW zero-coupon returns over the 1-year
   yield) on c^(1..10), using only 12-month returns that ended at or before the decision; the fitted
   value at M, over its expanding standard deviation, is z.
2. ZN instead of ZF.
3. Hold from the 15:00 mark of the first trading session of the month to that of the fourth-last
   (no overlap with EOM-1's window).
4. ν = 0.98.

4 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

2010-2015: the 5-year sat low against a trend inflation near 2%, so the cycle was mostly negative and
H1 short or flat in a rallying market, which would lose. 2016-2018 hikes lifted the cycle. 2022: trend
inflation lags, so the cycle was strongly positive and H1 long into the selloff. A negative development
result is a real possibility; a pass would give a slow duration-value sleeve that offsets momentum.
If INTL-1 is registered later and both pass, they are merged when their development positions
correlate above 0.5.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[cycle1]` before any study; Claude and Codex study it alone from
`research/briefs/signal_cycle1_study.md`; review; FINAL, `decision.json`, trials, registry, page.

## Amendments
