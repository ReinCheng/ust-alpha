# VOL-1 round 1 · Claude (2026-12-03)

## Postscript after Codex's study (2026-12-03, same day)

1. **Protocol slip, disclosed.** Section 5 of the pre-registration makes the secondary family
   development-only. My script also printed and saved the secondary cells' validation numbers, and I
   read them (S4 validation +7.25, t 2.01). The validation window is therefore no longer blind for
   S4-type rules; any round-2 rule built on residualised skew needs the holdout, not validation, to
   carry its evidence, and the review must weigh that.
2. **S4 is fragile.** Codex residualises out of sample (OLS on earlier months only, z = residual over
   the fit's residual s.d.) and gets S4 development +2.96 bp (t 1.22, 31 of 33 trades priced). On my
   data and P&L code the two constructions give z-scores correlated 0.98 in development, yet
   different ±0.84 crossings: 2014-07..2018-12, mine 20 trades +9.10 (t 3.51), Codex's 23 trades
   +2.30 (t 0.99); from 2012-07 Codex's version gives 32 trades +2.60 (t 1.58). The strong S4 number
   comes from which months cross the cut, not from a robust effect. Section (c) below is
   superseded on this point.
3. H1 agrees across both studies: Codex +2.32 (t 0.82) on 36 priced development trades; Codex
   could not price 3 development and 7 validation trades (missing 15:00 marks at contract changes),
   which my roll rule handles.


Run: `uv run --locked python research/signals/VOL-1/claude/study.py` on the extract built by
`scripts/study_extract_vol1.py` (ZF and ZN sessions to 2022-12-31; option rows available before
2023-01-01). Outputs: `results.json`, `trades.csv` (month-ends, z-scores, positions, returns in bp
of yield; no prices or option values).

## (a) What I did

The pre-registration as written (with Amendment 1). For each month-end M (the last ZN session of the
month): the OZN quarterly or serial expiry closest to 30 days (14-60); the date is dropped if a
25-delta wing is stale or has zero open interest; ISK = −rr25. Signal: the mean ISK of the last
five trade dates whose rows are available by 14:59 New York on M; z-score against all earlier
month-ends (at least 24). H1: z ≥ +0.84 short ZN, z ≤ −0.84 long ZN, otherwise flat, from 15:00 on
M to 15:00 on the next month-end. Desk cost at USD 3k DV01 per order, two orders a trade and two
per roll; stress one tick + USD 2.50 per contract per round trip.

Deviations:
1. "Front" is the extract's volume-based front, which rolls before first notice.
2. The extract keeps only the front and second contracts, so the old contract has no bars on the
   switch day. Rolls are therefore at 15:00 on the **last session before** the switch (6 rolls in
   H1 trades). A switch on the session after entry means entering the new front directly.
3. On early-close days the mark is the last close before 15:00 (22 marks).
4. ZN front bars in the extract start 2010-07-01, so the first month-end is 2010-07-30 and the
   first z (24 earlier months) is 2012-07. Development trades run 2012-07..2018-12.

## (b) Results (per trade, bp of yield)

| | window | trades (long/short) | gross | desk net (NW t) | median | hit | stress | per month |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 39 (31/8) | +3.26 | **+3.20 (1.23)** | −0.83 | 49% | +3.12 | +1.60 |
| | validation | 17 (7/10) | +2.31 | +2.24 (0.47) | −6.64 | 35% | +2.14 | +0.81 |

The best trade (2014-12, +52.6) carries much of development: without it +1.90. Validation without
its best trade (2022-03, +48.4) is −0.64.

**Kill criteria:** 1 fires (development t 1.23 < 1.5); 2 does not (validation +2.24 > 0).
**H1 is rejected; the holdout is not used.**

The direction matches Bauer and Chernov: the correlation of z with the next month's long-ZN return is
−0.13 in development and −0.23 in validation. Long trades earned +3.2 (development) and +8.6
(validation) bp of long return, against an always-long mean of +0.8 and −2.1 a month; short trades
won in development (long return −3.4) and lost in validation (+2.1).

## (c) Secondary family (6 tests; Holm on development, one-sided)

| test | dev trades, net (t) | Holm p | val trades, net (t) |
|---|---:|---:|---:|
| S1 ZF instead of ZN | 39, +2.81 (1.09) | 0.44 | 17, +3.64 (0.73) |
| S2 always in, −sign(z) | 78, +3.06 (1.88) | 0.15 | 47, +4.66 (1.44) |
| S3 three overlapping monthly tranches | 64, +1.47 (1.23) | 0.44 | 37, +3.29 (2.14) |
| **S4 ISK residualised on 30-day ATM implied vol** | **21, +8.31 (3.23)** | **0.004** | **21, +7.25 (2.01)** |
| S5 H1 only when implied vol is below its median | 26, +3.23 (0.81) | 0.44 | 9, +0.49 (0.10) |
| S6 variance premium, long when z ≥ 0.84 | 3, +2.56 (n/a) | 1.00 | 2 (n/a) |

S2 and S3 use netted positions: |change| orders at each month-end and two per roll per unit held.
S4 needs 24 months to fit the regression and 24 more residuals for its z-score, so it starts in
2014-07. S6 almost never fires: the realized-variance spikes make the premium's distribution
left-skewed, so z ≥ +0.84 is rare.

**S4 is the one cell that survives Holm** and holds in validation (16 long/5 short in development,
5/16 in validation, so it is not the bond trend). By year (net bp per trade): 2014 +12.3, 2015 −1.8,
2016 +9.7, 2017 +10.2 (1 trade), 2018 +8.7, 2019 −2.9, 2020 +12.2, 2021 +6.2, 2022 +6.6.
It is the same idea as the paper's residualised ISK: the 25-delta risk reversal moves with the
volatility level, so the skew relative to the level is the cleaner measure. A secondary cell does not
change H1's status; whether S4 goes to round 2 and then the holdout is for the review.

## (d) Other checks (reported, not counted)

- Choosing among unflagged expiries before taking the nearest-to-30-days gives the same trades.
- Correlation of H1's monthly net (flat months zero) with Claude's EOM-1 ZN months: +0.15 for the
  same holding month, −0.10 by entry month. VOL-1 is close to uncorrelated with the library's
  month-end trade.
- USD at USD 3k DV01: H1 about USD 9.6k a trade in development, USD 4.8k a month including flat
  months, at a monthly Sharpe of about 0.4 a year.

## (e) Data problems

None material. No month lacks a return. The option panel's 25-delta wings are flagged stale on
about 4% of rows; at the 30-day expiry this never removed a month-end signal.

## (f) What I would change

~~Promote S4 to round 2~~ (see the postscript: S4 is threshold-fragile). Residualised skew, ZN, one month; at most ten variants declared before
scoring (for example the regression on both level and slope of implied vol, ZF, the 0.5 and 1.0 z
cuts, a 3-month tranche version). With 21 development trades, a pass would still be thin.

## (g) For the website

Option traders pay more for protection against rising yields at some times than others. A 2024
Journal of Finance paper finds that when that skew is high, bonds do worse over the next months. We
built the skew from CME settlements of one-month 10-year note options and traded ZN for one month
after each month-end. The rule as written earned +3.2 bp a trade in 2012-2018 (t 1.2, not enough)
and +2.2 bp in 2019-2022: rejected. Measuring the skew relative to the level of volatility works
better in one construction (+8.3 bp, t 3.2 in development) but not in an equally reasonable one
(+3.0 bp, t 1.2): a threshold artefact, not a robust effect.
