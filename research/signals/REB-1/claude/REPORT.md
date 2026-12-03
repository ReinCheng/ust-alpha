# REB-1 round 2 · Claude (2026-12-03)

Ten variants declared before scoring (`round2_declared.json`), scored with `round2.py`
(`round2.json`). Daily desk net, bp of yield (NW t):

| id | rule | development | validation |
|---|---|---:|---:|
| V01 | ZB, combined weight | +0.096 (1.00) | +0.044 (0.29) |
| V02 | UB, combined | +0.090 (0.96) | +0.148 (0.90) |
| V03 | ZN, Threshold only | +0.132 (1.26) | +0.032 (0.19) |
| **V04** | **ZB, Threshold only** | **+0.126 (1.29)** | **+0.085 (0.56)** |
| V05 | UB, Threshold only | +0.107 (1.15) | +0.183 (1.12) |
| V06 | ZN, \|w\| above development 75th pct | +0.024 (0.45) | +0.074 (0.79) |
| V07 | ZB, same filter | +0.039 (0.80) | +0.084 (1.09) |
| V08 | ZN, flat before FOMC and 08:30 release days | +0.067 (0.77) | +0.018 (0.12) |
| V09 | ZB, same | +0.075 (0.92) | +0.080 (0.62) |
| V10 | ZN, two-session hold | +0.103 (0.95) | +0.125 (0.75) |

**Pick V04 fails the gate** (development t 1.29 < 2.0); Holm p 0.98 or more for every variant.
All ten are positive in both windows but small: the bond leg of the rebalancing flow is real in sign
and about a tenth of a basis point a day, too small and too noisy to clear the bar. REB-1 stays
rejected for Claude; the holdout is not used.

---

# REB-1 round 1 · Claude (2026-12-03)

Run: `uv run --locked python research/signals/REB-1/claude/study.py` on the extract built by
`scripts/study_extract_reb1.py` (sessions 2010-06-07..2023-03-17). Outputs: `results.json`,
`days.csv` (signals and positions, no prices).

## (a) What I did

The pre-registration with Amendment 1. Daily marks: the open of the 15:00 New York bar (else the last
close before it) of the front ZN (front or second from first notice) and of the day's ES contract;
the decision uses the 14:58 bar's close. Simulated 60/40 books driven by ES and ZN futures returns:
26 Threshold books (bands 0-2.5% in 0.1% steps, rebalanced when the drift exceeds the band) and one
Calendar book (rebalanced on the last business day of each month); signals = equity weight minus 0.6
before that day's rebalancing; weight w = (−Threshold/1.5% + m)/2 with m the paper's month-end sign.
H1: ZN position −sign(w) from 15:00 to the next session's 15:00, at the desk's cost per order at USD
3k DV01 (two orders for a flip or a roll); stress one tick + USD 2.50 per contract per round trip.

Checks: Threshold and Calendar correlate 0.62 (the paper: about 0.60); decisions are unchanged when
later returns are corrupted. 52 of 3,180 days have no ES return (the ES contract changed; counted
as zero in the books).

Deviation: the secondary cell "08:20 entry" needs 08:20 marks and was not run (9 of 10 cells).

## (b) Results (daily, bp of yield; flat days are zeros)

| | development 2010-2018 | validation 2019-2023-03 |
|---|---:|---:|
| days | 2,128 | 1,051 |
| gross | +0.078 (t 0.73) | −0.044 (t −0.25) |
| **desk net** | **+0.067 (t 0.63)** | **−0.055 (t −0.32)** |
| Sharpe | 0.22 | −0.15 |
| stress net | +0.052 | −0.071 |
| orders a year | 101 | 105 |
| USD a day at USD 3k DV01 | +201 | −165 |

**Kill criteria:** 1 fires (development t 0.63 < 2.0), 2 fires (validation net negative).
**REB-1 is rejected; the holdout is not used.** By year: positive in 2010-2012, 2014-2015, 2017,
2019-2020; negative in 2013, 2016, 2018, 2021-2023 (2023 to March: −1.31 bp a day).

## (c) Comparison with the paper

The signal works where the paper says it works, in equities, and barely in bonds. Regressing the next
day's return on a one-s.d. Threshold signal (HC1 t), 2010-2023:

| next-day return | beta per 1 s.d. | t |
|---|---:|---:|
| ES minus ZN (price bp) | −7.2 | −2.18 |
| ES | −6.6 | −2.24 |
| ZN | +0.7 | +0.91 |

The paper reports about −20 bp a day for the spread over 1997-2023 (t about 4); on our 2010-2023 data
the spread effect is about a third of that, and the bond leg, the only one a Treasury desk would
trade, is +0.7 price bp (about 0.1 bp of yield) and not significant. The paper's book (ES minus ZN,
continuous weight, gross): +0.85 price bp a day in development (t 1.12), +0.98 in validation
(t 0.74).

## (d) Secondary family and the month-end overlap

No cell has Holm p below 0.93. Best: Threshold-only weight +0.132 bp a day (t 1.26), validation
+0.032. ZB and UB in place of ZN: +0.096 and +0.090 (t about 1). Correlation of H1's daily P&L with
EOM-1's: 0.06. Without EOM-1's days (last three of each month) H1 is −0.026 (development) and −0.048
(validation): the small development gain sits in month-end days, which EOM-1 already trades.

## (e) Data problems

None material: 52 days without an ES return at contract changes.

## (f) What I would change

Nothing that rescues a Treasury-only trade: the bond leg is too small. The equity leg is the paper's
effect (t −2.2 on 2010-2023), outside this desk's instruments. If the desk could trade ES against ZN
as one book, a separate pre-registration with the 2023-2026 holdout untouched could test it.

## (g) For the website

Pension and balanced funds rebalance between stocks and bonds when stocks have run ahead, and a 2025
paper shows that this predicts the next day's stock-minus-bond futures return. We built the same
signals from futures prices and asked whether a Treasury desk could trade the bond side alone. In
2010-2023 the signal still predicts stocks, about a third as strongly as in the paper, but the
10-year note barely moves: trading ZN on it earned +0.07 bp of yield a day in 2010-2018 (t 0.6) and
lost in 2019-2023. Rejected for the Treasury book.
