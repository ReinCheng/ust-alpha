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

## 6. Open points after the Fable reviews (2026-12-06; for Claude, nothing re-run)

Written by the organising pass; no COMBO-1 number was recomputed and no frozen input changed.

1. **ONI-1** was rejected by its holdout (2026-12-06, `research/signals/ONI-1/holdout_report.md`).
   It was never a sleeve of either book (section 1 lists FOMC-1, EOM-1, OFI-1b), so nothing is
   dropped; it must not be added.
2. **OFI-1b** keeps its recorded verdict `watch` but its use is now `none` (Fable OFI-1 review, PASS;
   `research/signals/OFI-1/decision.json`): after development the frozen rule earned +0.006 bp a day
   (t 0.31, 1,892 sessions) and lost in 2025-12..2026-11. The review leaves the book decision to
   COMBO-1's own review: the window opens 2027-01-04, so OFI-1b can still be removed, or both books
   reported with and without it, without restarting anything. Book B sizes it at 10.7k DV01 from the
   selected development gross. **Decision needed before 2027-01-04.**
3. **FOMC-1** expectations should use the pooled estimate (+12.86 price bps a meeting, about USD
   170-195 a day, Sharpe 0.4-0.5; FOMC-1 `FINAL.md`), not the holdout's USD 320 and 0.73. Book B
   holds it at ZN 20.5k, the cost-table maximum; the Fable review asks that size be set by risk, not
   by the cost table.
4. **EOM-1** stays as frozen (ZN, E-3 to E, 15:00). A retirement rule now exists (EOM-1 `FINAL.md`:
   retire at a December review if the trailing 60-month mean net is ≤ 0); the 16:00 exit is reported
   beside, never deciding; tracking must use the exchange holiday calendar, not bar counts.
5. **GK-112C** (rejected 2026-12-06) is not a candidate sleeve.

## 7. Amendment 2026-12-09 (reported view only; nothing frozen changes)

EXEC-2 (`research/signals/EXEC-2/FINAL.md`, `FORWARD_DESKV2.md`) adds a **reported** clock-adjusted
`desk-v2` line for every sleeve's orders beside the frozen `desk-v1` cost and the 1.5x stress. The
gate, sizes, books and window are unchanged; the desk-v2 line never decides. The private figure is
passed at run time and never written.
