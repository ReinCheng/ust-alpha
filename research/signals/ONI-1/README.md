# ONI-1 · End-of-day order imbalance and the overnight reversal (ZN): pre-registration

Written by Claude on 2026-12-04, before any overnight return conditioned on flow was computed (only
the extract's spans and row counts were looked at). Changes after this point go under "Amendments"
with a date and a reason; the original text stays.

Category: Order flow › Overnight inventory reversal (book B: overnight). Study level **L1**
(`PROCESS.md` section 1; candidate card 33 in `QUEUE_proposal_2026-12-05.md`), on the fast track
(section 2a): Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: ONI-1 / order_flow.overnight_inventory_reversal / v1
lineage:        Boyarchenko, Larsen and Whelan, "The Overnight Drift", RFS 36(9), 2023 (NY Fed Staff
                Report 917): US equity index futures earn a positive drift around the European open
                (02:00-03:00 ET) tied to order imbalances at the previous US close; selloffs reverse
                strongly, rallies much less. Equity only; this is a transfer to Treasury futures.
                Mechanism: dealers absorb end-of-day imbalance and unload it when liquidity returns at
                a price concession (Grossman and Miller 1988).
question:       After an extreme signed-flow imbalance across the Treasury futures strip in the US
                afternoon, does ZN reverse from the evening reopen to 03:00 ET, after the desk's cost,
                and more than the same rule on the afternoon price move?
target:         H1 (decides). P&L per trade in yield bp per USD 3k DV01, and USD; statistics on the
                daily series.
inputs+latency: tick-rule signed volume per minute (13:00-16:00 ET, complete at 16:00); ZN 1-minute
                bars, all hours (entry 18:30 ET, exit 02:59 bar close).
universe/time:  CME sessions 2010-06-07 .. 2026-11-20.
landing shape:  book B, at most one overnight trade a session.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Session.** A CME session t ends at 17:00 ET on its date; the evening that starts at 18:00 ET
   belongs to the next session t + 1. All times are New York.
2. **Imbalance.** RSV_t = Σ_r D_r (buy − sell) / Σ_r D_r (buy + sell) over the minutes 13:00-15:59
   of session t, summed over all contracts of r in ZT, ZF, ZN, ZB, UB, with fixed nominal DV01 per
   contract D = 40, 48, 70, 150, 230 USD (stated approximations, constant over time). A session
   with no flow in any root, or a half-day session closing before 16:00, has no signal.
3. **Scale.** z_t = RSV_t / standard deviation of RSV over earlier sessions (at least 250).
4. **H1.** If |z_t| ≥ 1.28: a position of −sign(z_t) × USD 3k DV01 in the ZN front contract of session
   t + 1, opened at the open of the first ZN 1-minute bar starting at or after 18:30 ET of the evening
   that begins session t + 1 (after a Friday, the Sunday evening), closed at the close of the 02:59 ET
   bar (start 02:59, end 03:00) of the same session. Entry and exit in the same contract; no return
   spans the 17:00-18:00 break. If either bar is missing, use the nearest bar within 15 minutes
   after (entry) or before (exit) in the same contract, else no trade (listed).
5. **Returns.** Yield bp = −(price change in points) / (point value per bp of the contract) using
   D = 6.3 (ZN) as in `PROCESS.md` section 2b.
6. **Costs (decision, `desk-v1`).** The desk's all-in cost for two orders of USD 3k DV01 per trade.
   **Stress (`tick-v1`)**: one tick + USD 2.50 per contract per round trip, reported beside every
   headline because the desk model is fitted on US hours and overnight books are thinner.

## 2. Windows (`configs/holdouts.toml`, `[oni1]`; by session date of the signal)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (first signal after 250 sessions, mid-2011) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/oni1` (reader `ustalpha.studies.oni1`, built by `scripts/study_extract_oni1.py`):
the CARRY-1 extract (all-hours bars) plus OFI-1's tick-rule flow for sessions before 2023 (OFI-1's
2025-26 calibration span is dropped: it lies in this holdout).

**Prior exposure, stated now.** OFI-1's holdout (2023-01..2025-07) read strip flow and ZF 10-minute
returns in US hours (a different target); SEAS-2c's holdout read UB 18:00-00:00 returns 2023-2026
(unconditional, another contract); SEAS-1's holdout read 14:30-15:00. SEAS-2's development read
unconditional overnight ZN returns before 2023. No overnight return conditioned on flow was ever
computed.

## 3. Statistics

Per window: sessions, trades, share long / short, mean gross and net per trade (bp), mean net per
session (zero on no-trade sessions) with NW t on the daily series (lag max(floor(4(T/100)^(2/9)),
2)), annualised Sharpe of the daily series, hit rate, best and worst trade and the mean without each,
leave-one-year-out t range, the stress, USD per trade and per day at USD 3k DV01; by year; long and
short trades separately.

**Benchmarks (reported, not tests).** (a) Zero. (b) The same rule on the afternoon price move: z of
the ZN front's 13:00-16:00 yield change (expanding sd, at least 250), same threshold and sign
convention (fade); H1 minus (b) with its NW t on common sessions. (c) Always long 18:30-03:00 (the
unconditional overnight drift). **Diagnostics:** the correlation of RSV with the 13:00-16:00 price
move; the daily P&L correlation with OFI-1b where it can be rebuilt from its README on this extract
(else say so); the share of the H1 P&L earned 02:00-03:00.

## 4. Power, written down now

About 1,900 development sessions after burn-in, H1 active on about 20% (about 380 trades). The ZN
18:30-03:00 yield change has a standard deviation of about 2-2.5 bp; t ≥ 1.5 needs about 0.17 bp a
trade. The equity analogue implies perhaps 0.15 bp on imbalanced days: borderline. The desk cost is
about 0.1 bp a trade, so the edge would be 1-3 times the cost.

## 5. Secondary family (development only; every variant counted; Holm)

1. Long only: trade only after a sell imbalance (z ≤ −1.28), long ZN.
2. 02:00-03:00 only: entry at the 02:00 bar open, exit at the 02:59 bar close.
3. Exit at 08:00 (the close of the 07:59 bar) instead of 03:00.
4. ZN-only imbalance instead of the strip.
5. Imbalance window 14:00-14:59 (into the 15:00 settlement).
6. Continuous size on every session: w = clip(−z/2, −1, 1) units.

6 tests. Reported, not counted: the stress, by year, long and short, the benchmarks, the diagnostics.

## 6. Expectations written down now

The equity effect is strongest after selloffs; Treasury futures selloffs are rate rises, and
afternoon flow in Treasuries is often hedging around the 15:00 settlement, which may carry no
inventory concession. A null in development is the most likely outcome; secondary 1 and 5 say
whether any part of the equity mechanism transfers. A New York Fed blog (2026, unverified) says the
equity drift disappeared in 2021-2025, which overlaps validation and the holdout.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per trade ≤ 0, or NW t of the daily net series < 1.5 → reject.
2. **Validation:** mean net per trade ≤ 0 → reject.
3. **Stress:** if 1-2 pass but the development mean net under `tick-v1` ≤ 0, the verdict is at most
   `watch`.
4. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[oni1]` before any study; Claude and Codex study it alone from
`research/briefs/signal_oni1_study.md`; review; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-05, after round 1 and Grok's L2 study, before Antigravity's study and before the holdout; no rule change)

LIQ-1 (`research/signals/LIQ-1/README.md`, pre-registered the same day) scales ONI-1's H1 trades by
the previous VIX close relative to its trailing 252-day median. Its holdout statistics are computed
in ONI-1's single holdout run, from the same trades, and reported beside ONI-1's; ONI-1's own
verdict is decided by its own rules only. The holdout script must list the LIQ-1 rows before it is
run. Nothing else in this pre-registration changes.

### Amendment 2 (2026-12-06, after LIQ-1 was rejected in round 1, before the holdout; no rule change)

LIQ-1 was rejected by both round-1 studies (`research/signals/LIQ-1/review_r1.md`). As its
pre-registration (section 2) says, its rows in ONI-1's holdout run are reported as post-rejection
results only; they decide nothing for LIQ-1 or ONI-1. Because ONI-1's holdout trades and the VIX are
public, LIQ-1 can afterwards be confirmed only on its forward window.

### Amendment 3 (2026-12-06, before the holdout run; no rule change)

Recorded before the single holdout run (`HOLDOUT.md` section 2): (1) ONI-1 H1, its price-fade
benchmark (b) and the SEAS-2 reopen-reversal lead are one family,
`order_flow.overnight_inventory_reversal`; this run spends their 2023-2026 footprint together, and
their forward test is registered together from December 2026. (2) Prior exposure added to section 2:
SEAS-2's round 2 scored a price-conditioned overnight ZN reversal on the same development and
validation windows two days before ONI-1 was registered, so validation is weak confirmation; the
overnight cost study (`cost_overnight/`) read ZN top of book at 18:30 on every session
2025-12-01..2026-11-30, unconditional on any signal, for cost only. (3) The use rule of `HOLDOUT.md`
section 6 (a dollar sleeve needs the desk line, the both-sides-crossed line and a slope t of −2.0 or
lower) is fixed before the run.
