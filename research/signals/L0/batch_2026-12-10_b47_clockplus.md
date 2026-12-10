# L0 batch 47: improving the clock book, and the clock machine on intraday windows (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed. The
owner asked to keep iterating (2026-12-10). CLOCKWF-1 is the only book that held on unseen years
(2025-2026 Sharpe 1.25); its capacity study (`research/book/clockwf1_capacity/REPORT.md`) found it
limited by noise, not cost: 0.73 bp gross an event against an event sd of 6.2 bp. Widening its menu
added noise (batch 44). This batch tries to cut the noise, and tests one new footprint.

All three cards use the frozen machine `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`
(sha256 `8a0b623d...`) unchanged except where the card says. Walk-forward test years 2013-2024;
2025-2026 is spent for the clock family and is not read (CLOCKMIN-1 included: its windows lie inside
CLOCKWF-1's W2-W3 spans). Seal at 2025-01-01. desk-v1 / tick-v1, never printed.

## Cards

**CLOCKVOL-1: inverse-volatility event sizing.** Same cells chosen each year as CLOCKWF-1. Each
event's position is multiplied by v_ref / v_t, where v_t is the trailing 63-session standard
deviation of the instrument's daily 15:00-to-15:00 net change known at the entry mark, and v_ref
the same quantity's median over the cell's training events (so the average size is unchanged);
capped at 2x. Costs at the scaled size.

**CLOCKENS-1: an ensemble of machines.** 21 machines = training NW lag in {0, 2, 4, automatic, 6, 8,
10} x training t threshold in {2.0, 2.5, 3.0}; each runs the frozen walk-forward; the book is the
equal-weight average of the 21 daily books (each machine at the frozen scale), netted before cost.

**CLOCKMIN-1: the clock machine on intraday minute windows.** Timed clocks only (FOMC statement,
FOMC minutes, NFP, CPI, PPI, ECI/import, ISM manufacturing, ISM services, Conference Board,
nominal and TIPS auctions, refunding), CLOCKWF-1's event dates and release minutes. Windows: M1
T-60 to T-1 minute; M2 T-15 to T-1; M3 T+1 to T+15; M4 T+15 to T+60; M5 T+60 to T+180 (cut at
the 15:00 mark). The 12 instruments of CLOCKWF-1; one-minute bar closes; the same machine
(eligibility, one cell per clock, equal risk, netting).

## Pass rules

- **CLOCKVOL-1 and CLOCKENS-1** (both are changes to a book already judged, so they must improve it
  in both periods, not one): Sharpe at least CLOCKWF-1 + 0.15 on 2019-2024 (CLOCKWF-1 1.04) **and**
  at least CLOCKWF-1 + 0.10 on 2013-2018 (CLOCKWF-1 0.58), NW t >= 2.5 on 2019-2024, both builds agree.
  A pass replaces nothing by itself: it becomes a reported variant of BOOK-3's forward ledger.
- **CLOCKMIN-1**: 2019-2024 Sharpe >= 0.7, NW t >= 2.0, at least 4 of 6 years positive, above the
  95th percentile of 200 fake calendars, daily correlation with CLOCKWF-1 below 0.5, the equal-risk
  sum with CLOCKWF-1 above CLOCKWF-1 alone, both builds agree. A pass makes it a forward-ledger
  candidate beside BOOK-3 (no historical holdout is left for it).

## Who screens what

- CLOCKVOL-1 and CLOCKENS-1: P (`claude/b47p/`, `claude-r0-20261210`) and Q (`claude/b47q/`, `claude-r1-20261210`).
- CLOCKMIN-1: R (`claude/b47r/`, `claude-r0-20261210`) and S (`claude/b47s/`, `claude-r1-20261210`).

## Results

| book | screen | 2013-2018 Sharpe (t) | 2019-2024 Sharpe (t), years positive |
|---|---|---|---|
| CLOCKWF-1 (reference, reproduced exactly) | P, Q | 0.58 (1.59) | 1.04 (2.75), 6/6 |
| CLOCKVOL-1 | P, Q | 0.70 (1.94) | 0.99 (2.36), 6/6 |
| CLOCKENS-1 | P, Q | 0.51 (1.38) | 0.82 (2.21), 5/6 |
| CLOCKMIN-1 | R, S | 0.32 (0.79), placebo pct 82 | 0.30 (0.81), 4/6, placebo pct 70 |

CLOCKMIN-1: daily correlation with CLOCKWF-1 0.21; the equal-risk sum 0.87, below CLOCKWF-1 alone
(1.05 on test years 2019-2024). Most-held minute cells: auctions (2-year M4 ZN, TIPS M1 ZF,
3-year M1 ZT); the hour before the event (M1) is the most used window.

**Decision (Claude, 2026-12-10): all three rejected; the builds agree to the reported digits.**
- CLOCKVOL-1 lifts 2013-2018 (+0.12) but lowers 2019-2024 (-0.05): sizing by recent volatility does
  not cut the book's noise where it matters.
- CLOCKENS-1 is worse in both periods: the long-lag members (lag 8-10, 2019-2024 Sharpe 0.21-0.47)
  drag the average, and no member beats the frozen setting. The frozen machine is not an unlucky
  draw from a better family; it sits near the top of it.
- CLOCKMIN-1 finds nothing beyond fake calendars at minute horizons around the same events, and
  costs take about 56% of its gross. The clock information is at the session horizon, not inside
  the event hour.
