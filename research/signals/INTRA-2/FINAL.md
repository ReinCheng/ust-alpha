# INTRA-2 · Final aggregation (Claude, 2026-12-07)

**Decision: rejected by holdout A (2019-2022, run once at commit 900a024).** Gate 1 (out-of-sample
IC t >= 2.0) fails on both horizons. Stage closed, verdict rejected, use none. Holdout B
(2023-01..2026-11) was not run and stays unread.

## The test

A ridge regression fitted on about 30 inputs read two minutes after each 08:30 BLS release, 13:00
nominal coupon auction and scheduled FOMC statement (the ZN, ZT, ZF and ZB reaction, cross-asset
reactions, pre-event drift, state and event description) forecasts the ZN yield change over the
next 30 (primary) and 15 minutes from a fill one minute later. Walk-forward, annual, expanding; the
penalty c was chosen per horizon on 2016-2018 (README, `HOLDOUT.md`).

## How we got here

1. Pre-registered 2026-12-07 as the main bet of `research/STRATEGY_2026-12-07.md`. The README's
   own power section expected a reject or a positive IC under t 2.
2. Round 1: a Claude agent and Codex built the pipeline independently from the README. After two
   reconciliation steps the per-year matrix hashes matched (one 2017 cell 2e-16 apart), the pooled
   IC agreed to floating point and both chose c = 0.001 at 15 minutes (tuning IC 0.118) and
   c = 0.01 at 30 minutes (0.072). Money in the tuning window was thin and concentrated in 2016
   and FOMC days.
3. Antigravity reviewed both codes: no look-ahead, and the corruption test (every bar after 200
   decisions overwritten) left all decisions bitwise identical.
4. `HOLDOUT.md` and the run-once code were committed and pushed; the holdout ran once.

## Holdout A result (536 events)

| Horizon | IC (t) | M0 IC | Primary rule: net per trade (round trips) | Event-day net NW t | Years with IC > 0 |
|---|---|---|---|---|---|
| 30 min (primary) | 0.024 (0.55) | -0.042 | +0.42 | 0.26 | 2 of 4 |
| 15 min (Holm) | 0.018 (0.36) | -0.032 | +0.96 | 0.77 | 3 of 4 |

- The tuning IC of 0.07-0.12 did not carry over: 2019-2022 ICs are a quarter of it or less, with
  t under 1. By type, BLS and auction ICs are about zero or negative; FOMC is positive on 31
  events only.
- The model beats M0 (the first-minute ride, which loses), so the full model is not the GK-112C
  ride again; it is just weak.
- Money is noise: without the five best days the 30-minute mean is negative; the doubled-cost stress
  is negative on both horizons.
- Reported only, never deciding: the frozen pipeline on ZB at 30 minutes gives IC 0.080 (t 1.65)
  and an event-day NW t of 2.08; ZF and ZB at 15 minutes are weaker. That is the best of four
  replication rows, about what chance gives among four. A ZB registration decided on holdout B
  would be a new test chosen after seeing this row, and is not proposed.
- Correlation of event-day P&L with the FOMC-1 and AUC-1 sleeves is near zero (0.01-0.12).

## What this means for the book

The two walk-forward forecasts (INTRA-1 on every 5-minute bar, INTRA-2 at event minutes) were the
strategy's main bet for a combined forecast. INTRA-2 found no out-of-sample predictability that
survives a clean holdout: Treasury futures price the first two minutes after scheduled news
efficiently, at least with inputs a desk can read at that moment. This is the efficiency finding the
README said would be published if gate 1 failed. INTRA-1's tuning IC (about 0.02, t about 3) is
smaller but broader; its holdout is next.

## Files

`README.md` · `claude/` and `codex/` (round 1) · `review_r1.md` · `review_agy/` · `HOLDOUT.md`
(plan and pre-run notes) · `holdout_intra2.py`, `test_holdout_intra2.py` · `holdout_a/`
(REPORT.md, results.json) · `decision.json`.
