# OFI-1 study: Claude

## Round 2 (2026-12-01)

Part A: H1 is unchanged under C1-C5 (decisions skip 13:59-14:55 on scheduled FOMC days; the loss
of about 1.9 bp a day, t about −41, is the same decision).

Part B, OFI-1b: 20 fades of extreme **strip-wide** flow declared in `round2.py` before scoring
(13424ed): for each of ZT, ZF, ZN, ZB, UB, the signed volume of the last L minutes divided by its
trailing 20-day same-clock root-mean-square; the strip score is their mean; when |score| ≥ z, fade
in the traded contract at the next minute's open and hold h minutes; variants over the traded
contract (ZF, ZN, ZT, ZB, UB, a DV01 basket), L 5-30, z 2.5-4, h 10-30, and controls (own-contract
flow only, the other four contracts only, price agreeing with flow). The declared pick (highest
development t) is v16, the same rule as v01 at a smaller order size; under the decision-size rule
its results are private and the public candidate is **v01** (ZF, L 10, |z| ≥ 3, h 10, USD 3k).

| v01, desk cost, USD 3k DV01 | development 2010-18 | validation 2019-22 |
|---|---|---|
| trades a day | 0.67 | 0.59 |
| daily net, bp (NW t) | +0.056 (4.01) | +0.013 (0.54) |
| USD a day, annual Sharpe | +167, 1.40 | +38, 0.28 |
| one minute later, daily net (t) | +0.029 (2.07) | +0.021 (0.97) |
| gross per trade: first minute / minutes 1-10 | +0.032 / +0.091 | −0.014 / +0.076 |
| one tick + USD 2.50, daily net | −0.059 | −0.088 |
| without the largest day | +0.053 | +0.002 |

**Gate (Amendment 1): passes** (development t 4.01 ≥ 2.5, validation > 0), but thinly: validation
is one day (2022-07-13) away from zero, 2020 loses, and the stress loses in both windows. What the
controls say: flow in ZF alone does nothing (v17, development t 0.46); the four other contracts'
flow alone keeps most of it (v18, t 3.47). The edge is the market-wide liquidity shock, not the
traded contract's own flow, and it is in the minutes after the first one (not bar bounce).
Independent replication: Gemini's round-1 exploratory rule (the same construction) found
development t 4.62 and validation +USD 33 a day; Grok's round-2 version traded in ZB fails
validation (−USD 35 a day). ZF is where it survives.

Part C, OFI-1F (one rule, no new search): v01 on true aggressor flow in the calibration year
2025-12..2026-11: +0.006 bp a day (t 0.12, +USD 17 a day; tick-rule flow on the same days −USD 264).
It does not improve with true flow in that year. The rule is frozen for the forward test.

How far it goes: a merged OFI-1b candidate (ZF strip-flow fade at USD 3k) is eligible for the
OFI-1L holdout once all four round-2 studies are in. Even if it holds, it is about USD 40-170 a
day: a diversifying sleeve at best, nowhere near the desk target.

## Round 1

Script `study.py` (reads only the extract and the public calendars), results `results.json`.

## (a) What I did

The pre-registration as written. Per contract, a dense grid of trading days × minutes 07:00-15:59
New York in the traded contract (front, or second from the front's first notice day); clock k is a
decision at the end of minute k−1, using flow of minutes k−L..k−1, entering at the open of minute k
and exiting at the open of minute k+h (else the last close before it). Thresholds use the decision
clocks of the previous 20 trading days only; one position at a time; daily series = the sum of a
day's trades. The causal self-check passes (corrupting every minute from clock k on leaves I_5(k)
and the day's threshold unchanged). The basket averages the four legs' signals and returns at equal
DV01 and pays four orders of USD 0.75k each. No deviations.

## (b) Results (H1: ZN, L 5, h 5, continuation, 80th percentile; desk cost, USD 3k DV01 per order)

| | days | trades a day | gross per trade | net per trade (hit) | daily net, t | USD a day |
|---|---|---|---|---|---|---|
| development 2010-06..2018 | 2,142 | 28.4 | −0.012 | −0.066 (34%) | −1.88, t −40.8 | −5,649 |
| validation 2019..2022 | 1,001 | 28.4 | −0.009 | −0.063 (34%) | −1.80, t −25.9 | −5,392 |
| calibration 2025-12..2026-11, tick flow | 248 | 27.0 | −0.005 | −0.060 | −1.61, t −12.7 | −4,828 |
| calibration, TRUE aggressor flow | 248 | 26.4 | | −0.067 | −1.76, t −13.2 | −5,276 |

Kill criterion 1 fires: **H1 is rejected.** Flow continuation has no edge even before costs (gross
slightly negative), and at 28 trades a day the cost (about 0.054 bp a round trip) is paid every
time. The hit rate is low because many 5-minute ZN moves are zero ticks.

## (c) Versus the literature

The papers document contemporaneous impact: flow and price move together within the minute
(Cont, Kukanov and Stoikov 2014; Brandt and Kavajecz 2004). Nothing here contradicts that. What is
missing is predictability of the next minutes from minute-level flow: by the end of the minute the
flow is already in the price.

## (d) Family, conditioners, placebo, flow beyond price

- **Family** (7 units × L 1, 5, 15 × h 1, 5, 15, 30 × 80th, 95th percentile × continuation or
  reversal after large moves = 336 cells): **no cell is positive in both development and
  validation.** The best development cell was an equal-DV01 basket charged as four orders below the
  decision size, so its figures are private; it lost in validation. Holm p 1.0, deflated Sharpe 0.0.
- **H2** (reversal after large 5-minute moves): −0.033 bp per trade net (t −11.2) in development,
  −0.046 in validation.
- **Flow beyond price**: daily Fama-MacBeth slopes of the next 5-minute return on I_5 and the past
  5-minute return: the past return reverts (t −10.4 development, −7.8 validation), the flow adds
  nothing consistent (−2.5, +0.6, +0.7). The price-momentum twin of H1 loses as much as H1.
- **Placebo** (flow of a random earlier day): −0.054 bp per trade, i.e. gross zero, cost paid.
- **Conditioners** (two-sided, per-trade): time of day, release days, FOMC afternoons and the last
  minutes before the settlement are all indistinguishable from the rest; high-volatility days are
  worse (t −2.8).
- **True flow, calibration year**: the 5-minute true and tick-rule imbalances correlate 0.63; on true
  flow the 288-cell grid's best cell has t 1.0 (ZT, L 1, h 30, 95th percentile, reversal).

## (e) Data problems

None that change a number. The tick rule on 1-second bars is a noisy proxy (correlation 0.37-0.58
with true one-minute imbalance), but the true-flow year gives the same answer.

## (f) How far it can be pushed

Not with aggressive execution on minute bars. The gross edges of every flow rule are within ±0.01
bp a trade against a 0.05 bp round trip. Where money could be in order flow: (1) sub-second book
signals (queue imbalance) used to time passive entries, which is what the desk's algo already does;
(2) flow as a conditioner of slower signals rather than a signal of its own. Neither is a standalone
5-30 minute alpha. The finding that past 5-minute returns revert is real but too small to trade at
this cost.

## (g) Plain-language explanation

We asked whether a burst of buying or selling in Treasury futures over the last few minutes tells us
where the price goes next. It does not: by the time a minute closes, the buying has already moved
the price, and the next minutes are a coin toss, slightly tilted back the other way. Trading on it
28 times a day would lose about USD 5,600 a day at USD 3k DV01, mostly the execution cost. The same
holds with the exchange's true buyer and seller labels in 2025-2026.
