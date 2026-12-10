# L0 batch 50 screen L (Claude): TVRP-1

Binding: `research/signals/L0/batch_2026-12-10_b50_advisers2.md` (card TVRP-1 and its "Common
rules"), which keep the "Common rules" of `batch_2026-12-08_b31_clocks.md`. Run id
`claude-r1-20261210`, cost `desk-v1` at USD 3k DV01 per order (`ustalpha.eval.desk_cost`,
parameters never printed), stress one tick per side plus USD 1.25 per contract per side. Code
`run_b50l.py`, tests `test_run_b50l.py`. Windows: development 2012-01-01..2018-12-31 (HAR first fit
on 2010-06..2011-12), validation 2019-2022, recent 2023-2024, read in one run and reported apart.
Nothing dated 2025-01-01 or later is read. Built independently: screen K (`claude/b50k/`) was not
read. Readers, 15:00 marks, ledger, statistics and the CLOCKWF-1 book are copied from screen H of
batch 49b (`claude/b49h/run_b49h.py`, a different card); everything on implied vol, realised
variance, HAR and the VRP is new.

## Rulings (written before any return was computed)

The card and the batch files are silent on these points. Each ruling was fixed before the first run.

1. **Seal.** The default run reads session dates up to 2024-12-31 only: bar and IV partitions after
   2024 are never opened, every reader filters on the session (or trade) date before use, IV rows
   whose `available_at` falls on 2025-01-01 or later are dropped inside the query, and a guard
   raises on a later row and records the latest date loaded per input. `--post-pass-read` (the
   card's single frozen read after a pass) loads to 2026-11-30 and reports 2025-01-01..2026-11-30
   and each of 2025 and 2026 in a separate file. It is refused unless the sealed `results.json`
   records an H1 pass (L0 pass, batch 16 admission and recent net > 0) and no post-pass file
   exists; it was not run.
2. **Session calendar.** Sessions = dates with a 15:00 mark of the ZN front contract (as
   screen H). "Previous 252 sessions", the HAR lags and "the next 22 sessions" count sessions of
   this calendar. A week = an ISO calendar week; "each Friday at 15:00 (or the week's last
   session)" = the last calendar session of each ISO week.
3. **Marks, contracts, rolls, units** (screen H rulings 3-5). Mark = close of the last 1-minute bar
   starting 14:00-14:59 New York of the contract; the traded contract of session d is `front_id`
   of `ref/v1/rolls_volume.parquet` for d; a front change while a position is held closes the old
   contract and opens the new one on that session (|x_old| + |x_new| orders), so no return spans
   two contracts. P&L in bp of yield per USD 3k DV01 unit: x times (price change, points) times
   100 / `dv01_bp` (GSW synthetic CTD, curve dated before the session) of the decision session.
4. **Realised variance (RV).** Daily RV of session d = sum of squared 5-minute log returns of the
   ZN front contract of d from 08:20 to 15:00 New York (80 intervals). The price at the end of
   interval k (08:20 + 5k to 08:25 + 5k) = close of the last 1-minute bar starting in it; the
   reference price at 08:20 = close of the last bar starting 08:00-08:19. An interval without a
   bar carries the previous price (its move lands in the next interval with a bar). RV is missing
   when the reference price is missing, when fewer than 40 intervals are spanned (from 08:20 to
   the last interval with a bar), or when fewer than half of the spanned intervals have a bar; a
   session spanning fewer than 80 intervals (early close) is scaled by 80 / spanned. RV uses only
   bars up to 15:00 of d (known at the mark).
5. **HAR.** Features at session t: RV_d = RV_t, RV_w = mean of RV_{t-4..t}, RV_m = mean of
   RV_{t-21..t} (at least 4 of 5 and 18 of 22 present; RV_t must be present). Target y_t = mean of
   RV_{t+1..t+22} (at least 18 of 22 present). OLS of y on (1, RV_d, RV_w, RV_m) in levels. The fit
   used in year Y (Y = 2012..2024) is estimated in January of Y on every row t from 2010-06-07 on
   whose target window ends on a session before Y-01-01 (so its last target is known before the
   fit); the 2012 fit therefore uses 2010-06..2011-12. Forecast of the next 22 sessions' variance,
   annualised = 252 x (fitted y_t) (the "mean daily variance" scaled to a year, the same scale as
   the squared annualised IV).
6. **Implied vol.** IV_t = `atm_iv_ann` of the 30-day row (`target_days` = 30) of
   `features/v1/zn_option_iv/constant_maturity`: the panel's own constant-maturity interpolation
   (linear in total variance T x IV^2 between the nearest valid ATM expiries on each side of 30
   days, divided by 30 days, square root; an exact tenor uses its observed IV). The row used at
   session t is the latest valuation with `available_at` at or before 15:00 New York of t
   (`available_at` is 17:00 UTC the next calendar day, so normally the previous session's
   valuation). If that valuation's 30-day IV is missing, the latest earlier valuation with a finite
   30-day IV is used if its trade date is at most 7 calendar days before t (counted); otherwise IV
   is missing. No other interpolation.
7. **VRP and z.** VRP_t = IV_t^2 - (rule 5 forecast at t), annualised variance (decimal squared).
   RV is the 08:20-15:00 day session only (no overnight), so VRP has a positive level offset; the
   rolling z removes it. VRP for sessions in 2011 (needed only as z history for 2012 decisions)
   uses the 2012 fit, which is known in January 2012 before any trade; VRP of sessions in year Y
   >= 2012 uses the fit of Y. Every input of a decision at t is known at t. z_t = (VRP_t - mean of
   VRP over the previous 252 sessions t-252..t-1) / their sd (ddof 1), with at least 200 of the 252
   present; otherwise z is missing.
8. **Positions.** Decisions start at the first week-end session of 2012. H1: at each week-end
   session x = clip(z, -2, 2) / 2 units of USD 3k DV01 in the ZN front, held to the next week-end
   session's mark; a missing z gives x = 0 for that week. S1: x = sign(z) (1 unit) if |z| > 1,
   else 0, weekly. S2: ZF leg +x and ZB leg -x with x as H1 (z > 0: steepener, long ZF short ZB),
   each leg USD 3k DV01 per unit (DV01-neutral at the decision session's dv01). S3: H1's sizing
   decided every session. Diagnostic **D1** = H1 with fills at the mark itself (zero latency); it
   never decides and is not in Holm.
9. **Fills, latency and booking** (screen H ruling 7). x_t uses data up to the 15:00 mark of t.
   Every change fills at the close of the contract's first 1-minute bar starting in [15:00, 15:15)
   of session t (with no such bar, at the mark; counted). The P&L of session t + 1 = x_t (M_{t+1} -
   M_t) on the contract held minus, for each change D made on t, D (fill_t - M_t); the orders and
   stress of the changes made on t are booked on t + 1. A position needs marks of its contract on t
   and t + 1, otherwise it is 0 for that session (counted). The calendar's last session is flat:
   a position held into it is closed at its own mark, with the orders booked on that session
   (amended before any return was seen: the first run stopped on this case before writing output).
   There is one continuous run 2012-2024; a position held across a window edge books each
   session's P&L in the window of that session.
10. **Costs.** A change of size u units in a contract costs u desk-v1 orders at USD 3k DV01
    (`order_cost_bp(3)` x u; "cost per unit of position change"), each leg of S2 separately.
    "Gross >= 3x the round trip" = total gross / total desk-v1 cost >= 3 (gross per round trip =
    2 x gross / turnover against two orders). Stress = one tick (ZN 1/64, ZF 1/128, ZB 1/32) plus
    USD 1.25 per contract per side per unit of change, in place of desk-v1.
11. **Per-window metrics.** Daily series = the ledger of every calendar session in the window
    (flat = 0). Weeks = ISO weeks with a session in the window; active weeks = weeks with a
    non-zero position on any session. Reported: weeks, active weeks, mean |x| over sessions (S2:
    per leg), turnover (sum |change| over legs, units), gross and net bp per week (total / weeks)
    and per session, gross and net bp per unit of turnover, gross per round trip, gross / cost,
    floored t of daily net, gross and stress net, Sharpe, mean without the five best days, the
    largest calendar-year share of net, net by year.
12. **Statistics.** Floored daily t = mean / max(iid, Newey-West lag 10, lag 21 SE) of the daily
    net series. Sharpe = daily mean / sd x sqrt(252).
13. **L0 gates (development 2012-2018).** Floored t >= 2; summed net > 0 in at least 2 of the
    sub-periods 2012-14, 2015-16, 2017-18 (the batch 31 thirds 2010-12 / 2013-15 / 2016-18 do not
    fit a 2012 start); gross >= 3x round trip (ruling 10); validation MDE <= development mean net
    per session, MDE = 2 x (development floored SE x sqrt(n_dev)) / sqrt(four years of sessions at
    the development rate). Power: fewer than 100 active development weeks = underpowered (cannot
    pass).
14. **Batch 16 admission + recent** (screen H ruling 13). Net > 0 in development and validation;
    development floored t >= 1; mean without the five best days > 0 in development and validation;
    no calendar year above 40% of development net or 60% of validation net; daily correlation with
    CLOCKWF-1's 2019-2024 book below 0.3; and recent net > 0.
15. **CLOCKWF-1 book.** The frozen `b42_recon/clockwf1_frozen.py` (sha256 checked) is imported
    unchanged and run with test years 2019-2024, primary training lag, full book; correlation =
    Pearson of its daily net with the arm's daily net on its 2019-2024 sessions (arm missing = 0).
16. **Holm.** Over H1, S1, S2 and S3, two-sided normal p of the floored daily t, per window. H1
    alone decides.
17. **IC.** For each window: at every week-end decision session in the window (from 2012) with a
    finite z, the next-week ZN return = the sum of the daily same-contract long returns (bp per
    3k unit, mark to mark, front of each session, rolls as rule 3, no fills or costs) from the
    decision mark to the next week-end mark (all components present). IC = Spearman rank
    correlation of z with that return (Pearson also reported), with t = IC x sqrt(n - 2) /
    sqrt(1 - IC^2) on the non-overlapping weeks. Descriptive; it decides nothing.

## Results

Calendar: 3,640 sessions (2010-06-08..2024-12-31); decisions from the first week-end of 2012.
Seal record: every input's latest date loaded is 2024-12-31 (IV trade dates to 2024-12-30;
`results.json`). RV, IV, VRP and z are present on every development, validation and recent
session; 100 of 3,640 sessions used the IV fallback of ruling 6 (the latest 30-day IV missing), none
missing. 13.6% of 30-day IV rows interpolate between expiries on different futures (panel flag,
kept). HAR fits: 355 training rows in 2012 (in-sample R^2 0.14), 604-3,351 in 2013-2024 (R^2
0.26-0.49); each fit's last target session is the last session of the previous year. VRP > 0 on
86% / 89% / 99.6% of sessions (development / validation / recent; the day-session RV sits below
IV^2). CLOCKWF-1 2019-2024 book recomputed with the frozen functions: Sharpe 1.05 on 1,498 sessions.

bp of yield per USD 3k DV01 unit (S2: per leg); turnover in units over legs; t = floored daily t of
net; gross/RT = total gross / total desk-v1 cost; stress = one tick + fees per side per unit.

| arm | window | weeks (active) | mean abs x | turnover | gross/wk | net/wk | gross/turn | net/turn | gross/RT trip | gross/RT | t | stress net/wk | stress t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 366 (366) | 0.39 | 111.7 | -0.086 | -0.095 | -0.28 | -0.31 | -0.56 | -10.4 | -0.36 | -0.152 | -0.59 |
| H1 | validation | 209 (209) | 0.40 | 67.5 | 0.283 | 0.274 | 0.88 | 0.85 | 1.75 | 32.2 | 0.46 | 0.212 | 0.35 |
| H1 | recent | 105 (105) | 0.39 | 37.1 | 1.274 | 1.264 | 3.61 | 3.58 | 7.22 | 132.9 | 1.83 | 1.180 | 1.71 |
| S1 (abs z > 1) | development | 366 (172) | 0.34 | 111.0 | -0.352 | -0.360 | -1.16 | -1.19 | -2.32 | -42.7 | -1.17 | -0.417 | -1.35 |
| S1 | validation | 209 (94) | 0.34 | 63.0 | 0.337 | 0.328 | 1.12 | 1.09 | 2.23 | 41.1 | 0.49 | 0.271 | 0.41 |
| S1 | recent | 105 (47) | 0.28 | 38.0 | 1.155 | 1.145 | 3.19 | 3.16 | 6.38 | 117.5 | 1.42 | 1.058 | 1.31 |
| S2 (ZF-ZB steepener) | development | 366 (366) | 0.39 | 223.1 | 0.040 | 0.029 | 0.06 | 0.05 | 0.13 | 3.8 | 0.21 | -0.072 | -0.51 |
| S2 | validation | 209 (209) | 0.40 | 135.0 | 0.108 | 0.097 | 0.17 | 0.15 | 0.33 | 9.7 | 0.30 | -0.008 | -0.02 |
| S2 | recent | 105 (105) | 0.39 | 74.3 | 0.108 | 0.095 | 0.15 | 0.13 | 0.30 | 8.8 | 0.27 | -0.059 | -0.17 |
| S3 (daily) | development | 366 (366) | 0.40 | 258.4 | -0.142 | -0.161 | -0.20 | -0.23 | -0.40 | -7.4 | -0.58 | -0.295 | -1.06 |
| S3 | validation | 209 (209) | 0.41 | 141.3 | -0.060 | -0.079 | -0.09 | -0.12 | -0.18 | -3.3 | -0.13 | -0.207 | -0.34 |
| S3 | recent | 105 (105) | 0.38 | 83.2 | 0.930 | 0.908 | 1.17 | 1.15 | 2.35 | 43.2 | 1.15 | 0.718 | 0.91 |
| D1 (fill at mark) | development | 366 (366) | 0.39 | 111.7 | -0.093 | -0.101 | -0.31 | -0.33 | -0.61 | -11.2 | -0.39 | -0.159 | -0.61 |
| D1 | validation | 209 (209) | 0.40 | 67.5 | 0.289 | 0.280 | 0.89 | 0.87 | 1.79 | 32.9 | 0.47 | 0.218 | 0.36 |
| D1 | recent | 105 (105) | 0.39 | 37.1 | 1.265 | 1.255 | 3.58 | 3.56 | 7.17 | 131.9 | 1.82 | 1.170 | 1.70 |

Daily Sharpe (net): H1 -0.14 / 0.23 / 1.30 (development / validation / recent); S1 -0.44 / 0.25 /
1.01; S2 0.08 / 0.15 / 0.19; S3 -0.22 / -0.06 / 0.88.

- **Sub-periods** (summed development net, bp): H1 2012-14 -53.1, 2015-16 +0.5, 2017-18 +18.0 (2
  of 3, the only arm that passes this gate); S1 -89.2, -37.4, -5.2; S2 -0.7, -0.2, +11.6; S3 -50.8,
  -19.3, +11.3. H1 by year: 2012 -20.3, 2013 +4.3, 2014 -37.1, 2015 +31.4, 2016 -30.9, 2017 -7.8,
  2018 +25.8; validation 2019 +37.5, 2020 +59.3, 2021 +42.2, 2022 -81.7; recent 2023 +106.5, 2024
  +26.3.
- **Recent is one direction.** H1's recent gross is +129.6 from short-bond days and +3.2 from long
  days: z was mostly below its mean (recent mean z -0.38) and those low-premium weeks were followed
  by bond losses, in the card's direction, but 2023 alone gives 80% of recent net. In development
  both sides lose (short days -21.6, long days -12.5).
- **L0: fail** in every arm. H1: floored t -0.36 (needs 2), gross/RT -10.4 (needs 3), validation
  MDE 0.144 bp/day above the development mean (negative); sub-periods 2 of 3 pass. 366 active
  development weeks, so not underpowered.
- **Batch 16 admission: fail** in every arm (H1: development net < 0, development t < 1, mean
  without the five best days < 0 in both samples, validation year share 104% from 2019-2021 against
  a 2022 loss). S2 is the only arm with development and validation net > 0, but t 0.21 and 0.30.
- **Recent net > 0:** yes in every arm (H1 +1.26 bp/week, t 1.83), which cannot rescue a card that
  fails development.
- **One-tick stress:** H1 and S3 lose in development under stress; S2 loses in every window.
- **CLOCKWF-1 daily correlation 2019-2024:** H1 0.09, S1 0.12, S2 0.17, S3 0.12, D1 0.09 (all below
  0.3).
- **Holm** (H1, S1, S2, S3), adjusted p: development 1.00 / 0.97 / 1.00 / 1.00; validation 1.00
  for all; recent 0.27 / 0.47 / 0.78 / 0.50. Nothing survives.
- **IC of z with the next-week ZN return** (Spearman, Pearson; non-overlapping weeks): development
  0.03 (t 0.52), -0.00 (n 365); validation 0.04 (t 0.52), 0.06 (n 209); recent 0.15 (t 1.52), 0.13
  (n 104). No window is significant.
- The zero-latency fill (D1) changes no number by more than 0.01 bp per week and no verdict.

## Verdict

TVRP-1 **fails L0** (H1 net -0.09 bp per week, floored t -0.36 in 2012-2018; gross below the cost
of trading it) and **fails batch 16 admission** in every arm. The variance premium as built here
(30-day ZN ATM implied variance minus a HAR forecast of day-session realised variance, z-scored on
252 sessions) has no weekly predictive power for ZN in development or validation (rank IC 0.03 and
0.04); the 2023-2024 gain (rank IC 0.15, t 1.5) comes from short-bond weeks, mostly in 2023. No
secondary survives Holm; the 5s30s expression (S2) is flat after costs and negative under stress.
The card does not reach the post-pass read; `--post-pass-read` exists, is refused without a
recorded pass, and was not run.
