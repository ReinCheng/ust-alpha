# EXEC-2 · How hard are the near misses' clocks to trade? (measurement plan)

Written by Claude on 2026-12-09, before any statistic in this plan was computed. Step 0 of the
desk-v2 re-screen (`research/audit/desk_v2_sensitivity_2026-12-08.md`). Like EXEC-1 this is a
measurement, not an alpha: no holdout, but the clocks, policies, ratios and the decision rule are fixed
here and pushed before the run.

## The question and what the public tape can answer

The owner's lower desk tier `desk-v2` is a flat cost per order (private figure). Five studies failed
mainly on cost at `desk-v1` and might pass at `desk-v2` (the audit's ranked list): SEAS-1 H1, SEAS-2
V07, EVCRV-1 H1a, AUC-3 reversed, OFI-1b. Step 0 asked for the desk's all-in cost (implementation
shortfall against the decision price, with markouts) on orders at these signals' clocks.

We do not hold the desk's fills. The public CME tape cannot show what the desk pays, but it can show
**how much harder each signal clock is than an ordinary minute**: spread, depth, and the all-in cost
of three replayable policies. EXEC-1 found the desk's own cost far below every public policy on
ordinary minutes, so the tape is used here only as a **ratio**: a flat desk figure is scaled by how
much more (or less) a clock costs on the tape than the same contract's ordinary daytime minutes.
A near miss that still clears its gates at the clock-adjusted desk-v2 earns a pre-registered
re-screen or a forward desk-v2 view; before any capital, the desk's own realised cost at those
clocks would still be needed (a question for the owner).

## Data and exposure

- ZT, ZF, ZN, UB front contract by volume (`data/studies/exec1_conf/rolls_volume.parquet` logic as
  in EXEC-1), `data/norm/v1/bbo-1s` (top of book each second, joined on `ts_recv` at or before the
  decision) and `data/norm/v1/trades` (price, size, aggressor; used on `ts_event` after the
  decision plus 100 ms latency).
- **Window 2025-12-01..2026-11-30** (EXEC-1's estimate and confirm windows together). Excluded: roll
  days (front change or `rolled`), half days (detected from the tape as in EXEC-1), 2025-12-25,
  2026-01-01.
- **Exposure.** This window is inside the shared seal (from 2025-01-01). PROCESS section 4 allows
  reading prices for another question when recorded: every order here is placed **both as a buy and
  as a sell** at each clock, no signal direction is computed, and no markout is longer than 300
  seconds. No signal's rule, sign or return is computed on this window. OFI-1F's forward holdout
  starts 2026-12-01, after the window. Recorded in `configs/holdouts.toml [shared_seal]`.

## Clocks (New York time)

| Set | Contract(s) | Decision clocks | Days |
|---|---|---|---|
| Grid (reference) | ZT, ZF, ZN, UB | every 5 minutes 08:00-14:55, minus e-1..e+5 around 08:30 BLS releases, 10:00 releases, 13:00 coupon auctions and FOMC statements (EXEC-1 rule) | all eligible |
| SEAS-1 H1 | ZN | entry 14:30:00, exit 15:00:00 | all eligible |
| SEAS-2 V07 | ZN | entry 18:00:05 (first seconds of the reopen; V07 filled at the open of the 18:00 minute), exit 19:00:00 | Sunday-Thursday evenings |
| EVCRV-1 H1a | ZN and ZT | entry 08:37:00 (close of the 08:36 bar), exit 10:01:00 (close of the 10:00 bar) | dates in `us_bls_0830.csv` |
| AUC-3 reversed | auctioned contract (2y ZT; 3y, 5y ZF; 7y, 10y ZN; 20y, 30y UB) | entry 13:06:00, exit 14:56:00 | 13:00 coupon auctions, not TIPS or FRN |
| OFI-1b | ZF | entry at the end of the day's most volatile 10-minute window on the 5-minute grid 08:05-14:55 (largest absolute ZF mid change over the previous 10 minutes) plus one minute; exit 10 minutes later | all eligible |

The OFI-1b stress clock picks the minute after the fact (the day's largest move), which is fine for a
cost measurement with buy and sell orders and no direction; it stands in for "a minute when flow is
extreme", where OFI-1b trades.

## Orders and policies

- Size: USD 3k DV01 per order. Contracts = round(3000 / DV01), DV01 = mid price x USD per point x D /
  10,000, with USD per point 2,000 (ZT) and 1,000 (ZF, ZN, UB) and the book ledger's duration proxies
  D (`ustalpha.book.mtm_sources.DURATION`: ZT 1.9, ZF 4.1, ZN 6.3, UB 18.5). Cost in yield bp =
  side x (average fill - decision mid) / decision mid x 10,000 / D; positive = paid.
- **P0 cross now:** fill at the touch for the displayed size; the remainder pays one more tick (only
  L1 is held; an approximation, as in EXEC-1).
- **P1 rest 30 s:** join the touch on our side. Fills come only from trades after decision + 100 ms
  (`ts_event`): a trade at our price by an aggressor on the other side first uses up the displayed size
  ahead of us at joining, then fills us; a trade through our price fills us **only up to that trade's
  size** (capped, unlike EXEC-1's whole-order rule). Cancellations ahead of us are not credited
  (conservative). Prints with no aggressor side are ignored. At 30 s any remainder crosses as P0 on
  the book at that second.
- **P2 imbalance:** I = (bid size - ask size) / (bid size + ask size) at decision. Buying: cross now
  if I > 0.3, else P1. Selling: cross now if I < -0.3, else P1. As in EXEC-1, P2 against random
  directions overstates what a signal keeps (the Antigravity review of EXEC-1, finding 1); P0 is the
  primary ratio for that reason.
- Decision-anchored markouts of passive fills at +10, +60 and +300 s, and fill rates, are reported.

## Report (public, aggregates only)

For every clock set, contract and policy: orders, mean all-in cost per order with a day-clustered
standard error, median, half-spread, share of orders larger than the touch, passive fill share.
**Clock ratio** R = mean P0 cost at the clock / mean P0 cost on the same contract's grid (primary);
R_P2 the same with P2 (sensitivity). A positive control: the ZN grid's P0 and P2 should land near
EXEC-1's (0.112-0.117 and 0.086-0.087 bp); P2 will be higher here because of the capped
trade-through rule.

## Decision (phase 2, frozen now)

Clock-adjusted desk-v2 round trip of a trade = desk-v2 x the sum over its legs of (R at entry + R at
exit). The desk-v2 figure is read from the environment at run time and never written; the public
report states only pass or fail per gate. Each near miss is scored from its **recorded** results
(no new backtest):

| Near miss | Recorded development result (source) | Other read windows |
|---|---|---|
| SEAS-1 H1 | daily net at desk-v1 +0.009 bp, t 0.42, one ZN trade a day (`SEAS-1/FINAL.md`) | validation +0.015 (0.43) |
| SEAS-2 V07 | daily gross +0.038 bp, t 3.42; net at desk-v1 +0.016 (`SEAS-2/claude/REPORT_r2.md`) | validation gross +0.104, net +0.078 (seen before the pick) |
| EVCRV-1 H1a | 172 trades, gross +0.209 bp, t 2.28 (`L0/codex/b12/REPORT.md`) | none read |
| AUC-3 reversed, S2 (large surprises) | 271 trades, gross +0.173 bp, t 1.98, the sign of S2 reversed (`L0/claude/evt/REPORT_evt.md`); H1 reversed (575, +0.112, t 1.68) reported beside it | none read |
| OFI-1b | daily net at desk-v1 +0.056 bp, t 4.01, 0.67 ZF trades a day (`OFI-1/FINAL.md`) | validation +0.013 (0.54, 0.59 a day); holdout +0.031 (0.84, 0.54 a day) |

Gross from a recorded desk-v1 net adds back the desk-v1 round trip (private table) times trades. Net
t at the new cost keeps the recorded standard error. A near miss **passes step 0** only if, at the
clock-adjusted desk-v2 (R from P0):
1. development gross per trade is at least 3x the adjusted round trip;
2. development net t is at least 2.0;
3. net is positive in every other read window.

Routes on a pass (from the audit): SEAS-1 H1 and SEAS-2 V07, a forward ledger from 2027-01-04 with a
desk-v2 view; OFI-1b, a desk-v2 view added to the OFI-1F forward holdout before it is scored;
EVCRV-1, a re-screen on the unread 2019-2022 validation; AUC-3 reversed, its own card (windows to be
checked against the AUC-2 holdout and AUC-1's exposure). A fail closes the desk-v2 route for that
near miss unless the desk can show its own realised cost at those clocks.

## Code and checks

`research/signals/EXEC-2/claude/exec2.py` (tests beside it: as-of join never looks ahead, queue and
capped trade-through fills on hand-made tapes, sizes, the bp conversion). Results:
`claude/results.json` and `claude/REPORT.md`; the private phase-2 scores go to
`data/private/exec2_phase2.json` (not committed).
