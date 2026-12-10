# L0 batch 44: CLOCKWF-2, more clocks, instruments and windows for the clock book (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of the new cells was computed.
CLOCKWF-1 (batch 42) is the first book here to hold on unseen years (2025-2026 Sharpe 1.25; 2019-2024
1.04). Its Sharpe is about 1; the lever toward 2-3 is breadth. CLOCKWF-2 keeps the frozen machine and
widens what it may choose from.

## The machine (unchanged)

`research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256 `8a0b623d...`): walk-forward by
year, a cell is eligible if its training NW t (automatic lag) of net per event is >= 2.5 and its mean
has the same sign in both halves of training (at least 30 events); at most one cell per clock, the
highest training t; equal risk with one scale a year; netting of same-instrument same-minute orders;
desk-v1 at USD 3k DV01 (tick-v1 for SR3 packs). Only the lists below grow.

## Added clocks (from files on disk or published rules; each build writes its event counts first)

| clock | source |
|---|---|
| bill auctions, short (4-, 6-, 8-week; one clock), 13/26-week (one clock), 52-week | `data/cash/securities/auctions.parquet` (`security_type == bill`), close time from the file or 11:30 |
| FRN auctions | same file (`frn`) |
| TIPS auctions split into 5-, 10- and 30-year (replacing the pooled TIPS clock) | `configs/calendars/treasury_auctions_notes_bonds.csv` |
| weekly initial jobless claims, Thursday 08:30 (Wednesday when Thursday is a federal holiday; the 08:30 BLS days are not excluded) | published DOL rule, built by date |
| first session of the month (untimed) | session calendar |
| FOMC blackout start (second Saturday before the meeting → the next session, untimed) | FOMC calendar and the Fed's blackout rule |
| FOMC statements with a Summary of Economic Projections (a separate clock from non-SEP statements) | `configs/calendars/fomc_dates.csv` / `sep_medians.csv` |
| futures first notice day of the front contract (untimed) | the roll table and CME delivery rules |
| CFTC Commitments of Traders release, Friday 15:30 (next session when moved) | published CFTC rule, built by date |

## Added instruments and windows

- Instruments: SR3/ED white pack (positions 1-4) and green pack (9-12) at tick-v1; flies ZT/ZF/ZN and
  ZF/ZN/ZB (DV01 1:-2:1); the ZN/UB spread (DV01-neutral). TN keeps its 2016-01 start.
- Windows: W0 mark D-5 to mark D-3, W5 mark D+2 to mark D+5 (in addition to W1-W4).

## Pass rule (walk-forward test years 2013-2024; decision on 2019-2024)

1. CLOCKWF-2 book: Sharpe >= 1.2, NW t >= 2.5, at least 5 of 6 years positive, above the 95th
   percentile of 200 fake calendars through the same machine;
2. **incremental:** CLOCKWF-2 Sharpe above CLOCKWF-1's 1.04 on the same years, and the book of cells
   CLOCKWF-1 could not hold (new clocks, instruments or windows) positive on 2019-2024;
3. both builds agree.

No 2025-2026 read: that window is spent for the CLOCKWF family. A pass makes CLOCKWF-2 a forward
ledger beside BOOK-3 (not instead of it), judged on 2027.

## Who screens what

Two Claude agents, each extending the frozen script independently (the machine is shared; the added
clocks, instruments and windows are built separately): G (`claude/b44g/`, `claude-r0-20261209`) and
H (`claude/b44h/`, `claude-r1-20261209`). Seal at 2025-01-01 (the extended scripts must keep the
frozen script's refusal of later years).

## Results

| book, walk-forward | screen | 2013-2018 | 2019-2024 (decision) |
|---|---|---|---|
| CLOCKWF-2 (3,247 cells) | G | Sharpe 0.41, t 1.08, placebo pct 38.5 | **0.81**, t 1.94, 5/6 years, placebo pct 100 |
| CLOCKWF-2 | H | 0.41, t 1.08, placebo pct 47 | **0.85**, t 2.04, 5/6 years, placebo pct 100 |
| CLOCKWF-1 lists through each build's code | G / H | 0.58 / 0.58 | 1.0405 / 1.0405 (exact reproduction) |
| new-only cells | G / H | | 0.36 (pct 44.5) / 0.42 (pct 82.5) |

**Decision (Claude, 2026-12-09): CLOCKWF-2 rejected; both builds agree.** Widening the menu from 972
to 3,247 cells lowers the 2019-2024 Sharpe from 1.04 to 0.81-0.85. The book holds 22-26 cells a year
instead of 11-15; the new cells earn less (new-only Sharpe 0.36-0.42, not above the fake calendars),
and with equal risk they dilute the old winners; the highest training t over three times more cells
also picks more noise. The weekly clocks (claims, bills, COT) leave few free sessions, so their
placebo is degraded. **Lesson:** breadth helps only when the added cells carry information; a menu
widened by plausible clocks is mostly noise for this machine. CLOCKWF-1 stays the candidate (BOOK-3).
Differences between builds (SEP/non-SEP split, 6-week bill as the 42-day CMB, COT backlog dates)
change no conclusion.
