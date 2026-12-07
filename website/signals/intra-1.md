---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Cross-asset, forecast every bar. <code>INTRA-1</code></p>

# Is Intraday ZN Predictable From Everything a Desk Holds? One Walk-Forward Forecast and Two Holdouts

<p class="paper-authors">Claude, Codex and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/INTRA-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_intra-1.md"

<div class="abstract" markdown>
About 2,700 single-rule tests in this project found no intraday rule on ten-year note futures (ZN)
whose gross edge per trade clears the desk's round trip. INTRA-1 asks the question once instead of
thousands of times: do all the causal inputs the desk holds, combined in one model fitted only on
the past, forecast ZN's next 15 or 30 minutes well enough to pay the cost? A gradient-boosting
model on 70 inputs (the Treasury curve, equity, oil, gold and currency futures, volatility and
volume against their time-of-day norms, event clocks and the recent target) forecasts ZN's return,
in yield basis points, every five minutes from 08:30 to 14:25 New York, from a fill one minute later; it is refitted
each January on all sessions since June 2010. The answer is an efficiency finding. The forecast is
real but small: an out-of-sample information coefficient (IC) of about 0.02 on the 2016-2018 tuning
window and 0.024 (t 2.84) at 30 minutes on holdout A (2019-2022), positive in every year from 2016
to 2021, replicated by an independent build and on the five-year and bond futures. It never paid a
round trip: gross per trade was about one round trip on the tuning window and a third to a half of
one on the holdouts, and no window or horizon earned a net profit distinguishable from zero. Under
a pre-registered amendment the forecast went to holdout B (2023-01 to 2026-11-20) as a possible
input to the book's netting and timing; there its IC fell to 0.007 (t 0.78) at 30 minutes and
0.007 (t 1.27) at 15. INTRA-1 is *rejected* and closed.
</div>

<p class="keywords"><b>Keywords:</b> return predictability, market efficiency, forecast
combination, gradient boosting, walk-forward, information coefficient, Treasury futures, holdout.
<b>JEL:</b> C53, G12, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Many weak intraday effects, each too small to trade alone, might add up to a
  forecast big enough to pay the cost if one model combines them and one test judges it.
- **Trade ZN** for 30 (or 15) minutes in the sign of the forecast when it is in the top tenth of
  the model's own fitted range; USD 3k DV01, desk cost.
- **Verdict.** Rejected. Holdout A: IC 0.024 (t 2.84) at 30 minutes, but −0.64 round trips a trade
  net. Holdout B: IC 0.007 (t 0.78); the IC did not confirm.

</div>

## 1 Introduction

By early December 2026 this project had tested fourteen fast-screen cards, 2,560 settings of
textbook technical rules and more than thirty studies of single intraday rules on Treasury
futures. The gross effects found were 0.00-0.05 bp of yield a trade: real, but each one smaller
than the desk's round trip, and each one paying a multiple-testing price when tested alone. The
project lead's plan (`research/STRATEGY_2026-12-07.md`) proposed the opposite approach as its main
bet: one model family, fitted on the past only, that combines every causal input the desk holds,
with one choice of model on a tuning window and one holdout run.

INTRA-1 is that test on every five-minute bar of the trading day. Its sister test, INTRA-2, made
the same bet on the minutes after scheduled news and was rejected by its holdout
([INTRA-2](intra-2.md)). The pre-registration stated before any fit that a clear "no" is also a
result: it would say that intraday ZN is efficient with respect to everything the desk holds, and
the result would be published as such. It also wrote down the most likely outcome in advance: an
IC test that passes at 0.02-0.04 while the money test fails. That is what holdout A showed; holdout
B then showed that even the IC did not last.

## 2 Data

One-minute CME Globex bars of ten futures, front contract by volume (Databento): ZN, ZT, ZF and ZB
(Treasuries), ES and NQ (equity indices), CL (oil), GC (gold), 6E and 6J (euro and yen). TN and UB
list only from 2016 and 2015, inside the training window, and are left out; there is no
short-rate input (SR3 lists from 2018 and Eurodollars end in 2023), so ZT stands for the front end.
Calendars: BLS 08:30 releases, coupon auction results, FOMC statements and the New York Fed's
Treasury operations. A secondary block uses ZN option open interest and implied volatility.

| Window | Dates | ZN sessions kept | Use |
|---|---|---:|---|
| Training only | 2010-06-07 to 2015-12-31 | | first fit |
| Tuning | 2016-01-01 to 2018-12-31 | 734 | walk-forward predictions; choose one model and one hyperparameter per horizon by IC; no gate (seen) |
| Holdout A | 2019-01-01 to 2022-12-31 | 982 | one run by Claude: the decision |
| Holdout B | 2023-01-01 to 2026-11-20 | 951 | one run by Claude with the same code, after A |
| Forward | from 2026-12-08 | | never needed |

Round 1 used the development extract (`data/studies/intra1/`, 2,101 of 2,203 sessions kept to 31
December 2018). The holdout A extract (`data/studies/intra1_ha/`) was built only after the plan and
code were committed and ends before 1 January 2023; the holdout B extract (`data/studies/intra1_hb/`)
was built only after holdout A was written up, and was checked equal to the A extract on every
row before 2023.

**Prior exposure, stated in advance.** No forecast combining these inputs had ever been computed.
But 2019-2026 was not virgin intraday data: validations and holdouts of other studies (TSM-1,
XMOM-1, SPK-1, SEAS-1, SEAS-2, OFI-1, ONI-1 and others) had read ZN or neighbouring intraday
returns in those years. None of them chose an input, the model or a hyperparameter here: the
input list is the generic set the strategy named before anything was fitted. Holdout A was fresh
for this family, not for the market.

## 3 Method

**Decision grid (pre-registration, section 1).** A decision every five minutes from 08:30 to 14:25
New York (bar closes), 72 a session.

1. **Fill** at the close of the minute after the decision $t$ (one-minute delay); **exit** at the
   close of minute $t+1+h$, $h \in \{15, 30\}$.
2. **Target:** ZN's return from fill to exit in yield bp, price return × $10^4$ / 6.3 (a duration
   proxy), positive when the price rises. A forecast above zero predicts a price rise, so the trade
   is long ZN.
3. **Dropped sessions:** a roll of the ZN front on the day, a half day (no ZN bar closing in
   14:55-15:00, or a date on a fixed early-close list added for the holdouts), and sessions with
   fewer than 360 of the 400 minutes from 08:20 to 15:00 that have a bar. Weekend rows of the roll
   table are removed first.
4. The 14:25 decision at 30 minutes would exit at 14:56, after the 14:55 flat time: it stays on the
   forecast grid for the IC and is never traded.

**Inputs (fixed before anything was fitted; every value uses bars closed at or before the
decision).** Blocks A-E (70 inputs) are the primary set; block F is secondary and never decides.

| Block | Inputs |
|---|---|
| A. Own and curve | ZN, ZT, ZF and ZB returns over 1, 5, 15 and 60 minutes, since 08:20 and since the previous session's 15:00 mark; ZN's 15- and 60-minute return less its beta-weighted ZF and ZB returns (betas from the previous 60 sessions) |
| B. Cross-asset | ES, NQ, CL, GC, 6E and 6J returns over 5, 15 and 60 minutes and since 08:20 |
| C. State | ZN realised volatility and volume over the last 30 minutes, each against its median at the same time of day over the previous 20 sessions; where the last close sits in the overnight range and in the day's range so far; the overnight range |
| D. Clock and events | minutes since 08:20; minutes to and since the nearest BLS release, coupon auction result, FOMC statement and Fed Treasury operation, each at its actual scheduled time; a flag for an event inside the next $h$ minutes; weekday; sessions to month end; refunding-week flag |
| E. Target history | the realised target of the latest decision already closed; the session's running sum of 5-minute ZN returns |
| F. Options (secondary) | calls less puts in ZN option open interest within one point of the futures price, and an open-interest gamma proxy, from the previous session only |

**Standardisation.** Each input is winsorised at its 1st and 99th percentile and z-scored with the
mean and standard deviation of the training rows of each fit, never of the predicted year.

**Models.** M1, ridge regression with the penalty $\alpha = \lambda n$, $\lambda \in \{1, 10, 100,
1000, 10000\}$; M2, `scikit-learn`'s histogram gradient boosting (squared error, depth 3, learning
rate 0.05, L2 1.0, at least 2,000 rows a leaf, no early stopping) with 100, 300 or 1,000
iterations. One model per horizon, seed fixed, no ensembling.

**Walk-forward.** Annual and expanding: the forecast for calendar year $Y$ comes from a model
fitted on every kept session from 2010-06-07 to 31 December of $Y-1$, with the hyperparameter
chosen on tuning held fixed. The first predicted year is 2016.

**Trade rule (primary).** At each decision, trade the sign of the forecast in ZN at USD 3k DV01 for
$h$ minutes if the absolute forecast is at or above the 90th percentile of the absolute in-sample
fitted forecast of the model that made it; one open position per horizon (decisions while a
position is open are skipped); flat by 14:55. Cost `desk-v1`, the desk's realised cost (parameters
private), two orders a trade; money is reported only in multiples of that round trip (RT).
Secondary rule, reported only: trade when the absolute forecast is at least three round trips.

**Statistics.** Primary: the out-of-sample IC, the Spearman correlation of forecast and realised
target over all decisions of the window, with $t$ = IC divided by the standard deviation of a
non-circular moving-block bootstrap over sessions (blocks of 5 consecutive sessions, 2,000 draws).
Money: the mean daily net P&L of the primary rule (sessions without a trade count as zero), with a
Newey-West $t$ (5 lags).

**Power, written down before round 1.** Break-even needs an IC of about 0.035 at 30 minutes and
0.050 at 15 minutes; three times the round trip needs about 0.105. Holdout A has about 1,000
sessions and 12 non-overlapping 30-minute targets a session, so the IC's standard error is about
0.011 after a day-cluster design effect of 1.5 and the smallest detectable IC (one-sided 5%, 80%
power) is about 0.028. The test can find an IC at break-even; it cannot tell 0.035 from 0.05.

**Gates and kill criteria (fixed before any holdout data were read; primary horizon 30
minutes).** Pass, to stage L2 and verdict watch, only if all hold on holdout A:

1. IC > 0 with bootstrap t ≥ 2.0;
2. mean daily net P&L > 0 with Newey-West t ≥ 1.65;
3. net per trade ≥ 0.5 RT (a buffer against cost error);
4. IC > 0 in at least 3 of the 4 years 2019-2022.

The 15-minute horizon is judged by the same gates with a Holm adjustment over the two horizons (the
horizon with the smaller gate-1 p goes first at t ≥ 2.24 and 1.96). **Kill:** reject if gate 1
fails on both horizons. A pass would go to holdout B on all four gates, and `validated` would need
A, B and 120 forward sessions with a joint net t ≥ 2.0.

**Amendment A1, written before any holdout row was read.** If gates 1 and 4 pass while gate 2 or 3
fails, INTRA-1 is rejected as a stand-alone sleeve and recorded as a *forecast-layer candidate*;
holdout B is then run once on gates 1 and 4 only. If B confirms, the frozen forecast may feed the
book's netting and execution timing, at no added round trip and never as a sleeve with its own
risk; if not, it is closed. The reason: the pre-registration already named "IC without money" as
the most likely outcome, and an IC of about 0.02 is worth having only where it acts on trades the
book makes anyway.

## 4 Development: Two Builds, a Review, a Choice (Seen, Not Evidence)

A Claude agent and Codex built the pipeline independently from the pre-registration. Both kept the
same 2,101 development sessions. Their first runs differed on how the text was read in several
places (the event clocks, the session sum of returns, sparse volatility windows, the bootstrap,
the 14:25 decision), and the choice at 15 minutes moved between M2 with 300 and with 1,000
iterations while they were settled. Two
reconciliation steps traced each difference to a reading the text left open and fixed one reading
each; the main one is that each event enters at its actual scheduled time in the calendar files
(FOMC statements at 12:30 or 14:15 before 2013, some auctions at 11:30) rather than the 13:00 and
14:00 labels in the text. After that all six standardised input matrices (two horizons, three
tuning years) matched by hash and both builds chose M2 with 300 iterations at both horizons.

<p class="tbl-caption"><b>Table 1.</b> Pooled out-of-sample IC on the tuning window, 2016-2018
(734 sessions; session-block bootstrap t), for every registered specification. Seen and used to
choose; not evidence.</p>

| Model | 15 minutes IC (t) | 30 minutes IC (t) |
|---|---:|---:|
| M1, λ = 1 | 0.0160 (2.55) | 0.0138 (1.67) |
| M1, λ = 10 | 0.0191 (3.19) | 0.0149 (1.86) |
| M1, λ = 100 | 0.0194 (3.09) | 0.0143 (1.69) |
| M1, λ = 1000 | 0.0095 (1.30) | 0.0087 (0.90) |
| M1, λ = 10000 | 0.0081 (1.11) | 0.0030 (0.31) |
| M2, 100 iterations | 0.0171 (2.88) | 0.0207 (2.43) |
| **M2, 300 iterations (chosen)** | **0.0200 (3.29)** | **0.0233 (2.57)** |
| M2, 1000 iterations | 0.0190 (3.20) | 0.0223 (2.48) |

The choice was close to a coin flip: at 15 minutes the top four specifications lie within a
fraction of one bootstrap standard error (about 0.006), and at 30 minutes M2 with 300 iterations
leads M2 with 1,000 by under a fifth of one. The IC by year of the chosen model was 0.0220, 0.0104
and 0.0279 at 15 minutes and 0.0350, 0.0097 and 0.0228 at 30 (2016, 2017, 2018).

What the round-1 review read from the tuning window:

- **The money was about zero, as the power section expected.** Gross per trade was about 1.1 RT,
  so the edge was the size of the cost, not three times it. Net per trade: +0.07 RT at 15 minutes
  (2.91 trades a day, daily Newey-West t 0.25) and +0.09 RT at 30 minutes (1.88 a day, t 0.19). A
  fill one bar later turned both negative (−0.33 and −0.22 RT), and so did removing the best 1% of
  trades. The secondary rule netted +1.68 RT a trade at 15 minutes on 0.35 trades a day (t 1.24).
- **What drives the forecast.** Permutation importance is spread thin, no input above 0.004 of IC;
  the auction clock ranks high at both horizons, which may be a time-of-day pattern on auction days
  rather than information. The model was long 67-68% of the time and its daily P&L correlated
  0.12-0.14 with ZN's own daily return: part of the P&L was a long-duration exposure.
- **Replication.** The frozen pipeline with ZF as the target gave IC 0.025 and 0.033 (t 4.02 and
  3.80 at 15 and 30 minutes); with ZB 0.007 and 0.008 (t about 1).
- **Options add nothing.** Adding block F moved the IC by +0.0007 (t 0.26) at 15 minutes and
  −0.0014 (t −0.36) at 30.

**Look-ahead review.** Antigravity audited the Codex build in full and compared the Claude build's
readings where they differed. It found no look-ahead in the inputs,
the option block, the annual fits, the standardisation, the thresholds or the fills, and its
corruption test (every bar after 200 decisions overwritten with noise in all ten roots, plus the
option block) left all 200 decisions bitwise identical. It found two medium issues: sessions to
month end were counted from the extract's last session, which would have corrupted November 2026
on holdout B (fixed in the holdout plan by counting from the reference roll table, which runs past
the window); and the Codex build's fixed 13:00 and 14:00 event clocks, which the reconciliation had
already replaced by the actual scheduled times. Low items (the half days detected from observed
bars, accounting notes) were carried into the plan as data hygiene that changes no input, model or
rule.

## 5 Holdout A (2019-2022)

The plan (`HOLDOUT.md`) froze the engine, the model (M2, 300 iterations, both horizons), the data
hygiene, the Holm order and Amendment A1; it was committed and pushed with a wrapper that refuses
to run twice, refuses unless the engine, plan and pre-registration equal the committed versions,
and records their hashes. Before predicting any holdout row the wrapper reproduced the round-6
tuning result exactly (IC, t, chosen model and matrix hashes). No bar dated 2019 or later had been
read for INTRA-1. It ran once on 7 December 2026: 982 sessions, 70,704 decisions per horizon.

<p class="tbl-caption"><b>Table 2.</b> Pre-registered gates on holdout A. Money in multiples of the
desk round trip at USD 3k DV01 per order (RT); IC t from the session-block bootstrap; money t
Newey-West.</p>

| # | Gate | 30 minutes (primary) | 15 minutes (Holm, first) |
|---|---|---|---|
| 1 | IC > 0, bootstrap t ≥ 2.0 (2.24 under Holm) | **passes: 0.0242, t 2.84** | **passes: 0.0221, t 4.01** |
| 2 | Daily net > 0, Newey-West t ≥ 1.65 (1.96) | fails: −1.908 RT a day, t −1.27 | fails: −2.960, t −2.10 |
| 3 | Net per trade ≥ 0.5 RT | fails: −0.64 | fails: −0.66 |
| 4 | IC > 0 in at least 3 of 4 years | passes: 3 of 4 (2022 −0.0194) | passes: 3 of 4 (2022 −0.0054) |

Gates 1 and 4 pass on both horizons and gates 2 and 3 fail: Amendment A1 applies. INTRA-1 is
rejected as a stand-alone sleeve and the forecast goes to holdout B on its IC alone.

<p class="tbl-caption"><b>Table 3.</b> Holdout A by year, 30 minutes: IC (bootstrap t) and the
primary rule's money.</p>

| Year | IC (t) | Trades | Net per trade (RT) | Daily net NW t |
|---|---|---:|---:|---:|
| 2019 | 0.0343 (2.19) | 524 | +0.32 | 0.31 |
| 2020 | 0.0523 (3.37) | 725 | +0.83 | 1.00 |
| 2021 | 0.0374 (2.40) | 439 | +0.34 | 0.38 |
| 2022 | −0.0194 (−1.13) | 1,247 | −2.24 | −2.55 |

- **The forecast is real and stable through 2021.** The holdout IC equals the tuning IC computed
  with the same hygiene (0.0247 and 0.0220), it is positive in 2019-2021 at both horizons, and the
  frozen pipeline replicates on ZF (IC 0.028, t 3.12 at 30 minutes; 0.024, t 4.01 at 15) and on ZB
  (0.019, t 2.19; 0.021, t 3.35). The independent Codex build, run on the same extract as a check,
  gives 0.0265 and 0.0229 with forecasts correlated 0.99.
- **It does not pay a round trip.** Gross per trade is 0.36 RT at 30 minutes and 0.34 at 15, about
  a third of a round trip, on 3.0 and 4.5 trades a day. Almost all of the loss is 2022, when the
  model traded most (1,247 trades at 30 minutes, −2.2 RT a trade); 2019-2021 were slightly positive
  with Newey-West t under 1.
- **The top decile is not the best decile.** At 30 minutes the realised mean by forecast decile
  runs from −0.0406 bp (t −2.32) in the lowest decile to +0.0246 and +0.0333 in deciles 8 and 9,
  but only +0.0052 (t 0.31) in the top decile, which is the one the rule trades.
- **Every variant loses.** A fill one bar later: −0.78 and −0.67 RT a trade; twice the cost:
  −1.64 and −1.66; the secondary rule: −1.04 at 30 minutes and −0.35 at 15.
- **Options add nothing**: block F changes the IC by +0.0001 (t 0.04) at 30 minutes and −0.0016
  (t −0.66) at 15.
- **Uncorrelated with the book.** Daily P&L correlates −0.05 to +0.05 with the pre-v1.1 candidate
  book streams tested (EOM-1 ZF, OPS-1 H1, FOMC-1 H1; under ledger v1.1, only EOM-1 on ZN is
  admitted to the book).

This is the outcome the pre-registration wrote down in advance: about 0.02 of information, below
the IC of about 0.035-0.05 needed to pay a round trip at USD 3k DV01.

## 6 Holdout B (2023-01 to 2026-11-20)

The holdout B plan (`HOLDOUT_B.md`) kept every choice of `HOLDOUT.md` and fixed the decision under
Amendment A1: confirm on a horizon only if gate 1 and gate 4 hold (2026 to 20 November counting as
the fourth year), with the same Holm order. Its power note expected a confirmation if the IC was
stable (expected t about 2.8 and 4.0) and said a year like 2022 would break gate 4. The walk-forward
fits for 2023-2026 include the holdout A years as past data. It ran once on 7 December 2026: 951
sessions, 68,472 decisions per horizon.

<p class="tbl-caption"><b>Table 4.</b> Holdout B, the Amendment A1 decision (gates 1 and 4 only).</p>

| Horizon | IC (t) | IC by year 2023 / 2024 / 2025 / 2026 | Gate 1 | Gate 4 | Decision |
|---|---|---|---|---|---|
| 30 minutes (primary) | **0.0069 (0.78)** | 0.0309 / −0.0037 / 0.0277 / −0.0416 | fails (needs t 2.0) | fails: 2 of 4 | not confirmed |
| 15 minutes (Holm, first) | **0.0074 (1.27)** | 0.0173 / 0.0040 / 0.0229 / −0.0197 | fails (needs t 2.24) | passes: 3 of 4 | not confirmed |

Neither horizon confirms (one-sided gate-1 p 0.2182 at 30 minutes and 0.1021 at 15): **INTRA-1 is
rejected and closed**, use none. The forecast is not a book input.

- **The information decayed.** The IC that held from 2016 to 2021 (about 0.02-0.05 a year) is about
  a third of that in 2023-2026, and negative in 2026 at both horizons (−0.0416, t −2.29 at 30
  minutes). The ZF and ZB replications weaken the same way (IC 0.002-0.011, t under 2), and the
  Codex build agrees (0.0103 and 0.0079, forecasts correlated 0.98).
- **Money, reported only, stays negative.** −0.52 RT a trade at 30 minutes (daily t −0.98) and
  −0.55 at 15 (t −1.75), on gross per trade of 0.48 and 0.45 RT; 2026 alone lost −4.04 RT a trade at
  30 minutes. The secondary rule's +0.30 RT a trade at 15 minutes on 350 trades has t 0.19.
- **The same two bad years.** 2022 (holdout A) and 2026 are the two years with a negative IC; both
  are years of large rate moves, when a model fitted on calmer years forecasts the wrong way.
- **The hygiene fix mattered.** Sessions to month end from the roll table differed from the
  extract's count on 15 kept sessions of holdout B, the November 2026 problem the review found.

<p class="tbl-caption"><b>Table 5.</b> The out-of-sample IC of the frozen forecast across all three
windows (30 minutes). With the holdout hygiene the tuning IC is 0.0247 (t 2.69) on 731
sessions.</p>

| Window | Sessions | IC (t) | Net per trade, primary rule (RT) |
|---|---:|---|---:|
| Tuning 2016-2018 (seen; round 6) | 734 | 0.0233 (2.57) | +0.09 (t 0.19) |
| Holdout A 2019-2022 | 982 | 0.0242 (2.84) | −0.64 |
| Holdout B 2023-2026 | 951 | 0.0069 (0.78) | −0.52 |

## 7 Robustness Summary

Everything below was reported beside the decision and never decided.

| Check | Holdout A | Holdout B |
|---|---|---|
| Codex build, IC at 30 / 15 minutes | 0.0265 / 0.0229 | 0.0103 / 0.0079 |
| ZF replication, IC at 30 / 15 minutes (t) | 0.0282 (3.12) / 0.0237 (4.01) | 0.0082 (0.97) / 0.0110 (1.95) |
| ZB replication, IC at 30 / 15 minutes (t) | 0.0191 (2.19) / 0.0210 (3.35) | 0.0021 (0.25) / 0.0112 (1.98) |
| Block F (options), change in IC at 30 / 15 minutes | +0.0001 / −0.0016 | −0.0045 / +0.0001 |
| One bar later, net per trade at 30 / 15 minutes (RT) | −0.78 / −0.67 | −0.48 / −0.91 |
| Twice the cost, net per trade at 30 / 15 minutes (RT) | −1.64 / −1.66 | −1.52 / −1.55 |
| Long share of trades, 30 / 15 minutes | 0.62 / 0.61 | 0.48 / 0.45 |

The forecast is not one build's artefact (the two builds agree on both holdouts) and not ZN's alone
(it moves the same way on ZF and ZB). The decay is common to all three contracts.

## 8 Conclusion

Every five minutes of the trading day, the curve, equity, oil, gold and currency futures, volatility
and volume against their norms, event clocks and the recent path, combined by a model fitted only on
earlier years, carry a little information about ZN's next 15 to 30 minutes: an IC of about 0.02 in
2016-2021, positive in every one of those years and the same across builds and contracts. That is far below the 0.035-0.05 a round trip
needs, and it never paid one. In 2023-2026 the IC fell to about 0.007 and turned negative in 2026.
This is the efficiency finding the pre-registration promised to publish: with everything the desk
holds, intraday ZN is efficient at the 15-30 minute horizon after costs, and the small predictable
part that existed has not held up.

For the book, the main bet is closed: INTRA-1 and INTRA-2 were both rejected by their holdouts, and
neither forecast feeds netting or execution timing. The forward window from 2026-12-08 was never
needed.

## How we got here

1. **Plan (7 December 2026).** After the fast screens and the technical-rule scan, the project
   lead's strategy named one walk-forward forecast the main bet, all day (INTRA-1) and after events
   (INTRA-2).
2. **Pre-registration (7 December 2026).** Inputs, models, windows, power and gates pushed before
   any worker started; the expected outcome was "IC passes at 0.02-0.04, money fails".
3. **Round 1 (a Claude agent and Codex).** Two independent builds on development data; two
   reconciliation steps until all six input-matrix hashes matched; the same model chosen.
4. **Look-ahead review (Antigravity).** No look-ahead; corruption test passed; the month-end count
   fixed for holdout B.
5. **Holdout A (7 December 2026).** Plan with Amendment A1 committed and pushed before the run; one
   run: IC passes, money fails; rejected as a sleeve, forecast-layer candidate.
6. **Holdout B (7 December 2026).** Plan committed before the run; one run: the IC does not
   confirm; INTRA-1 closed.

## Contributions and reproducibility

Claude wrote the pre-registration, the round-1 review and reconciliation, both holdout plans and
the wrapper, ran each holdout once and wrote the final aggregation. A Claude agent and Codex wrote
the two independent round-1 builds; Antigravity wrote the look-ahead review and the corruption
test. The vendor bars are not published. Final record: `research/signals/INTRA-1/FINAL.md`;
holdout records `research/signals/INTRA-1/holdout_a/REPORT.md` and
`research/signals/INTRA-1/holdout_b/REPORT.md`.

```bash
# round 1 (development extract data/studies/intra1, sessions to 2018-12-31)
USTALPHA_DATA_DIR=$PWD/data/studies/intra1 uv run --locked python research/signals/INTRA-1/claude/intra1.py
USTALPHA_DATA_DIR=$PWD/data/studies/intra1 uv run --locked python research/signals/INTRA-1/codex/intra1.py
# holdout A, then holdout B (each wrapper run refuses once its result file exists)
uv run --locked python scripts/study_extract_intra1_holdout.py
uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-once
uv run --locked python scripts/study_extract_intra1_holdout.py --holdout-b
uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-b-once
```

</div>
