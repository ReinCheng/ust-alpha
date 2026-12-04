# COMBO-1 · Forward window, frozen (Claude, 2026-12-04)

This freezes the combination before any forward data exist. It adopts Codex's draft
(`codex/FORWARD_draft.md`) with the changes listed at the end. Nothing here places an order: the
forward run is a **shadow book** of simulated orders on market data; live trading is the owner's
decision and action. Changes after today are amendments with a date and a reason; a change to a
rule, size, limit, cost or calendar restarts the window.

## 1. What is frozen

| Item | Frozen value |
|---|---|
| Sleeves | FOMC-1 H1 (ZN, implementation at `e8c8517`), EOM-1 (ZN three-session primary, `59f1f29`), OFI-1b (ZF tick-rule `v01`, `08d35c6`), each exactly as in `codex/FORWARD_draft.md` "Frozen inputs" |
| Replay and accounting code | `src/ustalpha/combo/replay.py` and `scripts/build_combo1_replay.py` at `ba5c1dd` |
| Books | **Book A (primary): gross DV01 limit USD 3,000**, the cap book. **Book B (secondary): limit USD 52,000**, each sleeve at its development P&L-maximising size (ZN 20,500; ZF 10,735.25), the sized book of `codex/SIZED.md` |
| Sizing | From the published schedule at entry, as in `codex/REPLAY.md` and `codex/SIZED.md`: a calendar trade takes min(target, limit / scheduled overlaps); OFI-1b takes min(target, room left after the calendar reservation) and skips below USD 1,000 |
| Risk check | Gross DV01 ≤ limit after every simulated open, close and roll, on both layers (sleeve sum and dated-contract sum); an order that would breach is skipped and logged |
| Priority | Exits and closing legs of rolls first; calendar openings before OFI-1b |
| Cost | `desk-v1` per order, sleeve orders (primary) and netted ZN orders (reported); 1.5 × `desk-v1` reported as stress. Netted orders above the fitted range of the cost table are flagged |
| Marks | 15:00 New York, the close of the 14:59 bar of the held contract; a missing mark is carried and flagged |
| OFI-1b timing | On time (primary) and one minute late (reported), both from the same signal |
| Calendars | FOMC statements: the Federal Reserve's 2027 schedule as revised 2026-11-12 (January 27, March 17, April 28, June 9, July 28, September 15, November 17; October 26-27 strategy-only, no H1 trade); later revisions apply as of their announcement. Month ends and holiday hours: CME, as in force at each decision |

## 2. Window and evaluation

- **Window:** 2027-01-04 .. 2027-12-31 inclusive, scored once at its end. Both books start flat;
  OFI-1b warms up on earlier data only.
- **Statistics:** net USD per session, daily standard deviation, annualised Sharpe, maximum
  drawdown, worst day, sleeve correlations, the OFI-1b delay effect; per book.
- **Gate (frozen):** Book A's mean daily desk net > 0 over the window → the combination is
  `forward watch` evidence; ≤ 0 → it stays out of any promotion. Book B is reported beside it and
  judged by the same sign; its dollars are information for the owner's sizing decision, not a
  separate pass.
- **Power, stated now:** one year holds seven policy statements and twelve month ends. With
  Book A's validation daily SD (USD 6,707) and mean (USD 447), one year gives t ≈ 0.447 / 6.707 ×
  √252 ≈ 1.06 if the validation mean holds: the window can confirm the sign, not the Sharpe.

## 3. Stops (operational, never on P&L)

Suspend new shadow orders when the cap check fails, the order or price chronology fails, the
position ledger does not reconcile, an open position lacks a mark, or a calendar or cost snapshot is
missing; carry and flag existing positions, log unfilled exits, and resume only after Claude
reconciles. Never revise a score, size or sample in response to P&L.

## 4. Prior exposure and overlap

The forward dates were never read by any study. OFI-1F (the same OFI rule on true aggressor flow) runs
its own forward window to 2027-02-26; nothing from it may change COMBO-1. Results of new signals
studied during 2027 do not enter this book; a new sleeve means a new combination ID and window.

## 5. Changes from Codex's draft

1. Two books instead of one: the owner allowed research above USD 3k DV01 on 2026-12-04, so the
   sized book (52k) runs beside the cap book; the cap book stays primary because the verdict size is
   3k.
2. The gate, the power line and the stop rules are written as frozen rules rather than proposals.
3. Code is pinned at `ba5c1dd`, the commit that contains both the cap-book and the sized replay.
