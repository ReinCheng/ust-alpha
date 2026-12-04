# Brief: COMBO-1 trade-level replay (Codex, 2026-12-04)

Read `AGENTS.md`, `CONTRIBUTING.md` and `research/signals/PROCESS.md` (sections 4, 5, 8 and 9 bind
this task). Context: `research/signals/COMBO-1/panel_report.md` (your panel), and Claude's
`research/signals/COMBO-1/claude/REPORT.md`, `book.py`, `book.json` (the cap book). The cap book's
numbers are now the *historical combination baseline*. An architecture review found three gaps; this
task closes them so the book can be recomputed from inputs known at the time, trade by trade and
day by day.

## The three gaps

1. **Exit-date booking.** `src/ustalpha/combo/panel.py` books a whole trade's P&L on its exit
   session. Multi-day holds (FOMC-1 H1, EOM-1) therefore move their daily variance to the exit day,
   which changes daily volatility, correlations, Sharpe and drawdown.
2. **Ex-post sizing.** `book.py` sizes calendar trades from the largest number of calendar
   positions *active* during the hold, read from the panel's aligned `active` flags. The size must
   instead come from the schedule known before entry (FOMC dates and month ends are published in
   advance), and a replay must then verify the real gross DV01 after every open, close and roll.
3. **Average delay shift.** OFI-1b's one-minute-late case subtracts each window's average change
   per trade. It must be replayed trade by trade on the subset the cap book keeps.

## What to build

1. **Trade log per sleeve** (FOMC-1 H1, EOM-1, OFI-1b; frozen rules as in their `FINAL.md` and
   the panel builder): one row per fill with rule ID, decision time and fill time (UTC), dated
   contract, side, size in USD DV01, fill price, desk cost in USD at the real order size
   (`ustalpha.eval.desk_cost`), and the trade it belongs to. Reproduce each sleeve's published
   development, validation and holdout aggregates at USD 3k DV01 per order from it before going on
   (if one does not reproduce, stop and report the difference; adjust nothing).
2. **Planned sizes from the schedule.** For each calendar trade, the size is fixed at entry from
   the calendar trades already scheduled to overlap it (known in advance), following the cap-book
   rule (`book.py` docstring: at most USD 3k gross DV01; a calendar trade alone runs at 3k, two
   overlapping at 1.5k each; OFI-1b at 3k only on sessions with no calendar position open). State
   any case where the planned size and the ex-post size differ (missing prices, a cancelled or
   moved event, an early exit) and count them.
3. **Replay.** Walk the fills in time order, keep positions per contract, and assert gross DV01 ≤
   USD 3k after every position change. Report two cost conventions: *sleeve orders* (each sleeve
   trades its own orders) and *netted* (FOMC-1 and EOM-1 longs in the same ZN contract share one
   position; cost is paid on the net order change).
4. **OFI-1b delay.** Replay every kept OFI-1b trade with its signal and fill one minute later
   (prices, conflicts with calendar positions and costs re-evaluated per trade).
5. **Daily marks.** Mark every open position at each session's 15:00 New York mark (the 14:59 bar
   close; say which you use) and write a daily mark-to-market series by sleeve and for the book.
   Reconcile: for every trade, the sum of its daily marks plus entry and exit legs equals its
   exit-booked P&L (to 1e-9 bp); per window, cumulative gross, cost and net agree between the
   marked and the exit-booked series.
6. **Statistics from the marked series** for each window (development, validation, reused
   holdout): mean USD per session, daily standard deviation, annual Sharpe, maximum drawdown,
   sleeve correlations; beside the exit-booked figures from `book.json`.
7. **Forward-window draft** `research/signals/COMBO-1/codex/FORWARD_draft.md`: sleeve versions,
   risk limit and which layer it binds, order priority, netting, cost ID, evaluation calendar, stop
   conditions. Claude freezes it; do not start any forward run.
8. **Trial records**: `research/signals/COMBO-1/trials.jsonl`, one line per evaluated variant per
   window, in the `PROCESS.md` section 5 shape (`candidate_id` like `COMBO-1/capbook/planned`,
   `run_id` `codex-r1-20261204`, `cost_id` `desk-v1`, sample `development`, `validation` or
   `reused holdout`).

## Tests (`tests/combo/test_replay.py`, synthetic fixtures only)

Overlapping calendar trades sized from the schedule; same-contract netting; a roll inside a hold;
a missing mark (carried, flagged, never filled with a future price); a trade crossing a window
boundary (booked to the entry window, marks split, stated in the report); the gross-DV01 assertion
firing on a deliberate breach; reconciliation of marks against exit booking.

## Where to write

Code: `src/ustalpha/combo/replay.py`, `scripts/build_combo1_replay.py`, `tests/combo/**`.
Report: `research/signals/COMBO-1/codex/` (`REPLAY.md` with what you did, every deviation, results,
reconciliation, and a plain-language paragraph; `replay.json` with aggregates only) and
`research/signals/COMBO-1/trials.jsonl`. Private outputs (trade log with fill prices, daily marks):
`data/combo1/` in your worktree (gitignored). The bundle is read-only (`$USTALPHA_DATA_DIR` and
`data/studies`). Never print or write the desk cost parameters; by-size results are public, the
cost table is not. No raw prices in delivered files. Finish with `make format && make check`.
