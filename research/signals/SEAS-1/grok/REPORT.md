# SEAS-1 · Round 2

Researcher: Grok. Pre-registration: `research/signals/SEAS-1/README.md`,
including Amendments 1 and 2 of 2026-12-01. The paper is Baltussen, Da,
Lammers and Martens, Journal of Financial Economics 142 (2021) 377–403,
https://doi.org/10.1016/j.jfineco.2021.06.010. Full precision is in
`results.json`. Desk-cost parameters are withheld. P&L is yield basis points.
For a unit position that is price bps divided by duration. For a z-clip
position the reported bp is dollar P&L divided by 3,000, and the order size
is USD 3k DV01 times the scale. Annual Sharpe is √252 times the daily mean
over the daily standard deviation. Flat days stay in the mean as zeros.

## What changed

1. **C1.** A trading day is a regular ZN session with a bar starting at 14:59
   New York. The previous close is that bar, in the contract held today, on
   the previous trading day. Sessions without a 14:59 bar are skipped. The
   2014-10-03 vendor hole is one of those sessions, so 2014-10-06 keeps the
   2014-10-02 close. One regular session has a bar at 15:00 or later and no
   14:59 bar. It is off the calendar.
2. **C2.** The `not_fomc` filter uses scheduled statement dates, which are
   known before the session. The H1 conditioner still labels every realized
   statement date. Holm treats that contrast as two-sided.
3. **C3.** The primary price at a clock other than 15:00 is the last bar
   starting strictly before the clock and at most five minutes earlier. The
   ten development days this restores were one to three minutes short of the
   exact minute. The 15:00 close stays on the 14:59 bar. Every headline below
   is at the desk cost and at one tick. The exact-minute entry is the
   sensitivity.
4. **C4.** Strategy cells use a one-sided p. Contrasts use a two-sided p.
   Holm is across the stated family. Deflated Sharpe uses the
   cross-sectional variance of the trial Sharpes and the count of variants
   in that family.

The first session in the extract is 2010-06-08. It has no previous trading
day inside the extract, so H1 starts the next day. Development then has
2,141 days. Round 1 had 2,130 because it required the entry bar to be the
14:29 minute and it dropped the day after the vendor hole.

## H1, with kill verdicts

H1 is ZN, sign of the previous-close-to-14:30 return, entered at 14:30 and
exited at 15:00, two orders of USD 3k DV01. The decision is **reject**.

| window | days | traded | net bp | gross bp | t | Sharpe | USD/day | 1-tick bp | 1-tick t | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| development | 2,141 | 2,102 | +0.0091 | +0.0624 | 0.42 | 0.16 | 27 | −0.161 | −7.50 | reject |
| validation | 999 | 978 | +0.0147 | +0.0679 | 0.43 | 0.22 | 44 | −0.152 | −4.41 | pass |
| holdout | — | — | — | — | — | — | — | — | — | not run |

Development fails because the Newey-West t is below 2. Validation's mean is
positive, so that gate alone passes. The decision is reject. The holdout was
not run.

Development concentration: median −0.054 bp, 5% winsorised mean −0.014.
Largest day 2011-08-09 at +12.27 bp. Without it the mean is +0.0034 and the
t is 0.16. Smallest day 2011-08-10 at −5.03 bp. Leave-one-out t runs from
0.16 to 0.52.

Validation concentration: median −0.054, winsorised mean +0.011. Largest day
2022-05-04 at +7.47. Without it the mean is +0.0073 and the t is 0.22.
Smallest day 2022-11-02 at −6.75. Leave-one-out t runs from 0.22 to 0.64.

Exact-minute sensitivity, same cost. Development 2,131 days, net +0.0085 bp,
t 0.39, one-tick mean −0.162. Validation 998 days, net +0.0144, t 0.42,
one-tick mean −0.152. The kill verdict is unchanged.

The 11:00–11:30 placebo, same sign rule, loses in both windows. Development
2,140 days, net −0.056 bp, t −2.91. Validation 999 days, net −0.083, t −2.63.
One-tick t is −11.7 and −7.90.

Validation has 999 days. The other round-1 studies reported 1,001. Two
sessions account for the difference. 2020-02-27's front and second in the
extract stop at 13:20, so there is no 14:59 bar. One later regular session
prints from 15:00 and has no 14:59 bar, so it is not a trading day under C1.
Both are skipped. The next trading day uses the prior 14:59 close.

## SEAS-1b

The round-1 grid put the gross edge in the long end, and the pre-registered
family's best development Sharpe was UB, previous close to 14:30, sized by
min(|z|, 2). SEAS-1b is that neighborhood. Twenty variants were written down
before this run. The choice is the highest development annual Sharpe among
those with at least 200 trades, tie-broken by Newey-West t and then by id.
Validation was read after that choice. The same cell also has the highest
development t in the twenty, so a t-based choice would have matched.

Specification of the selected book:

- Contract: UB, the session front, or the second when first notice falls on
  or before the session. The previous close is the same contract.
- Signal: r_ROD from the previous 14:59 bar to the 14:30 mark.
- Size: sign(r_ROD) times min(|z|, 2). z is r_ROD divided by the standard
  deviation of the previous 60 finite values. Until those 60 exist the book
  is flat. There is no FOMC filter.
- Trade: enter at 14:30, exit on the 14:59 bar. One book a day.
- Cost: the desk model on each order. Order DV01 is USD 3,000 times the
  scale. The one-tick stress uses that day's entry price and the tick valid
  on that date, plus USD 2.50.

| id | dev trades | dev net bp | dev t | dev Sharpe | Holm p |
|---|---:|---:|---:|---:|---:|
| UB rod 14:30 sign | 2,114 | 0.0523 | 2.72 | 0.94 | 0.059 |
| UB rod 14:30 skip scheduled FOMC, sign | 2,046 | 0.0482 | 2.76 | 1.02 | 0.054 |
| UB rod 14:30 z-clip | 2,055 | 0.0618 | 3.16 | 1.15 | 0.016 |
| UB rod 14:30 skip scheduled FOMC, z-clip | 1,989 | 0.0475 | 2.59 | 1.00 | 0.081 |
| UB rod 14:45 sign | 2,112 | 0.0195 | 1.42 | 0.50 | 0.90 |
| UB rod 14:45 skip scheduled FOMC, sign | 2,044 | 0.0137 | 1.13 | 0.39 | 0.95 |
| UB rod 14:00 sign | 2,110 | 0.0263 | 0.93 | 0.33 | 0.95 |
| UB rod 14:00 skip scheduled FOMC, sign | 2,043 | 0.0269 | 1.09 | 0.41 | 0.95 |
| UB rod 14:50 sign | 2,114 | 0.0066 | 0.55 | 0.19 | 0.95 |
| UB rod 14:50 skip scheduled FOMC, sign | 2,046 | −0.0031 | −0.30 | −0.10 | 0.95 |
| UB session-to-14:30 sign | 2,093 | 0.0179 | 0.98 | 0.32 | 0.95 |
| UB session-to-14:30 skip scheduled FOMC, sign | 2,025 | 0.0199 | 1.18 | 0.42 | 0.95 |
| UB both predictors agree, sign | 1,585 | 0.0371 | 2.19 | 0.77 | 0.22 |
| UB both agree, skip scheduled FOMC, sign | 1,532 | 0.0331 | 2.24 | 0.83 | 0.20 |
| ZB rod 14:30 sign | 2,102 | 0.0284 | 1.44 | 0.51 | 0.90 |
| ZB rod 14:30 skip scheduled FOMC, sign | 2,033 | 0.0255 | 1.41 | 0.54 | 0.90 |
| ZB rod 14:30 z-clip | 2,044 | 0.0391 | 2.02 | 0.72 | 0.28 |
| basket ZF/ZN/ZB/UB rod 14:30 sign | 2,133 | 0.0214 | 1.26 | 0.47 | 0.93 |
| basket, skip scheduled FOMC, sign | 2,064 | 0.0080 | 0.53 | 0.20 | 0.95 |
| basket rod 14:30 z-clip | 2,073 | 0.0411 | 2.14 | 0.80 | 0.22 |

Selected cell: `UB|rod|1430_1500|none|zclip`.

| | development | validation |
|---|---:|---:|
| days | 2,133 | 999 |
| trades | 2,055 | 992 |
| trades per day | 0.963 | 0.993 |
| desk net bp | +0.0618 | +0.0440 |
| gross bp | +0.100 | +0.086 |
| Newey-West t | 3.16 | 1.05 |
| Sharpe | 1.15 | 0.52 |
| USD per day at the reporting unit | 185 | 132 |
| one-tick mean bp | +0.0131 | +0.0059 |

Development concentration: median 0, winsorised mean +0.044. Largest day
2011-09-21 at +8.25 bp. Without it the mean is +0.058 and the t is 3.04.
Smallest day 2011-08-09 at −9.17. Leave-one-out t runs from 3.04 to 3.36.

Validation concentration: median +0.0074, winsorised mean +0.035. Largest day
2020-03-17 at +21.33 bp. Without it the mean is +0.023 and the t is 0.67.
Smallest day 2020-03-19 at −13.00. Leave-one-out t runs from 0.67 to 1.28.

Exact-minute sensitivity of the same book. Development 1,984 days, 1,907
trades, net +0.0643 bp, t 3.17, Sharpe 1.18, one-tick mean +0.0158.
Validation 982 days, 976 trades, net +0.0463, t 1.08, Sharpe 0.54, one-tick
mean +0.0081.

**Amendment-2 gate: pass.** Development t is 3.16, above 2.5, and the
validation mean is positive, both at the desk cost and USD 3k DV01 per unit
order. The holdout was not run. That run belongs to the merged book.

Deflated Sharpe inside the twenty: per-day Sharpe 0.073, hurdle 0.039,
probability 0.94, z 1.58. All 20 Sharpes are finite. Holm one-sided p inside
the twenty is 0.016. The same cell inside the pre-registered 131 tests has
Holm p 0.10. Pooled with the 566-cell exploratory grid recomputed this round
(586 trials, overlap included): hurdle 0.183, probability about 10⁻⁷, z
−5.13. The twenty were chosen because round 1 had already searched this
neighborhood. The 20-trial deflated Sharpe is the round-2 family. It is not
a fresh-sample claim against the earlier grid.

A desk would trade this only in small size. The gate passes, and one tick
stays positive in both windows, but validation t is 1.05 and falls to 0.67
without 2020-03-17. The edge at one tick is a few thousandths of a yield
basis point.

## Notes

The causal check still passes. Corrupting every ZN close from 14:30 onward
leaves the finite 14:30 marks unchanged and moves the 15:00 marks. The
manual Newey-West t and a constant-only HAC t on H1 development still agree
to numerical noise. TN before 2016-01-12 stays unused. No tick on a day that
enters the P&L was missing. No expiry-date conflicts.
