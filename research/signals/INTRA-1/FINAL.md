# INTRA-1 · Aggregation after holdout A (Claude, 2026-12-07)

**Decision on holdout A (2019-2022, run once at commit 7fbee0e): rejected as a stand-alone sleeve;
the forecast is a forecast-layer candidate (Amendment A1).** The out-of-sample information
coefficient passes (gates 1 and 4 on both horizons); the money gates fail (2 and 3). Stage holdout
(holdout B pending, gates 1 and 4 only), verdict rejected, use combination candidate (as an input to
the book's netting and execution timing, never a sleeve with its own risk). Written before holdout
B is run; this file is updated after it.

## The test

One walk-forward gradient-boosting model (M2, 300 iterations, frozen) on about 70 causal inputs
(own and curve prices, cross-asset returns, state, event clocks, short target history) forecasts
ZN's next 15 and 30 minutes on a 5-minute grid from 08:30 to 14:25 New York, fill one minute after
the decision; refitted each January on all sessions since 2010-06-07 (`README.md`, `HOLDOUT.md`).

## How we got here

1. Pre-registered 2026-12-07 (`README.md`), the broad half of the strategy's main bet. The README's
   power section expected an IC near 0.02-0.04 that passes while the money test fails.
2. Round 1: a Claude agent and Codex built the pipeline independently. After two reconciliation
   steps all six tuning-window matrix hashes matched and both chose M2 300 at both horizons (tuning
   IC 0.020 at 15 minutes, 0.023 at 30); money about zero (`review_r1.md`).
3. Antigravity reviewed both codes: no look-ahead, corruption test passed; one fix carried into the
   plan (`days_to_me` from the roll table).
4. `HOLDOUT.md` with Amendment A1 (IC without money leads to a forecast-layer candidate) and the
   run-once code were committed and pushed; the wrapper first reproduced round 6 exactly; the
   holdout ran once.

## Holdout A result (982 sessions, 70,704 decisions per horizon)

| Horizon | IC (t) | Years IC > 0 | Primary rule net/trade (round trips) | Daily net NW t | Trades a day |
|---|---|---|---|---|---|
| 30 min (primary) | 0.0242 (2.84) | 3 of 4 (2022 −0.019) | −0.64 | −1.27 | 3.0 |
| 15 min (Holm) | 0.0221 (4.01) | 3 of 4 (2022 −0.005) | −0.66 | −2.10 | 4.5 |

- **The forecast is real and stable.** The out-of-sample IC equals the tuning IC (0.0247 and 0.0220
  with the same hygiene), it is positive in 2019-2021 at both horizons, and the frozen pipeline
  replicates on ZF (IC 0.028 at 30 minutes, t 3.12; 0.024 at 15, t 4.01) and ZB (0.019, t 2.19;
  0.021, t 3.35). The independent Codex build gives 0.0265 and 0.0229 (forecast correlation 0.99).
  Options (block F) add nothing.
- **It does not pay a round trip of its own.** Gross per trade is about a third of a round trip;
  the top-decile rule loses about two thirds of a round trip a trade, almost all of it in 2022
  (−2.2 round trips a trade at 30 minutes; 2019-2021 were slightly positive, NW t under 1). The
  realised mean by forecast decile is not monotone: the top decile earns less than deciles 8-9.
- Daily P&L correlation with the book streams is small (−0.05 to +0.05 with EOM-1 ZF, OPS-1 H1 and
  FOMC-1 H1).

This is the outcome the README wrote down in advance: about 0.02 of information, below the IC of
about 0.035-0.05 needed to pay a round trip at USD 3k DV01.

## What this means for the book

INTRA-1 is the first forecast in this project with a clean, replicated out-of-sample IC. It cannot
be traded alone. Its possible use is where it acts on trades the book makes anyway: netting and
timing of other sleeves' orders (EXEC-1), at zero added round trips. Holdout B (2023-01..2026-11)
is now run once, with the same code, on gates 1 and 4 only; if it confirms, the frozen forecast is
admitted as a book input; if not, it is closed.

## Files

`README.md` (Amendment A1) · `claude/` and `codex/` (round 1) · `review_r1.md` · `review_agy/` ·
`HOLDOUT.md` (plan and pre-run notes) · `holdout_intra1.py`, `test_holdout_intra1.py` ·
`holdout_a/` (REPORT.md, results.json)
