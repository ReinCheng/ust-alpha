# ATT-1 round 1 · Claude (2026-12-03)

Run: `uv run --locked python research/signals/ATT-1/claude/study.py` on the extract built by
`scripts/study_extract_att1.py` (sessions 2010-06-07..2023-12-31). Outputs: `results.json`,
`trades.csv` (dates, attention, reaction, returns; no prices).

## (a) What I did

The pre-registration as written, on 482 release days (Employment Situation, CPI, PPI; a day with
several releases counts once). Attention A = ZN front volume 06:00-08:25 over the median of the same
window on the previous 20 sessions without a BLS 08:30 release; reaction S = 08:29 close to 08:35
open, yield bp per unit long; percentiles and medians over earlier events only (at least 24). H1:
high A (≥ 70th percentile) and large |S| (≥ median): fade from 15:00 T+1 to 15:00 T+5. H2: low A
(≤ 30th) and large |S|: follow from 08:45 T to 15:00 T+5. Desk cost two orders at USD 3k DV01;
stress one tick + USD 2.50 per round trip.

Deviation: "front" is the extract's volume-based front contract (`is_front`), which rolls before
first notice in nearly every case; one H2 trade was shortened by a roll.

## (b) Results (per trade, bp of yield)

| | window | trades | gross | desk net (t) | median | hit | stress |
|---|---|---:|---:|---:|---:|---:|---:|
| H1 fade, high attention | development | 42 | +0.72 | +0.66 (0.48) | −0.63 | 48% | +0.59 |
| | validation | 29 | −2.66 | **−2.72 (−1.45)** | −1.19 | 41% | −2.80 |
| H2 follow, low attention | development | 35 | −2.74 | **−2.79 (−1.90)** | −3.39 | 37% | −2.87 |
| | validation | 26 | −0.91 | −0.96 (−0.45) | +0.99 | 54% | −1.05 |

**Kill criteria:** H1: 1 fires (t 0.48 < 1.5) and 2 fires (validation negative). H2: 1 and 2 fire.
**Both are rejected; the holdout is not used.**

## (c) Comparison with the literature

Kroner's reversal after high attention does not appear: H1 is flat in 2010-2015 (+1.05, t 0.76),
zero in 2016-2022-02, and loses in the 2022-2024 hiking and plateau regime (−4.70, t −1.84), exactly
when Kroner's attention effect should be strongest. That matches Benamar, Foucault and Vega (no
multi-day reversal) and Zhou (full pass-through): large release-day moves in the inflation surge kept
going. Kroner's drift after low attention does not appear either; the opposite does: large moves on
low-attention mornings partly **reversed** over the next five days in development (H2 −2.79, t −1.90;
CPI days −8.36 on 9 trades), less so in validation (−0.96, t −0.45).

## (d) Regimes, release types, secondary family

| regime | H1 trades, net (t) | H2 trades, net (t) |
|---|---|---|
| 2010-2015 zero lower bound | 28, +1.05 (0.76) | 24, −1.52 (−0.86) |
| 2016-2022-02 | 26, −0.02 | 23, −2.51 (−1.18) |
| 2022-03..2024-09 | 17, −4.70 (−1.84) | 14, −2.04 (−0.60) |

By release: H1 on payroll days +2.35 (t 1.58, 14 trades) in development and −4.05 (4 trades) in
validation; on CPI days −0.45 and −5.86. Secondary family (12 cells): no Holm p below 1.00; the best
development cells (H1 exit at T+3 +1.01, t 1.34; H1 entry at T +1.74, t 1.02) lose or are flat in
validation. Realized-volatility attention, the 80/20 cut, ZF and ZB do not help.

## (e) Data problems

None material. Attention needs 20 earlier quiet sessions and 24 earlier events, so trades start in
2011.

## (f) What I would change

The data say neither "fade high attention" nor "follow low attention" works in Treasury futures
over days. If anything is left, it is a general multi-day reversal of large release-day moves
outside the 2022-2024 regime (H2's sign flipped), which is a different hypothesis with weak and
regime-dependent evidence; a round-2 variant could test it on development only, with the regime
fixed in advance.

## (g) For the website

A working paper argues that when many investors watch a data release, bond yields overreact and then
partly reverse over the following days, and that when few watch, the move continues. We measured
attention from how actively Treasury futures traded before 08:30 on 482 payroll, CPI and PPI
mornings in 2011-2023. Neither half holds up: fading high-attention moves earned +0.7 bp a trade in
2011-2018 (not significant) and lost 2.7 bp in 2019-2023, when the inflation-era moves kept going;
following low-attention moves lost money in both periods. Rejected.
