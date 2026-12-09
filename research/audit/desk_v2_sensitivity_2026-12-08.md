# Would a cheaper desk change any intraday futures verdict? (2026-12-08)

Public-safe summary. No cost parameter is printed here. The full working, with the cost numbers, is
kept privately and is not committed.

## The question

The desk may be able to execute at **about one third of the desk-v1 cost** (call it `desk-v2`).
Which intraday futures studies (holds from minutes to about one session) would change verdict?

## How this was answered

- Recorded results only: trade counts, gross per trade, t statistics and gates already in the
  results files, trial ledgers and reports. No new backtest was run.
- Nothing dated 2025-01-01 or later was read. No unrun holdout was read. For INTRA-1 and INTRA-2
  only development and holdout A were used.
- **Approximation.** Desk-v2 net per trade = recorded gross minus the desk-v2 round trip for each
  leg. The t is rescaled with the same standard error (t x new net / old net, or gross t x new net /
  gross). Daily series use trades a day. Family tests (Romano-Wolf, SPA, Holm) were not re-run; the
  text says what t they would need. All desk-v2 t values below are approximations.
- An arm "failed only or mainly on cost" if its gross was positive but under 3x the desk-v1 round
  trip, or its net was not positive while its gross was.
- **Contract caveat.** "About one third" holds for ZN. If desk-v2 is one flat figure for every
  contract, the cut is smaller on the other contracts, smallest on ZB. A sensitivity run with "one
  third of desk-v1 on every contract" for TA-SCAN changes no conclusion.

## Short answer

**No intraday futures study passes its recorded gates at desk-v2.** Many arms move from a small
loss to a small gain. Almost all still fail on something cost does not touch: out-of-sample gross at
or below zero (or about one desk-v2 round trip), the family test, power, or decay after 2015. Five
families earn a pre-registered re-screen (ranked at the end). None is a sleeve yet.

## Family by family

| family | arms (recorded) | failed only or mainly on cost | at desk-v2 (approximate) | out-of-sample evidence | verdict at desk-v2 |
|---|---|---|---|---|---|
| TA-SCAN wave 1 | 2,556 testable settings on 5 contracts (510 on ZN) | 1,283 (228 on ZN) | 162 clear the 3x gate; 6 reach t >= 2 (best ZN t 2.17); none passes all L0 rules; a family-wise rejection needs about t 3.5 | only R05 read: validation gross negative in all four years | unchanged; cost cannot save it |
| TA-SCAN wave 2 | 435 testable on 5 contracts | 72 | 42 clear 3x; none reaches t 2 | stop-entry rules lose about a tick before cost | unchanged |
| Batch 14 (R05PAS-1, REV5PAS-1) | 14 development arms, 7 validation | 7 | R05 development t about 2.6 (cross at once); REV5 gross about one desk-v2 round trip, t about 0.3 | R05 validation gross negative (desk-v2 t about -0.7) | unchanged |
| INTRA-1 | 8 specs x 2 horizons (tuning), frozen for holdout A | primary rule, both horizons | holdout A gross about one desk-v2 round trip; net about zero, t about 0 | IC passed holdout A; money did not | unchanged |
| INTRA-2 | 2 horizons | none (failed on IC) | money t about 0.7 (30 min), 1.3 (15 min) | IC t 0.55 / 0.36 on holdout A | unchanged; cost not binding |
| SEAS-1 H1 (ZN 14:30-15:00) | H1 + 126 cells + 8,598 exploratory + 52 round-2 | H1 | development t about 2.0, validation about 1.4; clears 3x just | gross positive in both read windows | **borderline; re-screen forward** |
| SEAS-1b, SEAS-1c | follow-ups | no (decided by holdout) | not re-scored (holdout runs past 2024) | rejected by recorded holdouts | unchanged |
| SEAS-2 hour book / reopen hour | 42 books, 30 round-2 variants | reopen hour, V07 | hour book still negative; V07 development t about 2.7 (clears the 2.5 gate it failed) | V07 validation strong but seen before the pick; holdout spent | **V07: re-screen forward** |
| SEAS-2c | 1 | no | holdout gross about zero | rejected | unchanged |
| OFI-1 H1 | 1 + family | no | gross negative every year | | unchanged |
| OFI-1b | about 35,000 development variants | yes | development t about 5 (selected); validation t about 1.0, about 0.6 without its largest day | validation is the only honest window | **add a desk-v2 view to the running forward test** |
| XA-1 | 324 cells + about 16,300 trials + 78 round-2 | H1 | development t about 1.2 | validation gross below the desk-v2 round trip | unchanged |
| CRV-1, ICS-1 (legged) | 252 cells + 4,847 + 80 round-2; 10 | yes | gross only 1.0-1.3x the two-leg desk-v2 round trip; t about 0.1-0.3 | gross positive in validation, but too small | unchanged |
| LETF-1 | 3 | H1 | t about 0.2 (H1), 1.5 (ZN secondary, gone without five best events) | | unchanged |
| REL-1, AUC-3 | 6 arms x 2 screens | none (gross at or below zero) | | | unchanged; post-hoc reversal of AUC-3 noted below |
| Batch 11 (VOLREV-1, GAMMA-2, STIRLEAD-1, CHART-2, AGG-1) | 16 / 8 / 6 / 4 / 21 | 0 / 7 / 6 / 4 / most | gross about one desk-v2 round trip or less; AGG-1 cost still about 3x its gross | edges sit inside the fill minute | unchanged |
| Batch 12 (GAP-1, HOL-1, AUCRV-1, EVCRV-1) | 8 / 6 / 9 / 14 | 6 / 5 / 5 / 11 | GAP-1, HOL-1 t under 0.3; AUCRV-1 still under 3x; EVCRV-1 t about 1.85 (H1a), about 2.1 (NFP/CPI slice, no-filter variant) | EVCRV-1 2016-18 gross about zero; validation never read | EVCRV-1: **re-screen**; others unchanged |
| Batch 31 / 34 (SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1, SETMOM-1) | about 40 arms, two screens | SWEEP-1, LDNFIX-1 | SWEEP-1 development t about 3.5-4; LDNFIX-1 t under 1 | SWEEP-1 validation gross about zero (t about -1); SETREV-1 and SETMOM-1 (ZN) validation gross at or below zero | unchanged |
| MOM-1/2, PIN-1, EXLIQ-1, MARGIN-1, NOWCPI-1/2/3, AUC-1, PRE-1, OPX-1 | small cards | few | at most t about 1.4 in development | gross negative or validation about zero | unchanged |

## Multiple testing

Lowering the cost moves every arm up by the same amount; it does not reduce the number of tries.
TA-SCAN alone is about 3,000 settings, OFI-1b about 35,000 development variants, XA-1 about 16,000,
SEAS-1 about 8,700, CRV-1 about 5,000. A desk-v2 re-screen must declare one rule per family in
advance, count these tries, and never re-pick the best arm from the old grids.

## Adverse selection

Batch 14 showed that a resting order fills when the price trades through it, so passive fills are
the trades that were going wrong. That loss per trade was several times the whole desk-v2 round
trip. A desk-v2 round trip is a small fraction of one tick, so it can only come from internal
crossing or resting orders, and both can be selected against us. EXEC-1's validated saving is on
its own benchmark orders, not on signal-time orders. **Step 0 for every re-screen:** measure desk-v2
as implementation shortfall against the decision price, with markouts from 10 seconds to 5 minutes,
on signal-timed orders, by contract and by clock (08:30, 10:00, 13:01, 15:00, the 18:00 reopen), at
USD 3k DV01. If the all-in cost is not near the desk-v2 figure, stop.

## Ranked list: worth a pre-registered re-screen at desk-v2

1. **SEAS-1 H1 (ZN, 14:30-15:00 momentum into the settlement).** The registered rule, not a pick.
   Gross positive in development and validation. At desk-v2 about t 2.0 and 1.4. Risks: the ZN edge
   sits mostly on FOMC days; the edge per trade leaves no room for slippage. Fresh data: forward
   only (2023-2026 was spent by its holdout, and batches 31/34 read 2023-2024 at 15:00).
2. **OFI-1b (fade strip-wide order flow in ZF).** Validation t about 1.0 at desk-v2. Cheapest test:
   add a desk-v2 view, reported only, to the OFI-1F forward holdout (to 2027-02-26) before it is
   scored. Risks: picked from about 35,000 variants; it provides liquidity in shocks, where fills
   are most selected and desk cost is a floor.
3. **EVCRV-1 (fade the 2s10s move in the first minutes after 08:30 releases).** Largest gross per
   trade of the intraday arms; two implementations agree; its validation window (2019-2022) was
   never read. At desk-v2 about t 1.85 (H1a) to 2.1 (NFP/CPI). Risks: gross about zero in 2016-18,
   small N, two legs. Fresh data: 2019-2023; 2024 release mornings overlap a declared 08:30 holdout
   (GK-112/ATT-1/ANN-1), so 2024 needs an owner ruling.
4. **SEAS-2 V07 (long ZN 18:00-19:00 after a falling 15:00-17:00 close).** At desk-v2 its
   development t (about 2.7) clears the gate it failed. Validation was seen before it was chosen and
   the family holdout is spent. Fresh data: forward from 2027 only. Risk: reopen fills.
5. **AUC-3 reversed (long the auctioned sector after a large dealer takedown, 13:05-14:55).** Found
   by looking, so it needs its own card. At desk-v2 about t 1.3 (all auctions) and 1.7-2.2 (large
   surprises). Validation 2019-2022 not read for this card; check the declared AUC-2 holdout and
   AUC-1's exposure before choosing windows.

## Families a cost cut cannot save

- **Gross is chance or negative out of sample:** TA-SCAN waves 1 and 2, R05PAS-1, REV5PAS-1,
  SWEEP-1, SETREV-1, SETMOM-1 (ZN), SEAS-2 hour book, SEAS-2c, AUC-1.
- **Gross about one desk-v2 round trip or less:** XA-1, CRV-1, ICS-1 (legged), GAMMA-2, STIRLEAD-1,
  CHART-2, AGG-1, INTRA-1.
- **Failed on something cost does not touch:** INTRA-2 (IC); GAP-1, HOL-1, LDNFIX-1, LETF-1,
  AUCRV-1, PRE-1, OPX-1 (no edge or no power).
- **Gross at or below zero as registered:** OFI-1 H1, VOLREV-1, MOM-1/2, REL-1, AUC-3, CLOSE16-1,
  PIN-1, NOWCPI-1/2/3, EXLIQ-1, MARGIN-1.
