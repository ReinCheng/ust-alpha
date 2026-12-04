# OFI-1 · Grok study

## Round 2

C1-C5 are applied to H1. OFI-1b (tick-rule flow) and OFI-1F (true aggressor flow) are
scored from 20 variants written into `results.json` before any of their returns were
computed. The desk target is an annual Sharpe of 2 to 3 after its realized cost. This
round does not reach it. The OFI-1L holdout stays closed.

### Changes

- H1 stays the pre-registered rule: ZN, L = 5, h = 5, continuation, causal 80th
  percentile of |I_5|, clocks 08:35-14:55. On a scheduled FOMC statement day there is
  no new entry at or after 13:59. On every other day, 14:31-14:55 stays eligible.
  The threshold is the round-1 object. It is not refit on the smaller clock set.
- OFI-1b and OFI-1F use that FOMC blackout and also drop every new entry at or after
  14:31. A delay that would land inside the window is dropped with it.
- The headline enters at the open of the decision minute plus the variant's delay.
  Beside it, a one-minute-later entry keeps the same exit. The gross splits into the
  first minute and the rest of the hold. Both legs use the headline entry price.
- Every headline is at the desk cost, USD 3k DV01 per order, and at one tick plus
  USD 2.50. Each trade uses its own entry price and that day's tick.
- Holm is one-sided on the 20 design-window t statistics. The deflated Sharpe uses
  the cross-section of trial Sharpes and the full count: 776 round-1 variants plus
  these 20 (796) for OFI-1b, and 776 plus both passes (816) for OFI-1F. Restating
  H1 adds no trial.
- The book is ZB. Before any round-2 return, ZB had the lowest desk round trip at
  USD 3k DV01 among ZT, ZF, ZN, ZB and UB. TN is out. The basket is an equal-weight
  mean of ZF, ZN, ZB and UB. Its USD/day is that mean yield bp times 3,000, per
  USD 3k DV01 on the average leg.
- Selection was locked with the list. On the design window only, among variants with
  at least 100 development trades or 40 calibration trades, take the largest
  Newey-West t of daily desk-net. Ties go to a higher |z| cut, then a longer hold,
  then a one-minute delay, then a smaller id. Validation is not an input.

### H1 under C1-C5

| | development | validation |
|---|---:|---:|
| scored days | 2,132 | 1,000 |
| trades | 60,894 | 28,399 |
| trades / day | 28.56 | 28.40 |
| mean net / trade, yield bp | −0.0664 | −0.0631 |
| daily net, yield bp | −1.896 | −1.792 |
| USD / day at USD 3k DV01 | −5,687 | −5,375 |
| Newey-West t | −41.31 | −24.91 |
| hit rate | 34.5% | 33.8% |
| annual Sharpe | −15.44 | −14.21 |
| stress daily net, yield bp | −6.843 | −6.617 |
| stress t | −82.44 | −45.87 |

The FOMC afternoon blackout removes 75 development trades and 24 validation trades
from the round-1 counts. The daily loss is the same decision.

One minute later, same exit: development daily net −1.722 bp (t −44.03, 60,433
trades, stress −6.632); validation −1.599 bp (t −23.94, 28,239 trades, stress
−6.397). Gross split of the headline, yield bp per trade: development −0.0058 in
the first minute and −0.0063 after it; validation −0.0060 and −0.0028. Both parts
of the hold lose in both windows.

Concentration, development: median day −1.805 bp, 5% winsorised mean −1.886, largest
day +5.86, mean without it −1.899, smallest day −10.08, leave-one-out t in
[−41.85, −41.01]. Validation: median −1.793, winsorised mean −1.804, largest day
+7.71, leave-one-out t in [−25.73, −24.39]. Every year 2010-2022 has a negative
daily net. Mean gross per trade is negative, so every size loses and no size grid
is published.

**Kill 1: reject.** Development daily net is below zero and the t is below 2.
**Kill 2: reject.** Validation daily net is below zero. The holdout is not eligible.

### OFI-1b specification

Fade extreme strip-wide flow. The strip is the equal-weight mean of ZT, ZF, ZN, ZB
and UB, and it is defined only when all five are finite. `sv` is L-minute signed
volume divided by its trailing 20-session same-minute RMS. `imb` is the same ratio
on the L-minute imbalance. The RMS uses earlier sessions in the same segment only,
and it needs 10 of them. A fade sells the book when z ≥ +cut and buys it when
z ≤ −cut. One position at a time, flat overnight, hold h minutes from the entry.
On the tick-rule panel the L = 10 signed-volume z is finite on 99.4% of clocks.

The twenty variants, in the order declared:

| id | norm | L | \|z\| | h | delay | direction | book |
|---|---|---:|---:|---:|---:|---|---|
| b01 | sv | 10 | 3.0 | 10 | 1 | fade | ZB |
| b02 | sv | 10 | 3.0 | 30 | 1 | fade | ZB |
| b03 | sv | 10 | 4.0 | 10 | 1 | fade | ZB |
| b04 | sv | 10 | 4.0 | 30 | 1 | fade | ZB |
| b05 | sv | 10 | 2.5 | 10 | 1 | fade | ZB |
| b06 | sv | 5 | 3.0 | 10 | 1 | fade | ZB |
| b07 | sv | 15 | 3.0 | 10 | 1 | fade | ZB |
| b08 | sv | 10 | 3.0 | 15 | 1 | fade | ZB |
| b09 | imb | 10 | 3.0 | 10 | 1 | fade | ZB |
| b10 | imb | 10 | 3.0 | 30 | 1 | fade | ZB |
| b11 | imb | 10 | 4.0 | 10 | 1 | fade | ZB |
| b12 | sv | 10 | 3.0 | 10 | 0 | fade | ZB |
| b13 | sv | 10 | 3.0 | 30 | 0 | fade | ZB |
| b14 | sv | 10 | 4.0 | 10 | 0 | fade | ZB |
| b15 | imb | 10 | 3.0 | 10 | 0 | fade | ZB |
| b16 | sv | 10 | 3.5 | 10 | 1 | fade | ZB |
| b17 | sv | 10 | 3.0 | 10 | 1 | fade | basket4 |
| b18 | sv | 10 | 3.0 | 10 | 1 | continuation | ZB |
| b19 | sv | 10 | 2.5 | 30 | 1 | fade | ZB |
| b20 | imb | 5 | 3.0 | 10 | 1 | fade | ZB |

Development is 2010-06-07 to 2018-12-31. Validation is 2019-2022 and was scored
after the choice. Daily net is yield bp. USD is at USD 3k DV01 per order. Stress
is the daily net at one tick plus USD 2.50.

| id | dev t | dev bp | dev USD | dev n | dev stress | val t | val bp | val USD | val n |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| b01 | 1.07 | 0.0134 | 40 | 1,351 | −0.078 | −0.39 | −0.0068 | −20 | 558 |
| b02 | −0.35 | −0.0061 | −18 | 1,185 | −0.086 | −0.96 | −0.0227 | −68 | 486 |
| b03 | 1.11 | 0.0089 | 27 | 454 | −0.022 | −0.61 | −0.0065 | −19 | 175 |
| b04 | 0.58 | 0.0064 | 19 | 429 | −0.023 | −1.68 | −0.0279 | −84 | 158 |
| b05 | −0.45 | −0.0083 | −25 | 2,514 | −0.178 | −1.46 | −0.0415 | −125 | 1,090 |
| b06 | 0.55 | 0.0089 | 27 | 2,457 | −0.157 | −1.34 | −0.0315 | −95 | 918 |
| b07 | 0.96 | 0.0105 | 32 | 1,012 | −0.058 | −1.03 | −0.0164 | −49 | 445 |
| b08 | 0.61 | 0.0088 | 26 | 1,288 | −0.078 | −0.83 | −0.0152 | −46 | 531 |
| b09 | 1.00 | 0.0006 | 2 | 9 | −0.000 | −0.03 | −0.0001 | 0 | 22 |
| b10 | 1.69 | 0.0011 | 3 | 9 | 0.001 | 0.42 | 0.0019 | 6 | 22 |
| b11 | | 0 | 0 | 0 | 0 | | 0 | 0 | 0 |
| b12 | 3.31 | 0.0399 | 120 | 1,351 | −0.051 | −0.57 | −0.0117 | −35 | 560 |
| b13 | 0.51 | 0.0092 | 28 | 1,186 | −0.071 | −0.76 | −0.0173 | −52 | 487 |
| b14 | 3.02 | 0.0279 | 84 | 453 | −0.003 | 0.39 | 0.0044 | 13 | 175 |
| b15 | 1.24 | 0.0008 | 2 | 9 | 0.000 | 0.23 | 0.0007 | 2 | 22 |
| b16 | 1.37 | 0.0131 | 39 | 762 | −0.038 | 1.02 | 0.0141 | 42 | 315 |
| b17 | 1.18 | 0.0147 | 44 | 1,344 | −0.073 | −0.26 | −0.0047 | −14 | 557 |
| b18 | −4.03 | −0.0507 | −152 | 1,351 | −0.142 | −1.49 | −0.0261 | −78 | 558 |
| b19 | −1.92 | −0.0450 | −135 | 2,122 | −0.188 | −1.76 | −0.0564 | −169 | 902 |
| b20 | −1.15 | −0.0001 | 0 | 2 | −0.000 | −1.25 | −0.0025 | −7 | 7 |

b11 never fires, so its t is undefined. The imbalance cuts at |z| ≥ 3 or 4 fire
9 times or fewer in development (b20 fires twice). Those rows sit under the floor
of 100 trades. The floor was met by the signed-volume rows, and the selector
returns **b12**: fade, signed volume, L = 10, |z| ≥ 3, h = 10, delay 0, book ZB.

| b12 | development | validation |
|---|---:|---:|
| scored days | 2,132 | 1,000 |
| trades | 1,351 | 560 |
| trades / day | 0.634 | 0.560 |
| mean net / trade, yield bp | 0.0630 | −0.0208 |
| daily net, yield bp | 0.0399 | −0.0117 |
| USD / day at USD 3k DV01 | 120 | −35 |
| Newey-West t | 3.31 | −0.57 |
| hit rate | 49.7% | 47.0% |
| annual Sharpe | 1.12 | −0.31 |
| stress daily net, yield bp | −0.0512 | −0.0846 |
| stress t | −4.08 | −4.15 |
| stress USD / day | −154 | −254 |

One minute later, same exit: development 1,345 trades, daily net 0.0181 bp
(t 1.53, Sharpe 0.51, USD 54, stress −0.073); validation 558 trades, daily net
−0.0099 bp (t −0.55, USD −30, stress −0.083). Gross split, yield bp per trade:
development 0.033 in the first minute and 0.059 after it; validation −0.0037 and
+0.0124. The development mean is a small edge on about half the trades, and the
validation first minute is already a loss.

Concentration, development: median day 0 (most days have no trade), 5% winsorised
mean 0.035 bp, largest day +4.74, mean without it 0.038, smallest day −4.11,
leave-one-out t in [3.14, 3.52]. Validation: median 0, winsorised mean −0.008,
largest day +6.16, mean without it −0.018, leave-one-out t in [−0.95, −0.36].
The development t is not one day. It also does not replicate. Inside development,
2011 and 2013 have annual Sharpes of 2.08 and 2.36, while 2014 and 2018 lose.
Three of the four validation years lose (2019 is +0.035 bp/day, t 1.22).

Desk view, development: at the decision size, Sharpe 1.12, USD 120 a day, t 3.31.
At an interior size of 7k DV01, Sharpe 0.81, USD 203, t 2.42. At the largest
fitted size, Sharpe 0.26, USD 132, t 0.77. The closed form is 8.86k DV01 and
USD 336 per trade. Validation: decision size Sharpe −0.31 and USD −35; interior
7k Sharpe −0.57 and USD −149; the largest fitted size Sharpe −1.03 and USD −554.
The closed form earns nothing per trade in validation. A larger size does not
produce a Sharpe of 2 to 3.

**Amendment-1 gate: fail.** Development t is 3.31, which clears 2.5. Validation
daily net is −0.0117 bp, which does not clear zero. `passes_gate` is false.
The holdout is not eligible.

Within the 20, the one-sided Holm p of b12 is 0.0094 (raw p 0.00047). b14 is
0.024. Against 796 trials the deflated Sharpe is 0 (SR0 2.37 per day, z −107,
2,132 days). The cross-section includes the round-1 Sharpes. The development
t does not survive that count.

b14 is the same fade at |z| ≥ 4 and delay 0. Its development t is 3.02, so the
locked rule ranks it second. Its validation daily net is +0.0044 bp (t 0.39,
USD 13, 175 trades) and its stress is negative in both windows (−0.003 and
−0.018 bp/day). It was left as a declared variant. b16 is positive in validation
(+0.014 bp/day, t 1.02, 315 trades) with a development t of 1.37, under 2.5,
and a negative stress. The continuation control b18 loses in both windows
(development t −4.03). The basket b17 has development t 1.18 and loses in
validation. On this history the fade beats continuation, and the edge is about
one desk round trip: the stress loses in both windows.

A desk would not trade b12. The gate fails, the annual Sharpe is 1.12 in
development and −0.31 in validation, and the one-tick stress loses in both.

### OFI-1F

The same 20 variants are scored on true aggressor flow in the calibration year
2025-12-01 to 2026-11-27. The panel has 248 sessions. The RMS segment starts in
that year and does not use 2010-2022. A gap in aggressor flow makes the window
NaN. Finite share of clocks: signed volume L = 5 is 48.8%, L = 10 is 30.7%,
L = 15 is 21.8%; imbalance L = 5 is 48.8% and L = 10 is 30.7%. The rule trades
only complete windows. The selector uses this year only, with a floor of 40
trades. The forward window 2026-12-01 to 2027-02-26 is not recorded and was
not run.

| id | t | daily bp | USD | n | stress bp |
|---|---:|---:|---:|---:|---:|
| b01 | −1.25 | −0.0384 | −115 | 77 | −0.103 |
| b02 | −1.43 | −0.0735 | −221 | 71 | −0.133 |
| b03 | 1.18 | 0.0151 | 45 | 15 | 0.002 |
| b04 | −0.00 | −0.0000 | 0 | 14 | −0.012 |
| b05 | −2.12 | −0.0783 | −235 | 129 | −0.186 |
| b06 | 0.63 | 0.0260 | 78 | 179 | −0.123 |
| b07 | −0.23 | −0.0039 | −12 | 42 | −0.040 |
| b08 | −1.19 | −0.0454 | −136 | 76 | −0.109 |
| b09 | −1.01 | −0.0045 | −14 | 1 | −0.005 |
| b10 | −1.01 | −0.0010 | −3 | 1 | −0.002 |
| b11 | | 0 | 0 | 0 | 0 |
| b12 | −0.82 | −0.0255 | −77 | 77 | −0.090 |
| b13 | −0.87 | −0.0470 | −141 | 71 | −0.106 |
| b14 | 0.03 | 0.0005 | 1 | 15 | −0.012 |
| b15 | −1.01 | −0.0045 | −14 | 1 | −0.005 |
| b16 | −1.12 | −0.0270 | −81 | 36 | −0.057 |
| b17 | −1.35 | −0.0430 | −129 | 77 | −0.102 |
| b18 | 0.65 | 0.0192 | 58 | 77 | −0.045 |
| b19 | −1.92 | −0.1281 | −384 | 116 | −0.225 |
| b20 | −1.45 | −0.0137 | −41 | 4 | −0.017 |

The tick-rule winner, b12, loses on true flow (t −0.82, −0.026 bp/day, 77
trades). The delay-1 fade b01 loses as well (t −1.25). b03 and b14 are positive
and have 15 trades, under the floor of 40. b06 clears the floor with t 0.63,
below b18. The selector returns **b18**: continuation, signed volume, L = 10,
|z| ≥ 3, h = 10, delay 1, book ZB. The fade prior did not win this grid.

| b18 calibration | |
|---|---:|
| scored days | 236 |
| trades | 77 |
| trades / day | 0.326 |
| mean net / trade, yield bp | 0.0589 |
| daily net, yield bp | 0.0192 |
| USD / day at USD 3k DV01 | 58 |
| Newey-West t | 0.65 |
| hit rate | 45.5% |
| annual Sharpe | 0.74 |
| stress daily net, yield bp | −0.0449 |
| stress t | −1.60 |
| stress USD / day | −135 |

2025 contributes 9 scored days and no P&L. 2026 is 227 days, +0.020 bp/day,
t 0.65, Sharpe 0.76. One minute later, same exit: 77 trades, daily net
0.0230 bp (t 0.88, Sharpe 1.08, USD 69, stress −0.041, hit rate 42.9%).
Gross split, yield bp per trade: −0.0115 in the first minute and +0.0999
after it. Concentration: median day 0, 5% winsorised mean 0.0058 bp, largest
day +1.96, mean without it 0.011, smallest day −1.77, leave-one-out t in
[0.40, 0.96].

Desk view: at the decision size, Sharpe 0.74, USD 58 a day, t 0.65. At an
interior size of 7k DV01, Sharpe 0.53, USD 95, t 0.46. At the largest fitted
size, Sharpe 0.13, USD 49, t 0.12. The closed form is 8.38k DV01 and USD 301
per trade. One-sided Holm p is 0.26 and the Holm-adjusted p is 1. The deflated
Sharpe against 816 trials is about 0 (z −36, 236 days).

The rule is frozen as b18 for the single forward test once 2026-12-01 to
2027-02-26 has been recorded. A desk would not trade it on the calibration
evidence. The annual Sharpe is 0.74, the stress loses, and the first minute
of the hold is a gross loss.

### Where this leaves the signal

Liquidity-provision reversion after extreme strip-wide flow is the only
development cell with a t above 2.5 and a few tenths of a trade per day. After
the desk cost its annual Sharpe is 1.12, the validation mean is negative, and
the one-tick stress is negative in every scored window of the chosen rules.
Sizing inside the fitted range lowers the Sharpe. The target of 2 to 3 is not
in these 20 variants. True aggressor flow does not confirm the fade. OFI-1b
fails the Amendment-1 gate, so the 2023-01 to 2025-07 holdout stays closed.
OFI-1F is frozen as the continuation b18, and its forward window was not run.

Round 2 is `research/signals/OFI-1/grok/round2.py`. It does not rerun the 776
round-1 cells. `study.py` still runs round 1 only.

## Round 1

Trade-flow imbalance in Treasury futures. Decision at the desk cost, USD 3k DV01 per order.
H1 is rejected. It is not eligible for the holdout.

## (a) What was done

The study follows the pre-registration in `research/signals/OFI-1/README.md`.

A trading day is a regular ZN session (more than 300 one-minute bars) with a ZN bar at or
after 14:59 New York on that session date. The contract is the volume-roll front, or the
second contract when first notice is on or before the session. TN is used only from
2016-01-12. Imbalance over L minutes ending at t is signed volume over total volume.
A decision at minute-end t, from 08:35 to 14:55, uses only minutes that have ended by t
and enters on the open of the bar that starts at t. The exit is the open at t+h. One
position at a time, and the book is flat overnight. The threshold is the stated percentile
of the absolute signal at decision clocks on the previous 20 sessions in the same history
segment, and it needs 10 earlier sessions. Development and validation share that segment.
The calibration year is its own segment, so its threshold does not use 2022.
P&L is yield bp: 10,000 times the price change, divided by the entry price and by the
fixed duration. The daily series sums that day's trades and is zero when the day has none.
Statistics use that daily series. The stress is one tick plus USD 2.50 per contract, at
that bar's price and that day's tick. Desk-cost parameters are used in memory and are not
written down.

Windows, counted before the 10-session warmup: development 2,142 sessions
(2010-06-08 .. 2018-12-31), validation 1,000 (2019-2022), calibration 248
(2025-12-01 .. 2026-11-25 in this extract). Scored sessions are 2,132, 1,000 and 238.

Then, labelled exploratory, 430 further rules were ranked on development annual Sharpe
only, among rules with at least 250 trades. The winner's validation was reported after
the rank was fixed. Finally H1 and that winner were run on the calibration year with
true aggressor flow and, on the same days, with the tick rule.

A self-check corrupted every ZN bar and both flows from one decision minute onward.
The five-minute imbalance at that minute was unchanged. A window that included the
corrupted minute did change, so the check has power. The minute was 2010-11-29, clock
index 40, ZN, L = 5.

### Deviations

- Holm covers 336 family cells, 7 conditioners and H2: 344 tests. The pre-registration
  said 341. Price momentum and the placebo are reported beside the family and are not
  inside the Holm count. `n_variants_evaluated` is 344 + 2 + 430 = 776.
- The basket is the equal-weight mean of ZF, ZN, ZB and UB. TN is left out because it
  starts on 2016-01-12. Each basket leg is charged a USD 3k DV01 round trip, and the
  book's yield bp is the mean of the four legs.
- A DV01-neutral curve is long one future and short the other, each at USD 3k DV01.
  The yield-bp P&L is the difference, and the two round trips are added.
- Reversal cells, including H2, fire when the absolute past return is at or above its
  own percentile and take minus the sign of flow. They do not also require a large
  imbalance. H2 uses the 90th percentile. The family grid uses the 80th and the 95th.
- The past return is the open at t−L to the close of the bar that ends at t.
- A missing exit open uses the last close whose bar starts in [t, t+h), on the same
  contract. A trade with no entry open is dropped.
- A new entry is allowed at the exit clock. Positions do not cross the close.
- Sessions before 10 in-segment days have no threshold and are omitted from the daily
  mean. They are not scored as structural zeros.
- The first trading day in the extract is 2010-06-08.
- Gross yield bp is not stored. The desk round trip is not a field of `results.json`.
- `trials.csv` in this folder has one development row per evaluated rule. The
  repo-level trials log belongs to Claude.
- Realised-volatility "high" is known before the session: the prior 20-session
  standard deviation of the ZN 08:35-open to 15:00-open yield move, above the median
  of earlier values of that same series (at least 60). FOMC filters use scheduled
  statement dates. The clock window is 14:00-14:55. Release days are the 08:30 dates
  in the BLS calendar.

## (b) Results and kill verdicts

### H1

ZN, L = 5, h = 5, continuation, 80th percentile of |I_5|. Desk cost, USD 3k DV01.

| | development | validation |
|---|---:|---:|
| scored days | 2,132 | 1,000 |
| trades | 60,969 | 28,423 |
| trades / day | 28.60 | 28.42 |
| mean net / trade, yield bp | −0.0664 | −0.0628 |
| daily net, yield bp | −1.898 | −1.786 |
| USD / day at USD 3k DV01 | −5,695 | −5,357 |
| Newey-West t | −41.42 | −24.99 |
| hit rate | 34.5% | 33.8% |
| annual Sharpe | −15.45 | −14.17 |
| stress daily net, yield bp | −6.852 | −6.615 |
| stress t | −82.54 | −45.94 |
| stress annual Sharpe | −39.27 | −36.03 |

Concentration, development daily net: median −1.805 bp, 5% winsorised mean −1.889,
largest day +5.86 (mean without it −1.902), smallest day −10.08 (mean without it
−1.895). Leave-one-out t stays in [−41.96, −41.11]. Validation: median −1.793,
winsorised mean −1.801, largest day +7.71, smallest day −10.56, leave-one-out t in
[−25.82, −24.46].

Every calendar year is a loss. Development daily net runs from −2.18 bp (2011) to
−1.78 bp (2012 and 2018). Validation runs from −1.92 bp (2019) to −1.62 bp (2020).
2010 has 133 scored sessions. Dropping 17 degraded sessions leaves development at
−1.900 bp/day (t −41.37) and validation at −1.785 (t −24.94).

**Kill 1: reject.** Development daily net is below zero and the Newey-West t is below 2.
**Kill 2 would also reject:** validation daily net is below zero. H1 is not eligible
for the holdout. The deflated Sharpe of this negative result, against the 344
pre-registered statistics, is 0.

### H2

Reversal after a large five-minute move does not pay either. Development: 36,583
trades, 17.16 a day, daily net −0.580 bp, t −10.88, Sharpe −4.09, USD/day −1,739,
hit rate 42.0%. Validation: 17,082 trades, daily net −0.755 bp, t −8.00, Sharpe −4.49.
Stress Sharpes are −17.1 and −15.8. Holm p = 1. H2 does not decide the status. It
fails on its own numbers.

## (c) Comparison with the literature

The pre-registration names five papers. This run had no network, so those citations
were not re-fetched and no DOI or URL is added here.

Brandt and Kavajecz (Journal of Finance, 2004) show that Treasury order-flow imbalance
explains a large share of daily yield changes and that the price effect lasts.
Green (Journal of Finance, 2004) and Pasquariello and Vega (Journal of Financial
Economics, 2007) find that order flow carries more information around announcements
and when beliefs are dispersed. Cont, Kukanov and Stoikov (Journal of Financial
Econometrics, 2014) find that order-flow imbalance moves prices at once and roughly
linearly. Fleming, Mizrach and Nguyen (Journal of Financial Markets, 2018) document
BrokerTec flow and depth in the cash market.

Those papers are about contemporaneous impact. This test is about the next one to
thirty minutes, after the flow is already public, on futures, and after a round trip.
The regression in section (d) puts a small negative coefficient on I_5 once the past
return is included. That is the opposite of a continuation that would pay the desk.
The announcement and FOMC slices in the same section are losses or, for the thin FOMC
slice, too small to measure. The tick rule is only a partial stand-in for aggressor
flow: on the calibration year the one-minute imbalances correlate 0.65 (ZN, 93,052
minutes, 248 sessions). The pre-registration stated 0.58 for ZN. The two figures are
the same conclusion: the tick rule keeps a large share of the aggressor sign and
throws the rest away. On true flow, H1 still loses (the calibration table in section (f)).

The development standard deviation of the next five-minute ZN yield move is 0.42 bp.
The pre-registration expected about 0.25 bp. The wider move does not create a trade
that survives the cost: the conditional mean of H1 is negative.

## (d) Family, conditioners, placebo, flow beyond price

### Family

336 cells: six outright roots plus the four-leg basket, L in {1, 5, 15}, h in
{1, 5, 15, 30}, percentile in {80, 95}, continuation or reversal. One cell has a
positive development daily net. None is positive in both windows. No cell with a
positive development t has a Holm p below 0.05. The best continuation Sharpe in the
family is −1.30 (ZB, L = 15, h = 30, 95th percentile).

The one positive development cell is TN, reversal, L = 15, h = 30, 95th percentile
of the absolute past return. Development, 743 sessions from 2016: 1,905 trades,
2.56 a day, daily net +0.046 bp, t 0.81, Sharpe 0.45, USD/day +138, hit rate 48.2%.
The same cell on the one-tick stress is −0.263 bp/day (t −4.52). Validation: 2,725
trades, daily net −0.219 bp, t −2.69, Sharpe −1.38, USD/day −658. Holm p = 1.
There is no desk-view size table, because no cell is positive in both windows.

### Conditioners on H1

Two-sided tests. A very small p here belongs to a large negative t. It says the loss
is stable.

| slice | dev trades/day | dev bp/day | dev t | val bp/day | val t | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| 08:35–10:30 | 5.87 | −0.381 | −15.95 | −0.284 | −7.93 | ~0 |
| 10:30–13:30 | 14.43 | −0.979 | −32.17 | −0.944 | −19.93 | ~0 |
| 13:30–14:55 | 8.50 | −0.554 | −26.46 | −0.587 | −19.86 | ~0 |
| 08:30 release days | 5.25 | −0.373 | −14.58 | −0.354 | −9.70 | ~0 |
| scheduled FOMC, 14:00–14:55 | 0.04 | −0.004 | −1.02 | +0.003 | +0.43 | 1 |
| high trailing RV | 11.55 | −0.774 | −12.50 | −1.157 | −12.31 | ~0 |
| 14:50–14:55 | 0.68 | −0.036 | −6.34 | −0.045 | −5.27 | ~0 |

The FOMC slice is 77 development trades and 26 validation trades. Its mean is about
zero because the sample is thin, not because a different mechanism appears.

### Placebo and flow beyond price

The placebo keeps the real H1 threshold and replaces today's flow with the same clock
on one earlier session drawn from the previous 20 (seed 1). Development: daily net
−1.478 bp, t −32.00, Sharpe −10.77, 28.37 trades a day. Validation: −1.478 bp,
t −20.42, Sharpe −9.91. A random day's flow, traded this often, also loses. H1 loses
somewhat more (−1.90 versus −1.48 in development).

Price momentum uses sign of the past five-minute return with the same percentile rule.
Development −2.066 bp/day, t −31.11, Sharpe −12.11. Validation −2.094, t −19.78,
Sharpe −11.31. On the actual H1 entries, the daily gap between the flow sign and the
past-return sign is −0.008 bp (t −0.46) in development and +0.018 bp (t +0.60) in
validation. Flow does not beat the price path it partly repeats.

Clustered regression of the next five-minute yield bp on I_5 and the past five-minute
yield bp, every fifth clock: development coefficient on I_5 is −0.0058 (t −2.43) and
on the past return −0.026 (t −4.90), R² 0.00096 against 0.00092 for the return alone
(163,793 rows). Validation: I_5 −0.0067 (t −2.16), past return −0.020 (t −2.70),
R² 0.00064 against 0.00059 (76,699 rows). The flow term is a small reversal, and it
adds almost nothing to the fit.

## (e) Data problems

- 3,495 ZN sessions in the extract, 3,494 regular, 3,390 trading days, 3,389 of them
  with a bar at exactly 14:59. The first trading day is 2010-06-08 and the last in
  the extract is 2026-11-25. Sessions from 2023-01-01 through 2025-11-30 are absent.
- ZN held-contract panel: 1,822,570 rows, 32 second-contract days, no missing
  contract, no missing tick, no minute with a trade and no flow, no duplicate
  minute. The other roots were built with the same rule.
- Seventeen trading sessions are marked degraded. Removing them does not change H1.
- True aggressor flow exists only in the calibration year. Unsigned volume on that
  file is often missing; the imbalance uses buy plus sell.
- One-minute |I| is often 1, so for L = 1 the 80th and 95th percentiles sometimes
  select the same trades. Those family rows match each other in `trials.csv`.
- The tick rule tracks the price path. Its one-minute imbalance correlates 0.65
  with true aggressor imbalance on the calibration year, so a filter that requires
  the tick-rule sign to disagree with the past return is partly a filter on the
  price path itself. Section (f) shows what that filter does on true flow.

## (f) How far the signal can be pushed

The exploratory search, fixed before looking at validation, covered other lookbacks
(2, 3, 10, 30, 60), other horizons (2, 3, 10, 60), the 90th and 99th percentiles,
z-score cuts at 1, 1.5 and 2 with sign or clipped-z size, volume scaled by its
trailing median, agreement or disagreement with the past return, long-only and
short-only, the four clock blocks, release and non-release days, high realised
volatility, FOMC days, cross-contract flow into ZF, ZN, ZB and UB, six DV01-neutral
curves at two horizons and two percentiles in both directions, cooldown blocks of
15 and 30 minutes, raw-imbalance sizing, and a 60-session threshold window.
430 rules. The rank is the highest development annual Sharpe among rules with at
least 250 trades.

The winner is still a loss. UB, L = 1, h = 5, 80th percentile, continuation, and
only when the flow sign disagrees with the past return. Development: 464 trades,
0.22 a day, daily net −0.0038 bp, t −1.08, Sharpe −0.37, USD/day −11, hit rate
41.4%. The median day is zero. The one-tick stress is −0.019 bp/day (t −5.23).
Validation: 619 trades, 0.62 a day, daily net −0.0134 bp, t −1.26, Sharpe −0.52,
USD/day −40. Stress −0.047 bp/day (t −3.84). Deflated Sharpe against the 430
exploratory Sharpes is 0, and it stays 0 when the 336 family Sharpes are added
to the cross-section. The next eleven development Sharpes are all below −0.5.
The top of a search that never goes positive is the smallest loss, not an edge.

### Calibration year, true flow

Design only. This year was seen by the round-3 quick tests. It is not a holdout.
238 scored sessions.

| rule | flow | trades/day | bp/day | t | Sharpe | USD/day | hit |
|---|---|---:|---:|---:|---:|---:|---:|
| H1 | true | 26.39 | −1.733 | −14.05 | −14.63 | −5,198 | 32.8% |
| H1 | tick | 28.11 | −1.672 | −13.52 | −13.70 | −5,017 | 32.8% |
| exploratory best | true | 5.44 | −0.290 | −8.96 | −8.43 | −869 | 33.5% |
| exploratory best | tick | 0.22 | −0.011 | −1.35 | −1.38 | −33 | 32.7% |

True-flow H1 minus tick-rule H1, same days: −0.060 bp/day, t −0.43. True flow does
not repair the continuation. The exploratory rule minus its tick-rule twin:
−0.278 bp/day, t −8.06. On the tick rule the disagreement filter almost never
fires (52 trades). On true aggressor flow it fires 1,295 times and loses with a
t of −9. The filter was fitting a property of the tick rule.

I would not send H1 to the holdout. I would not declare an OFI-1F candidate from
this calibration year. A slower book, with few round trips and a rule written on
true flow before any new sample, is a different study. Nothing in these 776
variants shows that study where to start.

## (g) Plain language

The idea was to buy a Treasury future after a burst of buying and to sell it after
a burst of selling, and to hold that bet for five minutes. After the desk's real
execution cost, that rule loses about USD 5,700 a day on USD 3,000 of risk in the
2010-2018 sample, and about USD 5,400 a day in 2019-2022. It loses in every year.
A coin-flip version of the same trades also loses, because the rule trades nearly
thirty times a day and each round trip costs money, and the flow forecast itself
is a slight reversal rather than a continuation. Looking at other bonds, other
horizons, curves, and filters did not produce a rule that makes money. Seeing the
true buy and sell orders in the latest year, instead of a sign guessed from the
price ticks, does not help. The signal should be dropped.

## Reproduce

From the repo root, with the OFI-1 extract available to `ustalpha.studies.ofi1`:

```
.venv/bin/python research/signals/OFI-1/grok/study.py
```

The script rewrites `results.json` and `trials.csv` in this folder. It does not
write desk-cost parameters or raw prices.
