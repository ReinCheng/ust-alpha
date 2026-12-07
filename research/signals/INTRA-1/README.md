# INTRA-1 · One walk-forward intraday forecast for ZN (15 and 30 minutes): pre-registration

Declared 2026-12-07 by Claude, from the project-lead plan (`research/STRATEGY_2026-12-07.md`, WS1).
Pushed before any worker is dispatched (PROCESS.md, rule M7). Windows in `configs/holdouts.toml`
`[intra1]`.

## 0. Why this test, in one paragraph

About 2,700 single-rule tests (14 L0 cards, 2,560 TA settings, 30+ studies) found no intraday rule
whose gross per trade clears the desk round trip (about 0.06 yield bp on ZN at USD 3k DV01). The
gross effects we do find are 0.00-0.05 bp a trade: real but too small one at a time, and every
rule tested alone pays a multiple-testing price. INTRA-1 asks one question instead of thousands:
do all causal inputs we hold, combined in one model fitted only on the past, forecast ZN's next 15
or 30 minutes well enough that the trades taken on the strongest forecasts earn more than the
cost? One family, one choice of model on a tuning window, one holdout run. A clear "no" is also a
result: it says intraday ZN is efficient with respect to everything we hold.

## 1. Definitions

**Traded instrument.** ZN front contract by volume (`rolls_volume`), one-minute bars. Returns in
yield bp: `(P_exit / P_entry - 1) x 1e4 / 6.3` (the TA-SCAN duration proxy, `ustalpha.ta.engine`).

**Decision grid.** Every 5 minutes from 08:30 to 14:25 New York (bar closes), so the 30-minute
target ends by 14:55. A decision at bar close t fills at the close of minute t+1 (one-minute fill
delay, as TA-SCAN); the target is the return from that fill to the close of minute t+1+h, h in
{15, 30}. Sessions with a roll on the day (front changes), half days and sessions with fewer than
90% of the 08:20-15:00 minutes are dropped before anything is computed (stated count reported).

**Inputs (fixed now; every value uses bars closed at or before t).** Blocks A-E form the primary
set; block F is a declared secondary.

- A. Own and curve price: ZN returns over 1, 5, 15, 60 minutes, since 08:20 and since the prior
  15:00; the same for ZT, ZF and ZB (front contracts; TN and UB list only from 2016 and 2015,
  inside the training window, so they are left out); curve residuals: the ZN 15- and
  60-minute return less its beta-weighted ZF and ZB returns (betas from the trailing 60 sessions).
- B. Cross-asset: ES, NQ, CL, GC, 6E and 6J returns over 5, 15, 60 minutes and since 08:20 (no STIR
  input: SR3 lists only from 2018 and Eurodollars end in 2023; ZT stands for the front end).
- C. State: ZN realised volatility over the last 30 minutes and its volume over the last 30 minutes,
  each divided by its median at the same time of day over the trailing 20 sessions; position of the
  last close inside the overnight range (18:00-08:20) and the day's range so far (0-1); overnight
  range in bp.
- D. Clock and events: minutes since 08:20; minutes to and since the nearest scheduled event of each
  type: 08:30 BLS release, 13:00 coupon auction result,
  14:00 FOMC statement, Fed Treasury operation close (`data/ops/fed_tsy_ops.csv`); a flag for an
  event inside the next h minutes (decisions with such a flag are kept, the flag is an input);
  weekday; days to month end; Treasury refunding week flag. (No 10:00 release calendar is held;
  the 10:00 clock enters only through minutes since 08:20.)
- E. Short history of the target: the realised h-minute return of the previous decision (closed
  before t) and the session's sum of past signed 5-minute returns.
- F (secondary). Option positioning: ZN option open interest within +/-1 point of the futures
  price, calls less puts, and an open-interest gamma proxy from `zn_option_iv` (previous session's
  values only, so causal at 08:20).

No input is added, dropped or transformed after this file is pushed, except through a dated
amendment written before the tuning-window result is read.

**Standardisation.** Each input is winsorised at its 1st and 99th percentile and z-scored with
the mean and sd of the training window of each fit (never of the predicted window).

**Models.** M1 ridge regression (penalty chosen from {1, 10, 100, 1000, 10000} x n). M2
`sklearn` `HistGradientBoostingRegressor` (max depth 3, learning rate 0.05, l2 1.0, early
stopping off, number of iterations chosen from {100, 300, 1000}, min samples per leaf 2000).
Seeds fixed at 20261207. One model per horizon; no ensembling of M1 and M2 in the primary test.

**Walk-forward.** Annual, expanding: the forecast for calendar year Y uses a model fitted on all
sessions from 2010-06-07 to 31 December of Y-1, with the hyperparameters chosen in section 2 held
fixed. The first predicted year is 2016.

**Trade rule (primary).** At each decision, trade sign(forecast) at USD 3k DV01 for h minutes if
|forecast| is at or above the 90th percentile of |in-sample fitted forecast| of the model that made
it; at most one open position per horizon (a decision while a position is open is skipped); flat
by 14:55. Cost desk-v1 (two orders at USD 3k DV01; workers receive only the 3k cost). Secondary
rule: trade when |forecast| >= 3 x round trip (k = 3 fixed now).

## 2. Windows (`[intra1]`)

| Window | Dates | Use |
|---|---|---|
| Training only | 2010-06-07..2015-12-31 | first fit |
| Tuning | 2016-01-01..2018-12-31 | walk-forward predictions; choose one model (M1 or M2) and its one hyperparameter per horizon by the out-of-sample IC of section 3; no gate |
| Holdout A | 2019-01-01..2022-12-31 | one run by Claude: the decision |
| Holdout B | 2023-01-01..2026-11-20 | one run by Claude, same code, after A: confirms or not |
| Forward | 2026-12-08 onwards | read once after 120 sessions |

Workers receive development data only (an `l0_extract.py` extract to 2018-12-31).

### 2a. Prior exposure, stated in full

No forecast that combines these inputs was ever computed on any window. But 2019-2026 is not
virgin intraday data: validations of TSM-1, XMOM-1, MMOM-1, SPK-1, SEAS-2, OFI-1 and others read
ZN or neighbouring intraday returns after 2019; holdouts read ZF 10-minute returns 08:35-14:55 to
2025-07 (OFI-1), ZN marks 15:00 to 14:30 and 14:30-15:00 of every session to 2026-11-20 (SEAS-1),
and ZN 18:30-03:00 (ONI-1); TA-SCAN read development only. None of those results chose an input,
a model or a hyperparameter here: the input list above is the generic set named in the strategy
before any of it was fitted. Holdout A is therefore fresh for this family, not for the market;
the forward window is the only untouched data, and section 7 says what it is needed for.

## 3. Statistics

**Primary statistic (per horizon).** Out-of-sample information coefficient: the Spearman
correlation of forecast and realised target over all decisions of the window; standard error by
the session block bootstrap (blocks of 5 sessions, 2000 draws). **Money statistic.** Daily net P&L
of the primary trade rule (sessions without a trade count as zero), mean and Newey-West t (5 lags).

Also reported (never decide): IC by year; realised mean by forecast decile; gross and net per
trade; trades per day; turnover; hit rate; worst day; P&L by time of day; correlation of daily P&L
with ZN's own daily return and with the live sleeves; permutation importance on the tuning window;
the same frozen pipeline on ZF and ZB (replication, never decides).

## 4. Power, written down now (development, `l0b7` extract)

ZN 30-minute yield change on the grid: sd 0.98 bp (0.69 bp at 15 minutes), 2,203 sessions in
2010-06..2018-12. With top-decile trades, expected gross per trade is about IC x sd x 1.75, so
break-even (0.06 bp) needs IC about 0.035 at 30 minutes and 0.050 at 15 minutes; 3 x the round
trip needs about 0.105. Holdout A has about 1,000 sessions and 12 non-overlapping 30-minute
targets a session: IC standard error about 0.011 after a day-cluster design effect of 1.5, so the
minimum detectable IC (one-sided 5%, 80% power) is about 0.028. The test can detect an IC at
break-even; it cannot tell IC 0.035 from 0.05. Expected outcome stated now: an IC test that passes
at 0.02-0.04 while the money test fails is the most likely result.

## 5. Gates (fixed now, holdout A, primary horizon 30 minutes)

Pass (stage L2, verdict watch) only if all hold:
1. IC > 0 with bootstrap t >= 2.0;
2. mean daily net P&L > 0 with NW t >= 1.65;
3. net per trade >= 0.5 x round trip (a buffer against cost error);
4. IC > 0 in at least 3 of the 4 years 2019-2022.
The 15-minute horizon is judged by the same gates with Holm adjustment over the two horizons
(one-sided p from gate 1). Holdout B is then run once with the same code: it confirms (all four
gates, years 2023-2026) or the verdict stays watch with the reason written. `validated` needs A,
B and 120 forward sessions with net t >= 2.0 on all three joined.

Reject if gate 1 fails on both horizons; then INTRA-1 is closed and the result goes to the
website's Fast screens page as the efficiency finding.

## 6. Process

1. Round 1, development only: Claude agent and Codex build the pipeline independently from this
   file; each reports the tuning-window IC per model and hyperparameter, the choice it makes by
   the section 2 rule, and the tuning-window money statistics (seen, not evidence). They must agree
   on the input matrix (hash of the 2016-2018 matrix after standardisation, per year) before the
   choice is accepted.
2. Antigravity reviews both codes for look-ahead (`quant-code-review`), including a corruption test:
   overwrite every bar after t with noise and confirm no input at t changes.
3. Claude writes `HOLDOUT.md` (the exact code commit, model and hyperparameters, data paths),
   commits it, runs holdout A once, writes the result, then holdout B.
4. INTRA-2 (event-local forecasts) is pre-registered separately and does not wait for this result.

## 7. What this test cannot show

A pass on A and B is evidence of a forecast, not of a tradable book: it ignores queue position,
partial fills and the fact that the strongest forecasts cluster at volatile times when the real
cost is above the table's average. The forward window and an execution check (EXEC-1) are needed
before any use.

## Amendments

- **A1 (2026-12-07, before any holdout row was read; `HOLDOUT.md`).** If gates 1 and 4 pass on a
  horizon while gate 2 or 3 fails, INTRA-1 is rejected as a stand-alone sleeve and recorded as a
  forecast-layer candidate; holdout B is then run once to test gates 1 and 4 only. If B confirms,
  the frozen forecast may feed the book's netting and execution timing (never a sleeve with its own
  risk); otherwise it is closed. Data hygiene (weekend filter, fixed half-day list, `days_to_me`
  from the reference roll table) is listed in `HOLDOUT.md`; it changes no input, model or rule.
