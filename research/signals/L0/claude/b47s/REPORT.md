# CLOCKMIN-1 screen S (Claude, `claude-r1-20261210`)

Binding text: card CLOCKMIN-1 of `research/signals/L0/batch_2026-12-10_b47_clockplus.md`. Machine:
the frozen CLOCKWF-1 build `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256
`8a0b623d...`, checked at run time), imported unchanged. Built independently of screen R (b47r not
read). Run: `uv run --locked python research/signals/L0/claude/b47s/run_b47s.py` (a few minutes
with 200 placebos). Aggregates only: no price level, no cost parameter, no trade ledger.

## Rulings (written before any result was computed)

1. **Machine reused unchanged.** Event sessions and release minutes come from the frozen
   `raw_calendars` / `build_clocks`; selection from `select_year` (n >= 30 training events,
   automatic-lag Newey-West t >= 2.5 of the directional net, the net mean > 0 in both halves, one
   cell per clock with the highest training t); sizing from `size_year` (equal risk, one common
   scale per test year, at most one USD 3k DV01 unit per clock); costs from the frozen bases
   (desk-v1 per order for Treasury legs at the frozen size, tick-v1 for the pack); the OPS-1
   footprint from `ops_excluded`; book statistics from `period_stats`; placebo calendars from
   `placebo_clocks`. Only the cells (windows and their prices) and the ledger branch for
   intraday windows are new; the ledger nets orders of the same contract at the same minute
   before cost exactly as the frozen ledger does.
2. **Clocks: the 18 timed clocks.** FOMC statement, FOMC minutes, NFP, CPI, PPI, ECI + import
   prices, ISM manufacturing, ISM services, Conference Board, nominal auctions (2, 3, 5, 7, 10,
   20, 30 years), TIPS auctions, refunding. Month-end, quarter-end and the 15th have no release
   minute and are not used.
3. **Price at minute tau** = close of the last one-minute bar that starts in [tau-15, tau-1]
   (bar timestamps are bar starts, so this price is known at tau). Prices after the release
   never look back past the release-minute bar (the price at T+15 uses bars starting T..T+14).
   The entry of M3 (T+1) is the close of the first bar starting T..T+4 (the first price after
   the release minute, the frozen W3 rule with a 5-minute limit); without one the event is
   invalid.
4. **Windows** (T = release minute, New York time, same session): M1 T-60 to T-1; M2 T-15 to
   T-1; M3 T+1 to T+15; M4 T+15 to T+60; M5 T+60 to E, E = min(T+180, 15:00). M5 is undefined
   for an event with T+60 >= 15:00 (FOMC statements and minutes at 14:00), so those clocks have
   no M5 cell. Only M5 is cut at 15:00, as the card says (M4 of the 2011-2012 14:15 statements
   ends at 15:15; training only). The T-1 price is the frozen W2 end (bars T-16..T-2).
5. **Instruments:** the 12 CLOCKWF-1 instruments. Treasury return in bp per USD 3k DV01 unit =
   (exit - entry) x 100 / DV01 of the previous mark, the frozen formula, on bars of the contract
   held into that session's mark only (others make the event invalid). Pairs 0.5 long / 0.5
   short. Red pack: mean over the four legs held into the session (the frozen leg identities) of
   (exit - entry) / 0.01; all four legs must have both prices.
6. **Cost per event:** one entry and one exit order at the session's per-order cost, pairs 0.5 +
   0.5 per leg, no roll (nothing is held across a mark). Training uses this unnetted cost; the
   book nets before cost.
7. **Walk-forward:** test years 2013-2024; decision period 2019-2024, 2013-2018 information.
   Training for test year Y = valid events of sessions before 1 January Y; an event is traded in
   the year of its session. Events of one cell never overlap (concurrency 1).
8. **Placebo:** 200 fake calendars from the frozen `placebo_clocks` run on all 21 real clocks with
   seed 20261209 + k (the same fake calendars as CLOCKWF-1's placebo); the 18 timed fake clocks
   (fake dates, the year's real release minutes shuffled) go through the same machine.
   Percentile = share of placebo Sharpes below the real one (ties half).
9. **CLOCKWF-1 comparison:** CLOCKWF-1's full book recomputed with the frozen `run_machine`
   (primary lag), test years 2019-2024. Daily correlation over the 2019-2024 sessions. The
   equal-risk sum (deciding) divides each daily book by its own 2019-2024 daily sd and adds them
   (in-sample scaling; Sharpe does not depend on the overall scale). Reported beside it: the
   same with each book scaled by its 2013-2018 sd (past-only weights; CLOCKWF-1 recomputed for
   2013-2018 for that).
10. **Pass (batch rule, 2019-2024):** Sharpe >= 0.7, NW t (lag 10, daily net) >= 2.0, at least 4
    of 6 years positive, placebo percentile > 95, daily correlation with CLOCKWF-1 < 0.5, the
    equal-risk sum's Sharpe > CLOCKWF-1 alone. "Both builds agree" is judged at reconciliation
    with screen R, not here.
11. **Seal:** loading ends 2024-12-31. The frozen readers refuse later rows; the new minute
    query cuts year partitions at 2024 and `session_date <= 2024-12-31`, and the frozen `guard`
    raises on any later row. Test years after 2024 are refused before anything is read.
12. A training lag of 10 (the frozen variant) is reported only, never deciding.

## Results (computed after the rulings above)

Data: 3,640 sessions (first 2010-06, last 2024-12-31); 18 timed clocks, nine release minutes; 1,080
cells defined, 1,067 with events (the FOMC-minutes M5 cells and TN's FOMC-statement M5 cell have
none). ZN valid events: 2,833 in each of M1-M4, 2,608 in M5. Seal: the latest date loaded by every
input is at or before 2024-12-31 (`seal` in `results.json`).

| book, full | Sharpe | NW t (lag 10) | years > 0 | placebo pct (p50 / p95) |
|---|---:|---:|---:|---:|
| 2013-2018 (information) | 0.32 | 0.79 | 3/6 | 82.0 (-0.02 / 0.57) |
| **2019-2024 (decision)** | **0.30** | **0.81** | **4/6** | **70.0 (0.17 / 0.55)** |
| lag-10 variant, 2013-2018 / 2019-2024 | -0.20 / 0.29 | -0.45 / 0.80 | 3/6 / 4/6 | - |

By year (Sharpe): 2013 0.54, 2014 1.43, 2015 -0.60, 2016 2.00, 2017 -1.76, 2018 -0.07, 2019 1.50,
2020 0.57, 2021 1.18, 2022 -0.77, 2023 0.88, 2024 -1.19. Cells held per year: 5-10.

CLOCKWF-1 comparison (CLOCKWF-1 recomputed with the frozen machine, test years 2019-2024: Sharpe
1.05, NW t 2.78; 1.04 in the 2013-2024 run, the difference is late-December 2018 W1 entries):

| | 2019-2024 | 2013-2018 |
|---|---:|---:|
| daily correlation with CLOCKWF-1 | 0.21 | 0.12 |
| equal-risk sum Sharpe (in-sample sd, deciding) | 0.87 (t 2.31) | 0.60 |
| equal-risk sum Sharpe (2013-2018 sd, past-only weights) | 1.00 | - |
| CLOCKWF-1 alone | 1.05 | 0.58 |

Cells held most often (clock-years, 2013-2024, 85 in all): auc_2y/M4/ZN 9, auc_tips/M1/ZF 9,
auc_3y/M1/ZT 8, auc_5y/M1/UB 5, fomc_minutes/M3/ZT 5; then auc_30y/M2/ZF, auc_10y/M3/ZF,
auc_7y/M5/ZF, auc_7y/M5/ZT, ism_svc/M1/ZF, cb_conf/M3/TN 4 each. By window: M1 34, M3 16, M4 16,
M5 13, M2 6. Auction clocks hold 57 of the 85 clock-years; outrights 80 (ZF 29, ZT 26), pairs 5, the pack
never. In 2019-2024 (40 clock-years): auc_3y/M1/ZT 6, auc_tips/M1/ZF 6, fomc_minutes/M3/ZT 4,
cb_conf/M3/TN 4, auc_2y/M4/ZN 4; M1 21, M3 11, M4 4, M5 4, M2 0; 19 of 40 long.

## Verdict (batch rule, 2019-2024)

| gate | value | pass |
|---|---|---|
| Sharpe >= 0.7 | 0.30 | no |
| NW t >= 2.0 | 0.81 | no |
| >= 4 of 6 years positive | 4/6 | yes |
| above placebo p95 | percentile 70 | no |
| correlation with CLOCKWF-1 < 0.5 | 0.21 | yes |
| equal-risk sum > CLOCKWF-1 alone | 0.87 < 1.05 | no |

**CLOCKMIN-1 fails in this build** (four of six gates fail). The minute windows are nearly
uncorrelated with CLOCKWF-1 but carry no edge above random calendars, so adding them at equal
risk dilutes the book. The lag-10 variant agrees. "Both builds agree" awaits screen R.

Notes:
- The placebo median is positive in 2019-2024 (0.17): fake calendars through the same machine
  earn a little. The real calendar sits at the 70th percentile.
- `fake_dates_off_weekday` is 29,800 over 200 calendars (about 149 per calendar). The weekday pools
  run short because every real date of all 21 clocks is excluded, as in CLOCKWF-1's placebo.
- Uncertainty: the price rules in ruling 3 (15-minute look-back, 5-minute forward limit for the
  M3 entry) were chosen by this build; screen R may differ. With liquid one-minute bars they
  touch few events.
