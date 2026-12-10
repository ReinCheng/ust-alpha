# L0 batch 49b: REBALDR-1, the continuous version of the 60/40 rebalancing signal (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of this card was computed, at the
owner's request. **Results-informed:** REBALTH-1 (batch 49) was positive in development, validation
and recent in both builds (net +1.1 to +4.8 bp a trade, gross 22-30x the round trip) but fired only
about 7 times a year, so it failed on power (t about 1). REBALDR-1 uses the same weight tracker
continuously, to trade on many more days. Because the idea was chosen after seeing REBALTH-1, the
2010-2024 windows are not a clean test of it; the one clean test is the read of 2025-2026 if it
passes.

## Rule

- Weight tracker exactly as REBALTH-1: at each 15:00 New York mark, w_t = w_{t-1}(1 + R_ES) /
  (w_{t-1}(1 + R_ES) + (1 - w_{t-1})(1 + R_ZN)) from ES and ZN 15:00-to-15:00 price returns (ES an
  input only), w* = 0.60, **reset to w* on the last session of each month only** (no reset after a
  trigger: the signal is continuous).
- Position for session D to D+1 (15:00 mark to the next 15:00 mark): x_t = clip((w_t - w*) / 0.02,
  -1, +1) units of USD 3k DV01 in ZN (long when equities have outperformed, so rebalancers buy bonds),
  zero on the last three sessions of each month (keeps it apart from month-end index extension).
- Costs: desk-v1 on each change of position (a change of size u costs u orders), never printed;
  one-tick stress.
- Secondaries (Holm): S1 ZB instead of ZN; S2 no clipping (x_t = (w_t - w*) / 0.02).

## Pass rule

Batch 31 rules on development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024 (floored
daily t >= 2, gross >= 3x the round trip per unit of turnover, batch 16 admission, recent net > 0),
daily correlation with CLOCKWF-1's 2019-2024 book below 0.3, both builds agree. Seal at 2025-01-01.
**If it passes:** one read of 2025-01-01..2026-11-30 by Claude with the frozen code (the REBAL family
has never read it). Gate: net > 0 over 2025-2026, both years reported.

## Who screens what

G (`claude/b49g/`, from `claude/b49e/` code, `claude-r0-20261210`) and H (`claude/b49h/`, from
`claude/b49f/` code, `claude-r1-20261210`). Trial ids `REBALDR-1/<arm>/<build>`.

## Results

Net bp per session per USD 3k DV01 unit (floored daily t):

| arm | screen | development | validation | recent |
|---|---|---|---|---|
| H1 (ZN, clipped) | G | +0.046 (1.03) | +0.054 (0.61) | -0.026 (-0.26) |
| H1 | H | +0.042 (0.96) | +0.016 (0.18) | -0.004 (-0.04) |
| S1 (ZB) | G / H | +0.036 / +0.034 | +0.059 / +0.020 | +0.008 / +0.036 |
| S2 (unclipped) | G / H | +0.052 / +0.045 | +0.050 / +0.019 | -0.024 / -0.001 |

**Decision (Claude, 2026-12-10): REBALDR-1 rejected; both builds agree; no 2025-2026 read.** Trading
the drift continuously gives about 1,830 active development days instead of REBALTH-1's 60 trades,
but the edge thins (mean |position| 0.24 units: the monthly reset keeps the weight within about half
a percent of 0.60 on a typical day); development t is about 1, the gain sits in 2010-2015, 2016-2018
loses, 2020 is more than all of validation, and recent is flat or negative. The rebalancing effect,
if real, lives only in large deviations, which are too rare to test with power on these years.
Correlation with CLOCKWF-1 0.05-0.10.
