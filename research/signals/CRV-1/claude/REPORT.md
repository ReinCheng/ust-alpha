# CRV-1 study: Claude

## Round 2 (2026-12-01)

Part A: H1 unchanged under C1-C4 (−0.071 bp a day, t −2.58 development; −0.054, t −1.09
validation; the FOMC-afternoon skip is as registered).

Part B, CRV-1b: 20 fades declared in `round2.py` before scoring (committed 55e00da): long lookbacks
(L 180) or large moves (|z| ≥ 3), whole news days skipped (scheduled FOMC, 08:30 BLS releases,
coupon auctions: 980 of 2,142 development and 470 of 1,001 validation days), legs of USD 1k-3k DV01 at the desk cost for that
size, exits at 60 minutes, 15:00 or the next day's 15:00 settlement; single structures and a
four-structure book (2s5s, 5s30s, 2s5s10s, 10s30s).


**Gate: not passed** (no variant reaches development t 2.5; the best fail validation). Skipping news
days, smaller legs, slower holds and the book all leave the edge at a few dollars a day. Holding
overnight makes it worse. Nothing more can be drawn from intraday curve reversion with leg-by-leg
aggressive execution; the remaining lead is single-order spread execution (needs data the desk does
not yet have for its cost model).

## Round 1

Script `study.py` (reads only the SEAS-1 extract and the public calendars), results `results.json`.

## (a) What I did

The pre-registration as written: dense day × minute grids per contract in the traded contract;
structure moves and returns as DV01-weighted sums of leg yield-bp returns; z = the L-minute move over
its standard deviation at the decision clocks of the previous 20 trading days; decisions 08:35-14:55
(13:59-14:30 skipped on FOMC days); entry at the next minute's open; one position per structure at a
time; each leg pays the desk cost for two orders of its DV01 (fly belly USD 6k). No deviations.

## (b) Results (H1: 2s10s, L 60, |z| ≥ 2, fade, h 60; desk cost, USD 3k DV01 per leg)

| | days | trades a day | gross per trade | net per trade (hit) | daily net, t | USD a day |
|---|---|---|---|---|---|---|
| development 2010-06..2018 | 2,142 | 1.47 | +0.042 | −0.048 (49%) | −0.071, t −2.58 | −213 |
| validation 2019..2022 | 1,001 | 1.37 | +0.051 | −0.039 (46%) | −0.054, t −1.09 | −161 |

Kill criterion 1 fires: **H1 is rejected.** The curve does revert (gross +0.04-0.05 bp a trade in
both windows; the placebo with a random earlier day's signal loses the cost), but the two legs' cost
(about 0.09 bp a round trip at USD 3k per leg) is twice the edge.

## (c) Evidence

No peer-reviewed study of intraday futures curve reversion was found; this result agrees with the
unverified Gemini report that naive intraday curve and fly reversion does not pay after costs.

## (d) Family, conditioners, placebo

- **Family** (7 structures × L 15, 60, 180 × h 15, 60, to 15:00 × |z| 1.5, 2.5 × fade or follow =
  252 cells): 2 cells positive in both windows (5s30s follow, L 15, to 15:00, |z| 2.5: +0.014 /
  +0.049 bp a day, t 0.35 / 0.66; 5s30s fade, L 180, to 15:00: +0.005 / +0.000); best development t
  1.70 (2s10s, L 15, to 15:00, |z| 2.5, fade), validation −0.095 (t −1.74); Holm p 1.0 everywhere,
  deflated Sharpe 0.0.
- **Fade beats follow in every structure** (mean development t of the fade cells −2.8 to −11.8, of
  the follow cells −5.2 to −23.9): the reversion is real, the cost is the barrier.
- **Gross edges** of the strongest fades: 2s5s10s fly, L 180, to 15:00, |z| 2.5: +0.21 / +0.09 bp a
  trade; 5s30s, L 180, h 60: +0.08 / +0.12; 2s5s, L 180, h 60: +0.09 / +0.08. Against the cost on
  every leg: 0.7-2.5 times the gross at USD 1k per leg, 1.0-3.2 times at USD 3k. Only 5s30s and 2s5s
  at USD 1k per leg clear the cost, at about 0.35 trades a day: a few dollars a day.
- **Conditioners** (two-sided, per trade, development): auction days, release days, FOMC days, month
  ends and high volatility are not different (|t| ≤ 1.24).

## (e) Data problems

None that change a number.

## (f) How far it can be pushed

Intraday curve reversion is a real but small effect (a few hundredths of a bp per trade) that two
or three legs of execution cost remove. It could pay only with (1) execution of the whole structure
in one exchange spread order (CME inter-commodity spreads, one cost instead of two or three; the
desk's cost table has no such instruments yet), or (2) passive execution of the legs. As an
aggressive-execution signal it is dead.

## (g) Plain-language explanation

When the 2-year and 10-year futures move apart sharply within an hour, they do tend to come back a
little over the next hour or two: a few hundredths of a basis point per trade. But a curve trade
buys one contract and sells another, so it pays the execution cost twice, about twice what it
earns. The idea would only work if the whole curve trade could be executed for the price of one
order.
