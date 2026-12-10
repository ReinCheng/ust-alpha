# L0 batch 49b screen H (Claude): REBALDR-1

Binding: `research/signals/L0/batch_2026-12-10_b49b_rebaldr.md` (card REBALDR-1), which keeps the
REBALTH-1 weight tracker of `batch_2026-12-10_b49_advisers.md` and the "Common rules" of
`batch_2026-12-08_b31_clocks.md`. Run id `claude-r1-20261210`, cost `desk-v1` at USD 3k DV01 per
order (`ustalpha.eval.desk_cost`, parameters never printed), stress one tick per side plus USD 1.25
per contract per side. Code `run_b49h.py` (built from screen F, `claude/b49f/`: readers, 15:00 marks,
calendar, tracker returns, statistics and the CLOCKWF-1 book are copied unchanged), tests
`test_run_b49h.py`. Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent
2023-2024, read in one run and reported apart. Nothing dated 2025-01-01 or later is read. Built
without reading screen G or screen E.

## Rulings (written before any return was computed)

The card and the batch files are silent on these points. Each ruling was fixed before the first run.
Rulings 1-5 and 14 are screen F's rulings 1-5 and 11, unchanged.

1. **Seal.** The default run reads session dates up to 2024-12-31 only: partitions after 2024 are
   never opened, every reader filters on `session_date` before use, and a guard raises on a later
   row and records the latest date loaded. `--post-pass-read` (the card's single frozen read after
   a pass) loads to 2026-11-30 and reports 2025-01-01..2026-11-30 and each of 2025 and 2026, in a
   separate file. It is refused unless the sealed `results.json` records an H1 pass (L0 pass, batch
   16 admission and recent net > 0) and no post-pass file exists; it was not run.
2. **Session calendar.** Sessions = dates with a 15:00 mark of the ZN front contract. "The last
   session of the month" and "the last three sessions of the month" count sessions of this calendar.
3. **Marks.** The 15:00 mark of a contract on session d = the close of its last 1-minute bar
   starting 14:00-14:59 New York on that session date (last trade before 15:00).
4. **Contracts and rolls.** The traded contract for the position decided on session d is
   `front_id` of `ref/v1/rolls_volume.parquet` for d (chosen on the previous session's volume).
   When the front changes while a position is held, the old contract is closed and the new one
   opened on that session: a roll is a change of position in each contract (|x_old| + |x_new|
   orders), so no return spans two contracts. ES (an input only) uses its own front the same way.
5. **Units.** P&L in bp of yield per USD 3k DV01 unit: x x (price change, points) x 100 /
   `dv01_bp`, with `dv01_bp` from `ustalpha.risk.dv01.futures_dv01_bp_series` (GSW synthetic CTD,
   curve dated before the session) of the decision session. Re-sizing the contract count when the
   dv01 drifts with x unchanged is not traded and not charged.
6. **Costs.** A change of position of size u units in a contract costs u desk-v1 orders at USD 3k
   DV01 (`order_cost_bp(3)` x u, the card's "a change of size u costs u orders"), also for u < 1 or
   u > 1. "Gross >= 3x the round trip per unit of turnover" = total gross / total desk-v1 cost >= 3
   (gross per round trip = 2 x gross / turnover, against a round trip of two orders).
7. **Fills, latency and booking.** w_t and x_t use the 15:00 marks of session t (data up to the
   mark). Hard rule 1 (targets start one bar after the signal) puts the fill of every change at the
   close of the contract's first bar starting in [15:00, 15:15) of session t (as screen F ruling
   15); with no such bar the change fills at the mark (counted). The P&L of session t + 1 = x_t
   (M_{t+1} - M_t) on the contract held minus, for each change Δ made on session t, Δ (fill_t -
   M_t); the orders and stress of the changes made on session t are booked on session t + 1 too.
   Diagnostic **D1** fills at the mark itself (the card's literal "15:00 mark to the next 15:00
   mark", zero latency); it never decides. A position needs a mark of its contract on sessions t
   and t + 1; otherwise it is set to 0 for that session (counted). The calendar's last session is
   always flat.
8. **Tracker.** R_ES and R_ZN on session d = the same-contract (front of d) price return from the
   previous calendar session's mark to the mark of d. w starts at 0.60 on the first session; each
   session w <- w(1 + R_ES) / (w(1 + R_ES) + (1 - w)(1 + R_ZN)); a missing mark (either root)
   leaves w unchanged for that session (counted); after the update on the last session of each
   month w is reset to 0.60. No other reset. x_t = clip((w_t - 0.60) / 0.02, -1, 1) (S2 unclipped),
   x_t = 0 when t is among the last three sessions of its month. The tracker is ES/ZN in every arm.
9. **Stress.** Stress net = gross minus, per unit of change, one tick (ZN 1/64, ZB 1/32) plus USD
   1.25 per contract, at the decision session's dv01 (in place of desk-v1, as screen F).
10. **Windows and metrics.** A window's daily series = the ledger of every calendar session in the
    window (flat sessions 0). Positions cannot cross a window edge: the last three sessions of
    December are flat, so the last change of a year is booked in December. Per window: sessions,
    active days (sessions with x != 0), active months, mean |x| over all sessions and over active
    days, share of sessions at the clip, turnover (sum |change|, units) total and per year, gross
    and net bp per session, gross and net bp per unit of turnover, gross per round trip, gross /
    cost, floored t of net, gross and stress net, Sharpe, mean without the five best days, the
    largest calendar-year share of net, gross from long and from short days, net by year.
11. **Statistics.** Floored daily t = mean / max(iid, Newey-West lag 10, lag 21 SE) of the daily
    net series (batch 31 ruling 20). Sharpe = daily mean / sd x sqrt(252).
12. **L0 gates (development).** Floored t >= 2; summed net > 0 in at least 2 of the sub-periods
    2010-12, 2013-15, 2016-18 (by session year); gross >= 3x round trip (ruling 6); validation MDE
    <= development mean net per session, MDE = 2 x (development floored SE x sqrt(n_dev)) /
    sqrt(four years of sessions at the development rate). Power count: the tracker restarts every
    month, so independent episodes = months with an active position; fewer than 100 development
    active months = underpowered (cannot pass).
13. **Batch 16 admission + recent.** Net > 0 in development and validation; development floored t
    >= 1; daily mean without the five best days > 0 in development and validation; no calendar year
    above 40% of development net or 60% of validation net; daily correlation with CLOCKWF-1's
    2019-2024 book below 0.3; recent net > 0.
14. **CLOCKWF-1 book.** The frozen module `b42_recon/clockwf1_frozen.py` (sha256 checked) is
    imported unchanged and run with test years 2019-2024, primary training lag, full book.
    Correlation = Pearson of its daily net with the arm's daily net on its 2019-2024 sessions.
15. **Holm.** Over H1, S1 (ZB) and S2 (unclipped), two-sided normal p of the floored daily t, per
    window. H1 alone decides; D1 is reported and logged, never in Holm.

## Results

Sessions: 3,640 (2010-06-08..2024-12-31); 3,115 open (not among a month's last three), 3,109 with a
non-zero position. Seal record: every input's latest date loaded is 2024-12-31 (`results.json`).
Tracker: 27 sessions with a missing mark (ruling 8); on open sessions |w - 0.60| has median 0.45%
and 95th percentile 1.69%, and only 3.1% of open sessions are beyond the 2% band (at the clip). No
position was ever held across a roll (the volume rolls fall in the flat last three sessions), no
position was set flat for a missing mark, and every change had a first bar after the mark.
CLOCKWF-1 2019-2024 book recomputed with the frozen functions: Sharpe 1.05 on 1,498 sessions.

Per session: bp of yield per USD 3k DV01 unit, all sessions of the window (flat = 0). Turnover in
units of 3k DV01. t = floored daily t of net. Gross/RT = total gross / total desk-v1 cost.

| arm | window | active days | mean abs x | turnover (per yr) | gross/day | net/day | gross/turn | net/turn | gross/RT trip | gross/RT | t | stress net/day | stress t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 1,829 | 0.24 | 198 (23) | 0.045 | 0.042 | 0.48 | 0.45 | 0.96 | 17.7 | 0.96 | 0.025 | 0.56 |
| H1 | validation | 855 | 0.30 | 112 (28) | 0.019 | 0.016 | 0.17 | 0.15 | 0.35 | 6.4 | 0.18 | -0.005 | -0.05 |
| H1 | recent | 425 | 0.21 | 41 (20) | -0.001 | -0.004 | -0.02 | -0.04 | -0.03 | -0.6 | -0.04 | -0.023 | -0.23 |
| S1 (ZB) | development | 1,829 | 0.24 | 198 (23) | 0.036 | 0.034 | 0.39 | 0.37 | 0.77 | 26.3 | 0.79 | 0.019 | 0.43 |
| S1 | validation | 855 | 0.30 | 112 (28) | 0.022 | 0.020 | 0.19 | 0.18 | 0.39 | 13.1 | 0.23 | 0.004 | 0.04 |
| S1 | recent | 425 | 0.21 | 41 (20) | 0.037 | 0.036 | 0.46 | 0.44 | 0.91 | 30.9 | 0.41 | 0.017 | 0.20 |
| S2 (unclipped) | development | 1,829 | 0.25 | 210 (25) | 0.047 | 0.045 | 0.48 | 0.46 | 0.97 | 17.8 | 0.90 | 0.026 | 0.53 |
| S2 | validation | 855 | 0.33 | 125 (31) | 0.022 | 0.019 | 0.18 | 0.15 | 0.36 | 6.6 | 0.11 | -0.004 | -0.02 |
| S2 | recent | 425 | 0.21 | 41 (20) | 0.001 | -0.001 | 0.01 | -0.01 | 0.02 | 0.5 | -0.01 | -0.021 | -0.21 |
| D1 (fill at the mark) | development | 1,829 | 0.24 | 198 (23) | 0.047 | 0.045 | 0.51 | 0.48 | 1.02 | 18.8 | 1.02 | 0.027 | 0.62 |
| D1 | validation | 855 | 0.30 | 112 (28) | 0.022 | 0.019 | 0.20 | 0.17 | 0.40 | 7.3 | 0.21 | -0.002 | -0.02 |
| D1 | recent | 425 | 0.21 | 41 (20) | 0.004 | 0.002 | 0.05 | 0.02 | 0.09 | 1.7 | 0.01 | -0.018 | -0.18 |

Daily Sharpe (net): H1 0.33 / 0.09 / -0.03 (development / validation / recent); S1 0.27 / 0.11 /
0.29; S2 0.31 / 0.05 / -0.01.

- **Sub-periods** (summed development net, bp): H1 2010-12 +76.9, 2013-15 +53.5, 2016-18 -40.4
  (2 of 3); S1 +31.7, +74.7, -32.6; S2 +79.6, +61.4, -45.1. The edge is in 2010-2015 only; 2016
  and 2018 lose in every arm. Long-bond days carry it (H1 development gross +86.3 from 1,107 long
  days, +14.7 from 722 short days); in 2023-2024 the long days lose (-17.4) and the short days earn.
- **Validation** is one year: 2020 alone gives H1 +24.9 of +16.3 total (share 153%); 2019, 2021 and
  2022 together are negative. Recent: 2023 +14.8, 2024 -16.6.
- **L0: fail** in every arm: floored t below 2 (H1 0.96) and validation MDE 0.128 bp/day above the
  development mean 0.042. Sub-periods (2 of 3) and gross/RT (17.7) pass; 103 active development
  months, so not underpowered by ruling 12.
- **Batch 16 admission: fail** in every arm. H1 fails development t >= 1, validation mean without
  the five best days (-0.072) and the validation year share (153%); S1 also fails the development
  year share (2015, 66%); S2 as H1.
- **Recent net > 0:** H1 no (-0.004 bp/day), S1 yes (+0.036), S2 no (-0.001).
- **One-tick stress:** validation and recent stress net are at or below zero for H1 and S2.
- **CLOCKWF-1 daily correlation 2019-2024:** H1 0.07, S1 0.10, S2 0.06, D1 0.07 (all below 0.3).
- **Holm** (H1, S1, S2): adjusted p = 1.00 in every window. Nothing survives.
- The zero-latency fill (D1) adds about 0.003 bp/day and changes no verdict.

## Verdict

REBALDR-1 **fails L0** (H1 floored t 0.96 in development, validation MDE above the development
mean) and **fails batch 16 admission**; H1 loses money in 2023-2024 (-0.004 bp/day, t -0.04). The
continuous position trades on 85% of sessions but holds a mean of only 0.24 units, because the
month-end reset keeps w within about 0.5% of 0.60 on a typical day; the daily signal is a scaled
copy of REBALTH-1's rare triggers plus noise, and its development edge (2010-2015, long-bond days)
does not persist into 2016-2024. No secondary survives Holm. The card does not reach the post-pass
read; `--post-pass-read` exists, is refused without a recorded pass, and was not run.
